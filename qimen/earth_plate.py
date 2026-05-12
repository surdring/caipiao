"""
地盘三奇六仪模块

根据局数和遁法类型生成九宫三奇六仪排列。
核心算法依据 requirements.md 需求1b 地盘三奇六仪规范。
"""

from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 九宫编号映射：编号 → 宫位名称
# 数据来源：requirements.md 第50行、design.md 第70行
# ============================================================
PALACE_MAP = {
    1: "坎",
    2: "坤",
    3: "震",
    4: "巽",
    5: "中",
    6: "乾",
    7: "兑",
    8: "艮",
    9: "离",
}

# 宫位编号集合（用于验证）
VALID_PALACES = set(PALACE_MAP.keys())

# ============================================================
# 六仪序列与三奇序列（分别定义，按古籍规则分别顺逆布）
# 六仪：戊己庚辛壬癸
# 三奇：乙丙丁
# 古籍依据：《秘笈大全》“阳遁顺仪奇逆布，阴遁逆仪奇顺行”
# ============================================================
_LIUYI_SEQUENCE = ["戊", "己", "庚", "辛", "壬", "癸"]  # 六仪
_SANQI_SEQUENCE = ["乙", "丙", "丁"]  # 三奇

# 兼容旧接口：返回整体序列（六仪+三奇）
_QI_YI_SEQUENCE = _LIUYI_SEQUENCE + _SANQI_SEQUENCE

# ============================================================
# 阳遁九宫顺序（洛书九宫顺布 1→9）
# ============================================================
_YANG_DUN_SEQUENCE = [1, 2, 3, 4, 5, 6, 7, 8, 9]

# ============================================================
# 阴遁九宫顺序（洛书九宫逆布 9→1）
# ============================================================
_YIN_DUN_SEQUENCE = [9, 8, 7, 6, 5, 4, 3, 2, 1]


def get_qi_yi_sequence() -> list[str]:
    """
    返回三奇六仪的标准顺序序列。
    顺序：[戊, 己, 庚, 辛, 壬, 癸, 乙, 丙, 丁]

    :return: 三奇六仪名称列表
    """
    return _QI_YI_SEQUENCE.copy()


def get_palace_sequence(dun_type: str) -> list[int]:
    """
    根据遁法类型返回九宫排列顺序。
    阳遁：顺布 1→2→3→4→5→6→7→8→9
    阴遁：逆布 9→8→7→6→5→4→3→2→1

    :param dun_type: 遁法类型，"阳遁" 或 "阴遁"
    :return: 九宫编号列表
    :raises ValueError: 遁法类型无效时抛出
    """
    if dun_type == "阳遁":
        return _YANG_DUN_SEQUENCE.copy()
    elif dun_type == "阴遁":
        return _YIN_DUN_SEQUENCE.copy()
    else:
        raise ValueError(f"无效的遁法类型: {dun_type}，必须为'阳遁'或'阴遁'")


def arrange_earth_plate(ju_number: int, dun_type: str) -> dict[int, str]:
    """
    生成九宫三奇六仪排列。

    算法逻辑（依据古籍修正）：
    1. 戊从局数宫位起（阳遁1局则戊在坎1宫，阴遁9局则戊在离9宫）
    2. 六仪（戊己庚辛壬癸）与三奇（乙丙丁）分别按不同方向排布：
       - 阳遁：六仪顺布(1→9)，三奇逆布(9→1)
       - 阴遁：六仪逆布(9→1)，三奇顺布(1→9)
    3. 古籍依据：《秘笈大全》“阳遁顺仪奇逆布，阴遁逆仪奇顺行”
    4. 中5宫独立存在，排盘时寄坤2宫（本函数返回独立中5宫，调用方可按需处理寄宫逻辑）

    :param ju_number: 局数，1-9之间的整数
    :param dun_type: 遁法类型，"阳遁" 或 "阴遁"
    :return: 字典，键为宫位编号(1-9)，值为三奇六仪名称
    :raises ValueError: 局数或遁法类型无效时抛出

    示例：
    >>> arrange_earth_plate(1, "阳遁")
    {1: "戊", 2: "己", 3: "庚", 4: "辛", 5: "壬", 6: "癸", 9: "乙", 8: "丙", 7: "丁"}
    # 六仪顺布1-6宫，三奇逆布9-7宫

    >>> arrange_earth_plate(9, "阴遁")
    {9: "戊", 8: "己", 7: "庚", 6: "辛", 5: "壬", 4: "癸", 1: "乙", 2: "丙", 3: "丁"}
    # 六仪逆布9-4宫，三奇顺布1-3宫
    """
    # 参数校验
    if not isinstance(ju_number, int) or ju_number < 1 or ju_number > 9:
        raise ValueError(f"局数必须为1-9的整数，当前值: {ju_number}")

    if dun_type not in ("阳遁", "阴遁"):
        raise ValueError(f"遁法类型必须为'阳遁'或'阴遁'，当前值: {dun_type}")

    # 生成从局数宫位起的九宫遍历序列
    # 阳遁顺行(1→9)，阴遁逆行(9→1)
    if dun_type == "阳遁":
        base_seq = list(range(1, 10))  # [1,2,3,4,5,6,7,8,9]
    else:
        base_seq = list(range(9, 0, -1))  # [9,8,7,6,5,4,3,2,1]

    # 旋转序列，使局数宫位为起点
    start_idx = base_seq.index(ju_number)
    palace_seq = base_seq[start_idx:] + base_seq[:start_idx]
    # 例：阳遁5局 → [5,6,7,8,9,1,2,3,4]
    # 例：阴遁9局 → [9,8,7,6,5,4,3,2,1]

    earth_plate = {}

    # 六仪填入前6个宫位（与遍历方向一致：阳遁顺布，阴遁逆布）
    for i, liuyi in enumerate(_LIUYI_SEQUENCE):
        earth_plate[palace_seq[i]] = liuyi

    # 三奇填入后3个宫位的逆序（与遍历方向相反：阳遁奇逆布，阴遁奇顺布）
    remaining = palace_seq[6:]  # 遍历序列中剩余的3个宫位
    for i, sanqi in enumerate(_SANQI_SEQUENCE):
        earth_plate[remaining[2 - i]] = sanqi  # 逆序填入

    logger.debug(f"地盘排列: {dun_type}{ju_number}局 → {earth_plate}")
    return earth_plate


def get_palace_name(palace_number: int) -> str:
    """
    根据宫位编号获取宫位名称。

    :param palace_number: 宫位编号，1-9
    :return: 宫位名称，如"坎"、"坤"等
    :raises ValueError: 宫位编号无效时抛出
    """
    if palace_number not in PALACE_MAP:
        raise ValueError(f"无效的宫位编号: {palace_number}，必须为1-9的整数")
    return PALACE_MAP[palace_number]


def find_qi_yi_palace(qi_yi: str, earth_plate: dict[int, str]) -> int:
    """
    在地盘排列中查找指定三奇六仪所在的宫位。

    此函数用于旬首计算：旬首遁仪所在宫位 = 旬首宫位

    :param qi_yi: 三奇六仪名称，如"戊"、"乙"等
    :param earth_plate: 地盘排列字典（arrange_earth_plate返回值）
    :return: 宫位编号，1-9
    :raises ValueError: 未找到指定三奇六仪时抛出
    """
    for palace, qy in earth_plate.items():
        if qy == qi_yi:
            return palace
    raise ValueError(f"地盘中未找到三奇六仪: {qi_yi}")


def arrange_earth_plate_with_jikun(earth_plate: dict[int, str]) -> dict[int, str]:
    """
    返回中5宫寄坤2宫的标注版本（用于排盘展示）。

    使用场景说明：
    - **排盘展示（前端UI）**：使用本函数，坤2宫显示为"己（寄壬）"格式，直观展示寄宫关系
    - **统计分析（后端计算）**：使用 arrange_earth_plate()，中5宫独立，确保统计准确性

    寄宫规则：
    - 排盘展示时，中5宫的三奇六仪寄于坤2宫（即坤2宫显示两个三奇六仪）
    - 本函数仅添加展示标注，不修改原始地盘排列的数据结构

    :param earth_plate: 原始地盘排列（arrange_earth_plate返回值）
    :return: 寄宫标注字典，键为宫位编号，值为三奇六仪或带寄宫标注的字符串

    示例：
        >>> earth_plate = arrange_earth_plate(1, "阳遁")  # 中5宫壬，坤2宫己
        >>> arrange_earth_plate_with_jikun(earth_plate)[2]
        '己（寄壬）'
    """
    result = earth_plate.copy()

    # 中5宫寄坤2宫：坤2宫标注中5宫的三奇六仪
    if 5 in result and 2 in result:
        kun_qiyi = result[2]
        zhong_qiyi = result[5]
        result[2] = f"{kun_qiyi}（寄{zhong_qiyi}）"
        logger.debug(f"中5宫寄坤2宫: 坤2宫从'{kun_qiyi}'标注为'{result[2]}'")

    return result
