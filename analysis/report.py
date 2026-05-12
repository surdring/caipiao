"""报告生成模块

生成 Markdown 格式的统计检验报告，包含实验概述、数据概况、排盘标签分布、
卡方检验结果、Z-Score 异常、频次排名和科学结论共 7 部分。

设计依据: design.md §模块6 报告生成模块
tasks 依据: tasks.md §6.1 报告生成器
需求依据: requirements.md §需求6 报告生成模块 AC-6.1~AC-6.10
"""

import os
from datetime import datetime
from typing import Optional

from utils.logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# 常量与配置
# ============================================================================

_DEFAULT_OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'output', 'reports'
)

# 彩种中文映射
_LOTTERY_TYPE_NAME = {
    'ssq': '双色球',
    'lotto': '大乐透',
}

# 免责声明（强制包含）
_DISCLAIMER = (
    '> **免责声明**：彩票为独立随机事件，历史统计异常不等于未来预测有效。'
    '本报告为事后统计实验，非前瞻性预测工具。'
)


# ============================================================================
# 核心函数
# ============================================================================

def determine_conclusion(p_adjusted: float, cramers_v: float) -> str:
    """三段式结论判定

    依据 design.md §模块6 结论判定逻辑：
    - p_adjusted ≥ 0.05 → 验证了彩票结果在奇门历法上的随机分布一致性
    - p_adjusted < 0.05 且 V < 0.1 → 效应量极小，实际意义有限
    - p_adjusted < 0.05 且 V ≥ 0.1 → 需进一步验证是否为随机聚类

    Args:
        p_adjusted: Bonferroni 校正后 p 值
        cramers_v: Cramér's V 效应量

    Returns:
        科学结论文本（中文）
    """
    if p_adjusted >= 0.05:
        return "验证了彩票结果在奇门历法上的随机分布一致性"
    elif p_adjusted < 0.05 and cramers_v < 0.1:
        return "存在统计显著差异，但效应量极小，实际意义有限"
    else:
        return "定位异常分布的时间窗口，需进一步验证是否为随机聚类"


def format_test_results_table(results: list[dict]) -> str:
    """格式化卡方检验结果表（Markdown 表格）

    表格列：标签维度 / χ² / df / p / p_adjusted / Cramér's V

    Args:
        results: chi_square_test() 或 load_chi_square_results() 返回的结果字典列表

    Returns:
        Markdown 表格字符串
    """
    if not results:
        return "暂无卡方检验结果数据。\n"

    lines = [
        "| 标签维度 | 映射方案 | χ² | df | p | p_adjusted | Cramér's V | 结论 |",
        "|----------|----------|------|-----|------|-------------|------------|------|",
    ]

    for r in results:
        label = r.get('label_dimension', '-')
        scheme = r.get('mapping_scheme', '-')
        chi2 = r.get('chi2', 0.0)
        df = r.get('df', 0)
        p_val = r.get('p_value', 1.0)
        p_adj = r.get('p_adjusted', 1.0)
        v = r.get('cramers_v', 0.0)
        sig = "显著" if r.get('significant', False) else "不显著"

        # 格式化数值，保留适当精度
        chi2_str = f"{chi2:.4f}" if chi2 != 0.0 else "-"
        p_str = f"{p_val:.6f}" if p_val != 1.0 else "-"
        p_adj_str = f"{p_adj:.6f}" if p_adj != 1.0 else "-"
        v_str = f"{v:.4f}"

        lines.append(
            f"| {label} | {scheme} | {chi2_str} | {df} | {p_str} | {p_adj_str} | {v_str} | {sig} |"
        )

    return "\n".join(lines) + "\n"


def _format_anomalies_table(anomalies: list[dict], max_rows: int = 30) -> str:
    """格式化 Z-Score 异常号码列表（Markdown 表格）

    Args:
        anomalies: detect_anomalies() 返回的异常列表
        max_rows: 最多展示行数，超出部分提示省略

    Returns:
        Markdown 表格字符串
    """
    if not anomalies:
        return "暂无 Z-Score 异常号码数据。\n"

    lines = [
        "| 标签维度 | 标签值 | 号码 | 类型 | 观测频次 | 期望频次 | Z-Score | 方向 |",
        "|----------|--------|------|------|----------|----------|---------|------|",
    ]

    displayed = anomalies[:max_rows]
    for a in displayed:
        label_dim = a.get('label_dimension', '-')
        label_val = a.get('label_value', '-')
        number = a.get('number', '-')
        num_type = a.get('number_type', '-')
        observed = a.get('observed', 0)
        expected = a.get('expected', 0.0)
        z_score = a.get('z_score', 0.0)
        direction = "偏高" if a.get('direction') == 'over' else "偏低"

        exp_str = f"{expected:.2f}"
        z_str = f"{z_score:.4f}"

        lines.append(
            f"| {label_dim} | {label_val} | {number} | {num_type} | {observed} | {exp_str} | {z_str} | {direction} |"
        )

    if len(anomalies) > max_rows:
        lines.append(
            f"\n> 共 {len(anomalies)} 条异常记录，仅展示前 {max_rows} 条。"
        )

    return "\n".join(lines) + "\n"


def _format_frequency_ranking(
    frequencies: dict,
    label_value: Optional[str] = None,
    top_n: int = 5,
) -> str:
    """格式化频次排名文本（Top N / Bottom N）

    Args:
        frequencies: 频次字典 {number: count} 或嵌套 dict
        label_value: 标签值（如"阳遁5"），为 None 时取第一个键
        top_n: 排名数量

    Returns:
        Markdown 文本字符串
    """
    if not frequencies:
        return "暂无频次统计数据。\n"

    # 处理嵌套结构（frequencies 可能是 {label_value: {number: count}}）
    if isinstance(frequencies, dict) and frequencies:
        first_val = next(iter(frequencies.values()))
        if isinstance(first_val, dict):
            # 嵌套结构，取指定 label_value 或第一个
            if label_value and label_value in frequencies:
                freq_dict = frequencies[label_value]
            else:
                freq_dict = next(iter(frequencies.values()))
                label_value = next(iter(frequencies.keys()))
        else:
            freq_dict = frequencies
            label_value = label_value or "全部"
    else:
        return "频次数据格式异常。\n"

    if not freq_dict:
        return f"标签值 `{label_value}` 下无数值数据。\n"

    sorted_items = sorted(freq_dict.items(), key=lambda x: x[1], reverse=True)

    top = sorted_items[:top_n]
    bottom = sorted_items[-top_n:]

    lines = [f"**标签值：{label_value}**\n"]

    lines.append("- **高频号码（Top {}）**：".format(top_n))
    for num, cnt in top:
        lines.append(f"  - {num}：{cnt} 次")

    lines.append("\n- **低频号码（Bottom {}）**：".format(top_n))
    for num, cnt in bottom:
        lines.append(f"  - {num}：{cnt} 次")

    return "\n".join(lines) + "\n"


def _get_default_output_path(lottery_type: str, suffix: str = "") -> str:
    """获取默认报告输出路径

    Args:
        lottery_type: 彩种类型
        suffix: 文件名后缀

    Returns:
        绝对路径字符串
    """
    os.makedirs(_DEFAULT_OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{lottery_type}_report_{timestamp}{suffix}.md"
    return os.path.join(_DEFAULT_OUTPUT_DIR, name)


def generate_report(
    lottery_type: str,
    chi_square_results: list[dict],
    anomalies: list[dict],
    frequencies: dict,
    label_distribution: Optional[dict] = None,
    qimen_chart: Optional[dict] = None,
    total_records: int = 0,
    date_range: Optional[tuple[str, str]] = None,
    output_path: Optional[str] = None,
    save_to_file: bool = True,
    complementary_conclusions: Optional[list[dict]] = None,
) -> str:
    """生成 Markdown 格式完整报告

    报告包含 7 个部分：
    1. 实验概述（零假设 H₀、备择假设 H₁）
    2. 数据概况（样本量、时间跨度）
    3. 排盘标签分布（各局数样本数 + 当前排盘九宫）
    4. 卡方检验结果表
    5. Z-Score 异常号码列表
    6. 频次统计排名
    7. 科学结论（含免责声明）

    Args:
        lottery_type: 彩种类型（'ssq' / 'lotto'）
        chi_square_results: 卡方检验结果字典列表（各维度/各方案）
        anomalies: Z-Score 异常号码列表
        frequencies: 频次统计数据（如按局数统计的频次字典）
        label_distribution: 排盘标签分布统计，格式 {"阳遁1": 180, "阴遁3": 160}
        qimen_chart: 当前日期排盘结果（可选，用于展示九宫详情）
        total_records: 总样本量
        date_range: 数据时间跨度 (最早日期, 最晚日期)
        output_path: 报告输出路径，为 None 时自动生成
        save_to_file: 是否将报告写入文件

    Returns:
        完整 Markdown 报告字符串
    """
    start_time = datetime.now()

    # 彩种类型校验
    if lottery_type not in ('ssq', 'lotto'):
        logger.warning("未知的彩种类型: %s，报告将使用原始字符串", lottery_type)

    lottery_name = _LOTTERY_TYPE_NAME.get(lottery_type, lottery_type)
    logger.info("开始生成报告: lottery_type=%s, total_records=%d", lottery_type, total_records)

    # ------------------------------------------------------------------
    # 1. 实验概述
    # ------------------------------------------------------------------
    sections = [
        f"# 奇门遁甲彩票号码分布统计验证报告 — {lottery_name}",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 一、实验概述",
        "",
        "本实验以科学统计方法验证奇门遁甲时空标签与彩票号码分布之间的相关性。",
        "",
        "- **零假设（H₀）**：彩票号码分布与奇门历法时空标签无关，呈纯随机分布。",
        "- **备择假设（H₁）**：某些奇门标签下号码分布存在显著偏差。",
        "",
        "检验方法：卡方拟合优度检验 + Bonferroni 多重比较校正 + Cramér's V 效应量评估。",
        "",
    ]

    # ------------------------------------------------------------------
    # 2. 数据概况
    # ------------------------------------------------------------------
    sections.extend([
        "## 二、数据概况",
        "",
    ])

    if total_records > 0:
        sections.append(f"- **样本总量**：{total_records} 期")
    else:
        sections.append("- **样本总量**：未提供")

    if date_range and len(date_range) == 2:
        sections.append(f"- **时间跨度**：{date_range[0]} 至 {date_range[1]}")
    else:
        sections.append("- **时间跨度**：未提供")

    sections.extend([
        f"- **彩种**：{lottery_name}",
        "",
    ])

    # ------------------------------------------------------------------
    # 3. 排盘标签分布
    # ------------------------------------------------------------------
    sections.extend([
        "## 三、排盘标签分布",
        "",
    ])

    # 各局数样本数统计表
    if label_distribution:
        sections.extend([
            "### 各局数样本数统计",
            "",
            "| 遁局 | 样本数 | 占比 |",
            "|------|--------|------|",
        ])

        total_label_samples = sum(label_distribution.values())
        # 按阳遁1-9、阴遁1-9排序
        yang_dun = [(k, v) for k, v in label_distribution.items() if k.startswith('阳遁')]
        yin_dun = [(k, v) for k, v in label_distribution.items() if k.startswith('阴遁')]

        # 按局数排序
        yang_dun.sort(key=lambda x: int(x[0].replace('阳遁', '')) if x[0].replace('阳遁', '').isdigit() else 0)
        yin_dun.sort(key=lambda x: int(x[0].replace('阴遁', '')) if x[0].replace('阴遁', '').isdigit() else 0)

        for label, count in yang_dun + yin_dun:
            ratio = (count / total_label_samples * 100) if total_label_samples > 0 else 0
            sections.append(f"| {label} | {count} | {ratio:.2f}% |")

        sections.extend([
            f"| **合计** | **{total_label_samples}** | **100.00%** |",
            "",
        ])
    else:
        sections.append("> 未提供各局数样本数统计。\n")

    # 当前排盘九宫详情（作为子节）
    if qimen_chart:
        dun_type = qimen_chart.get('dun_type', '未知')
        ju_number = qimen_chart.get('ju_number', '-')
        solar_term = qimen_chart.get('solar_term', '未知')
        yuan = qimen_chart.get('yuan', '未知')
        xun_shou = qimen_chart.get('xun_shou', '未知')

        sections.extend([
            "### 当前排盘",
            "",
            f"- **排盘日期**：{qimen_chart.get('date', '未知')}",
            f"- **节气**：{solar_term}",
            f"- **遁法**：{dun_type}，**局数**：{ju_number}，**元**：{yuan}",
            f"- **旬首**：{xun_shou}",
            "",
            "#### 九宫格局",
            "",
            "| 宫位 | 名称 | 三奇六仪 | 九星 | 八门 | 八神 |",
            "|------|------|----------|------|------|------|",
        ])

        palace_names = {
            1: "坎", 2: "坤", 3: "震", 4: "巽",
            5: "中", 6: "乾", 7: "兑", 8: "艮", 9: "离",
        }

        for p in range(1, 10):
            earth = qimen_chart.get('earth_plate', {}).get(p, '')
            star = qimen_chart.get('star_plate', {}).get(p, '')
            door = qimen_chart.get('door_plate', {}).get(p, '')
            god = qimen_chart.get('god_plate', {}).get(p, '')
            name = palace_names.get(p, '')

            sections.append(
                f"| {p} | {name} | {earth} | {star} | {door} | {god} |"
            )

        sections.append("")
    else:
        sections.append("> 本次报告未附带当前排盘信息。\n")

    # ------------------------------------------------------------------
    # 4. 卡方检验结果
    # ------------------------------------------------------------------
    sections.extend([
        "## 四、卡方检验结果",
        "",
        format_test_results_table(chi_square_results),
    ])

    # ------------------------------------------------------------------
    # 5. Z-Score 异常号码
    # ------------------------------------------------------------------
    sections.extend([
        "## 五、Z-Score 异常号码",
        "",
        "|Z| > 2 视为统计异常。以下列出偏差显著的号码记录。",
        "",
        _format_anomalies_table(anomalies),
    ])

    # ------------------------------------------------------------------
    # 6. 频次统计排名
    # ------------------------------------------------------------------
    sections.extend([
        "## 六、频次统计排名",
        "",
        _format_frequency_ranking(frequencies),
    ])

    # ------------------------------------------------------------------
    # 7. 科学结论
    # ------------------------------------------------------------------
    sections.extend([
        "## 七、科学结论",
        "",
    ])

    if chi_square_results:
        # 提取最具代表性的结论：取 p_adjusted 最小的结果
        representative = min(
            chi_square_results,
            key=lambda r: r.get('p_adjusted', 1.0)
        )
        p_adj = representative.get('p_adjusted', 1.0)
        v = representative.get('cramers_v', 0.0)
        conclusion = determine_conclusion(p_adj, v)

        # 多数维度结论统计
        significant_count = sum(1 for r in chi_square_results if r.get('significant', False))
        not_significant_count = len(chi_square_results) - significant_count
        total_count = len(chi_square_results)

        # 判断多数维度结论方向
        majority_random = not_significant_count > significant_count

        sections.extend([
            f"基于卡方检验代表性结果（标签维度：{representative.get('label_dimension', '-')}",
            f"，映射方案：{representative.get('mapping_scheme', '-')}）：",
            "",
            f"- **校正后 p 值**：{p_adj:.6f}",
            f"- **Cramér's V 效应量**：{v:.4f}",
            f"- **结论**：{conclusion}",
            "",
        ])

        # 多数维度结论概览
        sections.extend([
            "### 多数维度结论概览",
            "",
            f"本次检验共涉及 **{total_count}** 个标签维度/方案组合，",
            f"其中 **{not_significant_count}** 个验证了随机分布一致性，",
            f"**{significant_count}** 个校正后显著。",
            "",
        ])

        if majority_random:
            sections.append(
                "> **说明**：多数维度（多数票）结论为「验证了随机分布一致性」，"
                "代表性结论可能来自少数异常维度。"
            )
        else:
            sections.append(
                "> **说明**：多数维度结论显示存在统计异常，需重点关注各维度具体差异。"
            )

        sections.append("")

        # 互补分析结论子节
        if complementary_conclusions:
            sections.extend([
                "### 互补分析（方案A vs 方案B）",
                "",
            ])
            for comp in complementary_conclusions:
                dim = comp.get('label_dimension', '-')
                conf = comp.get('complementary_conclusion', '')
                level = comp.get('confidence_level', '')
                sections.append(
                    f"- **{dim}**：{conf}（置信度：{level}）"
                )
            sections.extend(["", "> **说明**：互补分析比较直接统计法（方案A）与河图五行映射法（方案B）的跨方案一致性，可辅助判断结论稳健性。", ""])
    else:
        sections.extend([
            "暂无卡方检验结果数据，无法给出统计结论。",
            "请确认统计基线已建立（先执行初始化模式）。",
            "",
        ])

    # 免责声明（强制包含）
    sections.extend([
        "---",
        "",
        _DISCLAIMER,
        "",
    ])

    report = "\n".join(sections)

    # 写入文件
    if save_to_file:
        if output_path is None:
            output_path = _get_default_output_path(lottery_type)

        try:
            os.makedirs(os.path.dirname(output_path) or _DEFAULT_OUTPUT_DIR, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report)
            logger.info("报告已保存: %s", output_path)
        except OSError as e:
            logger.warning("报告写入文件失败: %s", e)

    # 生成耗时日志
    elapsed = (datetime.now() - start_time).total_seconds()
    logger.info("报告生成完成: lottery_type=%s, 耗时=%.3fs", lottery_type, elapsed)

    return report
