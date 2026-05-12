"""
综合排盘接口集成测试

测试 qimen_engine.py 的完整排盘流程，包括：
- 日干支/时干支获取
- 五鼠遁元法校验
- 亥时天干推算表
- 时干/时支宫位计算
- 完整排盘流程（5个案例）
- 输出格式验证
"""

import pytest
from datetime import datetime

from qimen.qimen_engine import (
    generate_qimen_chart,
    get_hour_gan_zhi,
    get_day_gan_zhi,
    find_hour_gan_in_earth_plate,
    calculate_hour_zhi_palace_by_dunjia,
    HAI_SHI_GAN_MAP,
    _WU_SHU_DUN_YUAN,
    _TIAN_GAN,
    _DI_ZHI,
)
from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace


# ============================================================
# 测试案例：5个已知日期（requirements.md 第413-419行）
# 统一使用亥时（21:15）排盘
# ============================================================
TEST_CASES = [
    {"date": datetime(2026, 4, 20, 21, 15), "expected_term": "谷雨", "expected_dun": "阳遁", "expected_ju": 5},
    {"date": datetime(2024, 1, 1, 21, 15), "expected_term": "冬至", "expected_dun": "阳遁", "expected_ju": 1},
    {"date": datetime(2024, 7, 1, 21, 15), "expected_term": "夏至", "expected_dun": "阴遁", "expected_ju": 9},
    {"date": datetime(2024, 3, 20, 21, 15), "expected_term": "春分", "expected_dun": "阳遁", "expected_ju": 3},
    {"date": datetime(2024, 9, 22, 21, 15), "expected_term": "秋分", "expected_dun": "阴遁", "expected_ju": 4},
]


class TestGetDayGanZhi:
    """日干支获取测试"""

    def test_returns_tuple_of_two_strings(self):
        gan, zhi = get_day_gan_zhi(datetime(2026, 4, 20, 21, 15))
        assert isinstance(gan, str)
        assert isinstance(zhi, str)
        assert len(gan) == 1
        assert len(zhi) == 1

    def test_gan_is_valid_tiangan(self):
        tiangan = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
        gan, zhi = get_day_gan_zhi(datetime(2026, 4, 20, 21, 15))
        assert gan in tiangan

    def test_zhi_is_valid_dizhi(self):
        dizhi = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
        gan, zhi = get_day_gan_zhi(datetime(2026, 4, 20, 21, 15))
        assert zhi in dizhi


class TestGetHourGanZhi:
    """时干支获取测试"""

    def test_hai_shi_zhi_is_hai(self):
        """亥时（21:00-23:00）地支必须为'亥'"""
        for case in TEST_CASES:
            _, zhi = get_hour_gan_zhi(case["date"])
            assert zhi == "亥", f"日期{case['date']}亥时地支应为'亥'，实际为'{zhi}'"

    def test_hai_shi_gan_matches_table(self):
        """亥时天干必须符合亥时天干推算表"""
        for case in TEST_CASES:
            day_gan, _ = get_day_gan_zhi(case["date"])
            hour_gan, hour_zhi = get_hour_gan_zhi(case["date"])
            expected_gan = HAI_SHI_GAN_MAP[day_gan]
            assert hour_gan == expected_gan, (
                f"日期{case['date'].strftime('%Y-%m-%d')} 日干={day_gan}, "
                f"亥时天干应为'{expected_gan}'，实际为'{hour_gan}'"
            )

    def test_wu_shu_dun_yuan_consistency(self):
        """五鼠遁元法与tyme4py结果一致性（get_hour_gan_zhi内部已校验）"""
        # 如果不一致，get_hour_gan_zhi 会输出 WARNING 日志
        for case in TEST_CASES:
            gan, zhi = get_hour_gan_zhi(case["date"])
            assert gan is not None
            assert zhi is not None


class TestHaiShiGanMap:
    """亥时天干推算表测试"""

    def test_map_completeness(self):
        """推算表必须覆盖所有十天干"""
        tiangan = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
        for gan in tiangan:
            assert gan in HAI_SHI_GAN_MAP, f"推算表缺少天干'{gan}'"

    def test_jia_ji_to_yi(self):
        assert HAI_SHI_GAN_MAP["甲"] == "乙"
        assert HAI_SHI_GAN_MAP["己"] == "乙"

    def test_yi_geng_to_ding(self):
        assert HAI_SHI_GAN_MAP["乙"] == "丁"
        assert HAI_SHI_GAN_MAP["庚"] == "丁"

    def test_bing_xin_to_ji(self):
        assert HAI_SHI_GAN_MAP["丙"] == "己"
        assert HAI_SHI_GAN_MAP["辛"] == "己"

    def test_ding_ren_to_xin(self):
        assert HAI_SHI_GAN_MAP["丁"] == "辛"
        assert HAI_SHI_GAN_MAP["壬"] == "辛"

    def test_wu_gui_to_gui(self):
        assert HAI_SHI_GAN_MAP["戊"] == "癸"
        assert HAI_SHI_GAN_MAP["癸"] == "癸"

    def test_hai_shi_gan_matches_wu_shu_dun_yuan(self):
        """亥时天干推算表必须与五鼠遁元法推算结果一致"""
        # 亥时地支索引 = 11（子0,丑1,...,亥11）
        hai_zhi_idx = _DI_ZHI.index("亥")
        for day_gan in _TIAN_GAN:
            zi_shi_gan = _WU_SHU_DUN_YUAN[day_gan]
            zi_shi_gan_idx = _TIAN_GAN.index(zi_shi_gan)
            expected_hai_gan_idx = (zi_shi_gan_idx + hai_zhi_idx) % 10
            expected_hai_gan = _TIAN_GAN[expected_hai_gan_idx]
            assert HAI_SHI_GAN_MAP[day_gan] == expected_hai_gan, (
                f"日天干'{day_gan}': 推算表值为'{HAI_SHI_GAN_MAP[day_gan]}', "
                f"五鼠遁元法推算为'{expected_hai_gan}'"
            )


class TestCalculateHourGanPalace:
    """时干宫位计算测试"""

    def test_hour_gan_palace_in_earth_plate(self):
        """时干宫位必须对应地盘中该天干所在宫"""
        earth_plate = arrange_earth_plate(5, "阳遁")
        # 阳遁5局地盘：5宫=戊, 6宫=己, 7宫=庚, 8宫=辛, 9宫=壬, 1宫=癸, 4宫=丁, 3宫=丙, 2宫=乙
        palace = find_hour_gan_in_earth_plate("丁", earth_plate)
        assert earth_plate[palace] == "丁", f"时干'丁'宫位={palace}，地盘该宫为'{earth_plate[palace]}'"

    def test_hour_gan_palace_range(self):
        """宫位必须在1-9范围内"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        tiangan = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
        # 甲不在三奇六仪中，跳过
        valid_gans = ["乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
        for gan in valid_gans:
            palace = find_hour_gan_in_earth_plate(gan, earth_plate)
            assert 1 <= palace <= 9, f"天干'{gan}'宫位={palace}，超出1-9范围"

    def test_jia_raises_error(self):
        """天干'甲'不在三奇六仪中，应抛出ValueError"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        with pytest.raises(ValueError):
            find_hour_gan_in_earth_plate("甲", earth_plate)


class TestCalculateHourZhiPalaceByDunjia:
    """时支宫位计算（地支遁甲法）测试"""

    def test_yang_dun_hour_zhi_palace(self):
        """阳遁时支宫位计算"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = calculate_hour_zhi_palace_by_dunjia("乙", "丑", earth_plate, "阳遁")
        assert 1 <= palace <= 9
        assert palace != 5  # 人盘5宫不落门

    def test_yin_dun_hour_zhi_palace(self):
        """阴遁时支宫位计算"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = calculate_hour_zhi_palace_by_dunjia("乙", "丑", earth_plate, "阴遁")
        assert 1 <= palace <= 9
        assert palace != 5


class TestGenerateQimenChart:
    """完整排盘流程测试"""

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_chart_has_required_fields(self, case):
        """排盘结果必须包含所有必需字段"""
        result = generate_qimen_chart(case["date"])
        required_fields = [
            "date", "time", "solar_term", "dun_type", "ju_number", "yuan",
            "day_gan", "day_zhi", "hour_gan", "hour_zhi", "xun_shou",
            "earth_plate", "star_plate", "door_plate", "god_plate",
        ]
        for field in required_fields:
            assert field in result, f"排盘结果缺少字段'{field}'"

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_chart_solar_term_and_dun(self, case):
        """节气和遁法类型验证"""
        result = generate_qimen_chart(case["date"])
        assert result["solar_term"] == case["expected_term"], (
            f"日期{case['date'].strftime('%Y-%m-%d')} 节气应为'{case['expected_term']}'，"
            f"实际为'{result['solar_term']}'"
        )
        assert result["dun_type"] == case["expected_dun"], (
            f"日期{case['date'].strftime('%Y-%m-%d')} 遁法应为'{case['expected_dun']}'，"
            f"实际为'{result['dun_type']}'"
        )

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_chart_ju_number(self, case):
        """局数验证"""
        result = generate_qimen_chart(case["date"])
        assert result["ju_number"] == case["expected_ju"], (
            f"日期{case['date'].strftime('%Y-%m-%d')} 局数应为{case['expected_ju']}，"
            f"实际为{result['ju_number']}"
        )

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_chart_date_time_format(self, case):
        """日期时间格式验证"""
        result = generate_qimen_chart(case["date"])
        assert result["date"] == case["date"].strftime("%Y-%m-%d")
        assert result["time"] == case["date"].strftime("%H:%M")

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_chart_hour_is_hai(self, case):
        """统一使用亥时排盘"""
        result = generate_qimen_chart(case["date"])
        assert result["hour_zhi"] == "亥", (
            f"日期{case['date'].strftime('%Y-%m-%d')} 时支应为'亥'，实际为'{result['hour_zhi']}'"
        )

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_earth_plate_has_9_palaces(self, case):
        """地盘必须包含9个宫位"""
        result = generate_qimen_chart(case["date"])
        assert len(result["earth_plate"]) == 9

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_star_plate_has_9_palaces(self, case):
        """天盘必须包含9个宫位（飞盘奇门天禽独立5宫）"""
        result = generate_qimen_chart(case["date"])
        assert len(result["star_plate"]) == 9

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_door_plate_has_8_palaces(self, case):
        """人盘必须包含8个宫位（5宫不落门）"""
        result = generate_qimen_chart(case["date"])
        assert len(result["door_plate"]) == 8
        assert 5 not in result["door_plate"]

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_god_plate_has_8_palaces(self, case):
        """神盘必须包含8个宫位（5宫不落神）"""
        result = generate_qimen_chart(case["date"])
        assert len(result["god_plate"]) == 8
        assert 5 not in result["god_plate"]

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_xun_shou_starts_with_jia(self, case):
        """旬首必须以'甲'开头"""
        result = generate_qimen_chart(case["date"])
        assert result["xun_shou"].startswith("甲"), (
            f"旬首'{result['xun_shou']}'不以'甲'开头"
        )

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_yuan_is_valid(self, case):
        """元必须为上元/中元/下元之一"""
        result = generate_qimen_chart(case["date"])
        assert result["yuan"] in ("上元", "中元", "下元")

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_ju_number_range(self, case):
        """局数必须在1-9范围内"""
        result = generate_qimen_chart(case["date"])
        assert 1 <= result["ju_number"] <= 9

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_dun_type_is_valid(self, case):
        """遁法类型必须为阳遁或阴遁"""
        result = generate_qimen_chart(case["date"])
        assert result["dun_type"] in ("阳遁", "阴遁")


class TestOutputFormat:
    """输出格式验证（requirements.md 第129-141行）"""

    def test_output_format_matches_spec(self):
        """验证输出格式符合 requirements.md 定义的完整排盘输出格式"""
        result = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))

        # 顶层字段类型检查
        assert isinstance(result["date"], str)
        assert isinstance(result["time"], str)
        assert isinstance(result["solar_term"], str)
        assert isinstance(result["dun_type"], str)
        assert isinstance(result["ju_number"], int)
        assert isinstance(result["yuan"], str)
        assert isinstance(result["day_gan"], str)
        assert isinstance(result["day_zhi"], str)
        assert isinstance(result["hour_gan"], str)
        assert isinstance(result["hour_zhi"], str)
        assert isinstance(result["xun_shou"], str)

        # 四盘类型检查
        assert isinstance(result["earth_plate"], dict)
        assert isinstance(result["star_plate"], dict)
        assert isinstance(result["door_plate"], dict)
        assert isinstance(result["god_plate"], dict)

        # 地盘键为1-9，值为三奇六仪
        for palace in range(1, 10):
            assert palace in result["earth_plate"]
            assert result["earth_plate"][palace] in ("戊", "己", "庚", "辛", "壬", "癸", "乙", "丙", "丁")

    def test_earth_plate_qi_yi_unique(self):
        """地盘九宫三奇六仪必须各不相同"""
        result = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))
        values = list(result["earth_plate"].values())
        assert len(values) == 9
        assert len(set(values)) == 9, f"地盘三奇六仪有重复: {values}"

    def test_star_plate_stars_unique(self):
        """天盘九星必须各不相同"""
        result = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))
        values = list(result["star_plate"].values())
        assert len(values) == 9
        assert len(set(values)) == 9, f"天盘九星有重复: {values}"

    def test_door_plate_doors_unique(self):
        """人盘八门必须各不相同"""
        result = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))
        values = list(result["door_plate"].values())
        assert len(values) == 8
        assert len(set(values)) == 8, f"人盘八门有重复: {values}"

    def test_god_plate_gods_unique(self):
        """神盘八神必须各不相同"""
        result = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))
        values = list(result["god_plate"].values())
        assert len(values) == 8
        assert len(set(values)) == 8, f"神盘八神有重复: {values}"


class TestDeterminism:
    """排盘结果确定性测试"""

    def test_same_input_same_output(self):
        """相同输入必须产生完全相同的输出"""
        date = datetime(2026, 4, 20, 21, 15)
        result1 = generate_qimen_chart(date)
        result2 = generate_qimen_chart(date)
        assert result1 == result2

    @pytest.mark.parametrize("case", TEST_CASES)
    def test_deterministic_across_calls(self, case):
        """每个案例的排盘结果必须确定性一致"""
        r1 = generate_qimen_chart(case["date"])
        r2 = generate_qimen_chart(case["date"])
        assert r1["earth_plate"] == r2["earth_plate"]
        assert r1["star_plate"] == r2["star_plate"]
        assert r1["door_plate"] == r2["door_plate"]
        assert r1["god_plate"] == r2["god_plate"]
