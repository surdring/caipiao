"""号码映射模块单元测试

验证映射规则与 requirements.md 验收标准 3.3-3.9 一致。

验收标准覆盖:
- AC-3.1: 方案A→每个号码独立不做映射
- AC-3.2: 方案B→双色球红球映射到金木水火土五组
- AC-3.3: 方案B双色球红球水组 = 01,06,11,16,21,26,31
- AC-3.4: 方案B双色球红球火组 = 02,07,12,17,22,27,32
- AC-3.5: 方案B双色球红球木组 = 03,08,13,18,23,28,33
- AC-3.6: 方案B双色球红球金组 = 04,09,14,19,24,29
- AC-3.7: 方案B双色球红球土组 = 05,10,15,20,25,30
- AC-3.8: 方案B大乐透前区扩展金组+34
- AC-3.9: 方案B大乐透前区扩展土组+35
"""

import pytest

from analysis.mapping import (
    map_numbers_scheme_a,
    map_numbers_scheme_b,
    get_wuxing_for_number,
    get_numbers_for_palace,
    get_palace_wuxing_map,
    get_wuxing_palace_map,
    get_all_wuxing_categories,
    SSQ_RED_WUXING_MAP,
    LOTTO_RED_WUXING_MAP,
    SSQ_BLUE_WUXING_MAP,
    LOTTO_BLUE_WUXING_MAP,
    PALACE_WUXING_MAP,
    WUXING_PALACE_MAP,
)


# ============================================================================
# AC-3.1: 方案A → 每个号码独立不做映射
# ============================================================================

class TestSchemeA:
    """方案A直接统计法测试"""

    def test_scheme_a_returns_same_numbers(self):
        """AC-3.1: 方案A保持号码独立，不做映射"""
        numbers = ["01", "05", "12", "18", "25", "33"]
        result = map_numbers_scheme_a(numbers)
        assert result == ["01", "05", "12", "18", "25", "33"]

    def test_scheme_a_empty_input(self):
        """方案A空输入返回空列表"""
        assert map_numbers_scheme_a([]) == []

    def test_scheme_a_single_number(self):
        """方案A单个号码原样返回"""
        assert map_numbers_scheme_a(["07"]) == ["07"]

    def test_scheme_a_returns_copy(self):
        """方案A返回新列表（非原列表引用）"""
        numbers = ["01", "02"]
        result = map_numbers_scheme_a(numbers)
        assert result == numbers
        assert result is not numbers


# ============================================================================
# AC-3.2~3.7: 方案B双色球红球河图五行映射
# ============================================================================

class TestSchemeBSSQRed:
    """方案B双色球红球河图五行映射测试"""

    def test_scheme_b_ssq_red_water(self):
        """AC-3.3: 双色球红球水组 = 01,06,11,16,21,26,31"""
        assert SSQ_RED_WUXING_MAP['水'] == ['01', '06', '11', '16', '21', '26', '31']

    def test_scheme_b_ssq_red_fire(self):
        """AC-3.4: 双色球红球火组 = 02,07,12,17,22,27,32"""
        assert SSQ_RED_WUXING_MAP['火'] == ['02', '07', '12', '17', '22', '27', '32']

    def test_scheme_b_ssq_red_wood(self):
        """AC-3.5: 双色球红球木组 = 03,08,13,18,23,28,33"""
        assert SSQ_RED_WUXING_MAP['木'] == ['03', '08', '13', '18', '23', '28', '33']

    def test_scheme_b_ssq_red_metal(self):
        """AC-3.6: 双色球红球金组 = 04,09,14,19,24,29"""
        assert SSQ_RED_WUXING_MAP['金'] == ['04', '09', '14', '19', '24', '29']

    def test_scheme_b_ssq_red_earth(self):
        """AC-3.7: 双色球红球土组 = 05,10,15,20,25,30"""
        assert SSQ_RED_WUXING_MAP['土'] == ['05', '10', '15', '20', '25', '30']

    def test_scheme_b_ssq_red_total_count(self):
        """双色球红球5组合计33个号码"""
        total = sum(len(v) for v in SSQ_RED_WUXING_MAP.values())
        assert total == 33

    def test_scheme_b_ssq_red_no_overlap(self):
        """双色球红球5组号码无重叠"""
        all_numbers = []
        for numbers in SSQ_RED_WUXING_MAP.values():
            all_numbers.extend(numbers)
        assert len(all_numbers) == len(set(all_numbers))

    def test_scheme_b_ssq_red_coverage(self):
        """双色球红球5组覆盖01-33全部号码"""
        all_numbers = set()
        for numbers in SSQ_RED_WUXING_MAP.values():
            all_numbers.update(numbers)
        expected = {str(i).zfill(2) for i in range(1, 34)}
        assert all_numbers == expected

    def test_scheme_b_ssq_red_mapping(self):
        """AC-3.2: 方案B将双色球红球映射到金木水火土五组"""
        numbers = ["01", "05", "12", "18", "25", "33"]
        result = map_numbers_scheme_b(numbers, 'ssq', 'red')
        assert result == ['水', '土', '火', '木', '土', '木']

    def test_scheme_b_ssq_red_five_categories(self):
        """方案B双色球红球恰好5个类别"""
        categories = set(map_numbers_scheme_b(
            [str(i).zfill(2) for i in range(1, 34)], 'ssq', 'red'
        ))
        assert categories == {'水', '火', '木', '金', '土'}


# ============================================================================
# AC-3.8~3.9: 方案B大乐透前区河图五行映射
# ============================================================================

class TestSchemeBLottoRed:
    """方案B大乐透前区河图五行映射测试"""

    def test_scheme_b_lotto_red_metal_extended(self):
        """AC-3.8: 大乐透前区扩展金组+34"""
        assert '34' in LOTTO_RED_WUXING_MAP['金']
        assert LOTTO_RED_WUXING_MAP['金'] == ['04', '09', '14', '19', '24', '29', '34']

    def test_scheme_b_lotto_red_earth_extended(self):
        """AC-3.9: 大乐透前区扩展土组+35"""
        assert '35' in LOTTO_RED_WUXING_MAP['土']
        assert LOTTO_RED_WUXING_MAP['土'] == ['05', '10', '15', '20', '25', '30', '35']

    def test_scheme_b_lotto_red_water_same_as_ssq(self):
        """大乐透前区水组与双色球相同"""
        assert LOTTO_RED_WUXING_MAP['水'] == SSQ_RED_WUXING_MAP['水']

    def test_scheme_b_lotto_red_fire_same_as_ssq(self):
        """大乐透前区火组与双色球相同"""
        assert LOTTO_RED_WUXING_MAP['火'] == SSQ_RED_WUXING_MAP['火']

    def test_scheme_b_lotto_red_wood_same_as_ssq(self):
        """大乐透前区木组与双色球相同"""
        assert LOTTO_RED_WUXING_MAP['木'] == SSQ_RED_WUXING_MAP['木']

    def test_scheme_b_lotto_red_total_count(self):
        """大乐透前区5组合计35个号码"""
        total = sum(len(v) for v in LOTTO_RED_WUXING_MAP.values())
        assert total == 35

    def test_scheme_b_lotto_red_coverage(self):
        """大乐透前区5组覆盖01-35全部号码"""
        all_numbers = set()
        for numbers in LOTTO_RED_WUXING_MAP.values():
            all_numbers.update(numbers)
        expected = {str(i).zfill(2) for i in range(1, 36)}
        assert all_numbers == expected

    def test_scheme_b_lotto_red_mapping(self):
        """方案B大乐透前区映射验证"""
        numbers = ["01", "05", "12", "34", "35"]
        result = map_numbers_scheme_b(numbers, 'lotto', 'red')
        assert result == ['水', '土', '火', '金', '土']


# ============================================================================
# 蓝球/后区河图五行映射
# ============================================================================

class TestSchemeBBlue:
    """方案B蓝球/后区河图五行映射测试"""

    def test_ssq_blue_water(self):
        """双色球蓝球水组 = 01,06,11,16"""
        assert SSQ_BLUE_WUXING_MAP['水'] == ['01', '06', '11', '16']

    def test_ssq_blue_fire(self):
        """双色球蓝球火组 = 02,07,12"""
        assert SSQ_BLUE_WUXING_MAP['火'] == ['02', '07', '12']

    def test_ssq_blue_wood(self):
        """双色球蓝球木组 = 03,08,13"""
        assert SSQ_BLUE_WUXING_MAP['木'] == ['03', '08', '13']

    def test_ssq_blue_metal(self):
        """双色球蓝球金组 = 04,09,14"""
        assert SSQ_BLUE_WUXING_MAP['金'] == ['04', '09', '14']

    def test_ssq_blue_earth(self):
        """双色球蓝球土组 = 05,10,15"""
        assert SSQ_BLUE_WUXING_MAP['土'] == ['05', '10', '15']

    def test_ssq_blue_total_count(self):
        """双色球蓝球5组合计16个号码"""
        total = sum(len(v) for v in SSQ_BLUE_WUXING_MAP.values())
        assert total == 16

    def test_ssq_blue_coverage(self):
        """双色球蓝球5组覆盖01-16全部号码"""
        all_numbers = set()
        for numbers in SSQ_BLUE_WUXING_MAP.values():
            all_numbers.update(numbers)
        expected = {str(i).zfill(2) for i in range(1, 17)}
        assert all_numbers == expected

    def test_lotto_blue_water(self):
        """大乐透后区水组 = 01,06,11"""
        assert LOTTO_BLUE_WUXING_MAP['水'] == ['01', '06', '11']

    def test_lotto_blue_fire(self):
        """大乐透后区火组 = 02,07,12"""
        assert LOTTO_BLUE_WUXING_MAP['火'] == ['02', '07', '12']

    def test_lotto_blue_wood(self):
        """大乐透后区木组 = 03,08"""
        assert LOTTO_BLUE_WUXING_MAP['木'] == ['03', '08']

    def test_lotto_blue_metal(self):
        """大乐透后区金组 = 04,09"""
        assert LOTTO_BLUE_WUXING_MAP['金'] == ['04', '09']

    def test_lotto_blue_earth(self):
        """大乐透后区土组 = 05,10"""
        assert LOTTO_BLUE_WUXING_MAP['土'] == ['05', '10']

    def test_lotto_blue_total_count(self):
        """大乐透后区5组合计12个号码"""
        total = sum(len(v) for v in LOTTO_BLUE_WUXING_MAP.values())
        assert total == 12

    def test_lotto_blue_coverage(self):
        """大乐透后区5组覆盖01-12全部号码"""
        all_numbers = set()
        for numbers in LOTTO_BLUE_WUXING_MAP.values():
            all_numbers.update(numbers)
        expected = {str(i).zfill(2) for i in range(1, 13)}
        assert all_numbers == expected

    def test_scheme_b_ssq_blue_mapping(self):
        """方案B双色球蓝球映射验证"""
        numbers = ["01", "07", "15"]
        result = map_numbers_scheme_b(numbers, 'ssq', 'blue')
        assert result == ['水', '火', '土']

    def test_scheme_b_lotto_blue_mapping(self):
        """方案B大乐透后区映射验证"""
        numbers = ["01", "07", "10"]
        result = map_numbers_scheme_b(numbers, 'lotto', 'blue')
        assert result == ['水', '火', '土']


# ============================================================================
# 九宫与号码对应关系
# ============================================================================

class TestPalaceNumberCorrespondence:
    """九宫与号码对应关系测试"""

    def test_palace_wuxing_map_completeness(self):
        """九宫五行映射覆盖1-9全部宫位"""
        assert set(PALACE_WUXING_MAP.keys()) == {1, 2, 3, 4, 5, 6, 7, 8, 9}

    def test_palace_wuxing_values(self):
        """九宫五行属性验证: 坎1水/坤2土/震3木/巽4木/中5土/乾6金/兑7金/艮8土/离9火"""
        assert PALACE_WUXING_MAP[1] == '水'
        assert PALACE_WUXING_MAP[2] == '土'
        assert PALACE_WUXING_MAP[3] == '木'
        assert PALACE_WUXING_MAP[4] == '木'
        assert PALACE_WUXING_MAP[5] == '土'
        assert PALACE_WUXING_MAP[6] == '金'
        assert PALACE_WUXING_MAP[7] == '金'
        assert PALACE_WUXING_MAP[8] == '土'
        assert PALACE_WUXING_MAP[9] == '火'

    def test_wuxing_palace_reverse_map(self):
        """五行→九宫反向映射验证"""
        assert WUXING_PALACE_MAP['水'] == [1]
        assert WUXING_PALACE_MAP['土'] == [2, 5, 8]
        assert WUXING_PALACE_MAP['木'] == [3, 4]
        assert WUXING_PALACE_MAP['金'] == [6, 7]
        assert WUXING_PALACE_MAP['火'] == [9]

    def test_palace1_water_numbers_ssq(self):
        """坎1宫(水)→双色球红球水行号码"""
        numbers = get_numbers_for_palace(1, 'ssq', 'red')
        assert numbers == ['01', '06', '11', '16', '21', '26', '31']

    def test_palace9_fire_numbers_ssq(self):
        """离9宫(火)→双色球红球火行号码"""
        numbers = get_numbers_for_palace(9, 'ssq', 'red')
        assert numbers == ['02', '07', '12', '17', '22', '27', '32']

    def test_palace6_metal_numbers_ssq(self):
        """乾6宫(金)→双色球红球金行号码"""
        numbers = get_numbers_for_palace(6, 'ssq', 'red')
        assert numbers == ['04', '09', '14', '19', '24', '29']

    def test_palace3_wood_numbers_ssq(self):
        """震3宫(木)→双色球红球木行号码"""
        numbers = get_numbers_for_palace(3, 'ssq', 'red')
        assert numbers == ['03', '08', '13', '18', '23', '28', '33']

    def test_palace2_earth_numbers_ssq(self):
        """坤2宫(土)→双色球红球土行号码"""
        numbers = get_numbers_for_palace(2, 'ssq', 'red')
        assert numbers == ['05', '10', '15', '20', '25', '30']

    def test_palace5_earth_same_as_palace2(self):
        """中5宫(土)与坤2宫(土)共享土行号码"""
        p2 = get_numbers_for_palace(2, 'ssq', 'red')
        p5 = get_numbers_for_palace(5, 'ssq', 'red')
        assert p2 == p5

    def test_palace8_earth_same_as_palace2(self):
        """艮8宫(土)与坤2宫(土)共享土行号码"""
        p2 = get_numbers_for_palace(2, 'ssq', 'red')
        p8 = get_numbers_for_palace(8, 'ssq', 'red')
        assert p2 == p8

    def test_palace4_wood_same_as_palace3(self):
        """巽4宫(木)与震3宫(木)共享木行号码"""
        p3 = get_numbers_for_palace(3, 'ssq', 'red')
        p4 = get_numbers_for_palace(4, 'ssq', 'red')
        assert p3 == p4

    def test_palace7_metal_same_as_palace6(self):
        """兑7宫(金)与乾6宫(金)共享金行号码"""
        p6 = get_numbers_for_palace(6, 'ssq', 'red')
        p7 = get_numbers_for_palace(7, 'ssq', 'red')
        assert p6 == p7

    def test_palace6_metal_numbers_lotto(self):
        """乾6宫(金)→大乐透前区金行号码（含34）"""
        numbers = get_numbers_for_palace(6, 'lotto', 'red')
        assert '34' in numbers
        assert numbers == ['04', '09', '14', '19', '24', '29', '34']

    def test_palace2_earth_numbers_lotto(self):
        """坤2宫(土)→大乐透前区土行号码（含35）"""
        numbers = get_numbers_for_palace(2, 'lotto', 'red')
        assert '35' in numbers
        assert numbers == ['05', '10', '15', '20', '25', '30', '35']

    def test_palace_invalid_raises(self):
        """无效宫位编号抛出异常"""
        with pytest.raises(ValueError, match="无效的宫位编号"):
            get_numbers_for_palace(0, 'ssq', 'red')

    def test_palace_invalid_10_raises(self):
        """宫位编号10超出范围抛出异常"""
        with pytest.raises(ValueError, match="无效的宫位编号"):
            get_numbers_for_palace(10, 'ssq', 'red')


# ============================================================================
# 辅助函数测试
# ============================================================================

class TestHelperFunctions:
    """辅助函数测试"""

    def test_get_wuxing_for_number_ssq_red(self):
        """查询单号码五行属性（双色球红球）"""
        assert get_wuxing_for_number('01', 'ssq', 'red') == '水'
        assert get_wuxing_for_number('33', 'ssq', 'red') == '木'
        assert get_wuxing_for_number('29', 'ssq', 'red') == '金'

    def test_get_wuxing_for_number_ssq_blue(self):
        """查询单号码五行属性（双色球蓝球）"""
        assert get_wuxing_for_number('16', 'ssq', 'blue') == '水'
        assert get_wuxing_for_number('15', 'ssq', 'blue') == '土'

    def test_get_wuxing_for_number_lotto_red(self):
        """查询单号码五行属性（大乐透前区）"""
        assert get_wuxing_for_number('34', 'lotto', 'red') == '金'
        assert get_wuxing_for_number('35', 'lotto', 'red') == '土'

    def test_get_wuxing_for_number_out_of_range(self):
        """号码不在映射范围内返回'未知'"""
        assert get_wuxing_for_number('99', 'ssq', 'red') == '未知'

    def test_get_palace_wuxing_map(self):
        """获取九宫五行映射"""
        m = get_palace_wuxing_map()
        assert m[1] == '水'
        assert len(m) == 9

    def test_get_wuxing_palace_map(self):
        """获取五行九宫反向映射"""
        m = get_wuxing_palace_map()
        assert m['土'] == [2, 5, 8]
        assert len(m) == 5

    def test_get_all_wuxing_categories(self):
        """获取所有五行类别"""
        cats = get_all_wuxing_categories()
        assert cats == ['水', '火', '木', '金', '土']

    def test_invalid_lottery_type_raises(self):
        """无效彩种类型抛出异常"""
        with pytest.raises(ValueError, match="无效的彩种/号码类型组合"):
            map_numbers_scheme_b(["01"], 'invalid', 'red')

    def test_invalid_number_type_raises(self):
        """无效号码类型抛出异常"""
        with pytest.raises(ValueError, match="无效的彩种/号码类型组合"):
            map_numbers_scheme_b(["01"], 'ssq', 'green')

    def test_scheme_b_out_of_range_number(self):
        """方案B映射范围外号码标记为'未知'"""
        result = map_numbers_scheme_b(["99"], 'ssq', 'red')
        assert result == ['未知']

    def test_scheme_b_mixed_valid_invalid(self):
        """方案B混合有效和无效号码"""
        result = map_numbers_scheme_b(["01", "99", "33"], 'ssq', 'red')
        assert result == ['水', '未知', '木']


# ============================================================================
# 映射规则一致性验证
# ============================================================================

class TestMappingConsistency:
    """映射规则一致性验证"""

    def test_ssq_blue_subset_of_ssq_red(self):
        """双色球蓝球号码是红球号码的子集（01-16 ⊂ 01-33）"""
        red_all = set()
        for numbers in SSQ_RED_WUXING_MAP.values():
            red_all.update(numbers)
        blue_all = set()
        for numbers in SSQ_BLUE_WUXING_MAP.values():
            blue_all.update(numbers)
        assert blue_all.issubset(red_all)

    def test_lotto_blue_subset_of_lotto_red(self):
        """大乐透后区号码是前区号码的子集（01-12 ⊂ 01-35）"""
        red_all = set()
        for numbers in LOTTO_RED_WUXING_MAP.values():
            red_all.update(numbers)
        blue_all = set()
        for numbers in LOTTO_BLUE_WUXING_MAP.values():
            blue_all.update(numbers)
        assert blue_all.issubset(red_all)

    def test_same_wuxing_same_category_blue_vs_red(self):
        """同一号码在红球和蓝球映射中五行属性一致"""
        # 双色球01-16范围内号码，红球和蓝球映射应一致
        for wuxing, blue_numbers in SSQ_BLUE_WUXING_MAP.items():
            for num in blue_numbers:
                red_wuxing = get_wuxing_for_number(num, 'ssq', 'red')
                assert red_wuxing == wuxing, (
                    f"号码{num}在双色球红球映射为{red_wuxing}，"
                    f"蓝球映射为{wuxing}，不一致"
                )

    def test_lotto_1_12_consistent_with_lotto_red(self):
        """大乐透01-12范围内后区与前区五行属性一致"""
        for wuxing, blue_numbers in LOTTO_BLUE_WUXING_MAP.items():
            for num in blue_numbers:
                red_wuxing = get_wuxing_for_number(num, 'lotto', 'red')
                assert red_wuxing == wuxing, (
                    f"号码{num}在大乐透前区映射为{red_wuxing}，"
                    f"后区映射为{wuxing}，不一致"
                )

    def test_ht_pattern_consistency(self):
        """河图数理规律验证：尾数1,6属水/2,7属火/3,8属木/4,9属金/5,0属土"""
        tail_wuxing = {'1': '水', '6': '水', '2': '火', '7': '火',
                       '3': '木', '8': '木', '4': '金', '9': '金',
                       '5': '土', '0': '土'}
        for num in [str(i).zfill(2) for i in range(1, 34)]:
            expected = tail_wuxing[num[1]]
            actual = get_wuxing_for_number(num, 'ssq', 'red')
            assert actual == expected, (
                f"号码{num}尾数{num[1]}应为{expected}，实际为{actual}"
            )
