"""图表生成模块

提供统计分析结果的可视化图表生成，包括：
- 九宫格热力图
- 局数-号码频次矩阵
- 五行频次对比柱状图
- p值分布直方图

设计依据: design.md §模块5 可视化模块
任务依据: tasks.md §5.1 图表生成
需求依据: requirements.md AC-5.1~5.5
"""

import os
import warnings
from typing import Optional

import matplotlib
matplotlib.use('Agg')  # 非交互式后端，避免显示窗口

import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np

from config.config_parser import load_config
from utils.logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# 模块级缓存（懒加载，避免重复扫描和文件 I/O）
# ============================================================================

_font_initialized: bool = False
_config_cache: dict | None = None

# ============================================================================
# 常量定义
# ============================================================================

# 洛书九宫数字布局（3×3矩阵位置）
# 行0: [4, 9, 2]  行1: [3, 5, 7]  行2: [8, 1, 6]
_JIUGONG_LAYOUT = np.array([
    [4, 9, 2],
    [3, 5, 7],
    [8, 1, 6],
])

# 宫位编号 → 宫位名称
_PALACE_NAMES = {
    1: '坎',
    2: '坤',
    3: '震',
    4: '巽',
    5: '中',
    6: '乾',
    7: '兑',
    8: '艮',
    9: '离',
}

# 五行名称与配色（暖色调低饱和）
_WUXING_COLORS = {
    '水': '#5B9BD5',  # 淡蓝
    '火': '#ED7D31',  # 暖橙
    '木': '#70AD47',  # 淡绿
    '金': '#FFC000',  # 淡金
    '土': '#A5A5A5',  # 暖灰
}

_WUXING_ORDER = ['水', '火', '木', '金', '土']

# 局数排序顺序：阳遁1-9 → 阴遁1-9
_JU_ORDER = [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]

# 热力图 colormap（暖色调）
_HEATMAP_CMAP = 'YlOrRd'


# ============================================================================
# 内部工具函数
# ============================================================================

def _setup_chinese_font() -> None:
    """配置 matplotlib 中文显示支持（懒加载，仅首次调用时执行）。

    从 config.yaml 读取 font_family 配置值作为首选字体，
    构建回退链：配置字体 → 硬编码候选列表 → 通用拉丁字体 → matplotlib 默认。
    同时关闭 unicode_minus 避免负号显示为方块。
    """
    global _font_initialized
    if _font_initialized:
        return

    # 读取配置中的首选字体
    vis_cfg = _get_visualization_config()
    configured_font = vis_cfg.get('font_family', 'SimHei')

    # 候选中文字体列表（已去重）
    font_list = ['SimHei', 'WenQuanYi Zen Hei', 'Noto Sans CJK SC',
                 'WenQuanYi Micro Hei', 'Droid Sans Fallback',
                 'Noto Sans SC',
                 'AR PL UMing CN', 'AR PL UMing TW',
                 'Ubuntu', 'Liberation Sans']

    # 查找系统中实际存在的中文支持字体
    available = set(f.name for f in fm.fontManager.ttflist)
    chinese_fonts = []
    for name in font_list:
        if name in available and name not in chinese_fonts:
            chinese_fonts.append(name)

    if not chinese_fonts:
        # 尝试模糊匹配
        for f in fm.fontManager.ttflist:
            if any(key in f.name.lower() for key in ['hei', 'cjk', 'noto', 'wqy', 'droid',
                                                        'uming', 'micro hei', 'simsun',
                                                        'microsoft yahei', 'song', 'fang']):
                if f.name not in chinese_fonts:
                    chinese_fonts.append(f.name)

    # 将配置字体插入回退链优先位置（若系统可用）
    if configured_font in available and configured_font not in chinese_fonts:
        chinese_fonts.insert(0, configured_font)
    elif configured_font in chinese_fonts:
        # 已在列表中，提升到最前
        chinese_fonts.remove(configured_font)
        chinese_fonts.insert(0, configured_font)
    else:
        logger.warning("配置字体 '%s' 在系统中不可用，使用回退字体", configured_font)

    # 构建完整回退链：通用拉丁字体 + 中文字体 + matplotlib 默认
    base_fallback = ['DejaVu Sans', 'Liberation Sans', 'Arial']
    existing_base = [f for f in base_fallback if f in available]
    existing_default = [f for f in plt.rcParams.get('font.sans-serif', [])
                        if f not in existing_base and f not in chinese_fonts]

    merged = existing_base + chinese_fonts + existing_default
    if merged:
        plt.rcParams['font.sans-serif'] = merged
        logger.debug("matplotlib 字体回退链: %s", merged)
    else:
        logger.warning("未找到合适的中文字体，图表中文可能显示为方块")

    plt.rcParams['axes.unicode_minus'] = False
    _font_initialized = True


def _get_output_dir() -> str:
    """获取图表输出目录（缓存配置，避免重复文件 I/O）。

    优先从 config.yaml 读取 output.charts_dir，
    失败时回退到默认路径 output/charts/。
    """
    config = _load_config_cached()
    charts_dir = config.get('output', {}).get('charts_dir', 'output/charts/')

    # 确保目录存在
    os.makedirs(charts_dir, exist_ok=True)
    return charts_dir


def _load_config_cached() -> dict:
    """加载并缓存配置（懒加载，仅首次读文件）。

    Returns:
        完整配置字典
    """
    global _config_cache
    if _config_cache is not None:
        return _config_cache
    try:
        _config_cache = load_config('config.yaml')
    except Exception:
        logger.warning("读取配置文件失败，使用空配置")
        _config_cache = {}
    return _config_cache


def _get_visualization_config() -> dict:
    """读取可视化相关配置（缓存配置，避免重复文件 I/O）。

    Returns:
        包含 dpi、figure_size、font_family 的字典
    """
    defaults = {'dpi': 150, 'figure_size': [12, 8], 'font_family': 'SimHei'}
    config = _load_config_cached()
    vis = config.get('visualization', {})
    return {
        'dpi': vis.get('dpi', defaults['dpi']),
        'figure_size': vis.get('figure_size', defaults['figure_size']),
        'font_family': vis.get('font_family', defaults['font_family']),
    }


def _save_figure(fig: plt.Figure, filename: str, output_dir: str) -> str:
    """保存图表到文件。

    Args:
        fig: matplotlib Figure 对象
        filename: 文件名（不含路径）
        output_dir: 输出目录

    Returns:
        完整文件路径
    """
    filepath = os.path.join(output_dir, filename)
    try:
        # 忽略 matplotlib 字体回退时的字形缺失警告（字符级回退机制仍能正确渲染）
        with warnings.catch_warnings():
            warnings.filterwarnings(
                'ignore',
                message=r'.*Glyph.*missing from font.*',
                category=UserWarning,
            )
            fig.savefig(filepath, dpi=fig.dpi, bbox_inches='tight',
                        facecolor='white', edgecolor='none')
        logger.info("图表已保存: %s", filepath)
    except Exception as e:
        logger.error("保存图表失败 (%s): %s", filepath, e)
        raise
    finally:
        plt.close(fig)
    return filepath


# ============================================================================
# 公开 API
# ============================================================================

def plot_jiugong_heatmap(
    ju_number: int,
    frequencies: dict[int, int | float],
    dun_type: str = '阳遁',
    output_dir: Optional[str] = None,
) -> str:
    """生成3×3九宫格热力图。

    颜色深浅表示各宫位频次高低，网格内标注宫位名称
    （坎/坤/震/巽/中/乾/兑/艮/离）及具体频次值。

    需求依据: requirements.md AC-5.1, AC-5.2
    设计依据: design.md §模块5

    Args:
        ju_number: 局数（1-9）
        frequencies: 宫位频次字典 {palace_number: frequency}
            palace_number 为整数 1-9，frequency 为数值
        dun_type: 遁法类型，用于标题，如 "阳遁" / "阴遁"
        output_dir: 输出目录，None 时从配置读取

    Returns:
        保存的图表文件完整路径

    Raises:
        ValueError: ju_number 不在 1-9 范围内
    """
    if not 1 <= ju_number <= 9:
        raise ValueError(f"局数必须在1-9之间，当前值: {ju_number}")

    _setup_chinese_font()
    vis_cfg = _get_visualization_config()
    if output_dir is None:
        output_dir = _get_output_dir()

    # 构建 3×3 数据矩阵
    data = np.zeros((3, 3), dtype=float)
    for row in range(3):
        for col in range(3):
            palace = int(_JIUGONG_LAYOUT[row, col])
            data[row, col] = float(frequencies.get(palace, frequencies.get(str(palace), 0)))

    figsize = vis_cfg['figure_size']
    fig, ax = plt.subplots(figsize=(figsize[0], figsize[1]), dpi=vis_cfg['dpi'])

    # 热力图（暖色调，白色背景）
    im = ax.imshow(data, cmap=_HEATMAP_CMAP, aspect='equal')

    # 隐藏坐标轴刻度
    ax.set_xticks([])
    ax.set_yticks([])

    # 在每个格子中标注宫位名称和频次
    for row in range(3):
        for col in range(3):
            palace = int(_JIUGONG_LAYOUT[row, col])
            name = _PALACE_NAMES.get(palace, str(palace))
            freq = data[row, col]
            # 宫位名称（大号）
            ax.text(col, row - 0.15, name, ha='center', va='center',
                    fontsize=18, fontweight='bold', color='#333333')
            # 频次值（小号）
            ax.text(col, row + 0.15, f'{freq:.0f}', ha='center', va='center',
                    fontsize=14, color='#555555')

    # 标题
    title = f'{dun_type}{ju_number}局 · 九宫宫位频次热力图'
    ax.set_title(title, fontsize=16, fontweight='bold', color='#333333', pad=15)

    # 颜色条
    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label('频次', fontsize=12, color='#555555')
    cbar.ax.tick_params(labelsize=10, colors='#555555')

    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    filename = f'jiugong_heatmap_{dun_type}{ju_number}.png'
    return _save_figure(fig, filename, output_dir)


def plot_ju_number_frequency_matrix(
    frequencies: dict[str, dict[str, int]],
    lottery_type: str = 'ssq',
    number_type: str = 'red',
    output_dir: Optional[str] = None,
) -> str:
    """生成局数-号码频次热力图矩阵。

    横轴为号码（01-33 或 01-35），纵轴为18个局数
    （阳遁1-9 + 阴遁1-9），颜色深浅表示频次。

    需求依据: requirements.md AC-5.3
    设计依据: design.md §模块5

    Args:
        frequencies: 局数-号码频次字典
            格式: {dun_ju: {number: count}}，如 {"阳遁1": {"01": 45, ...}, ...}
        lottery_type: 彩种类型，'ssq'（双色球）或 'lotto'（大乐透）
        number_type: 号码类型，'red' 或 'blue'
        output_dir: 输出目录，None 时从配置读取

    Returns:
        保存的图表文件完整路径
    """
    _setup_chinese_font()
    vis_cfg = _get_visualization_config()
    if output_dir is None:
        output_dir = _get_output_dir()

    # 确定号码范围
    if lottery_type == 'ssq':
        max_num = 33 if number_type == 'red' else 16
    elif lottery_type == 'lotto':
        max_num = 35 if number_type == 'red' else 12
    else:
        raise ValueError(f"无效的彩种类型: {lottery_type}，仅支持 'ssq' 或 'lotto'")

    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    # 构建 18 × max_num 矩阵
    matrix = np.zeros((18, max_num), dtype=float)
    for i, ju in enumerate(_JU_ORDER):
        ju_data = frequencies.get(ju, {})
        for j, num in enumerate(all_numbers):
            matrix[i, j] = float(ju_data.get(num, 0))

    figsize = vis_cfg['figure_size']
    fig, ax = plt.subplots(figsize=(figsize[0], figsize[1] * 1.2), dpi=vis_cfg['dpi'])

    # 热力图
    im = ax.imshow(matrix, cmap=_HEATMAP_CMAP, aspect='auto')

    # 设置坐标轴
    ax.set_xticks(np.arange(max_num))
    ax.set_xticklabels(all_numbers, fontsize=7, rotation=90)
    ax.set_yticks(np.arange(18))
    ax.set_yticklabels(_JU_ORDER, fontsize=9)

    ax.set_xlabel('号码', fontsize=12, color='#333333')
    ax.set_ylabel('局数', fontsize=12, color='#333333')

    # 标题
    type_name = '红球' if number_type == 'red' and lottery_type == 'ssq' else \
                '蓝球' if number_type == 'blue' and lottery_type == 'ssq' else \
                '前区' if number_type == 'red' and lottery_type == 'lotto' else '后区'
    lottery_name = '双色球' if lottery_type == 'ssq' else '大乐透'
    title = f'{lottery_name}{type_name} · 局数-号码频次矩阵'
    ax.set_title(title, fontsize=14, fontweight='bold', color='#333333', pad=15)

    # 颜色条
    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label('出现频次', fontsize=11, color='#555555')
    cbar.ax.tick_params(labelsize=9, colors='#555555')

    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')

    filename = f'ju_number_matrix_{lottery_type}_{number_type}.png'
    return _save_figure(fig, filename, output_dir)


def plot_wuxing_frequency_comparison(
    frequencies: dict[str, dict[str, int]],
    lottery_type: str = 'ssq',
    output_dir: Optional[str] = None,
) -> str:
    """生成五行频次对比分组柱状图。

    横轴为18个局数，每组5个柱子分别代表
    水、火、木、金、土五行的出现频次。

    需求依据: requirements.md AC-5.4
    设计依据: design.md §模块5

    Args:
        frequencies: 五行频次字典
            格式: {dun_ju: {wuxing: count}}，如 {"阳遁1": {"水": 120, ...}, ...}
        lottery_type: 彩种类型，用于标题
        output_dir: 输出目录，None 时从配置读取

    Returns:
        保存的图表文件完整路径
    """
    _setup_chinese_font()
    vis_cfg = _get_visualization_config()
    if output_dir is None:
        output_dir = _get_output_dir()

    # 提取有数据的局数并按顺序排列
    available_ju = [ju for ju in _JU_ORDER if ju in frequencies]
    if not available_ju:
        available_ju = list(frequencies.keys())
        # 尽量按标准顺序排序
        available_ju.sort(key=lambda x: _JU_ORDER.index(x) if x in _JU_ORDER else 999)

    n_groups = len(available_ju)
    n_bars = 5  # 五行
    bar_width = 0.15
    x = np.arange(n_groups)

    figsize = vis_cfg['figure_size']
    fig, ax = plt.subplots(figsize=(figsize[0] * 1.5, figsize[1]), dpi=vis_cfg['dpi'])

    for i, wuxing in enumerate(_WUXING_ORDER):
        values = []
        for ju in available_ju:
            ju_data = frequencies.get(ju, {})
            values.append(float(ju_data.get(wuxing, 0)))

        offset = (i - n_bars / 2 + 0.5) * bar_width
        ax.bar(x + offset, values, bar_width, label=wuxing,
               color=_WUXING_COLORS[wuxing], edgecolor='white', linewidth=0.5)

    ax.set_xlabel('局数', fontsize=12, color='#333333')
    ax.set_ylabel('出现频次', fontsize=12, color='#333333')

    lottery_name = '双色球' if lottery_type == 'ssq' else '大乐透'
    ax.set_title(f'{lottery_name} · 五行频次对比（按局数分组）',
                 fontsize=14, fontweight='bold', color='#333333', pad=15)

    ax.set_xticks(x)
    ax.set_xticklabels(available_ju, fontsize=9, rotation=45, ha='right')
    ax.legend(title='五行', fontsize=10, title_fontsize=11,
              frameon=True, facecolor='white', edgecolor='#CCCCCC')

    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color('#CCCCCC')
    ax.spines['bottom'].set_color('#CCCCCC')
    ax.tick_params(colors='#555555')
    ax.set_facecolor('white')
    fig.patch.set_facecolor('white')

    # 添加网格线
    ax.yaxis.grid(True, linestyle='--', alpha=0.3, color='#AAAAAA')
    ax.set_axisbelow(True)

    filename = f'wuxing_comparison_{lottery_type}.png'
    return _save_figure(fig, filename, output_dir)


def plot_p_value_distribution(
    p_values: list[float],
    output_dir: Optional[str] = None,
) -> str:
    """生成p值分布直方图，并标注显著性阈值线。

    绘制所有检验的原始p值分布，叠加 0.05 显著性阈值红色虚线。

    需求依据: requirements.md AC-5.5
    设计依据: design.md §模块5

    Args:
        p_values: 原始 p 值列表（浮点数，范围 [0, 1]）
        output_dir: 输出目录，None 时从配置读取

    Returns:
        保存的图表文件完整路径
    """
    _setup_chinese_font()
    vis_cfg = _get_visualization_config()
    if output_dir is None:
        output_dir = _get_output_dir()

    if not p_values:
        raise ValueError("p_values 不能为空列表")

    # 过滤有效p值
    valid_p = [float(p) for p in p_values if 0 <= float(p) <= 1]
    if not valid_p:
        raise ValueError("p_values 中无有效数值（必须在 [0, 1] 范围内）")

    figsize = vis_cfg['figure_size']
    fig, ax = plt.subplots(figsize=(figsize[0], figsize[1]), dpi=vis_cfg['dpi'])

    # 直方图（暖色调）
    n_bins = min(30, max(10, len(valid_p) // 5))
    ax.hist(valid_p, bins=n_bins, color='#ED7D31', edgecolor='white',
            alpha=0.85, linewidth=0.5)

    # 显著性阈值线 0.05
    ax.axvline(0.05, color='#C0504D', linestyle='--', linewidth=2,
               label='显著性阈值 α=0.05')

    # 标注阈值线两侧的数量
    below = sum(1 for p in valid_p if p < 0.05)
    above = len(valid_p) - below
    ax.text(0.025, ax.get_ylim()[1] * 0.95, f'p<0.05: {below}次',
            fontsize=11, color='#C0504D', fontweight='bold',
            ha='center', va='top')
    ax.text(0.25, ax.get_ylim()[1] * 0.95, f'p≥0.05: {above}次',
            fontsize=11, color='#555555',
            ha='center', va='top')

    ax.set_xlabel('p 值', fontsize=12, color='#333333')
    ax.set_ylabel('检验次数', fontsize=12, color='#333333')
    ax.set_title('p 值分布直方图（Bonferroni校正前）',
                 fontsize=14, fontweight='bold', color='#333333', pad=15)

    ax.legend(fontsize=10, frameon=True, facecolor='white', edgecolor='#CCCCCC')

    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color('#CCCCCC')
    ax.spines['bottom'].set_color('#CCCCCC')
    ax.tick_params(colors='#555555')
    ax.set_facecolor('white')
    fig.patch.set_facecolor('white')

    ax.set_xlim(-0.02, 1.02)
    ax.yaxis.grid(True, linestyle='--', alpha=0.3, color='#AAAAAA')
    ax.set_axisbelow(True)

    filename = 'p_value_distribution.png'
    return _save_figure(fig, filename, output_dir)
