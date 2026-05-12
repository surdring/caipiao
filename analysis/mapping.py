"""号码映射模块

将彩票号码映射到统计分类方案（方案A直接统计 / 方案B河图五行映射），
为统计检验模块提供多维度分类依据。

设计依据: design.md §模块3 号码映射模块
任务依据: tasks.md §3.4 号码映射
需求依据: requirements.md §需求3 号码映射模块

核心函数:
- map_numbers_scheme_a(): 方案A，每个号码独立不做映射
- map_numbers_scheme_b(): 方案B，河图五行映射

映射规则:
- 双色球红球(01-33): 水7/火7/木7/金6/土6
- 大乐透前区(01-35): 水7/火7/木7/金7/土7（扩展金+34, 土+35）
- 双色球蓝球(01-16): 水4/火3/木3/金3/土3
- 大乐透后区(01-12): 水3/火3/木2/金2/土2

九宫与号码对应关系（通过五行属性间接关联）:
- 坎1水 / 坤2土 / 震3木 / 巽4木 / 中5土 / 乾6金 / 兑7金 / 艮8土 / 离9火
"""

from utils.logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# 河图五行映射常量
# ============================================================================

# 双色球红球河图五行映射（01-33）
SSQ_RED_WUXING_MAP: dict[str, list[str]] = {
    '水': ['01', '06', '11', '16', '21', '26', '31'],
    '火': ['02', '07', '12', '17', '22', '27', '32'],
    '木': ['03', '08', '13', '18', '23', '28', '33'],
    '金': ['04', '09', '14', '19', '24', '29'],
    '土': ['05', '10', '15', '20', '25', '30'],
}

# 大乐透前区河图五行映射（01-35，扩展金组+34，土组+35）
LOTTO_RED_WUXING_MAP: dict[str, list[str]] = {
    '水': ['01', '06', '11', '16', '21', '26', '31'],
    '火': ['02', '07', '12', '17', '22', '27', '32'],
    '木': ['03', '08', '13', '18', '23', '28', '33'],
    '金': ['04', '09', '14', '19', '24', '29', '34'],
    '土': ['05', '10', '15', '20', '25', '30', '35'],
}

# 双色球蓝球河图五行映射（01-16）
SSQ_BLUE_WUXING_MAP: dict[str, list[str]] = {
    '水': ['01', '06', '11', '16'],
    '火': ['02', '07', '12'],
    '木': ['03', '08', '13'],
    '金': ['04', '09', '14'],
    '土': ['05', '10', '15'],
}

# 大乐透后区河图五行映射（01-12）
LOTTO_BLUE_WUXING_MAP: dict[str, list[str]] = {
    '水': ['01', '06', '11'],
    '火': ['02', '07', '12'],
    '木': ['03', '08'],
    '金': ['04', '09'],
    '土': ['05', '10'],
}

# 九宫与五行属性对应关系
# 坎1水 / 坤2土 / 震3木 / 巽4木 / 中5土 / 乾6金 / 兑7金 / 艮8土 / 离9火
PALACE_WUXING_MAP: dict[int, str] = {
    1: '水',
    2: '土',
    3: '木',
    4: '木',
    5: '土',
    6: '金',
    7: '金',
    8: '土',
    9: '火',
}

# 五行→九宫列表反向映射（同一五行可对应多个宫位）
WUXING_PALACE_MAP: dict[str, list[int]] = {
    '水': [1],
    '土': [2, 5, 8],
    '木': [3, 4],
    '金': [6, 7],
    '火': [9],
}

# 彩种+号码类型 → 映射表 查找索引
_WUXING_MAP_LOOKUP: dict[tuple[str, str], dict[str, list[str]]] = {
    ('ssq', 'red'): SSQ_RED_WUXING_MAP,
    ('ssq', 'blue'): SSQ_BLUE_WUXING_MAP,
    ('lotto', 'red'): LOTTO_RED_WUXING_MAP,
    ('lotto', 'blue'): LOTTO_BLUE_WUXING_MAP,
}

# 号码→五行 反向查找缓存（懒加载）
_number_to_wuxing_cache: dict[tuple[str, str, str], str] = {}

# 已构建缓存的 (lottery_type, number_type) 组合集合，O(1)查找
_cached_combos: set[tuple[str, str]] = set()


def get_wuxing_map(lottery_type: str, number_type: str) -> dict[str, list[str]]:
    """获取指定彩种+号码类型的五行映射表

    Args:
        lottery_type: 彩种类型，'ssq' 或 'lotto'
        number_type: 号码类型，'red' 或 'blue'

    Returns:
        五行映射表 {五行: [号码列表]}

    Raises:
        ValueError: 彩种类型或号码类型无效
    """
    key = (lottery_type, number_type)
    if key not in _WUXING_MAP_LOOKUP:
        raise ValueError(
            f"无效的彩种/号码类型组合: {lottery_type}/{number_type}，"
            f"仅支持 ssq/red, ssq/blue, lotto/red, lotto/blue"
        )
    return _WUXING_MAP_LOOKUP[key]


def _build_number_to_wuxing(lottery_type: str, number_type: str) -> dict[str, str]:
    """构建号码→五行的反向映射

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        号码→五行映射 {号码: 五行}
    """
    wuxing_map = get_wuxing_map(lottery_type, number_type)
    result = {}
    for wuxing, numbers in wuxing_map.items():
        for num in numbers:
            result[num] = wuxing
    return result


def map_numbers_scheme_a(numbers: list[str]) -> list[str]:
    """方案A：直接统计法，每个号码独立不做映射

    保持每个号码的独立性，用于逐号码的卡方检验。
    双色球红球33个号码(01-33)各自独立检验，
    大乐透前区35个号码(01-35)各自独立检验。

    需求依据: requirements.md AC-3.1

    Args:
        numbers: 号码列表，如 ["01", "05", "12"]

    Returns:
        原号码列表（不做任何映射）
    """
    return list(numbers)


def map_numbers_scheme_b(
    numbers: list[str],
    lottery_type: str,
    number_type: str = 'red',
) -> list[str]:
    """方案B：河图五行映射，将号码映射到金木水火土五组

    根据河图数理将号码按尾数规律映射到五行类别，
    将33/35个独立类别降维为5个五行类别，减少多重比较次数。

    需求依据: requirements.md AC-3.2~3.9

    Args:
        numbers: 号码列表，如 ["01", "05", "12"]
        lottery_type: 彩种类型，'ssq' 或 'lotto'
        number_type: 号码类型，'red'（红球/前区）或 'blue'（蓝球/后区）

    Returns:
        五行标签列表，如 ["水", "土", "火"]

    Raises:
        ValueError: 彩种类型或号码类型无效
    """
    wuxing_map = get_wuxing_map(lottery_type, number_type)

    # 构建号码→五行反向映射（仅首次构建）
    cache_key = (lottery_type, number_type)
    if cache_key not in _cached_combos:
        reverse_map = _build_number_to_wuxing(lottery_type, number_type)
        for num, wuxing in reverse_map.items():
            _number_to_wuxing_cache[(lottery_type, number_type, num)] = wuxing
        _cached_combos.add(cache_key)

    result = []
    for num in numbers:
        lookup_key = (lottery_type, number_type, num)
        if lookup_key in _number_to_wuxing_cache:
            result.append(_number_to_wuxing_cache[lookup_key])
        else:
            logger.warning("号码 %s 不在 %s/%s 映射范围内，标记为未知", num, lottery_type, number_type)
            result.append('未知')

    return result


def get_wuxing_for_number(
    number: str,
    lottery_type: str,
    number_type: str = 'red',
) -> str:
    """查询单个号码的五行属性

    Args:
        number: 号码字符串，如 "01"
        lottery_type: 彩种类型，'ssq' 或 'lotto'
        number_type: 号码类型，'red' 或 'blue'

    Returns:
        五行属性（金/木/水/火/土），不在映射范围时返回 '未知'
    """
    lookup_key = (lottery_type, number_type, number)
    if lookup_key in _number_to_wuxing_cache:
        return _number_to_wuxing_cache[lookup_key]

    reverse_map = _build_number_to_wuxing(lottery_type, number_type)
    for num, wuxing in reverse_map.items():
        _number_to_wuxing_cache[(lottery_type, number_type, num)] = wuxing
    _cached_combos.add((lottery_type, number_type))

    return _number_to_wuxing_cache.get(lookup_key, '未知')


def get_numbers_for_palace(
    palace: int,
    lottery_type: str,
    number_type: str = 'red',
) -> list[str]:
    """获取指定宫位五行属性对应的号码列表

    通过宫位→五行→号码的间接关联获取。
    震/巽同属木，乾/兑同属金，坤/艮/中同属土。

    design.md 注: 号码生成策略中"宫位对应号码"指该宫位五行属性
    对应的河图五行号码组。

    Args:
        palace: 宫位编号（1-9）
        lottery_type: 彩种类型，'ssq' 或 'lotto'
        number_type: 号码类型，'red' 或 'blue'

    Returns:
        该宫位五行属性对应的号码列表

    Raises:
        ValueError: 宫位编号无效
    """
    if palace not in PALACE_WUXING_MAP:
        raise ValueError(f"无效的宫位编号: {palace}，仅支持 1-9")

    wuxing = PALACE_WUXING_MAP[palace]
    wuxing_map = get_wuxing_map(lottery_type, number_type)
    return list(wuxing_map.get(wuxing, []))


def get_palace_wuxing_map() -> dict[int, str]:
    """获取九宫与五行属性对应关系

    Returns:
        宫位→五行映射 {1: '水', 2: '土', ..., 9: '火'}
    """
    return dict(PALACE_WUXING_MAP)


def get_wuxing_palace_map() -> dict[str, list[int]]:
    """获取五行与九宫列表反向映射

    Returns:
        五行→宫位列表 {'水': [1], '土': [2,5,8], ...}
    """
    return dict(WUXING_PALACE_MAP)


def _reset_cache() -> None:
    """重置号码→五行反向映射缓存

    用于测试间隔离，避免模块级可变缓存的测试间耦合。
    正常业务流程无需调用此函数。
    """
    _number_to_wuxing_cache.clear()
    _cached_combos.clear()


def get_all_wuxing_categories() -> list[str]:
    """获取所有五行类别（固定顺序）

    Returns:
        五行类别列表 ['水', '火', '木', '金', '土']
    """
    return ['水', '火', '木', '金', '土']
