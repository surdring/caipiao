"""
人盘八门模块

根据局数、遁法、旬首宫位、时支宫位生成人盘八门飞布。
核心算法依据 design.md §1.5 人盘八门模块规范。

体系声明：本模块采用飞盘奇门体系。八门按洛书宫位顺序飞布，5宫不落门。

古籍依据：《秘笈大全》"移直符于时干，寻直使于时支"
- 值符星随时干宫位，值使门随时支宫位
- 时支宫位计算采用旬内序数法（从旬首宫位起，数到时支在旬中的排位）
"""

from qimen.earth_plate import PALACE_MAP, find_qi_yi_palace
from qimen.xun_shou import calculate_xun_shou, get_xun_shou_qi_yi
from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 八门本位宫映射：门名 → 固定宫位编号
# 数据来源：design.md 第182行、requirements.md 第109行
# 休门(1坎)、生门(8艮)、伤门(3震)、杜门(4巽)、
# 景门(9离)、死门(2坤)、惊门(7兑)、开门(6乾)
# ============================================================
DOOR_BASE_PALACE = {
    "休门": 1,
    "死门": 2,
    "伤门": 3,
    "杜门": 4,
    "开门": 6,
    "惊门": 7,
    "生门": 8,
    "景门": 9,
}

# ============================================================
# 八门本位宫列表（按洛书宫位顺序，跳过5宫）
# 数据来源：design.md 第183行
# 1坎(休门)→2坤(死门)→3震(伤门)→4巽(杜门)→6乾(开门)→7兑(惊门)→8艮(生门)→9离(景门)
# 注：此列表用于飞布时按洛书宫位顺序查找本位门
# ============================================================
DOOR_BASE_PALACE_LIST = [
    (1, "休门"),
    (2, "死门"),
    (3, "伤门"),
    (4, "杜门"),
    (6, "开门"),
    (7, "惊门"),
    (8, "生门"),
    (9, "景门"),
]

# ============================================================
# 宫位编号 → 本位门 反向映射（用于通过宫位查找本位门）
# ============================================================
_PALACE_TO_DOOR = {v: k for k, v in DOOR_BASE_PALACE.items()}

# ============================================================
# 八门飞布顺序（按洛书宫位顺序，跳过5宫）
# 数据来源：design.md 第197行
# 飞布时按洛书宫位顺序(跳过5宫)逐宫填入本位门名
# ============================================================
_DOOR_FLIGHT_SEQUENCE = [door for _, door in DOOR_BASE_PALACE_LIST]

# ============================================================
# 阳遁九步计数序列（完整洛书1-9，含5宫占位）
# 用途：calculate_hour_zhi_palace 旬内序数法步进计数
# 设计依据：design.md §1.5 —— "九宫数字阳顺阴逆数到时支"，5宫作为步进占位
# ============================================================
_YANG_DUN_COUNT_SEQ = [1, 2, 3, 4, 5, 6, 7, 8, 9]

# ============================================================
# 阴遁九步计数序列（完整洛书9-1，含5宫占位）
# ============================================================
_YIN_DUN_COUNT_SEQ = [9, 8, 7, 6, 5, 4, 3, 2, 1]

# ============================================================
# 阳遁八宫顺飞序列（跳过5宫）
# 用途：arrange_door_plate 八门飞布（中宫无门）
# ============================================================
_YANG_DUN_PALACE_SEQ = [1, 2, 3, 4, 6, 7, 8, 9]

# ============================================================
# 阴遁八宫逆飞序列（跳过5宫）
# ============================================================
_YIN_DUN_PALACE_SEQ = [9, 8, 7, 6, 4, 3, 2, 1]


def get_door_base_palace() -> dict[str, int]:
    """
    返回八门本位宫映射。

    八门本位宫（固定宫位分配）：
    休门(1坎)、死门(2坤)、伤门(3震)、杜门(4巽)、
    开门(6乾)、惊门(7兑)、生门(8艮)、景门(9离)

    :return: 八门本位宫映射字典，键为门名，值为宫位编号
    """
    return DOOR_BASE_PALACE.copy()


def get_zhi_shi_door(xun_shou_palace: int) -> str:
    """
    获取值使门。

    值使门 = 旬首宫位对应的本位门。
    即本位宫编号等于旬首宫位的那扇门。

    **5宫寄宫规则**：若旬首宫位为5（中宫无门），寄坤2宫，值使门取"死门"。

    :param xun_shou_palace: 旬首宫位编号，1-9（5宫寄坤2宫）
    :return: 值使门名称，如"休门"、"开门"、"死门"等
    :raises ValueError: 旬首宫位无效时抛出
    """
    if xun_shou_palace == 5:
        # 5宫寄坤2宫，值使门取死门
        door = "死门"
        logger.debug(f"旬首宫位5(中宫)寄坤2宫 → 值使门{door}")
        return door
    if xun_shou_palace not in _PALACE_TO_DOOR:
        raise ValueError(f"无效的旬首宫位: {xun_shou_palace}，必须为1-9的整数")
    door = _PALACE_TO_DOOR[xun_shou_palace]
    logger.debug(f"旬首宫位{xun_shou_palace}({PALACE_MAP.get(xun_shou_palace, '?')}) → 值使门{door}")
    return door


def _get_hour_zhi_position_in_xun(hour_gan: str, hour_zhi: str) -> int:
    """
    计算时支在所属旬中的排位。

    六十甲子分为六旬，每旬10个干支组合：
    - 甲子旬(0-9): 甲子=0, 乙丑=1, 丙寅=2, 丁卯=3, 戊辰=4, 己巳=5, 庚午=6, 辛未=7, 壬申=8, 癸酉=9
    - 甲戌旬(10-19): 甲戌=0, 乙亥=1, 丙子=2, 丁丑=3, 戊寅=4, 己卯=5, 庚辰=6, 辛巳=7, 壬午=8, 癸未=9
    - 以此类推

    :param hour_gan: 时天干
    :param hour_zhi: 时地支
    :return: 排位(0-9)
    """
    from qimen.xun_shou import _TIAN_GAN, _DI_ZHI

    gan_idx = _TIAN_GAN.index(hour_gan)
    zhi_idx = _DI_ZHI.index(hour_zhi)

    # 计算干支在六十甲子中的序号(0-59)
    # 公式: n = (6 * gan_idx - 5 * zhi_idx) % 60
    ganzhi_idx = (6 * gan_idx - 5 * zhi_idx) % 60

    # 旬中排位 = 序号 % 10
    position = ganzhi_idx % 10

    return position


def calculate_hour_zhi_palace(hour_gan: str, hour_zhi: str,
                               earth_plate: dict[int, str],
                               dun_type: str) -> int:
    """
    计算时支宫位（旬内序数法）。

    算法依据：design.md §1.5 第191-198行（2026-04-22更新）
    从旬首宫位起，按九宫数字阳顺阴逆数到时支在旬中的排位。

    具体算法：
    1. 确定旬首宫位（地盘旬首遁仪所在宫位）
    2. 确定时支在所属旬中的排位（甲子=0, 乙丑=1, ...）
    3. 阳遁：从旬首宫位起，按洛书顺序(1→2→3→4→6→7→8→9，跳5宫)顺数N步
    4. 阴遁：从旬首宫位起，按洛书顺序(9→8→7→6→4→3→2→1，跳5宫)逆数N步

    古籍依据：《秘笈大全》"移直符于时干，寻直使于时支"；"从旬首宫位起甲，按九宫数字阳顺阴逆数到时支"

    :param hour_gan: 时天干，如"丁"、"乙"等
    :param hour_zhi: 时地支，如"亥"、"子"等
    :param earth_plate: 地盘排列字典（arrange_earth_plate返回值）
    :param dun_type: 遁法类型，"阳遁"或"阴遁"
    :return: 时支宫位编号，1-9（不含5）
    :raises ValueError: 参数无效时抛出

    示例：
    >>> # 阳遁1局，乙丑时（甲子旬，旬首宫位=1，乙丑排位=1）
    >>> calculate_hour_zhi_palace("乙", "丑", earth_plate, "阳遁")
    2  # 从1宫顺数1步→2宫（坤宫）
    >>> # 阴遁9局，乙丑时（甲子旬，旬首宫位=9，乙丑排位=1）
    >>> calculate_hour_zhi_palace("乙", "丑", earth_plate, "阴遁")
    8  # 从9宫逆数1步→8宫（艮宫）
    """
    from qimen.xun_shou import calculate_xun_shou, get_xun_shou_qi_yi

    # 1. 确定旬首宫位
    xun_shou_gan, xun_shou_zhi = calculate_xun_shou(hour_gan, hour_zhi)
    dun_yi = get_xun_shou_qi_yi(xun_shou_zhi)
    xun_shou_palace = find_qi_yi_palace(dun_yi, earth_plate)

    # 5宫寄坤2宫
    if xun_shou_palace == 5:
        xun_shou_palace = 2

    # 2. 确定时支排位
    position = _get_hour_zhi_position_in_xun(hour_gan, hour_zhi)

    # 3. 确定九步计数序列（完整洛书九宫，含5宫占位）
    # 注：计数步进使用9宫序列，与飞布序列(_YANG_DUN_PALACE_SEQ)分离
    if dun_type == "阳遁":
        count_seq = _YANG_DUN_COUNT_SEQ  # [1,2,3,4,5,6,7,8,9]
    elif dun_type == "阴遁":
        count_seq = _YIN_DUN_COUNT_SEQ   # [9,8,7,6,5,4,3,2,1]
    else:
        raise ValueError(f"无效的遁法类型: {dun_type}")

    # 4. 从旬首宫位起，按九宫数字数position步
    start_idx = count_seq.index(xun_shou_palace)
    target_idx = (start_idx + position) % 9
    hour_zhi_palace = count_seq[target_idx]

    # 5. 5宫寄坤2宫：若落5宫，寄坤2宫
    if hour_zhi_palace == 5:
        logger.debug(
            f"旬内序数法: 时干支{hour_gan}{hour_zhi}排位={position}, 旬首宫位={xun_shou_palace}, "
            f"{dun_type}数{position}步 → 落5宫 → 寄坤2宫"
        )
        return 2

    logger.debug(
        f"旬内序数法: 时干支{hour_gan}{hour_zhi}排位={position}, 旬首宫位={xun_shou_palace}, "
        f"{dun_type}数{position}步 → 时支宫位={hour_zhi_palace}"
    )
    return hour_zhi_palace


def arrange_door_plate(ju_number: int, dun_type: str,
                       xun_shou_palace: int, hour_zhi_palace: int) -> dict[int, str]:
    """
    生成人盘八门飞布。

    算法逻辑（飞盘奇门）：
    1. 值使门 = 旬首宫位对应的本位门
    2. 阳遁：值使门飞到时支所在宫位，其余门按洛书宫位顺序(1→2→3→4→6→7→8→9)顺飞
    3. 阴遁：值使门飞到时支所在宫位，其余门按洛书宫位顺序(9→8→7→6→4→3→2→1)逆飞
    4. 5宫(中宫)无门，飞布时跳过5宫
    5. 八门飞布规则：按洛书宫位顺序(跳过5宫)逐宫填入本位门名

    :param ju_number: 局数，1-9（保持接口一致性，当前算法未直接使用）
    :param dun_type: 遁法类型，"阳遁" 或 "阴遁"
    :param xun_shou_palace: 旬首宫位编号，1-9（5宫寄坤2宫）
    :param hour_zhi_palace: 时支所在宫位编号，1-9（不含5，由calculate_hour_zhi_palace计算）
    :return: 字典，键为宫位编号(1-9，不含5)，值为八门名称
    :raises ValueError: 参数无效时抛出

    示例：
    >>> # 阳遁1局，旬首宫位1(休门为值使门)，时支宫位1(甲子时，旬内序数法)
    >>> arrange_door_plate(1, "阳遁", 1, 1)
    {1: "休门", 2: "死门", 3: "伤门", 4: "杜门", 6: "开门", 7: "惊门", 8: "生门", 9: "景门"}
    >>> # 阳遁1局，旬首宫位1，时支宫位2(乙丑时，休门飞至2宫)
    >>> arrange_door_plate(1, "阳遁", 1, 2)
    {2: "休门", 3: "死门", 4: "伤门", 6: "杜门", 7: "开门", 8: "惊门", 9: "生门", 1: "景门"}
    """
    # 参数校验
    if not isinstance(ju_number, int) or ju_number < 1 or ju_number > 9:
        raise ValueError(f"局数必须为1-9的整数，当前值: {ju_number}")

    if dun_type not in ("阳遁", "阴遁"):
        raise ValueError(f"遁法类型必须为'阳遁'或'阴遁'，当前值: {dun_type}")

    if xun_shou_palace not in {1, 2, 3, 4, 5, 6, 7, 8, 9}:
        raise ValueError(f"旬首宫位必须为1-9的整数，当前值: {xun_shou_palace}")
    # 注：xun_shou_palace=5时，get_zhi_shi_door会按寄坤2宫规则返回"死门"

    if hour_zhi_palace not in {1, 2, 3, 4, 6, 7, 8, 9}:
        raise ValueError(f"时支宫位必须为1-9中除5的整数，当前值: {hour_zhi_palace}")

    # 1. 确定值使门
    zhi_shi_door = get_zhi_shi_door(xun_shou_palace)

    # 2. 确定宫位遍历序列
    if dun_type == "阳遁":
        palace_seq = _YANG_DUN_PALACE_SEQ
    else:
        palace_seq = _YIN_DUN_PALACE_SEQ

    # 3. 找到值使门在飞布顺序中的索引
    zhi_shi_idx = _DOOR_FLIGHT_SEQUENCE.index(zhi_shi_door)

    # 4. 找到时支宫位在宫位遍历序列中的起始位置
    start_palace_idx = palace_seq.index(hour_zhi_palace)

    # 5. 按飞布顺序依次将八门填入宫位
    #    值使门飞到时支宫位，后续门按飞布顺序填入后续宫位（循环）
    door_plate = {}
    for i in range(8):
        door_idx = (zhi_shi_idx + i) % 8
        palace_idx = (start_palace_idx + i) % 8
        door_plate[palace_seq[palace_idx]] = _DOOR_FLIGHT_SEQUENCE[door_idx]

    logger.debug(
        f"人盘八门: {dun_type}{ju_number}局, 值使门={zhi_shi_door}, "
        f"旬首宫位={xun_shou_palace}, 时支宫位={hour_zhi_palace} → {door_plate}"
    )
    return door_plate
