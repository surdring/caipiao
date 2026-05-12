"""
奇门遁甲排盘引擎模块

提供完整的奇门遁甲排盘功能，包括：
- 节气定局（阴阳遁、局数）
- 地盘三奇六仪
- 旬首计算
- 天盘九星
- 人盘八门
- 神盘八神
"""

__version__ = "1.0.0"

# 导出子模块功能
from .earth_plate import (
    arrange_earth_plate,
    arrange_earth_plate_with_jikun,
    get_qi_yi_sequence,
    get_palace_sequence,
    get_palace_name,
    find_qi_yi_palace,
    PALACE_MAP,
)

from .xun_shou import (
    calculate_xun_shou,
    get_xun_shou_qi_yi,
    get_xun_shou_palace,
    XUN_SHOU_DUN_YI_MAP,
    XUN_SHOU_LIST,
)

from .star_plate import (
    arrange_star_plate,
    get_star_base_palace,
    get_zhi_fu_star,
    STAR_BASE_PALACE,
    STAR_FLIGHT_SEQUENCE,
)

from .door_plate import (
    arrange_door_plate,
    get_door_base_palace,
    get_zhi_shi_door,
    calculate_hour_zhi_palace,
    DOOR_BASE_PALACE,
    DOOR_BASE_PALACE_LIST,
)

from .god_plate import (
    arrange_god_plate,
    get_god_sequence,
    YANG_DUN_GOD_SEQUENCE,
    YIN_DUN_GOD_SEQUENCE,
    YIN_DUN_ALTERNATE_NAMES,
)

from .qimen_engine import (
    generate_qimen_chart,
    get_hour_gan_zhi,
    get_day_gan_zhi,
    find_hour_gan_in_earth_plate,
    calculate_hour_zhi_palace_by_dunjia,
    HAI_SHI_GAN_MAP,
)
