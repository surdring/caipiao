"""
神盘八神模块单元测试

测试 get_god_sequence()、arrange_god_plate() 函数的正确性。
验证阳遁/阴遁9神序列、8宫飞布(跳5宫)、值符跟值符星宫位等符合 design.md §1.6 规范。
"""

import pytest
from qimen.god_plate import (
    arrange_god_plate,
    get_god_sequence,
    YANG_DUN_GOD_SEQUENCE,
    YIN_DUN_GOD_SEQUENCE,
    YIN_DUN_ALTERNATE_NAMES,
    _YANG_DUN_PALACE_SEQ,
    _YIN_DUN_PALACE_SEQ,
)


# ============================================================
# 常量测试
# ============================================================


class TestGodSequenceConstants:
    """测试9神序列常量定义"""

    def test_yang_dun_god_sequence_length(self):
        """阳遁9神序列包含9个神"""
        assert len(YANG_DUN_GOD_SEQUENCE) == 9

    def test_yin_dun_god_sequence_length(self):
        """阴遁9神序列包含9个神"""
        assert len(YIN_DUN_GOD_SEQUENCE) == 9

    def test_yang_dun_god_sequence_values(self):
        """阳遁9神顺序正确：值符→腾蛇→太阴→六合→勾陈→太常→朱雀→九地→九天"""
        assert YANG_DUN_GOD_SEQUENCE == [
            "值符", "腾蛇", "太阴", "六合", "勾陈", "太常", "朱雀", "九地", "九天"
        ]

    def test_yin_dun_god_sequence_values(self):
        """阴遁9神顺序正确：值符→九天→九地→朱雀→太常→白虎→六合→太阴→腾蛇"""
        assert YIN_DUN_GOD_SEQUENCE == [
            "值符", "九天", "九地", "朱雀", "太常", "白虎", "六合", "太阴", "腾蛇"
        ]

    def test_yang_dun_starts_with_zhi_fu(self):
        """阳遁9神序列以值符开头"""
        assert YANG_DUN_GOD_SEQUENCE[0] == "值符"

    def test_yin_dun_starts_with_zhi_fu(self):
        """阴遁9神序列以值符开头"""
        assert YIN_DUN_GOD_SEQUENCE[0] == "值符"

    def test_yang_dun_palace_seq(self):
        """阳遁八宫顺飞序列正确（跳5宫）"""
        assert _YANG_DUN_PALACE_SEQ == [1, 2, 3, 4, 6, 7, 8, 9]

    def test_yin_dun_palace_seq(self):
        """阴遁八宫逆飞序列正确（跳5宫）"""
        assert _YIN_DUN_PALACE_SEQ == [9, 8, 7, 6, 4, 3, 2, 1]

    def test_yin_dun_alternate_names(self):
        """阴遁神名兼看关系正确"""
        assert YIN_DUN_ALTERNATE_NAMES["白虎"] == "勾陈"
        assert YIN_DUN_ALTERNATE_NAMES["朱雀"] == "玄武"

    def test_yang_dun_taichang_at_index_5(self):
        """阳遁太常在第6位(index=5)"""
        assert YANG_DUN_GOD_SEQUENCE[5] == "太常"

    def test_yin_dun_taichang_at_index_4(self):
        """阴遁太常在第5位(index=4)"""
        assert YIN_DUN_GOD_SEQUENCE[4] == "太常"


# ============================================================
# get_god_sequence() 测试
# ============================================================


class TestGetGodSequence:
    """测试 get_god_sequence() 函数"""

    def test_yang_dun_returns_correct_sequence(self):
        """阳遁返回正确的9神序列"""
        result = get_god_sequence("阳遁")
        assert result == YANG_DUN_GOD_SEQUENCE

    def test_yin_dun_returns_correct_sequence(self):
        """阴遁返回正确的9神序列"""
        result = get_god_sequence("阴遁")
        assert result == YIN_DUN_GOD_SEQUENCE

    def test_yang_dun_returns_copy(self):
        """阳遁返回的是副本，修改不影响原数据"""
        result1 = get_god_sequence("阳遁")
        result1[0] = "测试"
        result2 = get_god_sequence("阳遁")
        assert result2[0] == "值符"

    def test_yin_dun_returns_copy(self):
        """阴遁返回的是副本，修改不影响原数据"""
        result1 = get_god_sequence("阴遁")
        result1[0] = "测试"
        result2 = get_god_sequence("阴遁")
        assert result2[0] == "值符"

    def test_invalid_dun_type_raises(self):
        """无效遁法类型抛出异常"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            get_god_sequence("阳")
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            get_god_sequence("")


# ============================================================
# arrange_god_plate() 测试 - 阳遁顺飞
# ============================================================


class TestArrangeGodPlateYangDun:
    """测试 arrange_god_plate() 阳遁顺飞"""

    def test_yang_dun_zhi_fu_at_palace_1(self):
        """阳遁，值符星宫位1 → 值符神在坎1宫，其余神按洛书宫位顺飞8宫

        阳遁8宫序列: 1,2,3,4,6,7,8,9
        从宫位1(index=0)开始，8神依次填入
        宫位1→值符, 2→腾蛇, 3→太阴, 4→六合, 6→勾陈, 7→朱雀, 8→九地, 9→九天
        """
        result = arrange_god_plate("阳遁", 1)
        assert result[1] == "值符"
        assert result[2] == "腾蛇"
        assert result[3] == "太阴"
        assert result[4] == "六合"
        assert result[6] == "勾陈"
        assert result[7] == "朱雀"
        assert result[8] == "九地"
        assert result[9] == "九天"

    def test_yang_dun_zhi_fu_at_palace_6(self):
        """阳遁，值符星宫位6 → 值符神在乾6宫

        阳遁8宫序列: 1,2,3,4,6,7,8,9
        从宫位6(index=4)开始
        宫位6→值符, 7→腾蛇, 8→太阴, 9→六合, 1→勾陈, 2→朱雀, 3→九地, 4→九天
        """
        result = arrange_god_plate("阳遁", 6)
        assert result[6] == "值符"
        assert result[7] == "腾蛇"
        assert result[8] == "太阴"
        assert result[9] == "六合"
        assert result[1] == "勾陈"
        assert result[2] == "朱雀"
        assert result[3] == "九地"
        assert result[4] == "九天"

    def test_yang_dun_zhi_fu_at_palace_9(self):
        """阳遁，值符星宫位9 → 值符神在离9宫

        阳遁8宫序列: 1,2,3,4,6,7,8,9
        从宫位9(index=7)开始
        宫位9→值符, 1→腾蛇, 2→太阴, 3→六合, 4→勾陈, 6→朱雀, 7→九地, 8→九天
        """
        result = arrange_god_plate("阳遁", 9)
        assert result[9] == "值符"
        assert result[1] == "腾蛇"
        assert result[2] == "太阴"
        assert result[3] == "六合"
        assert result[4] == "勾陈"
        assert result[6] == "朱雀"
        assert result[7] == "九地"
        assert result[8] == "九天"

    def test_yang_dun_zhi_fu_at_palace_4(self):
        """阳遁，值符星宫位4 → 值符神在巽4宫

        阳遁8宫序列: 1,2,3,4,6,7,8,9
        从宫位4(index=3)开始
        宫位4→值符, 6→腾蛇, 7→太阴, 8→六合, 9→勾陈, 1→朱雀, 2→九地, 3→九天
        """
        result = arrange_god_plate("阳遁", 4)
        assert result[4] == "值符"
        assert result[6] == "腾蛇"
        assert result[7] == "太阴"
        assert result[8] == "六合"
        assert result[9] == "勾陈"
        assert result[1] == "朱雀"
        assert result[2] == "九地"
        assert result[3] == "九天"


# ============================================================
# arrange_god_plate() 测试 - 阴遁逆飞
# ============================================================


class TestArrangeGodPlateYinDun:
    """测试 arrange_god_plate() 阴遁逆飞"""

    def test_yin_dun_zhi_fu_at_palace_9(self):
        """阴遁，值符星宫位9 → 值符神在离9宫，其余神按洛书宫位逆飞8宫

        阴遁8宫序列: 9,8,7,6,4,3,2,1
        阴遁9神序列: 值符→九天→九地→朱雀→太常→白虎→六合→太阴→腾蛇
        移除太常后8神: 值符→九天→九地→朱雀→白虎→六合→太阴→腾蛇
        从宫位9(index=0)开始，8神依次填入
        宫位9→值符, 8→九天, 7→九地, 6→朱雀, 4→白虎, 3→六合, 2→太阴, 1→腾蛇
        """
        result = arrange_god_plate("阴遁", 9)
        assert result[9] == "值符"
        assert result[8] == "九天"
        assert result[7] == "九地"
        assert result[6] == "朱雀"
        assert result[4] == "白虎"
        assert result[3] == "六合"
        assert result[2] == "太阴"
        assert result[1] == "腾蛇"

    def test_yin_dun_zhi_fu_at_palace_1(self):
        """阴遁，值符星宫位1 → 值符神在坎1宫

        阴遁8宫序列: 9,8,7,6,4,3,2,1
        移除太常后8神: 值符→九天→九地→朱雀→白虎→六合→太阴→腾蛇
        从宫位1(index=7)开始
        宫位1→值符, 9→九天, 8→九地, 7→朱雀, 6→白虎, 4→六合, 3→太阴, 2→腾蛇
        """
        result = arrange_god_plate("阴遁", 1)
        assert result[1] == "值符"
        assert result[9] == "九天"
        assert result[8] == "九地"
        assert result[7] == "朱雀"
        assert result[6] == "白虎"
        assert result[4] == "六合"
        assert result[3] == "太阴"
        assert result[2] == "腾蛇"

    def test_yin_dun_zhi_fu_at_palace_6(self):
        """阴遁，值符星宫位6 → 值符神在乾6宫

        阴遁8宫序列: 9,8,7,6,4,3,2,1
        移除太常后8神: 值符→九天→九地→朱雀→白虎→六合→太阴→腾蛇
        从宫位6(index=3)开始
        宫位6→值符, 4→九天, 3→九地, 2→朱雀, 1→白虎, 9→六合, 8→太阴, 7→腾蛇
        """
        result = arrange_god_plate("阴遁", 6)
        assert result[6] == "值符"
        assert result[4] == "九天"
        assert result[3] == "九地"
        assert result[2] == "朱雀"
        assert result[1] == "白虎"
        assert result[9] == "六合"
        assert result[8] == "太阴"
        assert result[7] == "腾蛇"


# ============================================================
# 5宫不落神测试
# ============================================================


class TestPalace5Boundary:
    """测试5宫（中宫）不落神规则"""

    def test_yang_dun_no_palace_5(self):
        """阳遁结果中不含5宫"""
        result = arrange_god_plate("阳遁", 1)
        assert 5 not in result

    def test_yin_dun_no_palace_5(self):
        """阴遁结果中不含5宫"""
        result = arrange_god_plate("阴遁", 9)
        assert 5 not in result

    def test_yang_dun_result_has_8_palaces(self):
        """阳遁结果包含8个宫位"""
        result = arrange_god_plate("阳遁", 1)
        assert len(result) == 8

    def test_yin_dun_result_has_8_palaces(self):
        """阴遁结果包含8个宫位"""
        result = arrange_god_plate("阴遁", 9)
        assert len(result) == 8

    def test_yang_dun_all_8_gods_present(self):
        """阳遁结果包含8个神名（9神中取8神排布8宫）"""
        result = arrange_god_plate("阳遁", 1)
        gods = set(result.values())
        # 9神中排布8宫，应有8个神
        assert len(gods) == 8
        # 值符必须在
        assert "值符" in gods

    def test_yin_dun_all_8_gods_present(self):
        """阴遁结果包含8个神名（9神中取8神排布8宫）"""
        result = arrange_god_plate("阴遁", 9)
        gods = set(result.values())
        assert len(gods) == 8
        assert "值符" in gods


# ============================================================
# 参数校验测试
# ============================================================


class TestArrangeGodPlateValidation:
    """测试 arrange_god_plate() 参数校验"""

    def test_invalid_dun_type(self):
        """无效遁法类型抛出异常"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_god_plate("阳", 1)
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_god_plate("", 1)

    def test_invalid_palace_zero(self):
        """值符星宫位0无效"""
        with pytest.raises(ValueError, match="值符星宫位必须为1-9的整数"):
            arrange_god_plate("阳遁", 0)

    def test_invalid_palace_ten(self):
        """值符星宫位10无效"""
        with pytest.raises(ValueError, match="值符星宫位必须为1-9的整数"):
            arrange_god_plate("阳遁", 10)

    def test_invalid_palace_negative(self):
        """值符星宫位负数无效"""
        with pytest.raises(ValueError, match="值符星宫位必须为1-9的整数"):
            arrange_god_plate("阳遁", -1)

    def test_invalid_palace_float(self):
        """值符星宫位非整数无效"""
        with pytest.raises(ValueError, match="值符星宫位必须为1-9的整数"):
            arrange_god_plate("阳遁", 1.5)


# ============================================================
# 集成测试：与天盘九星联动
# ============================================================


class TestGodPlateIntegration:
    """集成测试：天盘值符星宫位→神盘八神"""

    def test_yang_dun_1_ju_zhi_fu_star_at_palace_1(self):
        """阳遁1局，旬首宫位1(天蓬为值符星)，时干宫位1 → 值符星在坎1宫 → 值符神跟值符星宫位

        天盘：值符星天蓬飞到时干宫位1
        神盘：值符神跟值符星宫位1
        """
        from qimen.star_plate import arrange_star_plate, get_zhi_fu_star
        from qimen.earth_plate import arrange_earth_plate

        earth_plate = arrange_earth_plate(1, "阳遁")
        xun_shou_palace = 1
        hour_gan_palace = 1

        star_plate = arrange_star_plate(1, "阳遁", xun_shou_palace, hour_gan_palace)
        assert star_plate[1] == "天蓬"

        # 值符星宫位 = 时干宫位 = 1
        god_plate = arrange_god_plate("阳遁", hour_gan_palace)
        assert god_plate[1] == "值符"

    def test_yang_dun_1_ju_zhi_fu_star_at_palace_9(self):
        """阳遁1局，时干乙在离9宫 → 值符星天蓬飞到离9宫 → 值符神跟值符星宫位9

        天盘：值符星天蓬飞到时干乙宫位9
        神盘：值符神在离9宫
        """
        from qimen.star_plate import arrange_star_plate
        from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace

        earth_plate = arrange_earth_plate(1, "阳遁")
        hour_gan_palace = find_qi_yi_palace("乙", earth_plate)  # 乙在离9宫

        star_plate = arrange_star_plate(1, "阳遁", 1, hour_gan_palace)
        assert star_plate[hour_gan_palace] == "天蓬"

        god_plate = arrange_god_plate("阳遁", hour_gan_palace)
        assert god_plate[hour_gan_palace] == "值符"

    def test_yin_dun_9_ju_zhi_fu_star_at_palace_9(self):
        """阴遁9局，旬首宫位9(天英为值符星)，时干宫位9 → 值符星在离9宫 → 值符神跟值符星宫位9"""
        from qimen.star_plate import arrange_star_plate

        star_plate = arrange_star_plate(9, "阴遁", 9, 9)
        assert star_plate[9] == "天英"

        god_plate = arrange_god_plate("阴遁", 9)
        assert god_plate[9] == "值符"

    def test_yang_dun_value_fu_follows_star_palace(self):
        """验证值符神始终跟值符星宫位（阳遁全8宫位）"""
        for palace in [1, 2, 3, 4, 6, 7, 8, 9]:
            result = arrange_god_plate("阳遁", palace)
            assert result[palace] == "值符", f"阳遁值符星宫位{palace}时，值符神应在{palace}宫"

    def test_yin_dun_value_fu_follows_star_palace(self):
        """验证值符神始终跟值符星宫位（阴遁全8宫位）"""
        for palace in [1, 2, 3, 4, 6, 7, 8, 9]:
            result = arrange_god_plate("阴遁", palace)
            assert result[palace] == "值符", f"阴遁值符星宫位{palace}时，值符神应在{palace}宫"

    def test_yang_dun_all_palaces_covered(self):
        """阳遁全8宫位均有神落位"""
        for palace in [1, 2, 3, 4, 6, 7, 8, 9]:
            result = arrange_god_plate("阳遁", palace)
            assert set(result.keys()) == {1, 2, 3, 4, 6, 7, 8, 9}

    def test_yin_dun_all_palaces_covered(self):
        """阴遁全8宫位均有神落位"""
        for palace in [1, 2, 3, 4, 6, 7, 8, 9]:
            result = arrange_god_plate("阴遁", palace)
            assert set(result.keys()) == {1, 2, 3, 4, 6, 7, 8, 9}


class TestPalace5JiKun:
    """测试值符星宫位=5时寄坤2宫规则"""

    def test_yang_dun_palace_5_ji_kun(self):
        """阳遁，值符星宫位5 → 值符神寄坤2宫，顺飞8宫"""
        result = arrange_god_plate("阳遁", 5)
        assert result[2] == "值符"
        assert result[3] == "腾蛇"
        assert result[4] == "太阴"
        assert result[6] == "六合"
        assert result[7] == "勾陈"
        assert result[8] == "朱雀"
        assert result[9] == "九地"
        assert result[1] == "九天"

    def test_yin_dun_palace_5_ji_kun(self):
        """阴遁，值符星宫位5 → 值符神寄坤2宫，逆飞8宫"""
        result = arrange_god_plate("阴遁", 5)
        assert result[2] == "值符"
        assert result[1] == "九天"
        assert result[9] == "九地"
        assert result[8] == "朱雀"
        assert result[7] == "白虎"
        assert result[6] == "六合"
        assert result[4] == "太阴"
        assert result[3] == "腾蛇"

    def test_palace_5_no_5_in_result(self):
        """值符星宫位5时，结果中仍不含5宫"""
        assert 5 not in arrange_god_plate("阳遁", 5)
        assert 5 not in arrange_god_plate("阴遁", 5)

    def test_palace_5_has_8_palaces(self):
        """值符星宫位5时，结果仍包含8个宫位"""
        assert len(arrange_god_plate("阳遁", 5)) == 8
        assert len(arrange_god_plate("阴遁", 5)) == 8

    def test_palace_5_same_as_palace_2_yang(self):
        """阳遁值符星宫位5 ≡ 宫位2（5宫寄坤2宫）"""
        assert arrange_god_plate("阳遁", 5) == arrange_god_plate("阳遁", 2)

    def test_palace_5_same_as_palace_2_yin(self):
        """阴遁值符星宫位5 ≡ 宫位2（5宫寄坤2宫）"""
        assert arrange_god_plate("阴遁", 5) == arrange_god_plate("阴遁", 2)

    def test_yang_dun_2_ju_xin_at_palace_5(self):
        """阳遁2局，时干辛在地盘5宫 → 值符星宫位5 → 寄坤2宫不崩溃"""
        from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace
        earth_plate = arrange_earth_plate(2, "阳遁")
        hour_gan_palace = find_qi_yi_palace("辛", earth_plate)
        assert hour_gan_palace == 5
        god_plate = arrange_god_plate("阳遁", hour_gan_palace)
        assert god_plate[2] == "值符"

    def test_yin_dun_1_ju_gui_at_palace_5(self):
        """阴遁1局，时干癸在地盘5宫 → 值符星宫位5 → 寄坤2宫不崩溃"""
        from qimen.earth_plate import arrange_earth_plate, find_qi_yi_palace
        earth_plate = arrange_earth_plate(1, "阴遁")
        hour_gan_palace = find_qi_yi_palace("癸", earth_plate)
        assert hour_gan_palace == 5
        god_plate = arrange_god_plate("阴遁", hour_gan_palace)
        assert god_plate[2] == "值符"
