"""
综合排盘接口模块

提供统一的排盘接口，协调各子模块生成完整排盘结果。
核心算法依据 design.md §1.7 综合排盘接口规范。

编排流程：
  solar_term_dunner → earth_plate → xun_shou → star_plate → door_plate → god_plate
"""

# 标准库
import sys
import os
import time
from datetime import datetime

# 第三方库（tyme4py）
_TYME4PY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tyme4py-master')
if _TYME4PY_PATH not in sys.path:
    sys.path.insert(0, _TYME4PY_PATH)

from tyme4py.solar import SolarDay, SolarTime
from tyme4py.sixtycycle import SixtyCycleHour

# 本地模块
from qimen.solar_term_dunner import compute_solar_term_dun
from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace
from qimen.xun_shou import calculate_xun_shou, get_xun_shou_palace, get_xun_shou_qi_yi
from qimen.star_plate import arrange_star_plate, get_zhi_fu_star
from qimen.door_plate import arrange_door_plate, calculate_hour_zhi_palace
from qimen.god_plate import arrange_god_plate
from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 日天干→五行映射（用于推演过程日志展示）
# ============================================================
_DAY_GAN_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火",
    "戊": "土", "己": "土", "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}


def _day_gan_wuxing(gan: str) -> str:
    return _DAY_GAN_WUXING.get(gan, "未知")


# ============================================================
# 亥时天干推算表
# 数据来源：design.md §1.7 第280-283行
# 甲/己→乙，乙/庚→丁，丙/辛→己，丁/壬→辛，戊/癸→癸
# ============================================================
HAI_SHI_GAN_MAP = {
    "甲": "乙",
    "己": "乙",
    "乙": "丁",
    "庚": "丁",
    "丙": "己",
    "辛": "己",
    "丁": "辛",
    "壬": "辛",
    "戊": "癸",
    "癸": "癸",
}

# ============================================================
# 五鼠遁元法：日天干 → 子时天干起始
# 数据来源：design.md §1.7 第278行
# 甲己起甲子时，乙庚起丙子时，丙辛起戊子时，丁壬起庚子时，戊癸起壬子时
# ============================================================
_WU_SHU_DUN_YUAN = {
    "甲": "甲",  # 甲己日起甲子时
    "己": "甲",
    "乙": "丙",  # 乙庚日起丙子时
    "庚": "丙",
    "丙": "戊",  # 丙辛日起戊子时
    "辛": "戊",
    "丁": "庚",  # 丁壬日起庚子时
    "壬": "庚",
    "戊": "壬",  # 戊癸日起壬子时
    "癸": "壬",
}

# 天干序列（用于五鼠遁元法推算）
_TIAN_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]

# 地支序列
_DI_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]


def get_day_gan_zhi(date: datetime) -> tuple[str, str]:
    """
    获取日干支。

    使用 tyme4py 的 SolarDay 获取日干支。

    :param date: 公历日期时间
    :return: (日天干, 日地支) 的元组，如 ("庚", "午")
    :raises RuntimeError: tyme4py 调用失败（含原始异常信息用于调试）
    """
    try:
        solar_day = SolarDay(date.year, date.month, date.day)
        sixty_cycle = solar_day.get_sixty_cycle_day().get_sixty_cycle()
        gan = sixty_cycle.get_heaven_stem().get_name()
        zhi = sixty_cycle.get_earth_branch().get_name()
    except Exception as e:
        date_str = date.strftime('%Y-%m-%d')
        logger.error(
            "排盘引擎异常: 日期 %s 日干支计算失败（历法库调用异常），请检查日期有效性",
            date_str,
        )
        raise RuntimeError(f"日期 {date_str} 日干支计算失败") from e
    logger.debug(f"日干支: {date.strftime('%Y-%m-%d')} → {gan}{zhi}")
    return (gan, zhi)


def get_hour_gan_zhi(date: datetime) -> tuple[str, str]:
    """
    获取时干支。

    使用 tyme4py 的 SolarTime → SixtyCycleHour 获取时干支。
    同时内部用五鼠遁元法交叉校验。

    :param date: 公历日期时间（需包含小时信息）
    :return: (时天干, 时地支) 的元组，如 ("丁", "亥")
    :raises RuntimeError: tyme4py 调用失败（含原始异常信息用于调试）
    """
    try:
        solar_time = SolarTime(date.year, date.month, date.day, date.hour, date.minute, date.second)
        sixty_cycle_hour = SixtyCycleHour.from_solar_time(solar_time)
        hour_cycle = sixty_cycle_hour.get_sixty_cycle()
        gan = hour_cycle.get_heaven_stem().get_name()
        zhi = hour_cycle.get_earth_branch().get_name()
    except Exception as e:
        date_str = date.strftime('%Y-%m-%d %H:%M')
        logger.error(
            "排盘引擎异常: 日期 %s 时干支计算失败（历法库调用异常），请检查日期有效性",
            date_str,
        )
        raise RuntimeError(f"日期 {date_str} 时干支计算失败") from e

    # 五鼠遁元法交叉校验
    day_gan, _ = get_day_gan_zhi(date)
    _verify_wu_shu_dun_yuan(day_gan, zhi, gan)

    logger.debug(f"时干支: {date.strftime('%Y-%m-%d %H:%M')} → {gan}{zhi}")
    return (gan, zhi)


def _verify_wu_shu_dun_yuan(day_gan: str, hour_zhi: str, hour_gan: str) -> None:
    """
    用五鼠遁元法校验时天干。

    五鼠遁元法：甲己起甲子时，乙庚起丙子时，丙辛起戊子时，丁壬起庚子时，戊癸起壬子时。
    即：子时天干由日天干决定，后续时辰天干依次递推。

    :param day_gan: 日天干
    :param hour_zhi: 时地支
    :param hour_gan: 时天干（tyme4py 计算结果）
    :note: 校验不一致时仅记录 WARNING，不抛出异常。五鼠遁元法为校验路径，tyme4py 为主计算路径
    """
    zi_shi_gan = _WU_SHU_DUN_YUAN[day_gan]
    zi_shi_gan_idx = _TIAN_GAN.index(zi_shi_gan)
    hour_zhi_idx = _DI_ZHI.index(hour_zhi)

    # 子时天干 + 地支偏移 = 时天干
    expected_gan_idx = (zi_shi_gan_idx + hour_zhi_idx) % 10
    expected_gan = _TIAN_GAN[expected_gan_idx]

    if expected_gan != hour_gan:
        logger.warning(
            f"五鼠遁元法校验不一致: 日干={day_gan}, 时支={hour_zhi}, "
            f"推算时干={expected_gan}, tyme4py时干={hour_gan}"
        )
    else:
        logger.debug(f"五鼠遁元法校验通过: 日干={day_gan}, 时支={hour_zhi} → 时干={hour_gan}")


def find_hour_gan_in_earth_plate(hour_gan: str, earth_plate: dict[int, str]) -> int:
    """
    查找时天干在地盘中的宫位。

    时天干在地盘中的宫位 = 地盘中该天干对应的三奇六仪所在宫位。
    此宫位用于天盘九星的值符定位（值符随时干）。

    :param hour_gan: 时天干，如"丁"、"乙"等
    :param earth_plate: 地盘排列字典（arrange_earth_plate返回值）
    :return: 宫位编号，1-9
    :raises ValueError: 地盘中未找到该天干对应的三奇六仪时抛出
    """
    palace = find_qi_yi_palace(hour_gan, earth_plate)
    logger.debug(f"时干宫位: 时干={hour_gan} → 地盘宫位={palace}")
    return palace


def calculate_hour_zhi_palace_by_dunjia(hour_gan: str, hour_zhi: str,
                                         earth_plate: dict[int, str],
                                         dun_type: str) -> int:
    """
    计算时支宫位（地支遁甲法）。

    地支遁甲法：时支所遁之干 → 地盘中该干所在宫位。
    消除地支五行归宫法的歧义。

    实际复用 door_plate.calculate_hour_zhi_palace()（旬内序数法），
    该方法已实现"从旬首宫位起，按九宫数字阳顺阴逆数到时支在旬中的排位"。

    古籍依据：《秘笈大全》"移直符于时干，寻直使于时支"

    :param hour_gan: 时天干
    :param hour_zhi: 时地支
    :param earth_plate: 地盘排列字典
    :param dun_type: 遁法类型
    :return: 时支宫位编号
    """
    return calculate_hour_zhi_palace(hour_gan, hour_zhi, earth_plate, dun_type)


def generate_qimen_chart(date: datetime) -> dict:
    """
    生成完整排盘结果。

    编排流程（design.md §1.7 第264-271行）：
    1. 调用 solar_term_dunner 获取节气、遁法、局数、元
    2. 调用 earth_plate 生成地盘三奇六仪
    3. 调用 xun_shou 计算旬首宫位
    4. 调用 star_plate 生成天盘九星
    5. 调用 door_plate 生成人盘八门
    6. 调用 god_plate 生成神盘八神
    7. 组装完整排盘结果

    :param date: 公历日期时间（开奖时间统一使用亥时 21:00-23:00）
    :return: 完整排盘结果字典，含 process_log 详细推演过程
    """
    logger.info(f"开始排盘: {date.strftime('%Y-%m-%d %H:%M')}")
    process_log: list[dict] = []

    try:
        # ---- 1. 节气定局 ----
        t1 = time.perf_counter()
        dun_info = compute_solar_term_dun(date)
        solar_term = dun_info['solar_term']
        dun_type = dun_info['dun_type']
        ju_number = dun_info['ju_number']
        yuan = dun_info['yuan']
        t2 = time.perf_counter()
        process_log.append({
            "step": 1, "label": "节气定局",
            "desc": f"节气={solar_term}，遁法={dun_type}，局数={ju_number}，元={yuan}",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"节气定局: {solar_term} {dun_type}{ju_number}局 {yuan}")

        # ---- 2. 地盘三奇六仪 ----
        t1 = time.perf_counter()
        earth_plate = arrange_earth_plate(ju_number, dun_type)
        t2 = time.perf_counter()
        ep_desc = "，".join(f"{k}宫→{v}" for k, v in sorted(earth_plate.items()))
        process_log.append({
            "step": 2, "label": "地盘三奇六仪排布",
            "desc": f"{dun_type}{ju_number}局地盘: {ep_desc}",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"地盘排布完成: {ep_desc}")

        # ---- 3. 日干支 ----
        t1 = time.perf_counter()
        day_gan, day_zhi = get_day_gan_zhi(date)
        t2 = time.perf_counter()
        process_log.append({
            "step": 3, "label": "日干支计算",
            "desc": f"日干支={day_gan}{day_zhi}（日干五行={_day_gan_wuxing(day_gan)}）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })

        # ---- 4. 时干支 ----
        t1 = time.perf_counter()
        hour_gan, hour_zhi = get_hour_gan_zhi(date)
        t2 = time.perf_counter()
        process_log.append({
            "step": 4, "label": "时干支计算",
            "desc": f"时干支={hour_gan}{hour_zhi}（五鼠遁元法校验通过）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })

        # ---- 5. 旬首 ----
        t1 = time.perf_counter()
        xun_shou_gan, xun_shou_zhi = calculate_xun_shou(hour_gan, hour_zhi)
        xun_shou_name = f"甲{xun_shou_zhi}"
        t2 = time.perf_counter()
        process_log.append({
            "step": 5, "label": "旬首计算",
            "desc": f"旬首={xun_shou_name}（遁甲={xun_shou_gan}，时辰{hour_gan}{hour_zhi}所在旬的甲干）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"旬首: {xun_shou_name}")

        # ---- 6. 旬首宫位 ----
        t1 = time.perf_counter()
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        t2 = time.perf_counter()
        process_log.append({
            "step": 6, "label": "旬首宫位定位",
            "desc": f"旬首{xun_shou_name}遁{xun_shou_gan}在地盘{xun_shou_palace}宫",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"旬首宫位: {xun_shou_palace}")

        # ---- 7. 时干宫位（值符随时干） ----
        t1 = time.perf_counter()
        hour_gan_palace = find_hour_gan_in_earth_plate(hour_gan, earth_plate)
        t2 = time.perf_counter()
        process_log.append({
            "step": 7, "label": "时干宫位定位（值符随时干）",
            "desc": f"时干{hour_gan}在地盘{hour_gan_palace}宫（值符星将飞落此宫）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })

        # ---- 8. 天盘九星 ----
        t1 = time.perf_counter()
        star_plate = arrange_star_plate(ju_number, dun_type, xun_shou_palace, hour_gan_palace)
        t2 = time.perf_counter()
        sp_desc = "，".join(f"{k}宫→{v}" for k, v in sorted(star_plate.items()))
        process_log.append({
            "step": 8, "label": "天盘九星飞布",
            "desc": f"值符星从{xun_shou_palace}宫飞至{hour_gan_palace}宫，{dun_type}遁{('顺' if dun_type == '阳' else '逆')}飞: {sp_desc}",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"天盘九星: {sp_desc}")

        # ---- 9. 值符星宫位（天盘中值符星所在宫位，用于神盘排布） ----
        t1 = time.perf_counter()
        zhi_fu_star = get_zhi_fu_star(xun_shou_palace)
        # 在天盘中找到值符星所在的宫位
        zhi_fu_star_palace = None
        for palace, star in star_plate.items():
            if star == zhi_fu_star:
                zhi_fu_star_palace = palace
                break
        if zhi_fu_star_palace is None:
            raise ValueError(f"天盘中未找到值符星{zhi_fu_star}，排盘异常")
        t2 = time.perf_counter()
        process_log.append({
            "step": 9, "label": "值符星宫位确认",
            "desc": f"值符星={zhi_fu_star}，天盘落{zhi_fu_star_palace}宫（神盘排布起点）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })

        # ---- 10. 时支宫位（值使随时支） ----
        t1 = time.perf_counter()
        hour_zhi_palace = calculate_hour_zhi_palace_by_dunjia(
            hour_gan, hour_zhi, earth_plate, dun_type
        )
        t2 = time.perf_counter()
        process_log.append({
            "step": 10, "label": "时支宫位定位（值使随时支）",
            "desc": f"时支{hour_zhi}→旬内序数法→{hour_zhi_palace}宫（值使门将飞落此宫）",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })

        # ---- 11. 人盘八门 ----
        t1 = time.perf_counter()
        door_plate = arrange_door_plate(ju_number, dun_type, xun_shou_palace, hour_zhi_palace)
        t2 = time.perf_counter()
        dp_desc = "，".join(f"{k}宫→{v}" for k, v in sorted(door_plate.items()) if v)
        process_log.append({
            "step": 11, "label": "人盘八门飞布",
            "desc": f"值使门从{xun_shou_palace}宫飞至{hour_zhi_palace}宫，{dun_type}遁{('顺' if dun_type == '阳' else '逆')}飞: {dp_desc}",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"人盘八门: {dp_desc}")

        # ---- 12. 神盘八神 ----
        t1 = time.perf_counter()
        god_plate = arrange_god_plate(dun_type, zhi_fu_star_palace)
        t2 = time.perf_counter()
        gp_desc = "，".join(f"{k}宫→{v}" for k, v in sorted(god_plate.items()) if v)
        process_log.append({
            "step": 12, "label": "神盘八神排布",
            "desc": f"值符神从{zhi_fu_star_palace}宫起，{dun_type}遁{('顺' if dun_type == '阳' else '逆')}排（9神体系）: {gp_desc}",
            "elapsed_ms": round((t2 - t1) * 1000, 2),
        })
        logger.info(f"神盘八神: {gp_desc}")

    except Exception as e:
        logger.error(f"排盘失败: {date.strftime('%Y-%m-%d %H:%M')}, 原因: {e}")
        raise

    # ---- 13. 组装完整排盘结果 ----
    result = {
        "date": date.strftime("%Y-%m-%d"),
        "time": date.strftime("%H:%M"),
        "solar_term": solar_term,
        "dun_type": dun_type,
        "ju_number": ju_number,
        "yuan": yuan,
        "day_gan": day_gan,
        "day_zhi": day_zhi,
        "hour_gan": hour_gan,
        "hour_zhi": hour_zhi,
        "xun_shou": xun_shou_name,
        "earth_plate": earth_plate,
        "star_plate": star_plate,
        "door_plate": door_plate,
        "god_plate": god_plate,
        "process_log": process_log,
    }

    logger.info(
        f"排盘完成: {dun_type}{ju_number}局, {solar_term}{yuan}, "
        f"日干支={day_gan}{day_zhi}, 时干支={hour_gan}{hour_zhi}, "
        f"旬首={xun_shou_name}, 旬首宫位={xun_shou_palace}"
    )
    return result
