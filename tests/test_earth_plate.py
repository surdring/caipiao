"""
地盘三奇六仪模块单元测试

测试 arrange_earth_plate() 和 arrange_earth_plate_with_jikun() 函数的正确性。
验证阳遁1局、阴遁9局地盘排列符合 requirements.md 验收标准。
"""

import pytest
from qimen.earth_plate import (
    arrange_earth_plate,
    arrange_earth_plate_with_jikun,
    get_qi_yi_sequence,
    get_palace_sequence,
    get_palace_name,
    find_qi_yi_palace,
    PALACE_MAP,
    _QI_YI_SEQUENCE,
    _YANG_DUN_SEQUENCE,
    _YIN_DUN_SEQUENCE,
)


class TestGetQiYiSequence:
    """测试 get_qi_yi_sequence() 函数"""

    def test_returns_correct_sequence(self):
        """返回正确的三奇六仪顺序"""
        expected = ["戊", "己", "庚", "辛", "壬", "癸", "乙", "丙", "丁"]
        assert get_qi_yi_sequence() == expected

    def test_returns_copy(self):
        """返回的是副本，修改不影响原数据"""
        seq1 = get_qi_yi_sequence()
        seq1[0] = "X"
        seq2 = get_qi_yi_sequence()
        assert seq2[0] == "戊"  # 原数据未被修改


class TestGetPalaceSequence:
    """测试 get_palace_sequence() 函数"""

    def test_yang_dun_sequence(self):
        """阳遁返回顺布顺序 1→9"""
        assert get_palace_sequence("阳遁") == [1, 2, 3, 4, 5, 6, 7, 8, 9]

    def test_yin_dun_sequence(self):
        """阴遁返回逆布顺序 9→1"""
        assert get_palace_sequence("阴遁") == [9, 8, 7, 6, 5, 4, 3, 2, 1]

    def test_invalid_dun_type_raises(self):
        """无效遁法类型抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的遁法类型"):
            get_palace_sequence("阳")  # 不完整
        with pytest.raises(ValueError, match="无效的遁法类型"):
            get_palace_sequence("阴遁 ")  # 带空格
        with pytest.raises(ValueError, match="无效的遁法类型"):
            get_palace_sequence("")  # 空字符串
        with pytest.raises(ValueError, match="无效的遁法类型"):
            get_palace_sequence("invalid")  # 完全无效


class TestArrangeEarthPlate:
    """测试 arrange_earth_plate() 函数 - 核心功能"""

    def test_yang_dun_1_ju(self):
        """阳遁1局地盘排列验证 - AC-1.11

        期望结果（六仪顺布，三奇逆布）：
        坎1(戊)、坤2(己)、震3(庚)、巽4(辛)、中5(壬)、乾6(癸)、兑7(丁)、艮8(丙)、离9(乙)
        """
        result = arrange_earth_plate(1, "阳遁")
        expected = {
            1: "戊", 2: "己", 3: "庚", 4: "辛",
            5: "壬", 6: "癸", 7: "丁", 8: "丙", 9: "乙"
        }
        assert result == expected

    def test_yang_dun_1_ju_winter_solstice(self):
        """阳遁1局（冬至上元）地盘排列验证"""
        result = arrange_earth_plate(1, "阳遁")
        # 冬至阳遁1局是典型阳遁局
        assert result[1] == "戊"  # 戊从局数宫起
        assert result[2] == "己"  # 六仪顺布
        assert result[9] == "乙"  # 三奇逆布，乙在最高宫

    def test_yin_dun_9_ju(self):
        """阴遁9局地盘排列验证 - AC-1.12

        期望结果（六仪逆布，三奇顺布）：
        离9(戊)、艮8(己)、兑7(庚)、乾6(辛)、中5(壬)、巽4(癸)、坎1(乙)、坤2(丙)、震3(丁)
        """
        result = arrange_earth_plate(9, "阴遁")
        expected = {
            9: "戊", 8: "己", 7: "庚", 6: "辛",
            5: "壬", 4: "癸", 1: "乙", 2: "丙", 3: "丁"
        }
        assert result == expected

    def test_yin_dun_9_ju_summer_solstice(self):
        """阴遁9局（夏至上元）地盘排列验证"""
        result = arrange_earth_plate(9, "阴遁")
        # 夏至阴遁9局是典型阴遁局
        assert result[9] == "戊"  # 戊从局数宫起
        assert result[8] == "己"  # 六仪逆布
        assert result[3] == "丁"  # 三奇顺布，丁在最高宫

    def test_all_yang_dun_ju_numbers(self):
        """阳遁1-9局全覆盖测试"""
        # 阳遁1局：戊从坎1起，六仪顺布，三奇逆布
        result_1 = arrange_earth_plate(1, "阳遁")
        assert result_1[1] == "戊"

        # 阳遁5局：戊从中5起，六仪顺布5→6→7→8→9→1，三奇逆布4→3→2
        result_5 = arrange_earth_plate(5, "阳遁")
        assert result_5[5] == "戊"
        assert result_5[6] == "己"
        assert result_5[1] == "癸"  # 六仪第6个
        assert result_5[4] == "乙"  # 三奇逆布，乙在最高宫4

        # 阳遁9局：戊从离9起，六仪顺布9→1→2→3→4→5，三奇逆布8→7→6
        result_9 = arrange_earth_plate(9, "阳遁")
        assert result_9[9] == "戊"
        assert result_9[1] == "己"  # 六仪顺布到1宫

    def test_all_yin_dun_ju_numbers(self):
        """阴遁1-9局全覆盖测试"""
        # 阴遁1局：戊从坎1起，六仪逆布1→9→8→7→6→5，三奇顺布2→3→4
        result_1 = arrange_earth_plate(1, "阴遁")
        assert result_1[1] == "戊"
        assert result_1[9] == "己"  # 六仪逆布先到9宫

        # 阴遁5局：戊从中5起，六仪逆布5→4→3→2→1→9，三奇顺布6→7→8
        result_5 = arrange_earth_plate(5, "阴遁")
        assert result_5[5] == "戊"
        assert result_5[4] == "己"
        assert result_5[6] == "乙"  # 三奇顺布，乙在最低宫6
        assert result_5[8] == "丁"  # 三奇顺布，丁在最高宫8

        # 阴遁9局：戊从离9起，六仪逆布9→8→7→6→5→4，三奇顺布1→2→3
        result_9 = arrange_earth_plate(9, "阴遁")
        assert result_9[9] == "戊"
        assert result_9[8] == "己"

    def test_invalid_ju_number_zero(self):
        """局数0无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_earth_plate(0, "阳遁")

    def test_invalid_ju_number_ten(self):
        """局数10无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_earth_plate(10, "阳遁")

    def test_invalid_ju_number_negative(self):
        """局数负数无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_earth_plate(-1, "阳遁")

    def test_invalid_ju_number_float(self):
        """局数非整数无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_earth_plate(1.5, "阳遁")

    def test_invalid_ju_number_string(self):
        """局数字符串无效"""
        with pytest.raises(ValueError, match="局数必须为1-9的整数"):
            arrange_earth_plate("1", "阳遁")

    def test_invalid_dun_type_empty(self):
        """遁法类型空字符串无效"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_earth_plate(1, "")

    def test_invalid_dun_type_typo(self):
        """遁法类型错别字无效"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_earth_plate(1, "阳盾")
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_earth_plate(1, "阴盾")

    def test_invalid_dun_type_partial(self):
        """遁法类型不完整无效"""
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_earth_plate(1, "阳")
        with pytest.raises(ValueError, match="遁法类型必须为'阳遁'或'阴遁'"):
            arrange_earth_plate(1, "阴遁 ")


class TestGetPalaceName:
    """测试 get_palace_name() 函数"""

    def test_all_palace_names(self):
        """所有宫位名称正确"""
        assert get_palace_name(1) == "坎"
        assert get_palace_name(2) == "坤"
        assert get_palace_name(3) == "震"
        assert get_palace_name(4) == "巽"
        assert get_palace_name(5) == "中"
        assert get_palace_name(6) == "乾"
        assert get_palace_name(7) == "兑"
        assert get_palace_name(8) == "艮"
        assert get_palace_name(9) == "离"

    def test_invalid_palace_zero(self):
        """宫位0无效"""
        with pytest.raises(ValueError, match="无效的宫位编号"):
            get_palace_name(0)

    def test_invalid_palace_ten(self):
        """宫位10无效"""
        with pytest.raises(ValueError, match="无效的宫位编号"):
            get_palace_name(10)

    def test_invalid_palace_negative(self):
        """宫位负数无效"""
        with pytest.raises(ValueError, match="无效的宫位编号"):
            get_palace_name(-1)


class TestFindQiYiPalace:
    """测试 find_qi_yi_palace() 函数"""

    def test_find_existing_qi_yi(self):
        """查找存在的三奇六仪"""
        earth_plate = {1: "戊", 2: "己", 3: "庚"}
        assert find_qi_yi_palace("戊", earth_plate) == 1
        assert find_qi_yi_palace("己", earth_plate) == 2
        assert find_qi_yi_palace("庚", earth_plate) == 3

    def test_find_nonexistent_qi_yi_raises(self):
        """查找不存在的三奇六仪抛出异常"""
        earth_plate = {1: "戊", 2: "己"}
        with pytest.raises(ValueError, match="地盘中未找到三奇六仪"):
            find_qi_yi_palace("壬", earth_plate)

    def test_find_qi_yi_yang_dun_1(self):
        """阳遁1局查找各三奇六仪位置（六仪顺布，三奇逆布）"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        assert find_qi_yi_palace("戊", earth_plate) == 1
        assert find_qi_yi_palace("己", earth_plate) == 2
        assert find_qi_yi_palace("庚", earth_plate) == 3
        assert find_qi_yi_palace("辛", earth_plate) == 4
        assert find_qi_yi_palace("壬", earth_plate) == 5
        assert find_qi_yi_palace("癸", earth_plate) == 6
        assert find_qi_yi_palace("乙", earth_plate) == 9  # 三奇逆布
        assert find_qi_yi_palace("丙", earth_plate) == 8
        assert find_qi_yi_palace("丁", earth_plate) == 7

    def test_find_qi_yi_yin_dun_9(self):
        """阴遁9局查找各三奇六仪位置（六仪逆布，三奇顺布）"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        assert find_qi_yi_palace("戊", earth_plate) == 9
        assert find_qi_yi_palace("己", earth_plate) == 8
        assert find_qi_yi_palace("庚", earth_plate) == 7
        assert find_qi_yi_palace("辛", earth_plate) == 6
        assert find_qi_yi_palace("壬", earth_plate) == 5
        assert find_qi_yi_palace("癸", earth_plate) == 4
        assert find_qi_yi_palace("乙", earth_plate) == 1  # 三奇顺布
        assert find_qi_yi_palace("丙", earth_plate) == 2
        assert find_qi_yi_palace("丁", earth_plate) == 3


class TestArrangeEarthPlateWithJikun:
    """测试 arrange_earth_plate_with_jikun() 函数 - 寄宫逻辑"""

    def test_jikun_yang_dun_1(self):
        """阳遁1局中5宫寄坤2宫标注（六仪顺布，三奇逆布）"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        result = arrange_earth_plate_with_jikun(earth_plate)
        # 阳遁1局：中5宫是壬，坤2宫是己
        assert result[2] == "己（寄壬）"
        assert result[5] == "壬"  # 中5宫不变
        # 其他宫不变
        assert result[1] == "戊"

    def test_jikun_yin_dun_9(self):
        """阴遁9局中5宫寄坤2宫标注（六仪逆布，三奇顺布）"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        result = arrange_earth_plate_with_jikun(earth_plate)
        # 阴遁9局：中5宫是壬，坤2宫是丙
        assert result[2] == "丙（寄壬）"
        assert result[5] == "壬"

    def test_jikun_palace_5_missing(self):
        """中5宫不存在时不添加寄宫标注"""
        earth_plate = {1: "戊", 2: "己"}  # 缺少5宫
        result = arrange_earth_plate_with_jikun(earth_plate)
        assert result[2] == "己"  # 无寄宫标注

    def test_jikun_palace_2_missing(self):
        """坤2宫不存在时不添加寄宫标注"""
        earth_plate = {1: "戊", 5: "壬"}  # 缺少2宫
        result = arrange_earth_plate_with_jikun(earth_plate)
        assert 2 not in result

    def test_jikun_returns_copy(self):
        """返回的是副本，不修改原数据"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        original_kun = earth_plate[2]
        arrange_earth_plate_with_jikun(earth_plate)
        assert earth_plate[2] == original_kun  # 原数据未被修改


class TestConstants:
    """测试模块常量"""

    def test_palace_map_complete(self):
        """PALACE_MAP 包含所有9个宫位"""
        assert len(PALACE_MAP) == 9
        assert set(PALACE_MAP.keys()) == {1, 2, 3, 4, 5, 6, 7, 8, 9}

    def test_qi_yi_sequence_length(self):
        """三奇六仪序列长度为9"""
        assert len(_QI_YI_SEQUENCE) == 9

    def test_qi_yi_sequence_content(self):
        """三奇六仪序列内容正确"""
        expected = ["戊", "己", "庚", "辛", "壬", "癸", "乙", "丙", "丁"]
        assert _QI_YI_SEQUENCE == expected

    def test_yang_dun_sequence(self):
        """阳遁九宫顺序正确"""
        assert _YANG_DUN_SEQUENCE == [1, 2, 3, 4, 5, 6, 7, 8, 9]

    def test_yin_dun_sequence(self):
        """阴遁九宫顺序正确"""
        assert _YIN_DUN_SEQUENCE == [9, 8, 7, 6, 5, 4, 3, 2, 1]
