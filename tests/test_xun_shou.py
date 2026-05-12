"""
旬首计算模块单元测试

测试 calculate_xun_shou()、get_xun_shou_qi_yi()、get_xun_shou_palace() 函数的正确性。
验证六甲旬首遁仪映射和 AC-1.13 验收标准。
"""

import pytest
from qimen.xun_shou import (
    calculate_xun_shou,
    get_xun_shou_qi_yi,
    get_xun_shou_palace,
    XUN_SHOU_DUN_YI_MAP,
    XUN_SHOU_LIST,
    # 导入私有成员用于常量验证和测试数据构造，
    # Python 私有约定是软性的，测试模块访问内部常量是常见做法
    _TIAN_GAN,
    _DI_ZHI,
    _ZHI_TO_XUN_SHOU,
)
from qimen.earth_plate import arrange_earth_plate


# ============================================================
# 常量验证
# ============================================================
class TestXunShouConstants:
    """测试旬首模块常量"""

    def test_dun_yi_map_six_entries(self):
        """遁仪映射包含6个条目"""
        assert len(XUN_SHOU_DUN_YI_MAP) == 6

    def test_dun_yi_map_content(self):
        """遁仪映射内容正确：甲子遁戊、甲戌遁己、甲申遁庚、甲午遁辛、甲辰遁壬、甲寅遁癸"""
        expected = {
            "甲子": "戊",
            "甲戌": "己",
            "甲申": "庚",
            "甲午": "辛",
            "甲辰": "壬",
            "甲寅": "癸",
        }
        assert XUN_SHOU_DUN_YI_MAP == expected

    def test_dun_yi_values_are_liuyi(self):
        """遁仪值均为六仪（戊己庚辛壬癸），不含三奇（乙丙丁）"""
        liuyi = {"戊", "己", "庚", "辛", "壬", "癸"}
        sanqi = {"乙", "丙", "丁"}
        for xun_shou, qi_yi in XUN_SHOU_DUN_YI_MAP.items():
            assert qi_yi in liuyi, f"{xun_shou}遁{qi_yi}不是六仪"
            assert qi_yi not in sanqi, f"{xun_shou}遁{qi_yi}是三奇，不应为遁仪"

    def test_xun_shou_list_order(self):
        """六甲旬首按六十甲子顺序排列"""
        assert XUN_SHOU_LIST == ["甲子", "甲戌", "甲申", "甲午", "甲辰", "甲寅"]

    def test_zhi_to_xun_shou_mapping(self):
        """地支到旬首的反向映射正确"""
        assert _ZHI_TO_XUN_SHOU == {
            "子": "甲子",
            "戌": "甲戌",
            "申": "甲申",
            "午": "甲午",
            "辰": "甲辰",
            "寅": "甲寅",
        }


# ============================================================
# calculate_xun_shou() 测试
# ============================================================
class TestCalculateXunShou:
    """测试 calculate_xun_shou() 函数"""

    def test_jia_zi_xun_shou(self):
        """甲子旬：甲子→癸酉，时干支甲子→旬首甲子"""
        gan, zhi = calculate_xun_shou("甲", "子")
        assert gan == "甲"
        assert zhi == "子"

    def test_jia_zi_xun_mid(self):
        """甲子旬：丙寅（序号2）→旬首甲子"""
        gan, zhi = calculate_xun_shou("丙", "寅")
        assert gan == "甲"
        assert zhi == "子"

    def test_jia_zi_xun_end(self):
        """甲子旬：癸酉（序号9）→旬首甲子"""
        gan, zhi = calculate_xun_shou("癸", "酉")
        assert gan == "甲"
        assert zhi == "子"

    def test_jia_xu_xun_shou(self):
        """甲戌旬：甲戌（序号10）→旬首甲戌"""
        gan, zhi = calculate_xun_shou("甲", "戌")
        assert gan == "甲"
        assert zhi == "戌"

    def test_jia_xu_xun_mid(self):
        """甲戌旬：丁丑（序号13）→旬首甲戌"""
        gan, zhi = calculate_xun_shou("丁", "丑")
        assert gan == "甲"
        assert zhi == "戌"

    def test_jia_xu_xun_end(self):
        """甲戌旬：癸未（序号19）→旬首甲戌"""
        gan, zhi = calculate_xun_shou("癸", "未")
        assert gan == "甲"
        assert zhi == "戌"

    def test_jia_shen_xun(self):
        """甲申旬：甲申→癸午，时干支甲申→旬首甲申"""
        gan, zhi = calculate_xun_shou("甲", "申")
        assert gan == "甲"
        assert zhi == "申"

    def test_jia_shen_xun_mid(self):
        """甲申旬：壬辰（序号28）→旬首甲申"""
        gan, zhi = calculate_xun_shou("壬", "辰")
        assert gan == "甲"
        assert zhi == "申"

    def test_jia_wu_xun(self):
        """甲午旬：甲午→癸巳，时干支甲午→旬首甲午"""
        gan, zhi = calculate_xun_shou("甲", "午")
        assert gan == "甲"
        assert zhi == "午"

    def test_jia_chen_xun(self):
        """甲辰旬：甲辰→癸卯，时干支甲辰→旬首甲辰"""
        gan, zhi = calculate_xun_shou("甲", "辰")
        assert gan == "甲"
        assert zhi == "辰"

    def test_jia_yin_xun(self):
        """甲寅旬：甲寅→癸亥，时干支甲寅→旬首甲寅"""
        gan, zhi = calculate_xun_shou("甲", "寅")
        assert gan == "甲"
        assert zhi == "寅"

    def test_jia_yin_xun_end(self):
        """甲寅旬末尾：癸亥（序号59）→旬首甲寅"""
        gan, zhi = calculate_xun_shou("癸", "亥")
        assert gan == "甲"
        assert zhi == "寅"

    def test_hai_shi_ding_hai(self):
        """丁亥时→旬首甲申（丁亥在甲申旬，序号23）"""
        gan, zhi = calculate_xun_shou("丁", "亥")
        assert gan == "甲"
        assert zhi == "申"

    def test_all_sixty_ganzhi(self):
        """六十甲子全覆盖：遍历所有天干地支组合，跳过奇偶不匹配的无效组合"""
        xun_shou_zhi_list = ["子", "戌", "申", "午", "辰", "寅"]
        for gan_idx, gan in enumerate(_TIAN_GAN):
            for zhi_idx, zhi in enumerate(_DI_ZHI):
                # 跳过奇偶不匹配的干支（六十甲子中不存在，如甲丑、乙子等）
                if gan_idx % 2 != zhi_idx % 2:
                    continue
                result_gan, result_zhi = calculate_xun_shou(gan, zhi)
                assert result_gan == "甲"
                # 计算该干支的六十甲子序号以确定所属旬
                ganzhi_idx = (6 * gan_idx - 5 * zhi_idx) % 60
                expected_zhi = xun_shou_zhi_list[ganzhi_idx // 10]
                assert result_zhi == expected_zhi, (
                    f"干支{gan}{zhi}(序号{ganzhi_idx})应属甲{expected_zhi}旬，"
                    f"但返回甲{result_zhi}旬"
                )

    def test_invalid_gan_raises(self):
        """无效天干抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的天干"):
            calculate_xun_shou("X", "子")

    def test_invalid_zhi_raises(self):
        """无效地支抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的地支"):
            calculate_xun_shou("甲", "X")

    def test_empty_gan_raises(self):
        """空天干抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的天干"):
            calculate_xun_shou("", "子")

    def test_empty_zhi_raises(self):
        """空地支抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的地支"):
            calculate_xun_shou("甲", "")


# ============================================================
# get_xun_shou_qi_yi() 测试
# ============================================================
class TestGetXunShouQiYi:
    """测试 get_xun_shou_qi_yi() 函数"""

    def test_jia_zi_dun_wu(self):
        """甲子遁戊"""
        assert get_xun_shou_qi_yi("子") == "戊"

    def test_jia_xu_dun_ji(self):
        """甲戌遁己"""
        assert get_xun_shou_qi_yi("戌") == "己"

    def test_jia_shen_dun_geng(self):
        """甲申遁庚"""
        assert get_xun_shou_qi_yi("申") == "庚"

    def test_jia_wu_dun_xin(self):
        """甲午遁辛"""
        assert get_xun_shou_qi_yi("午") == "辛"

    def test_jia_chen_dun_ren(self):
        """甲辰遁壬"""
        assert get_xun_shou_qi_yi("辰") == "壬"

    def test_jia_yin_dun_gui(self):
        """甲寅遁癸"""
        assert get_xun_shou_qi_yi("寅") == "癸"

    def test_all_six_xun_shou_qi_yi(self):
        """六甲旬首遁仪映射全覆盖验证"""
        expected = {"子": "戊", "戌": "己", "申": "庚", "午": "辛", "辰": "壬", "寅": "癸"}
        for zhi, qi_yi in expected.items():
            assert get_xun_shou_qi_yi(zhi) == qi_yi

    def test_invalid_zhi_raises(self):
        """非旬首地支抛出 ValueError"""
        for zhi in ["丑", "卯", "巳", "未", "酉", "亥"]:
            with pytest.raises(ValueError, match="无效的旬首地支"):
                get_xun_shou_qi_yi(zhi)

    def test_empty_zhi_raises(self):
        """空地支抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的旬首地支"):
            get_xun_shou_qi_yi("")


# ============================================================
# get_xun_shou_palace() 测试
# ============================================================
class TestGetXunShouPalace:
    """测试 get_xun_shou_palace() 函数"""

    def test_ac_1_13_jia_zi_yang_dun_1(self):
        """AC-1.13: 甲子旬首→遁戊→宫位为地盘戊所在宫

        阳遁1局地盘：坎1(戊)、坤2(己)、震3(庚)、巽4(辛)、中5(壬)、乾6(癸)、兑7(丁)、艮8(丙)、离9(乙)
        甲子遁戊，地盘戊在坎1宫 → 旬首宫位=1
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "子", earth_plate)
        assert palace == 1

    def test_jia_xu_yang_dun_1(self):
        """甲戌旬首→遁己→阳遁1局地盘己在坤2宫→旬首宫位=2"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "戌", earth_plate)
        assert palace == 2

    def test_jia_shen_yang_dun_1(self):
        """甲申旬首→遁庚→阳遁1局地盘庚在震3宫→旬首宫位=3"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "申", earth_plate)
        assert palace == 3

    def test_jia_wu_yang_dun_1(self):
        """甲午旬首→遁辛→阳遁1局地盘辛在巽4宫→旬首宫位=4"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "午", earth_plate)
        assert palace == 4

    def test_jia_chen_yang_dun_1(self):
        """甲辰旬首→遁壬→阳遁1局地盘壬在中5宫→旬首宫位=5"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "辰", earth_plate)
        assert palace == 5

    def test_jia_yin_yang_dun_1(self):
        """甲寅旬首→遁癸→阳遁1局地盘癸在乾6宫→旬首宫位=6"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        palace = get_xun_shou_palace("甲", "寅", earth_plate)
        assert palace == 6

    def test_jia_zi_yin_dun_9(self):
        """甲子旬首→遁戊→阴遁9局地盘戊在离9宫→旬首宫位=9"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "子", earth_plate)
        assert palace == 9

    def test_jia_xu_yin_dun_9(self):
        """甲戌旬首→遁己→阴遁9局地盘己在艮8宫→旬首宫位=8"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "戌", earth_plate)
        assert palace == 8

    def test_jia_shen_yin_dun_9(self):
        """甲申旬首→遁庚→阴遁9局地盘庚在兑7宫→旬首宫位=7"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "申", earth_plate)
        assert palace == 7

    def test_jia_wu_yin_dun_9(self):
        """甲午旬首→遁辛→阴遁9局地盘辛在乾6宫→旬首宫位=6"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "午", earth_plate)
        assert palace == 6

    def test_jia_chen_yin_dun_9(self):
        """甲辰旬首→遁壬→阴遁9局地盘壬在中5宫→旬首宫位=5"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "辰", earth_plate)
        assert palace == 5

    def test_jia_yin_yin_dun_9(self):
        """甲寅旬首→遁癸→阴遁9局地盘癸在巽4宫→旬首宫位=4"""
        earth_plate = arrange_earth_plate(9, "阴遁")
        palace = get_xun_shou_palace("甲", "寅", earth_plate)
        assert palace == 4

    def test_yang_dun_5_ju_jia_zi(self):
        """阳遁5局甲子旬首→遁戊→地盘戊在中5宫→旬首宫位=5"""
        earth_plate = arrange_earth_plate(5, "阳遁")
        palace = get_xun_shou_palace("甲", "子", earth_plate)
        assert palace == 5

    def test_yang_dun_9_ju_jia_zi(self):
        """阳遁9局甲子旬首→遁戊→地盘戊在离9宫→旬首宫位=9"""
        earth_plate = arrange_earth_plate(9, "阳遁")
        palace = get_xun_shou_palace("甲", "子", earth_plate)
        assert palace == 9

    def test_invalid_xun_shou_zhi_raises(self):
        """非旬首地支抛出 ValueError"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        with pytest.raises(ValueError, match="无效的旬首地支"):
            get_xun_shou_palace("甲", "丑", earth_plate)

    def test_invalid_xun_shou_gan_raises(self):
        """旬首天干非'甲'抛出 ValueError"""
        earth_plate = arrange_earth_plate(1, "阳遁")
        with pytest.raises(ValueError, match="旬首天干必须为'甲'"):
            get_xun_shou_palace("乙", "子", earth_plate)

    def test_all_xun_shou_yang_dun_1(self):
        """阳遁1局所有六甲旬首宫位验证

        阳遁1局地盘：1(戊) 2(己) 3(庚) 4(辛) 5(壬) 6(癸) 9(乙) 8(丙) 7(丁)
        """
        earth_plate = arrange_earth_plate(1, "阳遁")
        expected = {
            "子": 1,  # 甲子遁戊，戊在1宫
            "戌": 2,  # 甲戌遁己，己在2宫
            "申": 3,  # 甲申遁庚，庚在3宫
            "午": 4,  # 甲午遁辛，辛在4宫
            "辰": 5,  # 甲辰遁壬，壬在5宫
            "寅": 6,  # 甲寅遁癸，癸在6宫
        }
        for zhi, expected_palace in expected.items():
            palace = get_xun_shou_palace("甲", zhi, earth_plate)
            assert palace == expected_palace, (
                f"甲{zhi}旬首宫位应为{expected_palace}，实际为{palace}"
            )

    def test_all_xun_shou_yin_dun_9(self):
        """阴遁9局所有六甲旬首宫位验证

        阴遁9局地盘：9(戊) 8(己) 7(庚) 6(辛) 5(壬) 4(癸) 1(乙) 2(丙) 3(丁)
        """
        earth_plate = arrange_earth_plate(9, "阴遁")
        expected = {
            "子": 9,  # 甲子遁戊，戊在9宫
            "戌": 8,  # 甲戌遁己，己在8宫
            "申": 7,  # 甲申遁庚，庚在7宫
            "午": 6,  # 甲午遁辛，辛在6宫
            "辰": 5,  # 甲辰遁壬，壬在5宫
            "寅": 4,  # 甲寅遁癸，癸在4宫
        }
        for zhi, expected_palace in expected.items():
            palace = get_xun_shou_palace("甲", zhi, earth_plate)
            assert palace == expected_palace, (
                f"甲{zhi}旬首宫位应为{expected_palace}，实际为{palace}"
            )


# ============================================================
# 集成测试：calculate_xun_shou → get_xun_shou_qi_yi → get_xun_shou_palace
# ============================================================
class TestXunShouIntegration:
    """旬首计算集成测试：模拟完整旬首计算流程"""

    def test_full_flow_yang_dun_1_丁亥(self):
        """阳遁1局丁亥时完整旬首计算流程

        丁亥时 → 旬首甲申 → 遁庚 → 地盘庚在震3宫 → 旬首宫位=3
        """
        earth_plate = arrange_earth_plate(1, "阳遁")

        # Step 1: 计算旬首
        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("丁", "亥")
        assert xun_shou_gan == "甲"
        assert xun_shou_zhi == "申"

        # Step 2: 获取遁仪
        qi_yi = get_xun_shou_qi_yi(xun_shou_zhi)
        assert qi_yi == "庚"

        # Step 3: 获取旬首宫位
        palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert palace == 3

    def test_full_flow_yin_dun_9_乙亥(self):
        """阴遁9局乙亥时完整旬首计算流程

        乙亥时 → 旬首甲戌 → 遁己 → 地盘己在艮8宫 → 旬首宫位=8
        """
        earth_plate = arrange_earth_plate(9, "阴遁")

        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("乙", "亥")
        assert xun_shou_gan == "甲"
        assert xun_shou_zhi == "戌"

        qi_yi = get_xun_shou_qi_yi(xun_shou_zhi)
        assert qi_yi == "己"

        palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert palace == 8

    def test_full_flow_yang_dun_5_癸亥(self):
        """阳遁5局癸亥时完整旬首计算流程

        癸亥时 → 旬首甲寅 → 遁癸 → 地盘癸在1宫 → 旬首宫位=1
        阳遁5局地盘：5(戊) 6(己) 7(庚) 8(辛) 9(壬) 1(癸) 4(乙) 3(丙) 2(丁)
        """
        earth_plate = arrange_earth_plate(5, "阳遁")

        xun_shou_gan, xun_shou_zhi = calculate_xun_shou("癸", "亥")
        assert xun_shou_gan == "甲"
        assert xun_shou_zhi == "寅"

        qi_yi = get_xun_shou_qi_yi(xun_shou_zhi)
        assert qi_yi == "癸"

        palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)
        assert palace == 1
