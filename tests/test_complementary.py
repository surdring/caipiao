"""方案A+B互补分析模块单元测试

验证四种组合场景的判定逻辑与输出结构。

设计依据: design.md §4.6
任务依据: tasks.md §4.6
"""

import pytest

from analysis.complementary import complementary_analysis


# ============================================================
# 四种组合场景（核心判定逻辑）
# ============================================================

class TestComplementaryAnalysisScenarios:
    """互补分析四分支判定测试"""

    def _make_result(self, significant: bool, p_adjusted: float = 1.0,
                     cramers_v: float = 0.0, label_dimension: str = 'dun_ju',
                     chi2: float = 0.0, df: int = 0, p_value: float = 1.0,
                     test_count: int = 1, n: int = 0) -> dict:
        """构造卡方检验结果字典"""
        return {
            'significant': significant,
            'p_adjusted': p_adjusted,
            'cramers_v': cramers_v,
            'label_dimension': label_dimension,
            'chi2': chi2,
            'df': df,
            'p_value': p_value,
            'test_count': test_count,
            'n': n,
        }

    def test_both_significant(self):
        """A显著 AND B显著 → 置信度较高"""
        result_a = self._make_result(significant=True, p_adjusted=0.01, cramers_v=0.15)
        result_b = self._make_result(significant=True, p_adjusted=0.02, cramers_v=0.12)

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is True
        assert outcome['scheme_b_result']['significant'] is True
        assert "微观号码层面和宏观五行层面均存在显著偏差" in outcome['complementary_conclusion']
        assert "非随机聚类的可能性增加" in outcome['complementary_conclusion']
        assert outcome['confidence_level'] == "较高"

    def test_a_significant_b_not(self):
        """A显著 AND B不显著 → 置信度较低"""
        result_a = self._make_result(significant=True, p_adjusted=0.03, cramers_v=0.08)
        result_b = self._make_result(significant=False, p_adjusted=0.46, cramers_v=0.03)

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is True
        assert outcome['scheme_b_result']['significant'] is False
        assert "仅微观号码层面异常" in outcome['complementary_conclusion']
        assert "随机噪声" in outcome['complementary_conclusion']
        assert outcome['confidence_level'] == "较低"

    def test_a_not_significant_b_significant(self):
        """A不显著 AND B显著 → 置信度较低"""
        result_a = self._make_result(significant=False, p_adjusted=0.55, cramers_v=0.04)
        result_b = self._make_result(significant=True, p_adjusted=0.01, cramers_v=0.11)

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is False
        assert outcome['scheme_b_result']['significant'] is True
        assert "仅宏观五行层面异常" in outcome['complementary_conclusion']
        assert "验证分类偏差" in outcome['complementary_conclusion']
        assert outcome['confidence_level'] == "较低"

    def test_neither_significant(self):
        """A不显著 AND B不显著 → 置信度高"""
        result_a = self._make_result(significant=False, p_adjusted=0.62, cramers_v=0.02)
        result_b = self._make_result(significant=False, p_adjusted=0.71, cramers_v=0.01)

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is False
        assert outcome['scheme_b_result']['significant'] is False
        assert "微观和宏观层面均无显著偏差" in outcome['complementary_conclusion']
        assert "验证了随机分布一致性" in outcome['complementary_conclusion']
        assert outcome['confidence_level'] == "高"


# ============================================================
# 边界与输入校验
# ============================================================

class TestComplementaryAnalysisEdgeCases:
    """边界条件与异常输入测试"""

    def test_missing_significant_field_a_raises(self):
        """方案A缺少 significant 字段应抛出 ValueError"""
        result_a = {'p_adjusted': 0.05, 'cramers_v': 0.1}
        result_b = {'significant': False, 'p_adjusted': 0.6, 'cramers_v': 0.02}

        with pytest.raises(ValueError, match="方案A结果缺少 'significant' 字段"):
            complementary_analysis(result_a, result_b)

    def test_missing_significant_field_b_raises(self):
        """方案B缺少 significant 字段应抛出 ValueError"""
        result_a = {'significant': True, 'p_adjusted': 0.01, 'cramers_v': 0.1}
        result_b = {'p_adjusted': 0.6, 'cramers_v': 0.02}

        with pytest.raises(ValueError, match="方案B结果缺少 'significant' 字段"):
            complementary_analysis(result_a, result_b)

    def test_both_missing_significant_raises_a_message(self):
        """两者均缺少 significant 字段，优先抛出方案A的错误"""
        result_a = {'p_adjusted': 0.05}
        result_b = {'p_adjusted': 0.6}

        with pytest.raises(ValueError, match="方案A结果缺少 'significant' 字段"):
            complementary_analysis(result_a, result_b)

    def test_snapshot_preserves_key_fields(self):
        """结果快照保留 significant / p_adjusted / cramers_v / label_dimension"""
        result_a = {
            'significant': True,
            'p_adjusted': 0.01,
            'cramers_v': 0.15,
            'label_dimension': 'dun_ju',
            'chi2': 120.5,
            'df': 17,
            'extra_field': 'should_be_dropped',
        }
        result_b = {
            'significant': False,
            'p_adjusted': 0.50,
            'cramers_v': 0.03,
            'label_dimension': 'star_1',
            'df': 8,
        }

        outcome = complementary_analysis(result_a, result_b)

        # 快照仅保留 4 个关键字段
        assert set(outcome['scheme_a_result'].keys()) == {
            'significant', 'p_adjusted', 'cramers_v', 'label_dimension'
        }
        assert set(outcome['scheme_b_result'].keys()) == {
            'significant', 'p_adjusted', 'cramers_v', 'label_dimension'
        }

        # 数值正确传递
        assert outcome['scheme_a_result']['p_adjusted'] == pytest.approx(0.01)
        assert outcome['scheme_a_result']['cramers_v'] == pytest.approx(0.15)
        assert outcome['scheme_b_result']['label_dimension'] == 'star_1'

    def test_result_contains_all_required_keys(self):
        """返回字典包含 design.md 定义的全部字段"""
        result_a = {'significant': False, 'p_adjusted': 0.5, 'cramers_v': 0.0, 'label_dimension': ''}
        result_b = {'significant': False, 'p_adjusted': 0.6, 'cramers_v': 0.0, 'label_dimension': ''}

        outcome = complementary_analysis(result_a, result_b)

        required_keys = {
            'scheme_a_result',
            'scheme_b_result',
            'complementary_conclusion',
            'confidence_level',
        }
        assert set(outcome.keys()) == required_keys

    def test_significant_none_treated_as_false(self):
        """significant 为 None 时应视为 False"""
        result_a = {'significant': None, 'p_adjusted': 0.5, 'cramers_v': 0.0, 'label_dimension': ''}
        result_b = {'significant': False, 'p_adjusted': 0.6, 'cramers_v': 0.0, 'label_dimension': ''}

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is False
        assert outcome['scheme_b_result']['significant'] is False
        assert outcome['confidence_level'] == "高"

    def test_significant_truthy_non_bool(self):
        """significant 为非布尔真值（如 1）时应视为 True"""
        result_a = {'significant': 1, 'p_adjusted': 0.01, 'cramers_v': 0.1, 'label_dimension': ''}
        result_b = {'significant': 0, 'p_adjusted': 0.6, 'cramers_v': 0.0, 'label_dimension': ''}

        outcome = complementary_analysis(result_a, result_b)

        assert outcome['scheme_a_result']['significant'] is True
        assert outcome['scheme_b_result']['significant'] is False
        assert outcome['confidence_level'] == "较低"

    def test_none_input_a_raises(self):
        """方案A传入 None 应抛出 ValueError"""
        result_a = None
        result_b = {'significant': False, 'p_adjusted': 0.6, 'cramers_v': 0.02, 'label_dimension': ''}

        with pytest.raises(ValueError, match="方案A结果不能为 None"):
            complementary_analysis(result_a, result_b)

    def test_none_input_b_raises(self):
        """方案B传入 None 应抛出 ValueError"""
        result_a = {'significant': True, 'p_adjusted': 0.01, 'cramers_v': 0.1, 'label_dimension': ''}
        result_b = None

        with pytest.raises(ValueError, match="方案B结果不能为 None"):
            complementary_analysis(result_a, result_b)
