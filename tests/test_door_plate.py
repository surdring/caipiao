"""
人盘八门模块单元测试

测试 get_door_base_palace()、get_zhi_shi_door()、calculate_hour_zhi_palace()、
arrange_door_plate() 函数的正确性。
验证阳遁/阴遁八门飞布符合 design.md §1.5 规范。
"""

import pytest
from qimen.door_plate import (
    arrange_door_plate,
    get_door_base_palace,
    get_zhi_shi_door,
    calculate_hour_zhi_palace,
    _get_hour_zhi_position_in_xun,
    DOOR_BASE_PALACE,
    DOOR_BASE_PALACE_LIST,
    _DOOR_FLIGHT_SEQUENCE,
    _YANG_DUN_PALACE_SEQ,
    _YIN_DUN_PALACE_SEQ,
    _PALACE_TO_DOOR,
)
from qimen.earth_plate import arrange_earth_plate


# ============================================================
# 常量测试
# ============================================================


class TestDoorBasePalaceConstants:
    """测试八门本位宫常量定义"""

    def test_door_base_palace_complete(self):
        """DOOR_BASE_PALACE 包含8个门"""
        assert len(DOOR_BASE_PALACE) == 8

    def test_door_base_palace_values(self):
        """八门本位宫映射正确：休门1/死门2/伤门3/杜门4/开门6/惊门7/生门8/景门9"""
        assert DOOR_BASE_PALACE == {
            "休门": 1, "死门": 2, "伤门": 3, "杜门": 4,
            "开门": 6, "惊门": 7, "生门": 8, "景门": 9,
        }

    def test_door_base_palace_list_order(self):
        """八门本位宫列表按洛书宫位顺序排列，跳过5宫"""
        expected = [
            (1, "休门"), (2, "死门"), (3, "伤门"), (4, "杜门"),
            (6, "开门"), (7, "惊门"), (8, "生门"), (9, "景门"),
        ]
        assert DOOR_BASE_PALACE_LIST == expected

    def test_door_base_palace_list_no_palace_5(self):
        """八门本位宫列表不含5宫"""
        palaces = [p for p, _ in DOOR_BASE_PALACE_LIST]
        assert 5 not in palaces

    def test_door_flight_sequence(self):
        """八门飞布顺序与本位宫列表一致"""
        expected = [door for _, door in DOOR_BASE_PALACE_LIST]
        assert _DOOR_FLIGHT_SEQUENCE == expected

    def test_palace_to_door_reverse_mapping(self):
        """宫位→门反向映射正确"""
        assert _PALACE_TO_DOOR[1] == "休门"
        assert _PALACE_TO_DOOR[2] == "死门"
        assert _PALACE_TO_DOOR[3] == "伤门"
        assert _PALACE_TO_DOOR[4] == "杜门"
        assert _PALACE_TO_DOOR[6] == "开门"
        assert _PALACE_TO_DOOR[7] == "惊门"
        assert _PALACE_TO_DOOR[8] == "生门"
        assert _PALACE_TO_DOOR[9] == "景门"

    def test_yang_dun_palace_seq(self):
        """阳遁八宫顺飞序列正确"""
        assert _YANG_DUN_PALACE_SEQ == [1, 2, 3, 4, 6, 7, 8, 9]

    def test_yin_dun_palace_seq(self):
        """阴遁八宫逆飞序列正确"""
        assert _YIN_DUN_PALACE_SEQ == [9, 8, 7, 6, 4, 3, 2, 1]


# ============================================================
# get_door_base_palace() 测试
# ============================================================


class TestGetDoorBasePalace:
    """测试 get_door_base_palace() 函数"""

    def test_returns_correct_mapping(self):
        """返回正确的八门本位宫映射"""
        result = get_door_base_palace()
        assert result == DOOR_BASE_PALACE

    def test_returns_copy(self):
        """返回的是副本，修改不影响原数据"""
        result1 = get_door_base_palace()
        result1["休门"] = 999
        result2 = get_door_base_palace()
        assert result2["休门"] == 1


# ============================================================
# get_zhi_shi_door() 测试
# ============================================================


class TestGetZhiShiDoor:
    """测试 get_zhi_shi_door() 函数"""

    def test_palace_1_xiu_men(self):
        """旬首宫位1 → 值使门休门"""
        assert get_zhi_shi_door(1) == "休门"

    def test_palace_2_si_men(self):
        """旬首宫位2 → 值使门死门"""
        assert get_zhi_shi_door(2) == "死门"

    def test_palace_3_shang_men(self):
        """旬首宫位3 → 值使门伤门"""
        assert get_zhi_shi_door(3) == "伤门"

    def test_palace_4_du_men(self):
        """旬首宫位4 → 值使门杜门"""
        assert get_zhi_shi_door(4) == "杜门"

    def test_palace_6_kai_men(self):
        """旬首宫位6 → 值使门开门"""
        assert get_zhi_shi_door(6) == "开门"

    def test_palace_7_jing_men(self):
        """旬首宫位7 → 值使门惊门"""
        assert get_zhi_shi_door(7) == "惊门"

    def test_palace_8_sheng_men(self):
        """旬首宫位8 → 值使门生门"""
        assert get_zhi_shi_door(8) == "生门"

    def test_palace_9_jing_men(self):
        """旬首宫位9 → 值使门景门"""
        assert get_zhi_shi_door(9) == "景门"

    def test_palace_5_ji_kun(self):
        """旬首宫位5寄坤2宫，值使门取死门"""
        assert get_zhi_shi_door(5) == "死门"

    def test_invalid_palace_raises(self):
        """无效旬首宫位抛出异常"""
        with pytest.raises(ValueError, match="无效的旬首宫位"):
            get_zhi_shi_door(0)
        with pytest.raises(ValueError, match="无效的旬首宫位"):
            get_zhi_shi_door(10)


# ============================================================
# calculate_hour_zhi_palace() 测试
# ============================================================


class TestGetHourZhiPositionInXun:
    """测试 _get_hour_zhi_position_in_xun() 函数（旬中排位计算）"""

    def test_jia_zi_position(self):
        """甲子排位=0"""
        assert _get_hour_zhi_position_in_xun("甲", "子") == 0

    def test_yi_chou_position(self):
        """乙丑排位=1"""
        assert _get_hour_zhi_position_in_xun("乙", "丑") == 1

    def test_gui_you_position(self):
        """癸酉排位=9"""
        assert _get_hour_zhi_position_in_xun("癸", "酉") == 9

    def test_jia_xu_position(self):
        """甲戌排位=0（新旬起点）"""
        assert _get_hour_zhi_position_in_xun("甲", "戌") == 0


class TestCalculateHourZhiPalace:
    """测试 calculate_hour_zhi_palace() 函数（旬内序数法）"""

    def test_yang_dun_1_ju_jia_zi_xun(self):
        """阳遁1局，甲子时（排位=0）→ 旬首宫位1，走0步→1宫"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("甲", "子", earth_plate, "阳遁")
        assert result == 1

    def test_yang_dun_1_ju_yi_chou(self):
        """阳遁1局，乙丑时（排位=1）→ 旬首宫位1，走1步(1→2)→2宫"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("乙", "丑", earth_plate, "阳遁")
        assert result == 2  # 1→2

    def test_yang_dun_1_ju_bing_yin(self):
        """阳遁1局，丙寅时（排位=2）→ 旬首宫位1，走2步(1→2→3)→3宫"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("丙", "寅", earth_plate, "阳遁")
        assert result == 3  # 1→2→3

    def test_yin_dun_9_ju_jia_zi_xun(self):
        """阴遁9局，甲子时（排位=0）→ 旬首宫位9，走0步→9宫"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        result = calculate_hour_zhi_palace("甲", "子", earth_plate, "阴遁")
        assert result == 9

    def test_yin_dun_9_ju_yi_chou(self):
        """阴遁9局，乙丑时（排位=1）→ 旬首宫位9，走1步(9→8)→8宫"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        result = calculate_hour_zhi_palace("乙", "丑", earth_plate, "阴遁")
        assert result == 8  # 9→8

    def test_yang_dun_1_wu_chen_position_4(self):
        """阳遁1局·甲子旬·戊辰时（排位=4）：9宫计数落5宫→寄坤2宫

        关键验证：9宫计数 vs 8宫计数在此处产生分歧
        - 9宫[1,2,3,4,5,6,7,8,9]：从1走4步→5宫→寄2
        - 8宫[1,2,3,4,6,7,8,9]：从1走4步→6宫（错误跳过5宫占位）
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("戊", "辰", earth_plate, "阳遁")
        assert result == 2  # 5宫寄坤2宫

    def test_yang_dun_1_ren_shen_position_8(self):
        """阳遁1局·甲子旬·壬申时（排位=8）：9宫计数→9宫

        关键验证：一旬之内不应重复。8宫计数此处回1=甲子，丢失区分度。
        - 9宫：从1走8步→9宫（正确）
        - 8宫：从1走8步→1宫=甲子（错误！壬申≠甲子）
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("壬", "申", earth_plate, "阳遁")
        assert result == 9  # 9宫计数正确，若为8宫计数则错误返回1

    def test_yang_dun_1_gui_you_position_9(self):
        """阳遁1局·甲子旬·癸酉时（排位=9）：9宫计数→1宫（癸酉回到旬首宫，合理）

        一旬10个时辰在九宫上走10步，自然模9回绕：排位9 ≡ 排位0 (mod 9)
        这是唯一合理的重复（旬首与旬末同宫），而非8宫计数的排位8-9双重复。
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = calculate_hour_zhi_palace("癸", "酉", earth_plate, "阳遁")
        assert result == 1  # 排位9 mod 9 = 0，回到旬首宫1

    def test_yin_dun_9_wu_chen_position_4(self):
        """阴遁9局·甲子旬·戊辰时（排位=4）：阴遁9宫计数落5宫→寄坤2宫"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        result = calculate_hour_zhi_palace("戊", "辰", earth_plate, "阴遁")
        # 阴遁9宫[9,8,7,6,5,4,3,2,1]，从9走4步→5宫→寄2
        assert result == 2


# ============================================================
# arrange_door_plate() 测试
# ============================================================


class TestArrangeDoorPlate:
    """测试 arrange_door_plate() 函数 - 核心飞布算法"""

    def test_yang_dun_1_ju_zhi_shi_xiu_men_at_palace_1(self):
        """阳遁1局，旬首宫位1(休门)，时支宫位1 → 值使门休门在坎1宫，其余门按洛书顺飞"""
        result = arrange_door_plate(1, "阳遁", 1, 1)
        # 值使门休门飞到时支宫位1
        assert result[1] == "休门"
        # 其余门按洛书宫位顺序顺飞：死门→2, 伤门→3, 杜门→4, 开门→6, 惊门→7, 生门→8, 景门→9
        assert result[2] == "死门"
        assert result[3] == "伤门"
        assert result[4] == "杜门"
        assert result[6] == "开门"
        assert result[7] == "惊门"
        assert result[8] == "生门"
        assert result[9] == "景门"

    def test_yang_dun_1_ju_zhi_shi_kai_men_at_palace_6(self):
        """阳遁1局，旬首宫位6(开门为值使门)，时支宫位6 → 开门在乾6宫"""
        result = arrange_door_plate(1, "阳遁", 6, 6)
        assert result[6] == "开门"
        # 顺飞：惊门→7, 生门→8, 景门→9, 休门→1, 死门→2, 伤门→3, 杜门→4
        assert result[7] == "惊门"
        assert result[8] == "生门"
        assert result[9] == "景门"
        assert result[1] == "休门"
        assert result[2] == "死门"
        assert result[3] == "伤门"
        assert result[4] == "杜门"

    def test_yang_dun_zhi_shi_sheng_men_at_palace_8(self):
        """阳遁，旬首宫位8(生门为值使门)，时支宫位8 → 生门在艮8宫"""
        result = arrange_door_plate(1, "阳遁", 8, 8)
        assert result[8] == "生门"
        # 顺飞：景门→9, 休门→1, 死门→2, 伤门→3, 杜门→4, 开门→6, 惊门→7
        assert result[9] == "景门"
        assert result[1] == "休门"
        assert result[2] == "死门"
        assert result[3] == "伤门"
        assert result[4] == "杜门"
        assert result[6] == "开门"
        assert result[7] == "惊门"

    def test_yin_dun_zhi_shi_xiu_men_at_palace_1(self):
        """阴遁，旬首宫位1(休门为值使门)，时支宫位1 → 休门在坎1宫，逆飞

        阴遁宫位序列: 9,8,7,6,4,3,2,1，从宫位1(index=7)开始
        门序列从休门(index=0)开始，按飞布顺序填入
        宫位1→休门, 9→死门, 8→伤门, 7→杜门, 6→开门, 4→惊门, 3→生门, 2→景门
        """
        result = arrange_door_plate(9, "阴遁", 1, 1)
        assert result[1] == "休门"
        assert result[9] == "死门"
        assert result[8] == "伤门"
        assert result[7] == "杜门"
        assert result[6] == "开门"
        assert result[4] == "惊门"
        assert result[3] == "生门"
        assert result[2] == "景门"

    def test_yin_dun_zhi_shi_kai_men_at_palace_9(self):
        """阴遁，旬首宫位6(开门为值使门)，时支宫位9 → 开门在离9宫

        阴遁宫位序列: 9,8,7,6,4,3,2,1，从宫位9(index=0)开始
        门序列从开门(index=4)开始，按飞布顺序填入
        宫位9→开门, 8→惊门, 7→生门, 6→景门, 4→休门, 3→死门, 2→伤门, 1→杜门
        """
        result = arrange_door_plate(9, "阴遁", 6, 9)
        assert result[9] == "开门"
        assert result[8] == "惊门"
        assert result[7] == "生门"
        assert result[6] == "景门"
        assert result[4] == "休门"
        assert result[3] == "死门"
        assert result[2] == "伤门"
        assert result[1] == "杜门"

    def test_no_palace_5_in_result(self):
        """结果中不含5宫"""
        result = arrange_door_plate(1, "阳遁", 1, 1)
        assert 5 not in result

    def test_result_has_8_palaces(self):
        """结果包含8个宫位"""
        result = arrange_door_plate(1, "阳遁", 1, 1)
        assert len(result) == 8

    def test_all_8_doors_present(self):
        """结果包含全部8门"""
        result = arrange_door_plate(1, "阳遁", 1, 1)
        doors = set(result.values())
        assert doors == {"休门", "死门", "伤门", "杜门", "开门", "惊门", "生门", "景门"}

    def test_yang_dun_zhi_shi_at_palace_9(self):
        """阳遁，旬首宫位9(景门)，时支宫位9 → 景门在离9宫"""
        result = arrange_door_plate(1, "阳遁", 9, 9)
        assert result[9] == "景门"
        # 顺飞绕回：休门→1, 死门→2, 伤门→3, 杜门→4, 开门→6, 惊门→7, 生门→8
        assert result[1] == "休门"
        assert result[2] == "死门"
        assert result[3] == "伤门"
        assert result[4] == "杜门"
        assert result[6] == "开门"
        assert result[7] == "惊门"
        assert result[8] == "生门"

    def test_yin_dun_zhi_shi_at_palace_4(self):
        """阴遁，旬首宫位4(杜门)，时支宫位4 → 杜门在巽4宫"""
        result = arrange_door_plate(9, "阴遁", 4, 4)
        assert result[4] == "杜门"

    # ============================================================
    # 参数校验测试
    # ============================================================

    def test_invalid_ju_number_zero(self):
        """局数0无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_door_plate(0, "阳遁", 1, 1)

    def test_invalid_ju_number_ten(self):
        """局数10无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_door_plate(10, "阳遁", 1, 1)

    def test_invalid_ju_number_float(self):
        """局数非整数无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_door_plate(1.5, "阳遁", 1, 1)

    def test_invalid_dun_type(self):
        """遁法类型无效"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_door_plate(1, "阳", 1, 1)
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_door_plate(1, "", 1, 1)

    def test_xun_shou_palace_5_ji_kun(self):
        """旬首宫位5寄坤2宫，值使门取死门"""
        result = arrange_door_plate(1, "阳遁", 5, 2)  # 寄坤2宫，时支宫位=2
        assert result[2] == "死门"  # 5宫寄坤2宫，值使门=死门

    def test_invalid_xun_shou_palace_out_of_range(self):
        """旬首宫位超出范围无效"""
        with pytest.raises(ValueError, match="旬首宫位必须为1-9的整数"):
            arrange_door_plate(1, "阳遁", 0, 1)
        with pytest.raises(ValueError, match="旬首宫位必须为1-9的整数"):
            arrange_door_plate(1, "阳遁", 10, 1)

    def test_invalid_hour_zhi_palace_5(self):
        """时支宫位5无效"""
        with pytest.raises(ValueError, match="时支宫位必须为1-9中除5的整数"):
            arrange_door_plate(1, "阳遁", 1, 5)

    def test_invalid_hour_zhi_palace_out_of_range(self):
        """时支宫位超出范围无效"""
        with pytest.raises(ValueError, match="时支宫位必须为1-9中除5的整数"):
            arrange_door_plate(1, "阳遁", 1, 0)
        with pytest.raises(ValueError, match="时支宫位必须为1-9中除5的整数"):
            arrange_door_plate(1, "阳遁", 1, 10)


# ============================================================
# 集成测试：完整排盘流程
# ============================================================


class TestDoorPlateIntegration:
    """集成测试：地盘+旬首+时支宫位→人盘八门"""

    def test_yang_dun_1_ju_jia_zi_shi(self):
        """阳遁1局，甲子时完整流程

        1. 地盘：戊1/己2/庚3/辛4/壬5/癸6/丁7/丙8/乙9
        2. 旬首：甲子遁戊 → 戊在坎1宫 → 旬首宫位=1
        3. 值使门：坎1宫本位门=休门
        4. 时支宫位：甲子时遁戊 → 戊在坎1宫 → 时支宫位=1
        5. 人盘：值使门休门飞到坎1宫，其余门顺飞
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        xun_shou_palace = 1  # 甲子遁戊，戊在坎1宫
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "子", earth_plate, "阳遁")
        assert hour_zhi_palace == 1  # 排位=0，不走

        result = arrange_door_plate(1, "阳遁", xun_shou_palace, hour_zhi_palace)
        assert result[1] == "休门"
        assert result[2] == "死门"
        assert result[3] == "伤门"
        assert result[4] == "杜门"
        assert result[6] == "开门"
        assert result[7] == "惊门"
        assert result[8] == "生门"
        assert result[9] == "景门"

    def test_yang_dun_1_ju_bing_yin_shi(self):
        """阳遁1局，丙寅时完整流程

        1. 地盘：戊1/己2/庚3/辛4/壬5/癸6/丁7/丙8/乙9
        2. 旬首：甲子遁戊 → 旬首宫位=1 → 值使门=休门
        3. 时支宫位：丙寅排位=2，走2步(1→2→3) → 3宫
        4. 人盘：值使门休门飞到震3宫
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        hour_zhi_palace = calculate_hour_zhi_palace("丙", "寅", earth_plate, "阳遁")
        assert hour_zhi_palace == 3  # 排位=2，走2步(1→2→3)

        result = arrange_door_plate(1, "阳遁", 1, hour_zhi_palace)
        assert result[3] == "休门"  # 休门飞到3宫

    def test_yang_dun_1_ju_jia_xu_shi(self):
        """阳遁1局，甲戌时完整流程

        1. 地盘：戊1/己2/庚3/辛4/壬5/癸6/丁7/丙8/乙9
        2. 旬首：甲戌遁己 → 己在坤2宫 → 旬首宫位=2 → 值使门=死门
        3. 时支宫位：甲戌遁己 → 己在坤2宫 → 时支宫位=2
        4. 人盘：值使门死门飞到坤2宫，其余门顺飞
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        xun_shou_palace = 2  # 甲戌遁己，己在坤2宫
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "戌", earth_plate, "阳遁")
        assert hour_zhi_palace == 2  # 甲戌排位=0，不走

        result = arrange_door_plate(1, "阳遁", xun_shou_palace, hour_zhi_palace)
        assert result[2] == "死门"
        # 顺飞：伤门→3, 杜门→4, 开门→6, 惊门→7, 生门→8, 景门→9, 休门→1
        assert result[3] == "伤门"
        assert result[4] == "杜门"
        assert result[6] == "开门"
        assert result[7] == "惊门"
        assert result[8] == "生门"
        assert result[9] == "景门"
        assert result[1] == "休门"

    def test_yin_dun_9_ju_jia_zi_shi(self):
        """阴遁9局，甲子时完整流程

        1. 地盘：乙1/丙2/丁3/癸4/壬5/辛6/庚7/己8/戊9
        2. 旬首：甲子遁戊 → 戊在离9宫 → 旬首宫位=9 → 值使门=景门
        3. 时支宫位：甲子遁戊 → 戊在离9宫 → 时支宫位=9
        4. 人盘：值使门景门飞到离9宫，其余门逆飞
        """
        earth_plate = arrange_earth_plate(9, "阴遁")
        xun_shou_palace = 9  # 甲子遁戊，戊在离9宫
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "子", earth_plate, "阴遁")
        assert hour_zhi_palace == 9  # 排位=0，不走

        result = arrange_door_plate(9, "阴遁", xun_shou_palace, hour_zhi_palace)
        assert result[9] == "景门"
        # 阴遁逆飞：宫位序列9,8,7,6,4,3,2,1，从9(index=0)开始
        # 门序列从景门(index=7)开始：景门→9, 休门→8, 死门→7, 伤门→6, 杜门→4, 开门→3, 惊门→2, 生门→1
        assert result[8] == "休门"
        assert result[7] == "死门"
        assert result[6] == "伤门"
        assert result[4] == "杜门"
        assert result[3] == "开门"
        assert result[2] == "惊门"
        assert result[1] == "生门"


# ============================================================
# 旬首宫位≠时支宫位场景测试
# 旬内序数法下，值使门真正随时支移动，旬首宫位≠时支宫位是常态
# ============================================================


class TestArrangeDoorPlateDifferentPalaces:
    """测试 arrange_door_plate() 在旬首宫位≠时支宫位时的正确性"""

    def test_yang_dun_xun_shou_1_hour_zhi_3(self):
        """阳遁，旬首宫位1(休门)，时支宫位3 → 值使门休门飞到震3宫"""
        result = arrange_door_plate(1, "阳遁", 1, 3)
        assert result[3] == "休门"
        # 顺飞：死门→4, 伤门→6, 杜门→7, 开门→8, 惊门→9, 生门→1, 景门→2
        assert result[4] == "死门"
        assert result[6] == "伤门"
        assert result[7] == "杜门"
        assert result[8] == "开门"
        assert result[9] == "惊门"
        assert result[1] == "生门"
        assert result[2] == "景门"

    def test_yang_dun_xun_shou_6_hour_zhi_1(self):
        """阳遁，旬首宫位6(开门)，时支宫位1 → 值使门开门飞到坎1宫"""
        result = arrange_door_plate(1, "阳遁", 6, 1)
        assert result[1] == "开门"
        # 顺飞：惊门→2, 生门→3, 景门→4, 休门→6, 死门→7, 伤门→8, 杜门→9
        assert result[2] == "惊门"
        assert result[3] == "生门"
        assert result[4] == "景门"
        assert result[6] == "休门"
        assert result[7] == "死门"
        assert result[8] == "伤门"
        assert result[9] == "杜门"

    def test_yang_dun_xun_shou_9_hour_zhi_4(self):
        """阳遁，旬首宫位9(景门)，时支宫位4 → 值使门景门飞到巽4宫"""
        result = arrange_door_plate(1, "阳遁", 9, 4)
        assert result[4] == "景门"
        # 顺飞：休门→6, 死门→7, 伤门→8, 杜门→9, 开门→1, 惊门→2, 生门→3
        assert result[6] == "休门"
        assert result[7] == "死门"
        assert result[8] == "伤门"
        assert result[9] == "杜门"
        assert result[1] == "开门"
        assert result[2] == "惊门"
        assert result[3] == "生门"

    def test_yin_dun_xun_shou_1_hour_zhi_9(self):
        """阴遁，旬首宫位1(休门)，时支宫位9 → 值使门休门飞到离9宫"""
        result = arrange_door_plate(9, "阴遁", 1, 9)
        assert result[9] == "休门"
        # 阴遁逆飞：死门→8, 伤门→7, 杜门→6, 开门→4, 惊门→3, 生门→2, 景门→1
        assert result[8] == "死门"
        assert result[7] == "伤门"
        assert result[6] == "杜门"
        assert result[4] == "开门"
        assert result[3] == "惊门"
        assert result[2] == "生门"
        assert result[1] == "景门"


# ============================================================
# 🟡-3 补充：5宫边界场景测试
# ============================================================


class TestPalace5Boundary:
    """测试5宫（中宫）边界场景"""

    def test_yang_dun_1_jia_chen_xun_shou_ji_kun(self):
        """阳遁1局甲辰时（遁壬），壬在5宫 → 旬首寄坤2宫，值使门=死门"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "辰", earth_plate, "阳遁")
        # 甲辰属于甲辰旬，排位=0（旬首本身）
        # 旬首宫位寄2宫，排位=0不走步，时支宫位=2宫
        assert hour_zhi_palace == 2

        # 验证寄宫后人盘正确
        result = arrange_door_plate(1, "阳遁", 5, hour_zhi_palace)
        # 旬首5寄坤2宫，值使门=死门，飞到2宫
        assert result[2] == "死门"

    def test_yin_dun_9_jia_chen_xun_shou_ji_kun(self):
        """阴遁9局甲辰时（遁壬），壬在5宫 → 旬首寄坤2宫"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "辰", earth_plate, "阴遁")
        # 甲辰属于甲辰旬，排位=0（旬首本身）
        # 旬首宫位寄2宫，排位=0不走步，时支宫位=2宫
        assert hour_zhi_palace == 2

        # 验证寄宫后人盘正确
        result = arrange_door_plate(9, "阴遁", 5, hour_zhi_palace)
        # 旬首5寄坤2宫，值使门=死门，飞到2宫
        assert result[2] == "死门"

    def test_arrange_door_plate_rejects_hour_zhi_palace_5(self):
        """arrange_door_plate 拒绝 hour_zhi_palace=5（时支宫位不应为5）"""
        with pytest.raises(ValueError, match="时支宫位必须为1-9中除5的整数"):
            arrange_door_plate(1, "阳遁", 1, 5)

    def test_yang_dun_1_jia_chen_full_flow(self):
        """阳遁1局甲辰时完整流程（寄坤2宫）"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "辰", earth_plate, "阳遁")

        # 甲辰时：属于甲辰旬，排位=0，旬首宫位(寄2)→不走步→2宫
        assert hour_zhi_palace == 2
        result = arrange_door_plate(1, "阳遁", 5, hour_zhi_palace)
        # 验证人盘：值使门死门在2宫
        assert result[2] == "死门"

    def test_yin_dun_9_jia_chen_full_flow(self):
        """阴遁9局甲辰时完整流程（寄坤2宫）"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        hour_zhi_palace = calculate_hour_zhi_palace("甲", "辰", earth_plate, "阴遁")

        # 甲辰时：属于甲辰旬，排位=0，旬首宫位(寄2)→不走步→2宫
        assert hour_zhi_palace == 2
        result = arrange_door_plate(9, "阴遁", 5, hour_zhi_palace)
        assert result[2] == "死门"


# ============================================================
# 🟢-2 补充：跨模块值符/值使差异化测试
# ============================================================


class TestStarDoorDifference:
    """跨模块测试：验证值符随时干、值使随时支的差异化逻辑"""

    def test_yang_dun_1_yi_chou_star_vs_door(self):
        """阳遁1局乙丑时：天盘值符星随时干乙，人盘值使门随时支遁仪戊

        时干支乙丑属甲子旬，遁戊。
        - 天盘：值符星天蓬飞到时干乙所在宫位（乙在离9宫）
        - 人盘：值使门休门飞到时支遁仪戊所在宫位（戊在坎1宫）
        两者宫位不同，体现"值符随时干，值使随时支"的核心规则。
        """
        from qimen.star_plate import arrange_star_plate, get_zhi_fu_star
        from qimen.earth_plate import find_qi_yi_palace

        earth_plate = arrange_earth_plate(1, "阳遁")

        # 天盘：值符星随时干
        hour_gan_palace = find_qi_yi_palace("乙", earth_plate)  # 乙在离9宫
        zhi_fu_star = get_zhi_fu_star(1)  # 天蓬
        star_plate = arrange_star_plate(1, "阳遁", 1, hour_gan_palace)
        assert star_plate[hour_gan_palace] == zhi_fu_star  # 值符星在时干宫位

        # 人盘：值使门随时支宫位（旬内序数法）
        hour_zhi_palace = calculate_hour_zhi_palace("乙", "丑", earth_plate, "阳遁")  # 2宫
        zhi_shi_door = get_zhi_shi_door(1)  # 休门
        door_plate = arrange_door_plate(1, "阳遁", 1, hour_zhi_palace)
        assert door_plate[hour_zhi_palace] == zhi_shi_door  # 值使门在时支宫位

        # 核心验证：时干宫位 ≠ 时支宫位（值符随时干，值使随时支）
        assert hour_gan_palace == 9  # 乙在离9宫
        assert hour_zhi_palace == 2  # 乙丑排位=1，走1步(1→2)→2宫
        assert hour_gan_palace != hour_zhi_palace  # 值符与值使定位不同

    def test_yang_dun_1_bing_yin_star_vs_door(self):
        """阳遁1局丙寅时：天盘值符星在时干丙宫位，人盘值使门在时支遁仪宫位

        时干支丙寅属甲子旬，遁戊。
        - 时干丙在地盘的宫位：丙在艮8宫
        - 时支遁仪戊在地盘的宫位：戊在坎1宫
        """
        from qimen.star_plate import arrange_star_plate, get_zhi_fu_star
        from qimen.earth_plate import find_qi_yi_palace

        earth_plate = arrange_earth_plate(1, "阳遁")

        hour_gan_palace = find_qi_yi_palace("丙", earth_plate)  # 丙在艮8宫
        hour_zhi_palace = calculate_hour_zhi_palace("丙", "寅", earth_plate, "阳遁")  # 丙寅排位=2，走2步(1→2→3)→3宫

        # 值符星飞到时干宫位，值使门飞到时支遁仪宫位
        zhi_fu_star = get_zhi_fu_star(1)
        star_plate = arrange_star_plate(1, "阳遁", 1, hour_gan_palace)
        assert star_plate[hour_gan_palace] == zhi_fu_star

        zhi_shi_door = get_zhi_shi_door(1)
        door_plate = arrange_door_plate(1, "阳遁", 1, hour_zhi_palace)
        assert door_plate[hour_zhi_palace] == zhi_shi_door

        # 验证差异化
        assert hour_gan_palace == 8  # 丙在艮8宫
        assert hour_zhi_palace == 3  # 丙寅排位=2，走2步→3宫
