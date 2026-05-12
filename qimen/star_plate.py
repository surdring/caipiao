"""
天盘九星模块

根据局数、遁法、旬首宫位、时干宫位生成天盘九星飞布。
核心算法依据 design.md §1.4 天盘九星模块规范。

体系声明：本模块采用飞盘奇门体系。九星按洛书宫位顺序飞布，
天禽独立飞入5宫，不寄坤2宫。与转盘奇门（天禽寄坤2宫）为根本分歧。
"""

from qimen.earth_plate import PALACE_MAP
from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 九星本位宫映射：星名 → 固定宫位编号
# 数据来源：design.md 第161行、requirements.md 第107行
# 天蓬(1坎)、天芮(2坤)、天冲(3震)、天辅(4巽)、
# 天禽(5中)、天英(9离)、天柱(7兑)、天心(6乾)、天任(8艮)
# ============================================================
STAR_BASE_PALACE = {
    "天蓬": 1,
    "天芮": 2,
    "天冲": 3,
    "天辅": 4,
    "天禽": 5,
    "天心": 6,
    "天柱": 7,
    "天任": 8,
    "天英": 9,
}

# ============================================================
# 九星飞布顺序（飞盘奇门按宫位1→9顺序飞布）
# 数据来源：design.md 第162行
# 天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任→天英
# 注：飞布顺序遵循洛书九宫1→2→3→4→5→6→7→8→9的顺序，
# 与本位宫编号一致。值符星定位后，其余星按此飞布顺序依次飞入各宫
# ============================================================
STAR_FLIGHT_SEQUENCE = ["天蓬", "天芮", "天冲", "天辅", "天禽", "天心", "天柱", "天任", "天英"]

# ============================================================
# 宫位编号 → 本位星 反向映射（用于通过宫位查找本位星）
# ============================================================
_PALACE_TO_STAR = {v: k for k, v in STAR_BASE_PALACE.items()}

# ============================================================
# 阳遁九宫顺飞序列
# ============================================================
_YANG_DUN_PALACE_SEQ = [1, 2, 3, 4, 5, 6, 7, 8, 9]

# ============================================================
# 阴遁九宫逆飞序列
# ============================================================
_YIN_DUN_PALACE_SEQ = [9, 8, 7, 6, 5, 4, 3, 2, 1]


def get_star_base_palace() -> dict[str, int]:
    """
    返回九星本位宫映射。

    九星本位宫（固定宫位分配）：
    天蓬(1坎)、天芮(2坤)、天冲(3震)、天辅(4巽)、
    天禽(5中)、天心(6乾)、天柱(7兑)、天任(8艮)、天英(9离)

    :return: 九星本位宫映射字典，键为星名，值为宫位编号
    """
    return STAR_BASE_PALACE.copy()


def get_zhi_fu_star(xun_shou_palace: int) -> str:
    """
    获取值符星。

    值符星 = 旬首宫位对应的本位星。
    即本位宫编号等于旬首宫位的那颗星。

    :param xun_shou_palace: 旬首宫位编号，1-9
    :return: 值符星名称，如"天蓬"、"天芮"等
    :raises ValueError: 旬首宫位无效时抛出
    """
    if xun_shou_palace not in _PALACE_TO_STAR:
        raise ValueError(f"无效的旬首宫位: {xun_shou_palace}，必须为1-9的整数")
    star = _PALACE_TO_STAR[xun_shou_palace]
    logger.debug(f"旬首宫位{xun_shou_palace}({PALACE_MAP.get(xun_shou_palace, '?')}) → 值符星{star}")
    return star


def arrange_star_plate(ju_number: int, dun_type: str,
                       xun_shou_palace: int, hour_gan_palace: int) -> dict[int, str]:
    """
    生成天盘九星飞布。

    算法逻辑（飞盘奇门）：
    1. 值符星 = 旬首宫位对应的本位星
    2. 阳遁：值符星飞到时干所在宫位，其余星按飞布顺序顺飞入后续宫位
       宫位序列：1→2→3→4→5→6→7→8→9（循环）
    3. 阴遁：值符星飞到时干所在宫位，其余星按飞布顺序逆飞入后续宫位
       宫位序列：9→8→7→6→5→4→3→2→1（循环）
    4. 天禽独立参与飞布，不寄坤2宫（飞盘奇门特征）

    :param ju_number: 局数，1-9（保持接口一致性，当前算法未直接使用）
    :param dun_type: 遁法类型，"阳遁" 或 "阴遁"
    :param xun_shou_palace: 旬首宫位编号，1-9
    :param hour_gan_palace: 时干所在宫位编号，1-9
    :return: 字典，键为宫位编号(1-9)，值为九星名称
    :raises ValueError: 参数无效时抛出

    示例：
    >>> # 阳遁1局，旬首宫位1(天蓬为值符星)，时干宫位7
    >>> arrange_star_plate(1, "阳遁", 1, 7)
    {7: "天蓬", 8: "天芮", 9: "天冲", 1: "天辅", 2: "天禽", 3: "天心", 4: "天柱", 5: "天任", 6: "天英"}
    """
    # 参数校验
    if not isinstance(ju_number, int) or ju_number < 1 or ju_number > 9:
        raise ValueError(f"局数必须为1-9的整数，当前值: {ju_number}")

    if dun_type not in ("阳遁", "阴遁"):
        raise ValueError(f"遁法类型必须为'阳遁'或'阴遁'，当前值: {dun_type}")

    if xun_shou_palace not in _PALACE_TO_STAR:
        raise ValueError(f"旬首宫位必须为1-9的整数，当前值: {xun_shou_palace}")

    if hour_gan_palace not in PALACE_MAP:
        raise ValueError(f"时干宫位必须为1-9的整数，当前值: {hour_gan_palace}")

    # 1. 确定值符星
    zhi_fu_star = get_zhi_fu_star(xun_shou_palace)

    # 2. 确定宫位遍历序列
    if dun_type == "阳遁":
        palace_seq = _YANG_DUN_PALACE_SEQ
    else:
        palace_seq = _YIN_DUN_PALACE_SEQ

    # 3. 找到值符星在飞布顺序中的索引
    zhi_fu_idx = STAR_FLIGHT_SEQUENCE.index(zhi_fu_star)

    # 4. 找到时干宫位在宫位遍历序列中的起始位置
    start_palace_idx = palace_seq.index(hour_gan_palace)

    # 5. 按飞布顺序依次将九星填入宫位
    #    值符星飞到时干宫位，后续星按飞布顺序填入后续宫位（循环）
    star_plate = {}
    for i in range(9):
        star_idx = (zhi_fu_idx + i) % 9
        palace_idx = (start_palace_idx + i) % 9
        star_plate[palace_seq[palace_idx]] = STAR_FLIGHT_SEQUENCE[star_idx]

    logger.debug(
        f"天盘九星: {dun_type}{ju_number}局, 值符星={zhi_fu_star}, "
        f"旬首宫位={xun_shou_palace}, 时干宫位={hour_gan_palace} → {star_plate}"
    )
    return star_plate
