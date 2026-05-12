"""
天盘九星模块单元测试

测试 get_star_base_palace()、get_zhi_fu_star()、arrange_star_plate() 函数的正确性。
验证九星本位宫映射、值符星计算、阳遁顺飞/阴遁逆飞逻辑、天禽独立5宫逻辑。
"""

import pytest
from qimen.star_plate import (
    arrange_star_plate,
    get_star_base_palace,
    get_zhi_fu_star,
    STAR_BASE_PALACE,
    STAR_FLIGHT_SEQUENCE,
    _PALACE_TO_STAR,
    _YANG_DUN_PALACE_SEQ,
    _YIN_DUN_PALACE_SEQ,
)
from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace
from qimen.xun_shou import calculate_xun_shou, get_xun_shou_palace


# ============================================================
# 常量验证
# ============================================================
class TestStarPlateConstants:
    """测试天盘九星模块常量"""

    def test_star_base_palace_nine_entries(self):
        """九星本位宫映射包含9个条目"""
        assert len(STAR_BASE_PALACE) == 9

    def test_star_base_palace_content(self):
        """九星本位宫映射内容正确

        数据来源：design.md 第161行
        天蓬(1坎)、天芮(2坤)、天冲(3震)、天辅(4巽)、
        天禽(5中)、天心(6乾)、天柱(7兑)、天任(8艮)、天英(9离)
        """
        expected = {
            "天蓬": 1, "天芮": 2, "天冲": 3, "天辅": 4,
            "天禽": 5, "天心": 6, "天柱": 7, "天任": 8, "天英": 9,
        }
        assert STAR_BASE_PALACE == expected

    def test_star_base_palace_values_range(self):
        """本位宫编号均为1-9"""
        for star, palace in STAR_BASE_PALACE.items():
            assert 1 <= palace <= 9, f"{star}本位宫{palace}不在1-9范围内"

    def test_star_base_palace_values_unique(self):
        """本位宫编号互不重复"""
        values = list(STAR_BASE_PALACE.values())
        assert len(values) == len(set(values))

    def test_star_flight_sequence_nine_stars(self):
        """飞布顺序包含9颗星"""
        assert len(STAR_FLIGHT_SEQUENCE) == 9

    def test_star_flight_sequence_content(self):
        """飞布顺序正确：天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任→天英"""
        expected = ["天蓬", "天芮", "天冲", "天辅", "天禽", "天心", "天柱", "天任", "天英"]
        assert STAR_FLIGHT_SEQUENCE == expected

    def test_star_flight_sequence_matches_base_palace_order(self):
        """飞布顺序与本位宫编号顺序一致（1→9）"""
        for i, star in enumerate(STAR_FLIGHT_SEQUENCE):
            assert STAR_BASE_PALACE[star] == i + 1, (
                f"{star}在飞布顺序中排第{i+1}，但本位宫为{STAR_BASE_PALACE[star]}"
            )

    def test_palace_to_star_reverse_mapping(self):
        """宫位→星名反向映射正确"""
        for star, palace in STAR_BASE_PALACE.items():
            assert _PALACE_TO_STAR[palace] == star

    def test_yang_dun_palace_seq(self):
        """阳遁宫位序列为1→9"""
        assert _YANG_DUN_PALACE_SEQ == [1, 2, 3, 4, 5, 6, 7, 8, 9]

    def test_yin_dun_palace_seq(self):
        """阴遁宫位序列为9→1"""
        assert _YIN_DUN_PALACE_SEQ == [9, 8, 7, 6, 5, 4, 3, 2, 1]


# ============================================================
# get_star_base_palace() 测试
# ============================================================
class TestGetStarBasePalace:
    """测试 get_star_base_palace() 函数"""

    def test_returns_correct_mapping(self):
        """返回正确的九星本位宫映射"""
        result = get_star_base_palace()
        assert result == STAR_BASE_PALACE

    def test_returns_copy(self):
        """返回的是副本，修改不影响原数据"""
        result1 = get_star_base_palace()
        result1["天蓬"] = 999
        result2 = get_star_base_palace()
        assert result2["天蓬"] == 1


# ============================================================
# get_zhi_fu_star() 测试
# ============================================================
class TestGetZhiFuStar:
    """测试 get_zhi_fu_star() 函数"""

    def test_palace_1_tian_peng(self):
        """宫位1 → 值符星天蓬"""
        assert get_zhi_fu_star(1) == "天蓬"

    def test_palace_2_tian_rui(self):
        """宫位2 → 值符星天芮"""
        assert get_zhi_fu_star(2) == "天芮"

    def test_palace_3_tian_chong(self):
        """宫位3 → 值符星天冲"""
        assert get_zhi_fu_star(3) == "天冲"

    def test_palace_4_tian_fu(self):
        """宫位4 → 值符星天辅"""
        assert get_zhi_fu_star(4) == "天辅"

    def test_palace_5_tian_qin(self):
        """宫位5 → 值符星天禽（独立5宫，非寄坤2宫）"""
        assert get_zhi_fu_star(5) == "天禽"

    def test_palace_6_tian_xin(self):
        """宫位6 → 值符星天心"""
        assert get_zhi_fu_star(6) == "天心"

    def test_palace_7_tian_zhu(self):
        """宫位7 → 值符星天柱"""
        assert get_zhi_fu_star(7) == "天柱"

    def test_palace_8_tian_ren(self):
        """宫位8 → 值符星天任"""
        assert get_zhi_fu_star(8) == "天任"

    def test_palace_9_tian_ying(self):
        """宫位9 → 值符星天英"""
        assert get_zhi_fu_star(9) == "天英"

    def test_all_palaces(self):
        """所有宫位1-9的值符星全覆盖验证"""
        expected = {1: "天蓬", 2: "天芮", 3: "天冲", 4: "天辅",
                    5: "天禽", 6: "天心", 7: "天柱", 8: "天任", 9: "天英"}
        for palace, star in expected.items():
            assert get_zhi_fu_star(palace) == star

    def test_invalid_palace_zero(self):
        """宫位0无效"""
        with pytest.raises(ValueError, match="无效的旬首宫位"):
            get_zhi_fu_star(0)

    def test_invalid_palace_ten(self):
        """宫位10无效"""
        with pytest.raises(ValueError, match="无效的旬首宫位"):
            get_zhi_fu_star(10)

    def test_invalid_palace_negative(self):
        """宫位负数无效"""
        with pytest.raises(ValueError, match="无效的旬首宫位"):
            get_zhi_fu_star(-1)


# ============================================================
# arrange_star_plate() 测试 - 阳遁顺飞
# ============================================================
class TestArrangeStarPlateYangDun:
    """测试 arrange_star_plate() 函数 - 阳遁顺飞逻辑"""

    def test_yang_dun_1_ju_xun_shou_1_hour_7(self):
        """阳遁1局：旬首宫位1(天蓬为值符星)，时干宫位7

        阳遁顺飞宫位序列：1→2→3→4→5→6→7→8→9
        值符星天蓬飞到宫位7，其余星按飞布顺序顺飞
        天蓬→7, 天芮→8, 天冲→9, 天辅→1, 天禽→2, 天心→3, 天柱→4, 天任→5, 天英→6
        """
        result = arrange_star_plate(1, "阳遁", 1, 7)
        expected = {
            7: "天蓬", 8: "天芮", 9: "天冲",
            1: "天辅", 2: "天禽", 3: "天心",
            4: "天柱", 5: "天任", 6: "天英",
        }
        assert result == expected

    def test_yang_dun_1_ju_xun_shou_1_hour_1(self):
        """阳遁1局：旬首宫位1(天蓬)，时干宫位1

        值符星天蓬飞到宫位1（时干宫位=旬首宫位=本位宫，星未移动）
        天蓬→1, 天芮→2, 天冲→3, 天辅→4, 天禽→5, 天心→6, 天柱→7, 天任→8, 天英→9
        """
        result = arrange_star_plate(1, "阳遁", 1, 1)
        expected = {
            1: "天蓬", 2: "天芮", 3: "天冲", 4: "天辅",
            5: "天禽", 6: "天心", 7: "天柱", 8: "天任", 9: "天英",
        }
        assert result == expected

    def test_yang_dun_1_ju_xun_shou_5_hour_3(self):
        """阳遁1局：旬首宫位5(天禽为值符星)，时干宫位3

        值符星天禽飞到宫位3，其余星按飞布顺序顺飞
        飞布顺序从天禽开始：天禽→天心→天柱→天任→天英→天蓬→天芮→天冲→天辅
        宫位从3开始顺飞：3→4→5→6→7→8→9→1→2
        天禽→3, 天心→4, 天柱→5, 天任→6, 天英→7, 天蓬→8, 天芮→9, 天冲→1, 天辅→2
        """
        result = arrange_star_plate(1, "阳遁", 5, 3)
        expected = {
            3: "天禽", 4: "天心", 5: "天柱", 6: "天任",
            7: "天英", 8: "天蓬", 9: "天芮", 1: "天冲", 2: "天辅",
        }
        assert result == expected

    def test_yang_dun_5_ju_xun_shou_5_hour_5(self):
        """阳遁5局：旬首宫位5(天禽)，时干宫位5

        值符星天禽飞到宫位5（本位宫，星未移动）
        天蓬→1, 天芮→2, 天冲→3, 天辅→4, 天禽→5, 天心→6, 天柱→7, 天任→8, 天英→9
        """
        result = arrange_star_plate(5, "阳遁", 5, 5)
        expected = {
            1: "天蓬", 2: "天芮", 3: "天冲", 4: "天辅",
            5: "天禽", 6: "天心", 7: "天柱", 8: "天任", 9: "天英",
        }
        assert result == expected

    def test_yang_dun_9_ju_xun_shou_9_hour_6(self):
        """阳遁9局：旬首宫位9(天英为值符星)，时干宫位6

        飞布顺序从天英开始：天英→天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任
        宫位从6开始顺飞：6→7→8→9→1→2→3→4→5
        天英→6, 天蓬→7, 天芮→8, 天冲→9, 天辅→1, 天禽→2, 天心→3, 天柱→4, 天任→5
        """
        result = arrange_star_plate(9, "阳遁", 9, 6)
        expected = {
            6: "天英", 7: "天蓬", 8: "天芮", 9: "天冲",
            1: "天辅", 2: "天禽", 3: "天心", 4: "天柱", 5: "天任",
        }
        assert result == expected


# ============================================================
# arrange_star_plate() 测试 - 阴遁逆飞
# ============================================================
class TestArrangeStarPlateYinDun:
    """测试 arrange_star_plate() 函数 - 阴遁逆飞逻辑"""

    def test_yin_dun_9_ju_xun_shou_9_hour_3(self):
        """阴遁9局：旬首宫位9(天英为值符星)，时干宫位3

        阴遁逆飞宫位序列：9→8→7→6→5→4→3→2→1
        值符星天英飞到宫位3（在逆飞序列中index=6）
        飞布顺序从天英开始：天英→天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任
        宫位从3开始逆飞：3→2→1→9→8→7→6→5→4
        天英→3, 天蓬→2, 天芮→1, 天冲→9, 天辅→8, 天禽→7, 天心→6, 天柱→5, 天任→4
        """
        result = arrange_star_plate(9, "阴遁", 9, 3)
        expected = {
            3: "天英", 2: "天蓬", 1: "天芮", 9: "天冲",
            8: "天辅", 7: "天禽", 6: "天心", 5: "天柱", 4: "天任",
        }
        assert result == expected

    def test_yin_dun_9_ju_xun_shou_9_hour_9(self):
        """阴遁9局：旬首宫位9(天英)，时干宫位9

        值符星天英飞到宫位9（本位宫，星未移动）
        逆飞宫位序列：9→8→7→6→5→4→3→2→1
        天英→9, 天蓬→8, 天芮→7, 天冲→6, 天辅→5, 天禽→4, 天心→3, 天柱→2, 天任→1
        """
        result = arrange_star_plate(9, "阴遁", 9, 9)
        expected = {
            9: "天英", 8: "天蓬", 7: "天芮", 6: "天冲",
            5: "天辅", 4: "天禽", 3: "天心", 2: "天柱", 1: "天任",
        }
        assert result == expected

    def test_yin_dun_1_ju_xun_shou_1_hour_1(self):
        """阴遁1局：旬首宫位1(天蓬)，时干宫位1

        值符星天蓬飞到宫位1（本位宫，星未移动）
        逆飞宫位序列：9→8→7→6→5→4→3→2→1
        天蓬在逆飞序列中宫位1的index=8
        飞布顺序从天蓬开始：天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任→天英
        宫位从1开始逆飞：1→9→8→7→6→5→4→3→2
        天蓬→1, 天芮→9, 天冲→8, 天辅→7, 天禽→6, 天心→5, 天柱→4, 天任→3, 天英→2
        """
        result = arrange_star_plate(1, "阴遁", 1, 1)
        expected = {
            1: "天蓬", 9: "天芮", 8: "天冲", 7: "天辅",
            6: "天禽", 5: "天心", 4: "天柱", 3: "天任", 2: "天英",
        }
        assert result == expected

    def test_yin_dun_5_ju_xun_shou_5_hour_5(self):
        """阴遁5局：旬首宫位5(天禽)，时干宫位5

        值符星天禽飞到宫位5（本位宫，星未移动）
        逆飞宫位序列：9→8→7→6→5→4→3→2→1
        天禽在逆飞序列中宫位5的index=4
        飞布顺序从天禽开始：天禽→天心→天柱→天任→天英→天蓬→天芮→天冲→天辅
        宫位从5开始逆飞：5→4→3→2→1→9→8→7→6
        天禽→5, 天心→4, 天柱→3, 天任→2, 天英→1, 天蓬→9, 天芮→8, 天冲→7, 天辅→6
        """
        result = arrange_star_plate(5, "阴遁", 5, 5)
        expected = {
            5: "天禽", 4: "天心", 3: "天柱", 2: "天任",
            1: "天英", 9: "天蓬", 8: "天芮", 7: "天冲", 6: "天辅",
        }
        assert result == expected


# ============================================================
# 天禽独立5宫逻辑测试
# ============================================================
class TestTianQinIndependentPalace5:
    """测试天禽独立5宫逻辑（飞盘奇门：天禽不寄坤2宫，独立飞入5宫）"""

    def test_tian_qin_base_palace_is_5(self):
        """天禽本位宫为5（非寄坤2宫）"""
        assert STAR_BASE_PALACE["天禽"] == 5

    def test_tian_qin_in_flight_sequence(self):
        """天禽在飞布顺序中独立存在（非与天芮合并）"""
        assert "天禽" in STAR_FLIGHT_SEQUENCE
        assert STAR_FLIGHT_SEQUENCE.count("天禽") == 1

    def test_tian_qin_independent_in_result(self):
        """天盘结果中天禽独立占据一个宫位（非与天芮同宫）"""
        result = arrange_star_plate(1, "阳遁", 1, 7)
        tian_qin_palace = None
        tian_rui_palace = None
        for palace, star in result.items():
            if star == "天禽":
                tian_qin_palace = palace
            if star == "天芮":
                tian_rui_palace = palace
        assert tian_qin_palace is not None, "天禽未出现在天盘中"
        assert tian_rui_palace is not None, "天芮未出现在天盘中"
        assert tian_qin_palace != tian_rui_palace, "天禽与天芮不应同宫"

    def test_all_nine_stars_present(self):
        """天盘结果包含全部9颗星（含天禽），无遗漏"""
        result = arrange_star_plate(1, "阳遁", 1, 7)
        stars_in_result = set(result.values())
        expected_stars = set(STAR_FLIGHT_SEQUENCE)
        assert stars_in_result == expected_stars

    def test_all_nine_palaces_filled(self):
        """天盘结果填满全部9个宫位"""
        result = arrange_star_plate(1, "阳遁", 1, 7)
        assert set(result.keys()) == {1, 2, 3, 4, 5, 6, 7, 8, 9}

    def test_tian_qin_can_be_zhi_fu_star(self):
        """天禽可作为值符星（旬首宫位=5时）"""
        zhi_fu = get_zhi_fu_star(5)
        assert zhi_fu == "天禽"

    def test_tian_qin_as_zhi_fu_star_yang_dun(self):
        """天禽为值符星时阳遁飞布正确

        旬首宫位5(天禽为值符星)，时干宫位3
        天禽→3, 天心→4, 天柱→5, 天任→6, 天英→7, 天蓬→8, 天芮→9, 天冲→1, 天辅→2
        """
        result = arrange_star_plate(1, "阳遁", 5, 3)
        assert result[3] == "天禽"
        assert result[5] == "天柱"  # 天禽飞走后5宫由天柱占据

    def test_tian_qin_as_zhi_fu_star_yin_dun(self):
        """天禽为值符星时阴遁飞布正确

        旬首宫位5(天禽为值符星)，时干宫位8
        逆飞宫位序列：9→8→7→6→5→4→3→2→1
        时干宫位8在逆飞序列中index=1
        飞布顺序从天禽(index=4)开始
        天禽→8, 天心→7, 天柱→6, 天任→5, 天英→4, 天蓬→3, 天芮→2, 天冲→1, 天辅→9
        """
        result = arrange_star_plate(5, "阴遁", 5, 8)
        assert result[8] == "天禽"
        assert result[7] == "天心"
        assert result[6] == "天柱"
        assert result[5] == "天任"
        assert result[4] == "天英"
        assert result[3] == "天蓬"
        assert result[2] == "天芮"
        assert result[1] == "天冲"
        assert result[9] == "天辅"


# ============================================================
# 参数校验测试
# ============================================================
class TestArrangeStarPlateValidation:
    """测试 arrange_star_plate() 参数校验"""

    def test_invalid_ju_number_zero(self):
        """局数0无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_star_plate(0, "阳遁", 1, 1)

    def test_invalid_ju_number_ten(self):
        """局数10无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_star_plate(10, "阳遁", 1, 1)

    def test_invalid_ju_number_negative(self):
        """局数负数无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_star_plate(-1, "阳遁", 1, 1)

    def test_invalid_ju_number_float(self):
        """局数非整数无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_star_plate(1.5, "阳遁", 1, 1)

    def test_invalid_dun_type(self):
        """遁法类型无效"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_star_plate(1, "阳", 1, 1)

    def test_invalid_xun_shou_palace_zero(self):
        """旬首宫位0无效"""
        with pytest.raises(ValueError, match="旬首宫位必须为1-9的整数"):
            arrange_star_plate(1, "阳遁", 0, 1)

    def test_invalid_xun_shou_palace_ten(self):
        """旬首宫位10无效"""
        with pytest.raises(ValueError, match="旬首宫位必须为1-9的整数"):
            arrange_star_plate(1, "阳遁", 10, 1)

    def test_invalid_hour_gan_palace_zero(self):
        """时干宫位0无效"""
        with pytest.raises(ValueError, match="时干宫位必须为1-9的整数"):
            arrange_star_plate(1, "阳遁", 1, 0)

    def test_invalid_hour_gan_palace_ten(self):
        """时干宫位10无效"""
        with pytest.raises(ValueError, match="时干宫位必须为1-9的整数"):
            arrange_star_plate(1, "阳遁", 1, 10)


# ============================================================
# 集成测试：完整天盘计算流程
# ============================================================
class TestStarPlateIntegration:
    """天盘九星集成测试：模拟完整天盘计算流程"""

    def test_full_flow_yang_dun_1_丁亥(self):
        """阳遁1局丁亥时完整天盘计算流程

        阳遁1局地盘：1(戊) 2(己) 3(庚) 4(辛) 5(壬) 6(癸) 9(乙) 8(丙) 7(丁)
        丁亥时 → 旬首甲申 → 遁庚 → 地盘庚在震3宫 → 旬首宫位=3
        值符星 = 天冲 (本位宫3)
        时干=丁，地盘丁在兑7宫 → 时干宫位=7
        阳遁顺飞：天冲→7, 天辅→8, 天禽→9, 天心→1, 天柱→2, 天任→3, 天英→4, 天蓬→5, 天芮→6
        """
        earth_plate = arrange_earth_plate(1, "阳遁")

        # 计算旬首宫位
        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("丁", "亥")
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert xun_shou_palace == 3

        # 时干宫位
        hour_gan_palace = find_qi_yi_palace("丁", earth_plate)
        assert hour_gan_palace == 7

        # 天盘九星
        result = arrange_star_plate(1, "阳遁", xun_shou_palace, hour_gan_palace)
        assert result[7] == "天冲"  # 值符星天冲飞到时干宫位7
        assert result[8] == "天辅"
        assert result[9] == "天禽"
        assert result[1] == "天心"
        assert result[2] == "天柱"
        assert result[3] == "天任"
        assert result[4] == "天英"
        assert result[5] == "天蓬"
        assert result[6] == "天芮"

    def test_full_flow_yin_dun_9_乙亥(self):
        """阴遁9局乙亥时完整天盘计算流程

        阴遁9局地盘：9(戊) 8(己) 7(庚) 6(辛) 5(壬) 4(癸) 1(乙) 2(丙) 3(丁)
        乙亥时 → 旬首甲戌 → 遁己 → 地盘己在艮8宫 → 旬首宫位=8
        值符星 = 天任 (本位宫8)
        时干=乙，地盘乙在坎1宫 → 时干宫位=1
        阴遁逆飞宫位序列：9→8→7→6→5→4→3→2→1
        时干宫位1在逆飞序列中index=8
        飞布顺序从天任(index=7)开始
        天任→1, 天英→9, 天蓬→8, 天芮→7, 天冲→6, 天辅→5, 天禽→4, 天心→3, 天柱→2
        """
        earth_plate = arrange_earth_plate(9, "阴遁")

        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("乙", "亥")
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert xun_shou_palace == 8

        hour_gan_palace = find_qi_yi_palace("乙", earth_plate)
        assert hour_gan_palace == 1

        result = arrange_star_plate(9, "阴遁", xun_shou_palace, hour_gan_palace)
        assert result[1] == "天任"  # 值符星天任飞到时干宫位1
        assert result[9] == "天英"
        assert result[8] == "天蓬"
        assert result[7] == "天芮"
        assert result[6] == "天冲"
        assert result[5] == "天辅"
        assert result[4] == "天禽"
        assert result[3] == "天心"
        assert result[2] == "天柱"

    def test_full_flow_yang_dun_5_癸亥(self):
        """阳遁5局癸亥时完整天盘计算流程

        阳遁5局地盘：5(戊) 6(己) 7(庚) 8(辛) 9(壬) 1(癸) 4(乙) 3(丙) 2(丁)
        癸亥时 → 旬首甲寅 → 遁癸 → 地盘癸在坎1宫 → 旬首宫位=1
        值符星 = 天蓬 (本位宫1)
        时干=癸，地盘癸在坎1宫 → 时干宫位=1
        阳遁顺飞：天蓬→1, 天芮→2, 天冲→3, 天辅→4, 天禽→5, 天心→6, 天柱→7, 天任→8, 天英→9
        """
        earth_plate = arrange_earth_plate(5, "阳遁")

        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("癸", "亥")
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert xun_shou_palace == 1

        hour_gan_palace = find_qi_yi_palace("癸", earth_plate)
        assert hour_gan_palace == 1

        result = arrange_star_plate(5, "阳遁", xun_shou_palace, hour_gan_palace)
        assert result[1] == "天蓬"
        assert result[2] == "天芮"
        assert result[3] == "天冲"
        assert result[4] == "天辅"
        assert result[5] == "天禽"
        assert result[6] == "天心"
        assert result[7] == "天柱"
        assert result[8] == "天任"
        assert result[9] == "天英"

    def test_full_flow_yin_dun_5_丙子(self):
        """阴遁5局丙子时完整天盘计算流程

        阴遁5局地盘：5(戊) 4(己) 3(庚) 2(辛) 1(壬) 9(癸) 6(乙) 7(丙) 8(丁)
        丙子时 → 旬首甲戌 → 遁己 → 地盘己在巽4宫 → 旬首宫位=4
        值符星 = 天辅 (本位宫4)
        时干=丙，地盘丙在兑7宫 → 时干宫位=7
        阴遁逆飞宫位序列：9→8→7→6→5→4→3→2→1
        时干宫位7在逆飞序列中index=2
        飞布顺序从天辅(index=3)开始
        天辅→7, 天禽→6, 天心→5, 天柱→4, 天任→3, 天英→2, 天蓬→1, 天芮→9, 天冲→8
        """
        earth_plate = arrange_earth_plate(5, "阴遁")

        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("丙", "子")
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert xun_shou_palace == 4

        hour_gan_palace = find_qi_yi_palace("丙", earth_plate)
        assert hour_gan_palace == 7

        result = arrange_star_plate(5, "阴遁", xun_shou_palace, hour_gan_palace)
        assert result[7] == "天辅"  # 值符星天辅飞到时干宫位7
        assert result[6] == "天禽"
        assert result[5] == "天心"
        assert result[4] == "天柱"
        assert result[3] == "天任"
        assert result[2] == "天英"
        assert result[1] == "天蓬"
        assert result[9] == "天芮"
        assert result[8] == "天冲"

    def test_zhi_fu_star_always_at_hour_gan_palace(self):
        """值符星始终飞到时干宫位（阳遁/阴遁全覆盖验证）"""
        for xun_shou_palace in range(1, 10):
            zhi_fu_star = get_zhi_fu_star(xun_shou_palace)
            for hour_gan_palace in range(1, 10):
                result_yang = arrange_star_plate(1, "阳遁", xun_shou_palace, hour_gan_palace)
                assert result_yang[hour_gan_palace] == zhi_fu_star, (
                    f"阳遁: 值符星{zhi_fu_star}应在宫位{hour_gan_palace}，"
                    f"实际为{result_yang[hour_gan_palace]}"
                )
                result_yin = arrange_star_plate(1, "阴遁", xun_shou_palace, hour_gan_palace)
                assert result_yin[hour_gan_palace] == zhi_fu_star, (
                    f"阴遁: 值符星{zhi_fu_star}应在宫位{hour_gan_palace}，"
                    f"实际为{result_yin[hour_gan_palace]}"
                )

    def test_all_stars_unique_in_result(self):
        """天盘结果中9颗星互不重复（阳遁/阴遁全覆盖）"""
        for dun_type in ["阳遁", "阴遁"]:
            for xun_shou in range(1, 10):
                for hour_gan in range(1, 10):
                    result = arrange_star_plate(1, dun_type, xun_shou, hour_gan)
                    stars = list(result.values())
                    assert len(stars) == 9, f"{dun_type} xun={xun_shou} hour={hour_gan}: 星数不为9"
                    assert len(set(stars)) == 9, f"{dun_type} xun={xun_shou} hour={hour_gan}: 有重复星"

    def test_flight_sequence_preserved_yang_dun(self):
        """阳遁飞布结果中相邻星的飞布顺序保持一致

        值符星之后的星按飞布顺序依次排列在宫位序列的后续位置
        """
        result = arrange_star_plate(1, "阳遁", 1, 3)
        # 值符星天蓬在宫位3
        # 阳遁宫位序列：1→2→3→4→5→6→7→8→9
        # 从宫位3开始：3→4→5→6→7→8→9→1→2
        # 飞布顺序从天蓬开始：天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任→天英
        palace_order = [3, 4, 5, 6, 7, 8, 9, 1, 2]
        for i, palace in enumerate(palace_order):
            assert result[palace] == STAR_FLIGHT_SEQUENCE[i], (
                f"宫位{palace}应为{STAR_FLIGHT_SEQUENCE[i]}，实际为{result[palace]}"
            )

    def test_flight_sequence_preserved_yin_dun(self):
        """阴遁飞布结果中相邻星的飞布顺序保持一致

        值符星之后的星按飞布顺序依次排列在逆飞宫位序列的后续位置
        """
        result = arrange_star_plate(9, "阴遁", 9, 3)
        # 值符星天英在宫位3
        # 阴遁宫位序列：9→8→7→6→5→4→3→2→1
        # 从宫位3开始：3→2→1→9→8→7→6→5→4
        # 飞布顺序从天英(index=8)开始：天英→天蓬→天芮→天冲→天辅→天禽→天心→天柱→天任
        palace_order = [3, 2, 1, 9, 8, 7, 6, 5, 4]
        flight_from_zhi_fu = STAR_FLIGHT_SEQUENCE[8:] + STAR_FLIGHT_SEQUENCE[:8]
        for i, palace in enumerate(palace_order):
            assert result[palace] == flight_from_zhi_fu[i], (
                f"宫位{palace}应为{flight_from_zhi_fu[i]}，实际为{result[palace]}"
            )
