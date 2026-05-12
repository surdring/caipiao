"""号码生成器模块

基于奇门排盘和历史统计生成5组参考号码。

设计依据: design.md §模块7 参考号码生成模块
tasks依据: tasks.md §7.1 号码生成器
demand依据: requirements.md §需求7 参考号码生成模块

核心函数:
- generate_reference_numbers(): 生成5组参考号码（orchestration函数）
- strategy_1_auspicious_palace(): 策略1 吉门吉星宫位高频号
- strategy_2_wuxing_prosperous(): 策略2 五行旺相号码
- strategy_3_zscore_anomaly(): 策略3 Z-Score异常偏高号码
- strategy_4_sanqi_liuyi(): 策略4 三奇六仪宫位号码
- strategy_5_comprehensive(): 策略5 综合加权评分

号码规则:
- 双色球: 6红球(01-33) + 1蓝球(01-16)
- 大乐透: 5前区(01-35) + 2后区(01-12)

免责声明:
彩票为独立随机事件，历史统计异常不等于未来预测有效。
"""

import os
import random
import sqlite3
import time
from datetime import datetime
from typing import Optional
from statistics import median

from analysis.mapping import (
    get_numbers_for_palace,
    get_wuxing_for_number,
    get_all_wuxing_categories,
    get_wuxing_map,
    PALACE_WUXING_MAP,
)
from analysis.frequency import load_frequency_from_baseline, get_top_bottom_numbers
from analysis.z_score import load_z_score_anomalies
from qimen.star_plate import STAR_BASE_PALACE
from qimen.door_plate import DOOR_BASE_PALACE

from utils.logger import get_logger

logger = get_logger(__name__)

# 默认数据库路径
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# ============================================================================
# 号码范围常量
# ============================================================================

# 双色球号码范围
SSQ_RANGES = {
    'red': (1, 33),   # 红球 01-33，选6个
    'blue': (1, 16),  # 蓝球 01-16，选1个
}

# 大乐透号码范围
LOTTO_RANGES = {
    'red': (1, 35),   # 前区 01-35，选5个
    'blue': (1, 12),  # 后区 01-12，选2个
}

# 彩种→号码范围映射
LOTTERY_RANGES = {
    'ssq': SSQ_RANGES,
    'lotto': LOTTO_RANGES,
}

# ============================================================================
# 十天干五行旺相映射表
# ============================================================================

# 旺相规则: 同类为旺、我生为相、生我为休、克我为囚、我克为死
# 设计依据: design.md §4.4 五行旺相映射表
DAY_GAN_WUXING_MAP = {
    '甲': '木', '乙': '木',
    '丙': '火', '丁': '火',
    '戊': '土', '己': '土',
    '庚': '金', '辛': '金',
    '壬': '水', '癸': '水',
}

# 五行相生相克关系
WUXING_SHENG_KE = {
    '木': {'sheng': '火', 'ke': '土', 'bei_sheng': '水', 'bei_ke': '金'},
    '火': {'sheng': '土', 'ke': '金', 'bei_sheng': '木', 'bei_ke': '水'},
    '土': {'sheng': '金', 'ke': '水', 'bei_sheng': '火', 'bei_ke': '木'},
    '金': {'sheng': '水', 'ke': '木', 'bei_sheng': '土', 'bei_ke': '火'},
    '水': {'sheng': '木', 'ke': '火', 'bei_sheng': '金', 'bei_ke': '土'},
}

# 旺相状态权重
WUXING_STATE_WEIGHTS = {
    '旺': 0.6,
    '相': 0.4,
    '休': 0.2,
    '囚': 0.1,
    '死': 0.0,
}

# ============================================================================
# 吉门吉星优先级定义
# ============================================================================

# 吉门优先级: 开门 > 生门 > 休门
AUSPICIOUS_DOORS = ['开门', '生门', '休门']

# 吉星优先级: 天心 > 天任 > 天辅
AUSPICIOUS_STARS = ['天心', '天任', '天辅']

# 三奇六仪优先级: 乙奇 > 丙奇 > 丁奇 > 戊仪
SANQI_LIUYI_PRIORITY = {
    '乙': 4,  # 日奇，最高优先级
    '丙': 3,  # 月奇
    '丁': 2,  # 星奇
    '戊': 1,  # 甲子遁，六仪之首
}

# 三奇六仪完整列表
SANQI = ['乙', '丙', '丁']  # 三奇
LIUYI = ['戊', '己', '庚', '辛', '壬', '癸']  # 六仪

# 策略权重（用于策略5综合加权）
STRATEGY_WEIGHTS = {
    'auspicious': 0.30,   # 吉门吉星
    'wuxing': 0.25,       # 五行旺相
    'zscore': 0.25,       # Z-Score异常
    'sanqi': 0.20,        # 三奇六仪
}

# 免责声明
DISCLAIMER = "彩票为独立随机事件，历史统计异常不等于未来预测有效"

# Z-Score归一化上限常量（Z>3的极端异常封顶处理）
_Z_SCORE_NORM_MAX = 3.0

# 合法彩种
_VALID_LOTTERY_TYPES = {'ssq', 'lotto'}


def _validate_lottery_type(lottery_type: str) -> None:
    """校验彩种类型"""
    if lottery_type not in _VALID_LOTTERY_TYPES:
        raise ValueError(f"无效的彩种类型: {lottery_type}，仅支持 ssq/lotto")


def _get_number_range(lottery_type: str, number_type: str) -> tuple[int, int]:
    """获取号码范围"""
    ranges = LOTTERY_RANGES.get(lottery_type, {})
    return ranges.get(number_type, (1, 1))


def _get_select_count(lottery_type: str, number_type: str) -> int:
    """获取指定彩种+号码类型需选取的号码数量

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        需选号码数量
    """
    if lottery_type == 'ssq':
        return 6 if number_type == 'red' else 1
    else:  # lotto
        return 5 if number_type == 'red' else 2


def _get_all_numbers(lottery_type: str, number_type: str) -> list[str]:
    """获取所有可能的号码列表"""
    min_num, max_num = _get_number_range(lottery_type, number_type)
    return [f"{i:02d}" for i in range(min_num, max_num + 1)]


def _select_random_unique(
    candidates: list[str],
    count: int,
    exclude: Optional[set[str]] = None,
) -> list[str]:
    """从候选列表中随机选取指定数量的不重复号码

    Args:
        candidates: 候选号码列表
        count: 需要选取的数量
        exclude: 需要排除的号码集合

    Returns:
        选取的号码列表（已排序）
    """
    if exclude is None:
        exclude = set()

    available = [n for n in candidates if n not in exclude]

    if len(available) < count:
        logger.warning("可用候选号码不足: 需%d个，仅%d个可用", count, len(available))
        count = len(available)

    selected = random.sample(available, count) if available else []
    return sorted(selected)


def _determine_confidence(supporting_dimensions: int, total_dimensions: int = 4) -> str:
    """判定置信度

    依据: design.md §模块7 置信度标注规则

    Args:
        supporting_dimensions: 支持该号码的维度数量
        total_dimensions: 总维度数（默认4: 吉门吉星/五行旺相/Z-Score/三奇六仪）

    Returns:
        置信度等级: 'high'/'medium'/'low'
    """
    if supporting_dimensions >= 4:
        return 'high'
    elif supporting_dimensions >= 2:
        return 'medium'
    else:
        return 'low'


def _get_day_gan_wuxing_states(day_gan: str) -> dict[str, str]:
    """获取日干对应的五行旺相状态

    依据: design.md §4.4 十天干五行旺相映射表

    Args:
        day_gan: 日干（甲、乙、丙、丁、戊、己、庚、辛、壬、癸）

    Returns:
        五行状态字典 {五行: 状态(旺/相/休/囚/死)}
    """
    day_wuxing = DAY_GAN_WUXING_MAP.get(day_gan, '木')  # 默认木

    relations = WUXING_SHENG_KE.get(day_wuxing, {})

    states = {}
    for wuxing in get_all_wuxing_categories():
        if wuxing == day_wuxing:
            states[wuxing] = '旺'  # 同类为旺
        elif wuxing == relations.get('sheng'):
            states[wuxing] = '相'  # 我生为相
        elif wuxing == relations.get('bei_sheng'):
            states[wuxing] = '休'  # 生我为休
        elif wuxing == relations.get('bei_ke'):
            states[wuxing] = '囚'  # 克我为囚
        elif wuxing == relations.get('ke'):
            states[wuxing] = '死'  # 我克为死
        else:
            states[wuxing] = '死'  # 默认死

    return states


def _get_palace_by_star(star_name: str, star_plate: dict[int, str]) -> Optional[int]:
    """根据星名查找所在宫位

    Returns:
        宫位编号(1-9)，未找到返回None
    """
    for palace, star in star_plate.items():
        if star == star_name:
            return palace
    return None


def _get_palace_by_door(door_name: str, door_plate: dict[int, str]) -> Optional[int]:
    """根据门名查找所在宫位

    Returns:
        宫位编号(1-9)，未找到返回None
    """
    for palace, door in door_plate.items():
        if door == door_name:
            return palace
    return None


def _get_palace_by_qiyi(qi_yi: str, earth_plate: dict[int, str]) -> Optional[int]:
    """根据三奇六仪查找所在宫位

    Returns:
        宫位编号(1-9)，未找到返回None
    """
    for palace, qy in earth_plate.items():
        if qy == qi_yi:
            return palace
    return None


def strategy_1_auspicious_palace(
    qimen_chart: dict,
    frequencies: dict[str, dict[str, int]],
    star_frequencies: dict[str, dict[str, int]],
    door_frequencies: dict[str, dict[str, int]],
    lottery_type: str,
    number_type: str = 'red',
) -> tuple[list[str], str, int, list[dict]]:
    """策略1: 吉门吉星宫位高频号

    依据: design.md §模块7 策略1详解

    定位吉门(开门>生门>休门)和吉星(天心>天任>天辅)所在宫位，
    从该宫位对应号码中选取历史同局数/同星/同门下高频号码。

    Args:
        qimen_chart: 奇门排盘结果
        frequencies: 局数频次基线 {label_value: {number: count}}
        star_frequencies: 星频次基线 {label_value: {number: count}}
        door_frequencies: 门频次基线 {label_value: {number: count}}
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        (selected_numbers, reason, support_count, number_details)
        - selected_numbers: 选取的号码列表
        - reason: 选择理由说明（中文）
        - support_count: 支持的维度计数
        - number_details: 每个号码的评分明细 [{number, score, dimensions: [{name, value, desc}]}]
    """
    star_plate = qimen_chart.get('star_plate', {})
    door_plate = qimen_chart.get('door_plate', {})
    dun_ju = qimen_chart.get('dun_ju', '')

    selected_palaces = []
    reasons = []

    # 定位吉星宫位（按优先级，去重）
    for star_name in AUSPICIOUS_STARS:
        palace = _get_palace_by_star(star_name, star_plate)
        if palace is not None and palace not in selected_palaces:
            selected_palaces.append(palace)
            reasons.append(f"{star_name}落{_get_palace_name(palace)}{palace}宫")

    # 定位吉门宫位（按优先级，去重）
    for door_name in AUSPICIOUS_DOORS:
        palace = _get_palace_by_door(door_name, door_plate)
        if palace is not None and palace not in selected_palaces:
            selected_palaces.append(palace)
            reasons.append(f"{door_name}落{_get_palace_name(palace)}{palace}宫")

    if not selected_palaces:
        #  fallback：随机选取
        logger.warning("策略1未找到吉门吉星，使用随机选取")
        all_nums = _get_all_numbers(lottery_type, number_type)
        count = _get_select_count(lottery_type, number_type)
        return sorted(random.sample(all_nums, min(count, len(all_nums)))), "吉门吉星未定位，随机选取", 0, []

    # 获取宫位对应号码
    candidate_numbers = []
    for palace in selected_palaces:
        palace_nums = get_numbers_for_palace(palace, lottery_type, number_type)
        candidate_numbers.extend(palace_nums)

    candidate_numbers = list(set(candidate_numbers))  # 去重

    # 从历史频次中选取高频号 —— 融合局数/星/门三维度基线
    freq_data = frequencies.get(dun_ju, {})

    # 获取吉星所在宫位对应的星名，查询星频次基线
    star_freq_data = {}
    for star_name in AUSPICIOUS_STARS:
        palace = _get_palace_by_star(star_name, star_plate)
        if palace is not None:
            star_freq_data = star_frequencies.get(star_name, {})
            break

    # 获取吉门所在宫位对应的门名，查询门频次基线
    door_freq_data = {}
    for door_name in AUSPICIOUS_DOORS:
        palace = _get_palace_by_door(door_name, door_plate)
        if palace is not None:
            door_freq_data = door_frequencies.get(door_name, {})
            break

    # 三维度频次加权融合（动态归一化：空维度权重重分配给非空维度）
    dim_weights = {'ju': 0.5, 'star': 0.25, 'door': 0.25}
    if not star_freq_data:
        dim_weights['ju'] += dim_weights.pop('star')
    if not door_freq_data:
        dim_weights['ju'] += dim_weights.pop('door')

    combined_freq = {}
    for n in candidate_numbers:
        ju_f = freq_data.get(n, 0)
        st_f = star_freq_data.get(n, 0) if star_freq_data else 0
        do_f = door_freq_data.get(n, 0) if door_freq_data else 0
        combined_freq[n] = ju_f * dim_weights.get('ju', 0) + st_f * dim_weights.get('star', 0) + do_f * dim_weights.get('door', 0)

    # 按融合频次排序候选号码
    sorted_candidates = sorted(
        [(n, combined_freq.get(n, 0)) for n in candidate_numbers],
        key=lambda x: x[1],
        reverse=True
    )

    # 确定需要选取的数量
    count = _get_select_count(lottery_type, number_type)

    # 从高频池中随机选取，打破纯频次排序导致的彩种间高度重叠
    # 同时保证选取的号码仍属于历史高频范围
    top_pool_size = min(count * 2, len(sorted_candidates))
    top_pool = [n for n, _ in sorted_candidates[:top_pool_size]]

    if len(top_pool) >= count:
        selected = random.sample(top_pool, count)
    else:
        selected = [n for n, _ in sorted_candidates[:count]]

    # 如果高频号不足，从候选中随机补充
    if len(selected) < count:
        remaining = [n for n in candidate_numbers if n not in selected]
        additional = _select_random_unique(remaining, count - len(selected))
        selected.extend(additional)

    reason = "；".join(reasons[:2])  # 取前两个理由
    support_count = len(selected_palaces)

    # 构建每个选中号码的评分明细
    # 记录每个号码所属宫位（用于明细展示）
    num_palace_map = {}
    for palace in selected_palaces:
        for n in get_numbers_for_palace(palace, lottery_type, number_type):
            if n not in num_palace_map:
                num_palace_map[n] = []
            num_palace_map[n].append(f"{_get_palace_name(palace)}{palace}宫")

    number_details = []
    for n in sorted(selected):
        ju_f = freq_data.get(n, 0)
        st_f = star_freq_data.get(n, 0) if star_freq_data else 0
        do_f = door_freq_data.get(n, 0) if door_freq_data else 0
        score = combined_freq.get(n, 0)
        palaces_str = ",".join(num_palace_map.get(n, ["未知"]))
        number_details.append({
            'number': n,
            'score': round(score, 2),
            'dimensions': [
                {'name': '局数频次', 'value': ju_f, 'desc': f'{dun_ju}局频次={ju_f}'},
                {'name': '星频次', 'value': st_f, 'desc': f'吉星频次={st_f}' if star_freq_data else '无数据'},
                {'name': '门频次', 'value': do_f, 'desc': f'吉门频次={do_f}' if door_freq_data else '无数据'},
            ],
            'source': palaces_str,
        })

    return sorted(selected), reason, support_count, number_details


def strategy_2_wuxing_prosperous(
    qimen_chart: dict,
    wuxing_frequencies: dict[str, dict[str, int]],
    lottery_type: str,
    number_type: str = 'red',
) -> tuple[list[str], str, int, list[dict]]:
    """策略2: 五行旺相号码

    依据: design.md §模块7 策略2详解

    根据日干确定当日五行旺衰，取旺(权重0.6)和相(权重0.4)五行对应号码。
    结合wuxing频次基线，优先选取该五行类别下历史高频号码。

    Args:
        qimen_chart: 奇门排盘结果
        wuxing_frequencies: 五行频次基线 {label_value: {number: count}}
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        (selected_numbers, reason, support_count, number_details)
        - selected_numbers: 选取的号码列表
        - reason: 选择理由说明（中文）
        - support_count: 支持的维度计数
        - number_details: 每个号码的评分明细 [{number, score, dimensions: [{name, value, desc}]}]
    """
    day_gan = qimen_chart.get('day_gan', '甲')

    # 获取五行旺相状态
    wuxing_states = _get_day_gan_wuxing_states(day_gan)

    # 筛选旺和相的五行
    prosperous_wuxing = [
        wx for wx, state in wuxing_states.items()
        if state in ('旺', '相')
    ]

    # 按权重排序（旺优先）
    prosperous_wuxing.sort(
        key=lambda wx: WUXING_STATE_WEIGHTS.get(wuxing_states.get(wx, '死'), 0),
        reverse=True
    )

    # 获取对应号码（分别收集旺和相的号码，用于优先选取）
    wang_numbers = []  # 旺五行号码
    xiang_numbers = []  # 相五行号码

    wuxing_map = get_wuxing_map(lottery_type, number_type)

    for wuxing in prosperous_wuxing:
        nums = wuxing_map.get(wuxing, [])
        if wuxing_states.get(wuxing) == '旺':
            wang_numbers.extend(nums)
        elif wuxing_states.get(wuxing) == '相':
            xiang_numbers.extend(nums)

    wang_numbers = list(set(wang_numbers))
    xiang_numbers = list(set(xiang_numbers))

    # 优先从"旺"号码中选取，结合wuxing频次基线排序
    # 旺号码按该五行类别的历史频次排序
    wang_with_freq = []
    for n in wang_numbers:
        freq_sum = 0
        for wx in prosperous_wuxing:
            if wuxing_states.get(wx) == '旺':
                freq_sum += wuxing_frequencies.get(wx, {}).get(n, 0)
        wang_with_freq.append((n, freq_sum))
    wang_with_freq.sort(key=lambda x: x[1], reverse=True)
    wang_numbers = [n for n, _ in wang_with_freq]

    # 相号码同样按频次排序
    xiang_with_freq = []
    for n in xiang_numbers:
        freq_sum = 0
        for wx in prosperous_wuxing:
            if wuxing_states.get(wx) == '相':
                freq_sum += wuxing_frequencies.get(wx, {}).get(n, 0)
        xiang_with_freq.append((n, freq_sum))
    xiang_with_freq.sort(key=lambda x: x[1], reverse=True)
    xiang_numbers = [n for n, _ in xiang_with_freq]

    # 确定需要选取的数量
    count = _get_select_count(lottery_type, number_type)

    # 优先从"旺"号码中选取，不足时再从"相"号码补充
    selected = []
    if len(wang_numbers) >= count:
        # 从旺号码高频池中随机选取
        pool_size = min(count * 2, len(wang_numbers))
        selected = random.sample(wang_numbers[:pool_size], count)
    else:
        selected = wang_numbers[:]
        remaining_needed = count - len(selected)
        # 从相号码中排除已选的旺号码
        xiang_available = [n for n in xiang_numbers if n not in selected]
        if len(xiang_available) >= remaining_needed:
            pool_size = min(remaining_needed * 2, len(xiang_available))
            additional = random.sample(xiang_available[:pool_size], remaining_needed)
        else:
            additional = _select_random_unique(xiang_available, remaining_needed)
        selected.extend(additional)
        # 若旺+相仍不足，从全部号码中随机补充
        if len(selected) < count:
            all_nums = _get_all_numbers(lottery_type, number_type)
            remaining = [n for n in all_nums if n not in selected]
            additional = _select_random_unique(remaining, count - len(selected))
            selected.extend(additional)
    selected.sort()

    # 构建理由
    state_strs = []
    for wx in prosperous_wuxing[:2]:  # 取前两个
        state = wuxing_states.get(wx, '')
        state_strs.append(f"{wx}({state})")

    reason = f"日干{day_gan}，五行旺相: {', '.join(state_strs)}"
    support_count = len(prosperous_wuxing)

    # 构建每个选中号码的评分明细
    number_details = []
    for n in selected:
        num_wuxing = get_wuxing_for_number(n, lottery_type, number_type)
        state = wuxing_states.get(num_wuxing, '死')
        weight = WUXING_STATE_WEIGHTS.get(state, 0)
        wx_freq_val = wuxing_frequencies.get(num_wuxing, {}).get(n, 0)
        score = weight * (1 + wx_freq_val / 100.0)
        number_details.append({
            'number': n,
            'score': round(score, 2),
            'dimensions': [
                {'name': '五行', 'value': weight, 'desc': f'{num_wuxing}({state}, 权重={weight})'},
                {'name': '五行频次', 'value': wx_freq_val, 'desc': f'{num_wuxing}类频次={wx_freq_val}'},
            ],
            'source': f'{num_wuxing}({state})',
        })

    return selected, reason, support_count, number_details


def strategy_3_zscore_anomaly(
    qimen_chart: dict,
    lottery_type: str,
    number_type: str = 'red',
    threshold: float = 2.0,
    db_path: Optional[str] = None,
) -> tuple[list[str], str, int, list[dict]]:
    """策略3: Z-Score异常偏高号码

    依据: design.md §模块7 策略3详解

    查询当日局数/星/门/神多维度下Z>2.0的号码随机组合，置信度low。
    design.md标准阈值为2.0（与4.3节异常检测阈值统一）。

    Args:
        qimen_chart: 奇门排盘结果
        lottery_type: 彩种类型
        number_type: 号码类型
        threshold: Z-Score阈值（默认2.0，与design.md统一）
        db_path: 数据库路径

    Returns:
        (selected_numbers, reason, support_count, number_details)
        - selected_numbers: 选取的号码列表
        - reason: 选择理由说明（中文）
        - support_count: 支持的维度计数
        - number_details: 每个号码的评分明细 [{number, score, dimensions: [{name, value, desc}]}]
    """
    dun_ju = qimen_chart.get('dun_ju', '')
    star_plate = qimen_chart.get('star_plate', {})
    door_plate = qimen_chart.get('door_plate', {})
    god_plate = qimen_chart.get('god_plate', {})

    # 从数据库查询多维度Z-Score异常
    # 维度1: 局数（权重0.4）
    all_anomalies = []
    try:
        ju_anomalies = load_z_score_anomalies(
            lottery_type=lottery_type,
            label_dimension='dun_ju',
            label_value=dun_ju,
            direction='over',
            db_path=db_path,
        )
        for a in ju_anomalies:
            a['_weight'] = 0.4
            all_anomalies.append(a)
    except Exception as e:
        logger.warning("加载局数Z-Score异常失败: %s", e)

    # 维度2: 星（权重0.2）—— 查询吉星对应的Z-Score
    for star_name in AUSPICIOUS_STARS:
        palace = _get_palace_by_star(star_name, star_plate)
        if palace is not None:
            try:
                star_anomalies = load_z_score_anomalies(
                    lottery_type=lottery_type,
                    label_dimension='star',
                    label_value=star_name,
                    direction='over',
                    db_path=db_path,
                )
                for a in star_anomalies:
                    a['_weight'] = 0.2
                    all_anomalies.append(a)
            except Exception as e:
                logger.warning("加载星Z-Score异常失败: %s", e)
            break  # 只取第一个吉星

    # 维度3: 门（权重0.2）—— 查询吉门对应的Z-Score
    for door_name in AUSPICIOUS_DOORS:
        palace = _get_palace_by_door(door_name, door_plate)
        if palace is not None:
            try:
                door_anomalies = load_z_score_anomalies(
                    lottery_type=lottery_type,
                    label_dimension='door',
                    label_value=door_name,
                    direction='over',
                    db_path=db_path,
                )
                for a in door_anomalies:
                    a['_weight'] = 0.2
                    all_anomalies.append(a)
            except Exception as e:
                logger.warning("加载门Z-Score异常失败: %s", e)
            break  # 只取第一个吉门

    # 维度4: 神（权重0.2）—— 查询值符神对应的Z-Score
    god_1 = god_plate.get(1, '') if god_plate else ''
    if god_1:
        try:
            god_anomalies = load_z_score_anomalies(
                lottery_type=lottery_type,
                label_dimension='god',
                label_value=god_1,
                direction='over',
                db_path=db_path,
            )
            for a in god_anomalies:
                a['_weight'] = 0.2
                all_anomalies.append(a)
        except Exception as e:
            logger.warning("加载神Z-Score异常失败: %s", e)

    # 筛选超过阈值的异常（仅保留数字格式的号码）
    def _is_valid_number(num: str) -> bool:
        """验证号码格式为两位数字（如'01','33'）"""
        return isinstance(num, str) and len(num) == 2 and num.isdigit()

    # 按号码聚合多维度Z-Score，加权求和（聚合后归一化）
    number_zscore_raw = {}  # {number: weighted_z}
    number_weight_sum = {}  # {number: sum_of_weights} 用于归一化
    number_dims = {}   # {number: set(dim_name)}
    for a in all_anomalies:
        if a.get('z_score', 0) > threshold \
                and a.get('number_type') == number_type \
                and _is_valid_number(a.get('number', '')):
            num = a['number']
            w = a.get('_weight', 0.2)
            z = a.get('z_score', 0)
            number_zscore_raw[num] = number_zscore_raw.get(num, 0) + z * w
            number_weight_sum[num] = number_weight_sum.get(num, 0) + w
            if num not in number_dims:
                number_dims[num] = set()
            number_dims[num].add(a.get('label_dimension', ''))

    # 归一化：将实际权重总和缩放到1.0，避免空维度导致权重损失
    number_zscore = {}
    for num, raw_z in number_zscore_raw.items():
        w_sum = number_weight_sum.get(num, 1.0)
        number_zscore[num] = raw_z / w_sum if w_sum > 0 else raw_z

    # 按加权Z-Score排序
    sorted_anomalies = sorted(number_zscore.items(), key=lambda x: x[1], reverse=True)

    # 确定需要选取的数量
    count = _get_select_count(lottery_type, number_type)

    if len(sorted_anomalies) >= count:
        # 从Z-Score异常池中随机选取
        pool_size = min(count * 2, len(sorted_anomalies))
        pool = [n for n, _ in sorted_anomalies[:pool_size]]
        selected = sorted(random.sample(pool, count))
        top_z = sorted_anomalies[0][1]
        dim_count = len(number_dims.get(sorted_anomalies[0][0], set()))
        reason = f"多维度Z-Score>{threshold}异常号码(局数+星+门+神)，最高加权Z={top_z:.2f}，{dim_count}个维度支持"
        support_count = dim_count
    else:
        # 异常号码不足，随机补充
        selected = [n for n, _ in sorted_anomalies]
        all_nums = _get_all_numbers(lottery_type, number_type)
        remaining = [n for n in all_nums if n not in selected]
        additional = _select_random_unique(remaining, count - len(selected))
        selected.extend(additional)
        selected.sort()

        if sorted_anomalies:
            reason = f"多维度Z-Score>{threshold}仅{len(sorted_anomalies)}个号码，已随机补充"
            support_count = 1
        else:
            reason = f"多维度Z-Score>{threshold}无异常号码，已随机选取"
            support_count = 0

    # 构建每个选中号码的评分明细
    number_details = []
    for n in selected:
        norm_z = number_zscore.get(n, 0)
        dims = number_dims.get(n, set())
        dim_list = []
        for dim_name in sorted(dims):
            dim_list.append({'name': dim_name, 'value': round(norm_z, 2),
                             'desc': f'{dim_name}维度Z-Score贡献'})
        if not dim_list:
            dim_list.append({'name': '随机补充', 'value': 0, 'desc': '无Z-Score异常，随机补充'})
        number_details.append({
            'number': n,
            'score': round(norm_z, 2),
            'dimensions': dim_list,
            'source': f"{len(dims)}维支持" if dims else "随机",
        })

    return selected, reason, support_count, number_details


def strategy_4_sanqi_liuyi(
    qimen_chart: dict,
    qi_yi_frequencies: dict[str, dict[str, int]],
    lottery_type: str,
    number_type: str = 'red',
) -> tuple[list[str], str, int, list[dict]]:
    """策略4: 三奇六仪宫位号码

    依据: design.md §模块7 策略4详解

    优先级：乙奇宫>丙奇宫>丁奇宫>戊仪宫
    结合qi_yi频次基线，优先选取该三奇六仪类别下历史高频号码。

    Args:
        qimen_chart: 奇门排盘结果
        qi_yi_frequencies: 三奇六仪频次基线 {label_value: {number: count}}
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        (selected_numbers, reason, support_count, number_details)
        - selected_numbers: 选取的号码列表
        - reason: 选择理由说明（中文）
        - support_count: 支持的维度计数
        - number_details: 每个号码的评分明细 [{number, score, dimensions: [{name, value, desc}]}]
    """
    earth_plate = qimen_chart.get('earth_plate', {})

    # 按优先级查找三奇六仪所在宫位
    # 注：策略4仅搜索乙(日奇)、丙(月奇)、丁(星奇)、戊(六仪之首)，
    # 不搜索己庚辛壬癸（其余六仪非吉），与design.md策略4优先级一致
    selected_palaces = []
    found_qiyi = []

    for qiyi in ['乙', '丙', '丁', '戊']:
        palace = _get_palace_by_qiyi(qiyi, earth_plate)
        if palace is not None:
            selected_palaces.append(palace)
            found_qiyi.append(qiyi)

    if not selected_palaces:
        # fallback：随机选取
        logger.warning("策略4未找到三奇六仪，使用随机选取")
        all_nums = _get_all_numbers(lottery_type, number_type)
        count = _get_select_count(lottery_type, number_type)
        return sorted(random.sample(all_nums, min(count, len(all_nums)))), "三奇六仪未定位，随机选取", 0, []

    # 获取宫位对应号码
    candidate_numbers = []
    palace_names = []

    for i, palace in enumerate(selected_palaces):
        qiyi = found_qiyi[i]
        palace_nums = get_numbers_for_palace(palace, lottery_type, number_type)
        candidate_numbers.extend(palace_nums)
        palace_names.append(f"{qiyi}奇仪" if qiyi in SANQI else f"{qiyi}仪")

    candidate_numbers = list(set(candidate_numbers))

    # 结合qi_yi频次基线，按历史频次排序候选号码
    # 按三奇六仪优先级加权：乙(1.0) > 丙(0.75) > 丁(0.5) > 戊(0.25)
    combined_freq = {}
    for i, palace in enumerate(selected_palaces):
        qiyi = found_qiyi[i]
        priority = SANQI_LIUYI_PRIORITY.get(qiyi, 0.25)
        qi_freq = qi_yi_frequencies.get(qiyi, {})
        palace_nums = get_numbers_for_palace(palace, lottery_type, number_type)
        for n in palace_nums:
            if n in candidate_numbers:
                freq = qi_freq.get(n, 0)
                combined_freq[n] = combined_freq.get(n, 0) + freq * priority

    # 按融合频次排序
    sorted_candidates = sorted(
        [(n, combined_freq.get(n, 0)) for n in candidate_numbers],
        key=lambda x: x[1],
        reverse=True
    )

    # 确定需要选取的数量
    count = _get_select_count(lottery_type, number_type)

    # 从高频池中随机选取
    top_pool_size = min(count * 2, len(sorted_candidates))
    top_pool = [n for n, _ in sorted_candidates[:top_pool_size]]

    if len(top_pool) >= count:
        selected = random.sample(top_pool, count)
    else:
        selected = [n for n, _ in sorted_candidates[:count]]

    # 如果高频号不足，从候选中随机补充
    if len(selected) < count:
        remaining = [n for n in candidate_numbers if n not in selected]
        additional = _select_random_unique(remaining, count - len(selected))
        selected.extend(additional)

    reason = f"{' > '.join(palace_names[:3])}落宫位对应号码（结合三奇六仪频次基线）"
    support_count = len(selected_palaces)

    # 构建每个选中号码的评分明细
    # 记录每个号码对应的奇仪及宫位
    num_qiyi_map = {}
    for i, palace in enumerate(selected_palaces):
        qiyi = found_qiyi[i]
        for n in get_numbers_for_palace(palace, lottery_type, number_type):
            if n not in num_qiyi_map:
                num_qiyi_map[n] = []
            priority = SANQI_LIUYI_PRIORITY.get(qiyi, 0.25)
            num_qiyi_map[n].append((qiyi, palace, priority))

    number_details = []
    for n in sorted(selected):
        score = combined_freq.get(n, 0)
        qiyi_info = num_qiyi_map.get(n, [])
        dim_list = []
        for qiyi, palace, priority in qiyi_info:
            qi_freq = qi_yi_frequencies.get(qiyi, {})
            freq_val = qi_freq.get(n, 0)
            label = f"{qiyi}奇" if qiyi in SANQI else f"{qiyi}仪"
            dim_list.append({'name': label, 'value': freq_val,
                             'desc': f'{qiyi}({_get_palace_name(palace)}{palace}宫, 优先级={priority})频次={freq_val}'})
        if not dim_list:
            dim_list.append({'name': '随机补充', 'value': 0, 'desc': '无奇仪宫位匹配，随机补充'})
        source_str = ",".join(f"{q}({_get_palace_name(p)}{p}宫)" for q, p, _ in qiyi_info)
        number_details.append({
            'number': n,
            'score': round(score, 2),
            'dimensions': dim_list,
            'source': source_str or '随机',
        })

    return sorted(selected), reason, support_count, number_details


def strategy_5_comprehensive(
    qimen_chart: dict,
    all_frequencies: dict[str, dict[str, dict[str, int]]],
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> tuple[list[str], str, int, list[dict]]:
    """策略5: 综合加权评分

    依据: design.md §模块7 策略5详解

    评分公式: score = 0.3×吉门吉星(局数+星+门) + 0.25×五行旺相(wuxing) + 0.25×Z-Score(局数+星+门+神) + 0.2×三奇六仪(qi_yi)

    Args:
        qimen_chart: 奇门排盘结果
        all_frequencies: 全部维度频次基线 {dim_name: {label_value: {number: count}}}
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        (selected_numbers, reason, support_count, number_details)
        - selected_numbers: 选取的号码列表
        - reason: 选择理由说明（中文）
        - support_count: 支持的维度计数
        - number_details: 每个号码的评分明细 [{number, score, dimensions: [{name, value, desc}]}]
    """
    all_numbers = _get_all_numbers(lottery_type, number_type)

    # 初始化各维度得分
    scores = {n: 0.0 for n in all_numbers}
    # 记录每个号码各维度的得分明细（用于透明化展示）
    score_details = {n: {} for n in all_numbers}  # {number: {dim_name: score}}

    star_plate = qimen_chart.get('star_plate', {})
    door_plate = qimen_chart.get('door_plate', {})
    earth_plate = qimen_chart.get('earth_plate', {})
    god_plate = qimen_chart.get('god_plate', {})
    day_gan = qimen_chart.get('day_gan', '甲')
    dun_ju = qimen_chart.get('dun_ju', '')

    # ===== 维度1: 吉门吉星（融合局数+星+门三基线） =====
    auspicious_palaces = set()
    # 记录每个号码被哪些维度支持（用于per-number置信度计算）
    num_dim_support = {n: set() for n in all_numbers}

    for star_name in AUSPICIOUS_STARS:
        palace = _get_palace_by_star(star_name, star_plate)
        if palace is not None:
            auspicious_palaces.add(palace)
    for door_name in AUSPICIOUS_DOORS:
        palace = _get_palace_by_door(door_name, door_plate)
        if palace is not None:
            auspicious_palaces.add(palace)

    # 局数频次加分
    ju_freq = all_frequencies.get('dun_ju', {}).get(dun_ju, {})
    # 星频次加分
    star_freq_data = {}
    for star_name in AUSPICIOUS_STARS:
        palace = _get_palace_by_star(star_name, star_plate)
        if palace is not None:
            star_freq_data = all_frequencies.get('star', {}).get(star_name, {})
            break
    # 门频次加分
    door_freq_data = {}
    for door_name in AUSPICIOUS_DOORS:
        palace = _get_palace_by_door(door_name, door_plate)
        if palace is not None:
            door_freq_data = all_frequencies.get('door', {}).get(door_name, {})
            break

    for palace in auspicious_palaces:
        palace_nums = get_numbers_for_palace(palace, lottery_type, number_type)
        for num in palace_nums:
            if num in scores:
                # 三基线频次加权（动态归一化：空维度权重重分配）
                s5_dim_w = {'ju': 0.5, 'star': 0.25, 'door': 0.25}
                if not star_freq_data:
                    s5_dim_w['ju'] += s5_dim_w.pop('star')
                if not door_freq_data:
                    s5_dim_w['ju'] += s5_dim_w.pop('door')
                ju_f = ju_freq.get(num, 0)
                st_f = star_freq_data.get(num, 0) if star_freq_data else 0
                do_f = door_freq_data.get(num, 0) if door_freq_data else 0
                baseline_score = ju_f * s5_dim_w.get('ju', 0) + st_f * s5_dim_w.get('star', 0) + do_f * s5_dim_w.get('door', 0)
                dim_score = STRATEGY_WEIGHTS['auspicious'] * (1 + baseline_score / 100.0)
                scores[num] += dim_score
                score_details[num]['auspicious'] = round(dim_score, 2)
                num_dim_support[num].add('auspicious')

    # ===== 维度2: 五行旺相（融合wuxing基线） =====
    wuxing_states = _get_day_gan_wuxing_states(day_gan)
    prosperous_wuxing = [
        wx for wx, state in wuxing_states.items()
        if state in ('旺', '相')
    ]

    wuxing_map = get_wuxing_map(lottery_type, number_type)
    wx_freq = all_frequencies.get('wuxing', {})

    for wuxing in prosperous_wuxing:
        weight = WUXING_STATE_WEIGHTS.get(wuxing_states.get(wuxing, '死'), 0)
        wx_baseline = wx_freq.get(wuxing, {})
        for num in wuxing_map.get(wuxing, []):
            if num in scores:
                baseline_score = wx_baseline.get(num, 0)
                dim_score = STRATEGY_WEIGHTS['wuxing'] * weight * (1 + baseline_score / 100.0)
                scores[num] += dim_score
                score_details[num]['wuxing'] = round(dim_score, 2)
                num_dim_support[num].add('wuxing')

    # ===== 维度3: Z-Score异常（融合局数+星+门+神四维度，归一化） =====
    # 先收集各号码的Z-Score原始贡献和权重，最后归一化后加到scores
    _ZSCORE_DIM_WEIGHTS = {'dun_ju': 0.4, 'star': 0.2, 'door': 0.2, 'god': 0.2}
    zscore_contrib = {}   # {number: raw_weighted_z}
    zscore_wsum = {}     # {number: sum_of_dim_weights}

    try:
        ju_anomalies = load_z_score_anomalies(
            lottery_type=lottery_type,
            label_dimension='dun_ju',
            label_value=dun_ju,
            db_path=db_path,
        )
        for a in ju_anomalies:
            if a.get('number_type') == number_type and a.get('number') in scores:
                z = a.get('z_score', 0)
                if z > 0:
                    num = a['number']
                    w = _ZSCORE_DIM_WEIGHTS['dun_ju']
                    zscore_contrib[num] = zscore_contrib.get(num, 0) + z * w
                    zscore_wsum[num] = zscore_wsum.get(num, 0) + w
                    num_dim_support[num].add('zscore_ju')
    except Exception as e:
        logger.warning("策略5加载局数Z-Score异常失败: %s", e)

    # 星Z-Score
    try:
        for star_name in AUSPICIOUS_STARS:
            palace = _get_palace_by_star(star_name, star_plate)
            if palace is not None:
                star_anomalies = load_z_score_anomalies(
                    lottery_type=lottery_type,
                    label_dimension='star',
                    label_value=star_name,
                    db_path=db_path,
                )
                for a in star_anomalies:
                    if a.get('number_type') == number_type and a.get('number') in scores:
                        z = a.get('z_score', 0)
                        if z > 0:
                            num = a['number']
                            w = _ZSCORE_DIM_WEIGHTS['star']
                            zscore_contrib[num] = zscore_contrib.get(num, 0) + z * w
                            zscore_wsum[num] = zscore_wsum.get(num, 0) + w
                            num_dim_support[num].add('zscore_star')
                break
    except Exception as e:
        logger.warning("策略5加载星Z-Score异常失败: %s", e)

    # 门Z-Score
    try:
        for door_name in AUSPICIOUS_DOORS:
            palace = _get_palace_by_door(door_name, door_plate)
            if palace is not None:
                door_anomalies = load_z_score_anomalies(
                    lottery_type=lottery_type,
                    label_dimension='door',
                    label_value=door_name,
                    db_path=db_path,
                )
                for a in door_anomalies:
                    if a.get('number_type') == number_type and a.get('number') in scores:
                        z = a.get('z_score', 0)
                        if z > 0:
                            num = a['number']
                            w = _ZSCORE_DIM_WEIGHTS['door']
                            zscore_contrib[num] = zscore_contrib.get(num, 0) + z * w
                            zscore_wsum[num] = zscore_wsum.get(num, 0) + w
                            num_dim_support[num].add('zscore_door')
                break
    except Exception as e:
        logger.warning("策略5加载门Z-Score异常失败: %s", e)

    # 神Z-Score
    god_1 = god_plate.get(1, '') if god_plate else ''
    if god_1:
        try:
            god_anomalies = load_z_score_anomalies(
                lottery_type=lottery_type,
                label_dimension='god',
                label_value=god_1,
                db_path=db_path,
            )
            for a in god_anomalies:
                if a.get('number_type') == number_type and a.get('number') in scores:
                    z = a.get('z_score', 0)
                    if z > 0:
                        num = a['number']
                        w = _ZSCORE_DIM_WEIGHTS['god']
                        zscore_contrib[num] = zscore_contrib.get(num, 0) + z * w
                        zscore_wsum[num] = zscore_wsum.get(num, 0) + w
                        num_dim_support[num].add('zscore_god')
        except Exception as e:
            logger.warning("策略5加载神Z-Score异常失败: %s", e)

    # 归一化后加到scores：将实际权重总和缩放到1.0
    for num, raw_z in zscore_contrib.items():
        w_sum = zscore_wsum.get(num, 1.0)
        norm_z = raw_z / w_sum if w_sum > 0 else raw_z
        dim_score = STRATEGY_WEIGHTS['zscore'] * min(norm_z / _Z_SCORE_NORM_MAX, 1.0)
        scores[num] += dim_score
        score_details[num]['zscore'] = round(dim_score, 2)

    # ===== 维度4: 三奇六仪（融合qi_yi基线） =====
    qi_freq = all_frequencies.get('qi_yi', {})
    for qiyi, priority in SANQI_LIUYI_PRIORITY.items():
        palace = _get_palace_by_qiyi(qiyi, earth_plate)
        if palace is not None:
            palace_nums = get_numbers_for_palace(palace, lottery_type, number_type)
            qi_baseline = qi_freq.get(qiyi, {})
            for num in palace_nums:
                if num in scores:
                    baseline_score = qi_baseline.get(num, 0)
                    dim_score = STRATEGY_WEIGHTS['sanqi'] * (priority / 4.0) * (1 + baseline_score / 100.0)
                    scores[num] += dim_score
                    score_details[num]['sanqi'] = round(dim_score, 2)
                    num_dim_support[num].add('sanqi')

    # 按得分排序选取
    sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)

    # 确定需要选取的数量
    count = _get_select_count(lottery_type, number_type)

    # 从高分池中随机选取，打破纯得分排序导致的彩种间高度重叠
    top_pool_size = min(count * 2, len(sorted_scores))
    top_pool = [n for n, _ in sorted_scores[:top_pool_size]]

    if len(top_pool) >= count:
        selected = random.sample(top_pool, count)
    else:
        selected = [n for n, _ in sorted_scores[:count]]

    # 计算per-number维度支持数，取中位数作为策略置信度依据
    if selected:
        per_number_dims = [len(num_dim_support[n]) for n in selected]
        supporting_dims = int(median(per_number_dims))
    else:
        supporting_dims = 0

    reason = f"综合加权评分: 吉门吉星({len(auspicious_palaces)}宫,局数+星+门基线) + 五行旺相({len(prosperous_wuxing)}行,wuxing基线) + Z-Score(局数+星+门+神) + 三奇六仪(qi_yi基线)"

    # 构建每个选中号码的评分明细
    dim_name_map = {
        'auspicious': '吉门吉星',
        'wuxing': '五行旺相',
        'zscore': 'Z-Score',
        'sanqi': '三奇六仪',
    }
    number_details = []
    for n in sorted(selected):
        total = scores.get(n, 0)
        details = score_details.get(n, {})
        dim_list = []
        for dim_key, dim_label in dim_name_map.items():
            dim_val = details.get(dim_key, 0)
            if dim_val > 0:
                dim_list.append({'name': dim_label, 'value': dim_val,
                                 'desc': f'{dim_label}得分={dim_val:.2f}'})
        if not dim_list:
            dim_list.append({'name': '无维度得分', 'value': 0, 'desc': '未命中任何维度'})
        support_set = num_dim_support.get(n, set())
        number_details.append({
            'number': n,
            'score': round(total, 2),
            'dimensions': dim_list,
            'source': f"{len(support_set)}维支持",
        })

    return sorted(selected), reason, supporting_dims, number_details


def _get_palace_name(palace: int) -> str:
    """获取宫位名称"""
    palace_names = {
        1: '坎', 2: '坤', 3: '震', 4: '巽',
        5: '中', 6: '乾', 7: '兑', 8: '艮', 9: '离',
    }
    return palace_names.get(palace, '')


def generate_reference_numbers(
    qimen_chart: dict,
    lottery_type: str,
    db_path: Optional[str] = None,
) -> tuple[list[dict], list[dict]]:
    """生成5组参考号码

    依据: design.md §模块7 核心函数

    Args:
        qimen_chart: 奇门排盘结果（含star_plate/door_plate/earth_plate等）
        lottery_type: 彩种类型 'ssq' 或 'lotto'
        db_path: 数据库路径，默认为项目根目录caipiao.db

    Returns:
        (strategies, process_log) 元组:
        - strategies: 5组参考号码列表
        - process_log: 推演过程日志
    """
    _validate_lottery_type(lottery_type)

    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    dun_ju = qimen_chart.get('dun_ju', '')
    chart_date = qimen_chart.get('date', '')
    process_log: list[dict] = []

    # 为当前推演设置确定性随机种子
    # 同一日期+彩种结果可复现，同一日期+不同彩种结果不同
    old_random_state = random.getstate()
    random.seed(f"{chart_date}_{lottery_type}")

    # 加载全部8维度基线数据（供5个策略使用）
    t1 = time.perf_counter()
    if not os.path.exists(db_path):
        raise RuntimeError("统计基线数据库尚未初始化")

    # 红球6维度
    red_freq_ju = load_frequency_from_baseline(lottery_type, 'dun_ju', db_path)
    red_freq_wx = load_frequency_from_baseline(lottery_type, 'wuxing', db_path)
    red_freq_star = load_frequency_from_baseline(lottery_type, 'star', db_path)
    red_freq_door = load_frequency_from_baseline(lottery_type, 'door', db_path)
    red_freq_god = load_frequency_from_baseline(lottery_type, 'god', db_path)
    red_freq_qi = load_frequency_from_baseline(lottery_type, 'qi_yi', db_path)

    # 蓝球2维度（蓝球仅有dun_ju_blue和wuxing_blue，其余维度传空字典）
    blue_freq_ju = load_frequency_from_baseline(lottery_type, 'dun_ju_blue', db_path)
    blue_freq_wx = load_frequency_from_baseline(lottery_type, 'wuxing_blue', db_path)
    blue_freq_star: dict[str, dict[str, int]] = {}
    blue_freq_door: dict[str, dict[str, int]] = {}
    blue_freq_god: dict[str, dict[str, int]] = {}
    blue_freq_qi: dict[str, dict[str, int]] = {}

    # 校验核心基线存在
    if not red_freq_ju:
        raise RuntimeError("历史统计基线尚未建立，请先执行数据初始化流程")

    t2 = time.perf_counter()
    loaded = {
        'dun_ju': len(red_freq_ju), 'wuxing': len(red_freq_wx),
        'star': len(red_freq_star), 'door': len(red_freq_door),
        'god': len(red_freq_god), 'qi_yi': len(red_freq_qi),
        'dun_ju_blue': len(blue_freq_ju), 'wuxing_blue': len(blue_freq_wx),
    }
    process_log.append({"step": 1, "label": "加载历史频次基线", "desc": f"{lottery_type} {dun_ju}局: {loaded}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    strategies = []

    # ===== 策略1: 吉门吉星宫位高频号 =====
    t1 = time.perf_counter()
    try:
        red_nums, red_reason, red_support, red_details = strategy_1_auspicious_palace(
            qimen_chart, red_freq_ju, red_freq_star, red_freq_door, lottery_type, 'red'
        )
        blue_nums, blue_reason, blue_support, blue_details = strategy_1_auspicious_palace(
            qimen_chart, blue_freq_ju, blue_freq_star, blue_freq_door, lottery_type, 'blue'
        )

        confidence = _determine_confidence(red_support + blue_support)

        strategies.append({
            'group': 1,
            'strategyName': '吉门吉星宫位高频号',
            'strategy': 'strategy_1',
            'red': red_nums,
            'blue': blue_nums,
            'confidence': confidence,
            'reason': f"红球: {red_reason}; 蓝球: {blue_reason}",
            'explanation': '吉门（如开门、休门、生门）代表生机与顺利，吉星（如天心、天任、天辅）代表吉庆，结合历史同局数高频号码生成',
            'numberDetails': {'red': red_details, 'blue': blue_details},
        })
    except Exception as e:
        logger.error("策略1执行失败: %s", e)
        strategies.append(_fallback_strategy(1, lottery_type, 'strategy_1', '吉门吉星宫位高频号'))
    t2 = time.perf_counter()
    s1 = strategies[0]
    process_log.append({"step": 2, "label": "策略1: 吉门吉星宫位高频号", "desc": f"红球={s1['red']} 蓝球={s1['blue']} 置信度={s1['confidence']} 理由={s1['reason']}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # ===== 策略2: 五行旺相号码 =====
    t1 = time.perf_counter()
    try:
        red_nums, red_reason, red_support, red_details = strategy_2_wuxing_prosperous(
            qimen_chart, red_freq_wx, lottery_type, 'red'
        )
        blue_nums, blue_reason, blue_support, blue_details = strategy_2_wuxing_prosperous(
            qimen_chart, blue_freq_wx, lottery_type, 'blue'
        )

        confidence = _determine_confidence(red_support + blue_support)

        strategies.append({
            'group': 2,
            'strategyName': '五行旺相号码',
            'strategy': 'strategy_2',
            'red': red_nums,
            'blue': blue_nums,
            'confidence': confidence,
            'reason': f"红球: {red_reason}; 蓝球: {blue_reason}",
            'explanation': '根据日干五行确定当日旺相五行（旺为同类、相为我生），优先选取旺相五行对应的号码',
            'numberDetails': {'red': red_details, 'blue': blue_details},
        })
    except Exception as e:
        logger.error("策略2执行失败: %s", e)
        strategies.append(_fallback_strategy(2, lottery_type, 'strategy_2', '五行旺相号码'))
    t2 = time.perf_counter()
    s2 = strategies[1]
    process_log.append({"step": 3, "label": "策略2: 五行旺相号码", "desc": f"红球={s2['red']} 蓝球={s2['blue']} 置信度={s2['confidence']} 理由={s2['reason']}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # ===== 策略3: Z-Score异常偏高号码 =====
    t1 = time.perf_counter()
    try:
        red_nums, red_reason, red_support, red_details = strategy_3_zscore_anomaly(
            qimen_chart, lottery_type, 'red', db_path=db_path
        )
        blue_nums, blue_reason, blue_support, blue_details = strategy_3_zscore_anomaly(
            qimen_chart, lottery_type, 'blue', db_path=db_path
        )

        # Z-Score策略默认置信度low
        confidence = 'low'

        strategies.append({
            'group': 3,
            'strategyName': 'Z-Score异常偏高号码',
            'strategy': 'strategy_3',
            'red': red_nums,
            'blue': blue_nums,
            'confidence': confidence,
            'reason': f"红球: {red_reason}; 蓝球: {blue_reason}",
            'explanation': '选取历史同局数下Z-Score>2.0的统计异常号码（偏高），注意：统计异常不等于预测有效',
            'numberDetails': {'red': red_details, 'blue': blue_details},
        })
    except Exception as e:
        logger.error("策略3执行失败: %s", e)
        strategies.append(_fallback_strategy(3, lottery_type, 'strategy_3', 'Z-Score异常偏高号码'))
    t2 = time.perf_counter()
    s3 = strategies[2]
    process_log.append({"step": 4, "label": "策略3: Z-Score异常偏高号码", "desc": f"红球={s3['red']} 蓝球={s3['blue']} 置信度={s3['confidence']} 理由={s3['reason']}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # ===== 策略4: 三奇六仪宫位号码 =====
    t1 = time.perf_counter()
    try:
        red_nums, red_reason, red_support, red_details = strategy_4_sanqi_liuyi(
            qimen_chart, red_freq_qi, lottery_type, 'red'
        )
        blue_nums, blue_reason, blue_support, blue_details = strategy_4_sanqi_liuyi(
            qimen_chart, blue_freq_qi, lottery_type, 'blue'
        )

        confidence = _determine_confidence(red_support + blue_support)

        strategies.append({
            'group': 4,
            'strategyName': '三奇六仪宫位号码',
            'strategy': 'strategy_4',
            'red': red_nums,
            'blue': blue_nums,
            'confidence': confidence,
            'reason': f"红球: {red_reason}; 蓝球: {blue_reason}",
            'explanation': '三奇（乙丙丁）为吉，六仪中戊为吉，按优先级乙奇>丙奇>丁奇>戊仪选取对应宫位号码',
            'numberDetails': {'red': red_details, 'blue': blue_details},
        })
    except Exception as e:
        logger.error("策略4执行失败: %s", e)
        strategies.append(_fallback_strategy(4, lottery_type, 'strategy_4', '三奇六仪宫位号码'))
    t2 = time.perf_counter()
    s4 = strategies[3]
    process_log.append({"step": 5, "label": "策略4: 三奇六仪宫位号码", "desc": f"红球={s4['red']} 蓝球={s4['blue']} 置信度={s4['confidence']} 理由={s4['reason']}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # ===== 策略5: 综合加权评分 =====
    t1 = time.perf_counter()
    try:
        red_nums, red_reason, red_support, red_details = strategy_5_comprehensive(
            qimen_chart,
            {
                'dun_ju': red_freq_ju, 'wuxing': red_freq_wx,
                'star': red_freq_star, 'door': red_freq_door,
                'god': red_freq_god, 'qi_yi': red_freq_qi,
            },
            lottery_type, 'red', db_path
        )
        blue_nums, blue_reason, blue_support, blue_details = strategy_5_comprehensive(
            qimen_chart,
            {
                'dun_ju': blue_freq_ju, 'wuxing': blue_freq_wx,
                'star': blue_freq_star, 'door': blue_freq_door,
                'god': blue_freq_god, 'qi_yi': blue_freq_qi,
            },
            lottery_type, 'blue', db_path
        )

        confidence = _determine_confidence(red_support + blue_support)

        strategies.append({
            'group': 5,
            'strategyName': '综合加权评分',
            'strategy': 'strategy_5',
            'red': red_nums,
            'blue': blue_nums,
            'confidence': confidence,
            'reason': f"红球: {red_reason}; 蓝球: {blue_reason}",
            'explanation': '综合加权评分: 0.3×吉门吉星 + 0.25×五行旺相 + 0.25×Z-Score + 0.2×三奇六仪，取评分最高号码',
            'numberDetails': {'red': red_details, 'blue': blue_details},
        })
    except Exception as e:
        logger.error("策略5执行失败: %s", e)
        strategies.append(_fallback_strategy(5, lottery_type, 'strategy_5', '综合加权评分'))
    t2 = time.perf_counter()
    s5 = strategies[4]
    process_log.append({"step": 6, "label": "策略5: 综合加权评分", "desc": f"红球={s5['red']} 蓝球={s5['blue']} 置信度={s5['confidence']} 理由={s5['reason']}", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # 添加免责声明到每组
    for s in strategies:
        s['disclaimer'] = DISCLAIMER

    logger.info("生成%d组参考号码完成: %s", len(strategies), lottery_type)

    # 恢复 random 状态
    random.setstate(old_random_state)

    return strategies, process_log


def _fallback_strategy(
    group: int,
    lottery_type: str,
    strategy_id: str,
    strategy_name: str,
) -> dict:
    """生成fallback策略结果（随机号码）"""
    red_count = 6 if lottery_type == 'ssq' else 5
    blue_count = 1 if lottery_type == 'ssq' else 2
    red_max = 33 if lottery_type == 'ssq' else 35
    blue_max = 16 if lottery_type == 'ssq' else 12

    red_nums = sorted([f"{i:02d}" for i in random.sample(range(1, red_max + 1), red_count)])
    blue_nums = sorted([f"{i:02d}" for i in random.sample(range(1, blue_max + 1), blue_count)])

    return {
        'group': group,
        'strategyName': strategy_name,
        'strategy': strategy_id,
        'red': red_nums,
        'blue': blue_nums,
        'confidence': 'low',
        'reason': '策略执行异常，使用随机选取作为fallback',
        'explanation': '系统异常时的保底策略',
        'numberDetails': {'red': [], 'blue': []},
        'disclaimer': DISCLAIMER,
    }


def get_strategy_explanation(strategy_id: str) -> str:
    """获取策略说明文本"""
    explanations = {
        'strategy_1': '吉门（如开门、休门、生门）代表生机与顺利，吉星（如天心、天任、天辅）代表吉庆，结合历史同局数高频号码生成',
        'strategy_2': '根据日干五行确定当日旺相五行（旺为同类、相为我生），优先选取旺相五行对应的号码',
        'strategy_3': '选取历史同局数下Z-Score>2.0的统计异常号码（偏高），注意：统计异常不等于预测有效',
        'strategy_4': '三奇（乙丙丁）为吉，六仪中戊为吉，按优先级乙奇>丙奇>丁奇>戊仪选取对应宫位号码',
        'strategy_5': '综合加权评分: 0.3×吉门吉星 + 0.25×五行旺相 + 0.25×Z-Score + 0.2×三奇六仪，取评分最高号码',
    }
    return explanations.get(strategy_id, '')
