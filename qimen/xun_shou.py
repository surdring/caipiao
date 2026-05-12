"""
旬首计算模块

根据时干支推算旬首天干地支、旬首宫位、旬首三奇六仪。
核心算法依据 requirements.md 需求1c 旬首计算规范。
古籍依据：六甲旬首遁仪映射——甲子遁戊、甲戌遁己、甲申遁庚、甲午遁辛、甲辰遁壬、甲寅遁癸
"""

from qimen.earth_plate import find_qi_yi_palace
from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 天干序列（用于计算干支序号）
# ============================================================
_TIAN_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]

# ============================================================
# 地支序列（用于计算干支序号）
# ============================================================
_DI_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

# ============================================================
# 六甲旬首遁仪映射
# 数据来源：requirements.md 第105行、design.md 第143行
# 甲子遁戊、甲戌遁己、甲申遁庚、甲午遁辛、甲辰遁壬、甲寅遁癸
# ============================================================
XUN_SHOU_DUN_YI_MAP = {
    "甲子": "戊",
    "甲戌": "己",
    "甲申": "庚",
    "甲午": "辛",
    "甲辰": "壬",
    "甲寅": "癸",
}

# 六甲旬首列表（按六十甲子顺序排列）
XUN_SHOU_LIST = ["甲子", "甲戌", "甲申", "甲午", "甲辰", "甲寅"]

# 旬首地支到旬首名称的反向映射（用于通过地支查找旬首）
_ZHI_TO_XUN_SHOU = {
    "子": "甲子",
    "戌": "甲戌",
    "申": "甲申",
    "午": "甲午",
    "辰": "甲辰",
    "寅": "甲寅",
}


def calculate_xun_shou(hour_gan: str, hour_zhi: str) -> tuple[str, str]:
    """
    根据时干支推算所属旬的旬首天干地支。

    六十甲子分为六旬，每旬10个干支组合，旬首均为甲+某地支：
    - 甲子旬：甲子→癸酉（序号0-9）
    - 甲戌旬：甲戌→癸未（序号10-19）
    - 甲申旬：甲申→癸午（序号20-29）
    - 甲午旬：甲午→癸巳（序号30-39）
    - 甲辰旬：甲辰→癸卯（序号40-49）
    - 甲寅旬：甲寅→癸亥（序号50-59）

    算法：计算干支序号 → 序号÷10取整 → 确定所属旬 → 返回旬首

    :param hour_gan: 时天干，如"甲"、"乙"等
    :param hour_zhi: 时地支，如"子"、"亥"等
    :return: (旬首天干, 旬首地支) 的元组，旬首天干始终为"甲"
    :raises ValueError: 天干或地支无效时抛出
    """
    if hour_gan not in _TIAN_GAN:
        raise ValueError(f"无效的天干: {hour_gan}，必须为十天干之一")
    if hour_zhi not in _DI_ZHI:
        raise ValueError(f"无效的地支: {hour_zhi}，必须为十二地支之一")

    # 计算干支序号（0-59）
    gan_idx = _TIAN_GAN.index(hour_gan)
    zhi_idx = _DI_ZHI.index(hour_zhi)

    # 六十甲子序号：天干序号与地支序号必须同奇偶才有效
    # 公式：序号 = (天干序号 * 6 - 地支序号 * 5) % 60
    # 简化：找到满足 (n%10==gan_idx) 且 (n%12==zhi_idx) 的最小非负整数n
    xun_idx = _find_ganzhi_index(gan_idx, zhi_idx)

    # 确定所属旬（序号÷10取整）
    xun_number = xun_idx // 10  # 0-5，对应六旬

    # 旬首名称
    xun_shou_name = XUN_SHOU_LIST[xun_number]
    xun_shou_gan = "甲"
    xun_shou_zhi = xun_shou_name[1]  # 取第二个字符作为地支

    logger.debug(f"时干支{hour_gan}{hour_zhi}(序号{xun_idx}) → 旬首{xun_shou_name}(第{xun_number}旬)")
    return (xun_shou_gan, xun_shou_zhi)


def _find_ganzhi_index(gan_idx: int, zhi_idx: int) -> int:
    """
    根据天干索引和地支索引计算六十甲子序号。

    六十甲子中，序号n满足：n%10==gan_idx 且 n%12==zhi_idx
    由于10和12的最小公倍数为60，在0-59范围内恰好有唯一解。

    使用中国剩余定理（CRT）直接求解：n = (6 * gan_idx - 5 * zhi_idx) % 60
    前提条件：gan_idx 与 zhi_idx 奇偶性相同（否则该干支组合不存在于六十甲子中）。

    :param gan_idx: 天干索引（0-9）
    :param zhi_idx: 地支索引（0-11）
    :return: 六十甲子序号（0-59）
    :raises ValueError: 干支组合无效（奇偶不匹配）时抛出
    """
    if gan_idx % 2 != zhi_idx % 2:
        raise ValueError(
            f"无效的干支组合: {_TIAN_GAN[gan_idx]}{_DI_ZHI[zhi_idx]}"
            f"（天干索引{gan_idx}与地支索引{zhi_idx}奇偶不匹配）"
        )
    return (6 * gan_idx - 5 * zhi_idx) % 60


def get_xun_shou_qi_yi(xun_shou_zhi: str) -> str:
    """
    获取旬首对应的三奇六仪（遁仪）。

    六甲旬首遁仪映射：
    - 甲子遁戊、甲戌遁己、甲申遁庚、甲午遁辛、甲辰遁壬、甲寅遁癸

    :param xun_shou_zhi: 旬首地支，如"子"、"戌"等
    :return: 遁仪名称，如"戊"、"己"等
    :raises ValueError: 旬首地支无效时抛出
    """
    if xun_shou_zhi not in _ZHI_TO_XUN_SHOU:
        raise ValueError(f"无效的旬首地支: {xun_shou_zhi}，必须为六甲旬首地支之一(子/戌/申/午/辰/寅)")

    xun_shou_name = _ZHI_TO_XUN_SHOU[xun_shou_zhi]
    qi_yi = XUN_SHOU_DUN_YI_MAP[xun_shou_name]

    logger.debug(f"旬首甲{xun_shou_zhi} → 遁仪{qi_yi}")
    return qi_yi


def get_xun_shou_palace(xun_shou_gan: str, xun_shou_zhi: str,
                         earth_plate: dict[int, str]) -> int:
    """
    获取旬首宫位（地盘中旬首所遁之仪所在宫位）。

    旬首宫位 = 地盘中该三奇六仪（遁仪）所在宫位
    例：甲子旬首遁戊，旬首宫位 = 地盘中戊所在宫位

    :param xun_shou_gan: 旬首天干（始终为"甲"）
    :param xun_shou_zhi: 旬首地支，如"子"、"戌"等
    :param earth_plate: 地盘排列字典（arrange_earth_plate返回值）
    :return: 宫位编号，1-9
    :raises ValueError: 旬首天干非"甲"、旬首地支无效或地盘中未找到遁仪时抛出
    """
    if xun_shou_gan != "甲":
        raise ValueError(f"旬首天干必须为'甲'，当前值: {xun_shou_gan}")

    # 获取旬首遁仪
    qi_yi = get_xun_shou_qi_yi(xun_shou_zhi)

    # 复用 earth_plate 模块的查找函数
    palace = find_qi_yi_palace(qi_yi, earth_plate)

    logger.debug(f"旬首甲{xun_shou_zhi}遁{qi_yi} → 宫位{palace}")
    return palace
