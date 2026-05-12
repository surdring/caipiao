"""卡方拟合优度检验模块单元测试

验证内容:
- calculate_expected_frequency: 期望频次计算
- calculate_cramers_v: Cramér's V 效应量计算
- chi_square_test: 卡方检验主函数（与 scipy 对比误差<0.001）
- 均匀数据 → p > 0.05
- 已知偏差数据 → p < 0.05
- save_chi_square_results / load_chi_square_results: DB 持久化
"""

import sqlite3
import tempfile
import os
import math

import numpy as np
import pytest
from scipy.stats import chi2_contingency

from analysis.chi_square import (
    calculate_expected_frequency,
    calculate_cramers_v,
    chi_square_test,
    save_chi_square_results,
    load_chi_square_results,
    _build_contingency_table,
    bonferroni_correction,
    calculate_test_count,
    _EPSILON,
)
from analysis.db_schema import create_all_tables


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture
def temp_db():
    """创建临时数据库文件，初始化表结构"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    create_all_tables(path)
    yield path
    os.unlink(path)


def _make_labeled_records(
    label_values: list[str],
    numbers_per_label: list[list[list[str]]],
    label_column: str = 'dun_ju',
) -> list[dict]:
    """构造带排盘标签的测试记录

    Args:
        label_values: 标签值列表，如 ['阳遁1', '阳遁2']
        numbers_per_label: 每个标签值对应的号码列表，
            如 [ [['01','05','12'], ['03','08','15']], [['02','07','11']] ]
        label_column: 标签列名

    Returns:
        带排盘标签的记录列表
    """
    records = []
    for i, label_val in enumerate(label_values):
        for nums in numbers_per_label[i]:
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i+1:03d}',
                'red': nums,
                'blue': nums[:1] if nums else [],
                'qimen': {label_column: label_val},
            })
    return records


def _generate_uniform_records(
    n_periods: int = 1000,
    n_labels: int = 18,
    n_numbers: int = 33,
    label_column: str = 'dun_ju',
) -> list[dict]:
    """生成均匀分布的模拟数据（纯随机号码）

    每期从 01-33 中随机选 6 个号码，标签均匀分配到 18 个局数。
    """
    rng = np.random.RandomState(42)
    all_numbers = [f'{i:02d}' for i in range(1, n_numbers + 1)]
    label_names = [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]

    records = []
    for i in range(n_periods):
        label_val = label_names[i % n_labels]
        chosen = rng.choice(all_numbers, size=6, replace=False).tolist()
        records.append({
            'date': f'2026-{(i // 30) + 1:02d}-{(i % 30) + 1:02d}',
            'no': f'2026{i:04d}',
            'red': sorted(chosen),
            'blue': [rng.choice(all_numbers[:16])],
            'qimen': {label_column: label_val},
        })
    return records


def _generate_biased_records(
    n_periods: int = 1000,
    n_labels: int = 18,
    n_numbers: int = 33,
    label_column: str = 'dun_ju',
    bias_label: str = '阳遁1',
    bias_numbers: list[str] = None,
) -> list[dict]:
    """生成已知偏差的模拟数据

    指定标签值下，特定号码出现频率显著偏高。
    """
    if bias_numbers is None:
        bias_numbers = ['01', '02', '03', '04', '05']

    rng = np.random.RandomState(42)
    all_numbers = [f'{i:02d}' for i in range(1, n_numbers + 1)]
    label_names = [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]

    records = []
    for i in range(n_periods):
        label_val = label_names[i % n_labels]

        if label_val == bias_label:
            # 偏差标签：80% 概率选偏差号码
            n_bias = rng.choice([3, 4, 5], p=[0.1, 0.1, 0.8])
            chosen_bias = rng.choice(bias_numbers, size=n_bias, replace=False).tolist()
            remaining = [n for n in all_numbers if n not in chosen_bias]
            n_remaining = 6 - n_bias
            if n_remaining > 0:
                chosen_rest = rng.choice(remaining, size=n_remaining, replace=False).tolist()
            else:
                chosen_rest = []
            chosen = sorted(chosen_bias + chosen_rest)
        else:
            chosen = rng.choice(all_numbers, size=6, replace=False).tolist()
            chosen = sorted(chosen)

        records.append({
            'date': f'2026-{(i // 30) + 1:02d}-{(i % 30) + 1:02d}',
            'no': f'2026{i:04d}',
            'red': chosen,
            'blue': [rng.choice(all_numbers[:16])],
            'qimen': {label_column: label_val},
        })
    return records


# ============================================================
# 测试: calculate_expected_frequency
# ============================================================
class TestCalculateExpectedFrequency:
    """期望频次计算测试"""

    def test_basic_calculation(self):
        """基本计算: E = 总次数 / 类别数"""
        assert calculate_expected_frequency(1000, 33) == pytest.approx(1000 / 33, rel=1e-10)

    def test_even_distribution(self):
        """均匀分布: 1000 / 5 = 200"""
        assert calculate_expected_frequency(1000, 5) == pytest.approx(200.0)

    def test_single_category(self):
        """单类别: 期望频次等于总次数"""
        assert calculate_expected_frequency(500, 1) == pytest.approx(500.0)

    def test_large_numbers(self):
        """大数计算"""
        assert calculate_expected_frequency(100000, 33) == pytest.approx(100000 / 33, rel=1e-10)

    def test_zero_category_count_uses_epsilon(self):
        """类别数为0时使用 _EPSILON 替代零值，返回极大期望值标记异常"""
        result = calculate_expected_frequency(100, 0)
        assert result == 100.0 / _EPSILON  # 极大值，标记数据异常但不中断

    def test_negative_category_count_uses_epsilon(self):
        """类别数为负数时使用 _EPSILON 替代零值"""
        result = calculate_expected_frequency(100, -1)
        assert result == 100.0 / _EPSILON


# ============================================================
# 测试: calculate_cramers_v
# ============================================================
class TestCalculateCramersV:
    """Cramér's V 效应量计算测试"""

    def test_zero_chi2(self):
        """χ²=0 时 V=0（完全无关联）"""
        assert calculate_cramers_v(0.0, 1000, 17) == pytest.approx(0.0)

    def test_small_effect(self):
        """小效应量: V < 0.1"""
        v = calculate_cramers_v(50.0, 3180, 17)
        assert 0 < v < 0.1

    def test_known_value(self):
        """已知值验证: V = sqrt(χ² / (n × df))"""
        chi2 = 123.45
        n = 3180
        df = 17
        expected_v = math.sqrt(chi2 / (n * df))
        assert calculate_cramers_v(chi2, n, df) == pytest.approx(expected_v, rel=1e-10)

    def test_zero_n_returns_zero(self):
        """n=0 时返回 0.0"""
        assert calculate_cramers_v(100.0, 0, 5) == 0.0

    def test_zero_df_returns_zero(self):
        """df=0 时返回 0.0"""
        assert calculate_cramers_v(100.0, 1000, 0) == 0.0

    def test_max_value_range(self):
        """V 值范围 [0, 1]"""
        # 完全关联的极端情况: χ² = n × df → V = 1.0
        v = calculate_cramers_v(1000.0, 1000, 1)
        assert 0.0 <= v <= 1.0 + 1e-10


# ============================================================
# 测试: _build_contingency_table
# ============================================================
class TestBuildContingencyTable:
    """列联表构建测试"""

    def test_scheme_a_basic(self):
        """方案A: 基本列联表构建"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33']],
                [['02', '07', '14', '19', '27', '30']],
            ],
        )
        table, row_labels, col_labels = _build_contingency_table(
            records, 'dun_ju', 'A', 'ssq', 'red'
        )
        assert len(row_labels) == 2
        assert len(col_labels) == 12  # 6+6=12 个不同号码
        assert table.shape == (2, 12)
        # 每行总和为6（每期6个红球）
        assert table.sum(axis=1)[0] == pytest.approx(6.0)
        assert table.sum(axis=1)[1] == pytest.approx(6.0)

    def test_scheme_b_basic(self):
        """方案B: 五行类别列联表"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33']],
                [['02', '07', '14', '19', '27', '30']],
            ],
        )
        table, row_labels, col_labels = _build_contingency_table(
            records, 'dun_ju', 'B', 'ssq', 'red'
        )
        assert len(row_labels) == 2
        assert col_labels == ['水', '火', '木', '金', '土']
        assert table.shape == (2, 5)

    def test_empty_records(self):
        """空记录返回空表"""
        table, row_labels, col_labels = _build_contingency_table(
            [], 'dun_ju', 'A', 'ssq', 'red'
        )
        assert table.size == 0
        assert row_labels == []
        assert col_labels == []

    def test_single_label(self):
        """单一标签值（至少2行才能做卡方检验）"""
        records = _make_labeled_records(
            ['阳遁1'],
            [[['01', '05', '12', '18', '25', '33']]],
        )
        table, row_labels, col_labels = _build_contingency_table(
            records, 'dun_ju', 'A', 'ssq', 'red'
        )
        assert len(row_labels) == 1  # 单行，chi_square_test 应返回数据不足

    def test_invalid_scheme_raises(self):
        """无效映射方案抛出 ValueError"""
        records = _make_labeled_records(
            ['阳遁1'],
            [[['01', '05']]],
        )
        with pytest.raises(ValueError, match="无效的映射方案"):
            _build_contingency_table(records, 'dun_ju', 'C', 'ssq', 'red')


# ============================================================
# 测试: chi_square_test - 与 scipy 对比（误差<0.001）
# ============================================================
class TestChiSquareTestScipyComparison:
    """卡方检验与 scipy.stats.chi2_contingency 对比测试"""

    def test_matches_scipy_result(self):
        """与 scipy 结果对比，误差 < 0.001"""
        # 构造已知列联表数据
        records = _make_labeled_records(
            ['阳遁1', '阳遁2', '阳遁3'],
            [
                [['01', '05', '12', '18', '25', '33'],
                 ['02', '07', '14', '19', '27', '30'],
                 ['03', '08', '15', '20', '28', '33'],
                 ['04', '09', '16', '22', '26', '31'],
                 ['01', '06', '13', '19', '24', '32']],
                [['02', '07', '14', '19', '27', '30'],
                 ['03', '08', '15', '20', '28', '33'],
                 ['05', '10', '17', '23', '29', '01'],
                 ['06', '11', '18', '24', '30', '02'],
                 ['04', '09', '16', '22', '26', '31']],
                [['03', '08', '15', '20', '28', '33'],
                 ['05', '10', '17', '23', '29', '01'],
                 ['06', '11', '18', '24', '30', '02'],
                 ['07', '12', '19', '25', '31', '03'],
                 ['04', '09', '16', '22', '26', '31']],
            ],
        )

        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        # 用 scipy 直接计算验证
        table, _, _ = _build_contingency_table(records, 'dun_ju', 'A', 'ssq', 'red')
        chi2_scipy, p_scipy, dof_scipy, _ = chi2_contingency(table, correction=False)

        # 验收标准: 误差 < 0.001
        assert result['chi2'] == pytest.approx(chi2_scipy, abs=0.001)
        assert result['p_value'] == pytest.approx(p_scipy, abs=0.001)
        assert result['df'] == dof_scipy

    def test_matches_scipy_scheme_b(self):
        """方案B与 scipy 对比"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33'],
                 ['02', '07', '14', '19', '27', '30'],
                 ['03', '08', '15', '20', '28', '33']],
                [['04', '09', '16', '22', '26', '31'],
                 ['05', '10', '17', '23', '29', '01'],
                 ['06', '11', '18', '24', '30', '02']],
            ],
        )

        result = chi_square_test(records, 'dun_ju', 'B', 'ssq', 'red')

        table, _, _ = _build_contingency_table(records, 'dun_ju', 'B', 'ssq', 'red')
        chi2_scipy, p_scipy, dof_scipy, _ = chi2_contingency(table, correction=False)

        assert result['chi2'] == pytest.approx(chi2_scipy, abs=0.001)
        assert result['p_value'] == pytest.approx(p_scipy, abs=0.001)
        assert result['df'] == dof_scipy


# ============================================================
# 测试: 均匀数据 → p > 0.05
# ============================================================
class TestUniformData:
    """均匀数据卡方检验测试

    注意：随机数据 p 值存在波动，极小概率可能因随机波动导致 p<0.05。
    使用 5000 期样本量使 p>0.05 概率极高，但仍非 100% 确定。
    若因随机波动失败，可重试（CI 环境建议配置 rerun）。
    """

    @pytest.mark.flaky(reruns=3)
    def test_uniform_data_not_significant(self):
        """均匀数据: p > 0.05（不显著）"""
        records = _generate_uniform_records(n_periods=5000, n_labels=18, n_numbers=33)
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        # 均匀随机数据，p 值应大于 0.05
        # 5000期样本量下 p>0.05 概率极高，但随机波动仍可能导致失败
        assert result['p_value'] > 0.05, \
            f"均匀数据 p 值过低: {result['p_value']:.6f}，可能随机波动，可重试"
        assert result['n'] > 0

    @pytest.mark.flaky(reruns=3)
    def test_uniform_data_scheme_b(self):
        """均匀数据方案B: p > 0.05"""
        records = _generate_uniform_records(n_periods=5000, n_labels=18, n_numbers=33)
        result = chi_square_test(records, 'dun_ju', 'B', 'ssq', 'red')

        # 方案B降维后，p 值更可能不显著
        assert result['p_value'] > 0.05, \
            f"均匀数据方案B p 值过低: {result['p_value']:.6f}，可能随机波动，可重试"


# ============================================================
# 测试: 已知偏差数据 → p < 0.05
# ============================================================
class TestBiasedData:
    """已知偏差数据卡方检验测试"""

    def test_biased_data_significant(self):
        """已知偏差数据: p < 0.05（显著）"""
        records = _generate_biased_records(
            n_periods=1000, n_labels=18, n_numbers=33,
            bias_label='阳遁1',
            bias_numbers=['01', '02', '03', '04', '05'],
        )
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        # 人为构造的偏差数据，p 值应显著
        assert result['p_value'] < 0.05, \
            f"偏差数据 p 值不显著: {result['p_value']:.6f}"

    def test_biased_data_cramers_v(self):
        """偏差数据 Cramér's V > 0"""
        records = _generate_biased_records(
            n_periods=1000, n_labels=18, n_numbers=33,
            bias_label='阳遁1',
            bias_numbers=['01', '02', '03', '04', '05'],
        )
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        assert result['cramers_v'] > 0.0


# ============================================================
# 测试: Bonferroni 校正（chi_square_test 集成）
# ============================================================
class TestBonferroniCorrection:
    """Bonferroni 校正测试（chi_square_test 集成）"""

    def test_p_adjusted_equals_p_times_test_count(self):
        """校正后 p 值 = 原始 p 值 × 检验次数"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33'],
                 ['02', '07', '14', '19', '27', '30'],
                 ['03', '08', '15', '20', '28', '33']],
                [['04', '09', '16', '22', '26', '31'],
                 ['05', '10', '17', '23', '29', '01'],
                 ['06', '11', '18', '24', '30', '02']],
            ],
        )
        test_count = 594
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red', test_count=test_count)

        expected_p_adjusted = min(result['p_value'] * test_count, 1.0)
        assert result['p_adjusted'] == pytest.approx(expected_p_adjusted, rel=1e-10)

    def test_p_adjusted_capped_at_one(self):
        """校正后 p 值上限为 1.0"""
        records = _generate_uniform_records(n_periods=100, n_labels=2, n_numbers=33)
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red', test_count=10000)

        assert result['p_adjusted'] <= 1.0

    def test_significance_uses_adjusted_p(self):
        """显著性判断基于校正后 p 值"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33'],
                 ['02', '07', '14', '19', '27', '30'],
                 ['03', '08', '15', '20', '28', '33']],
                [['04', '09', '16', '22', '26', '31'],
                 ['05', '10', '17', '23', '29', '01'],
                 ['06', '11', '18', '24', '30', '02']],
            ],
        )
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red', test_count=100)

        # significant 基于 p_adjusted < 0.05
        if result['p_adjusted'] >= 0.05:
            assert result['significant'] is False
        else:
            assert result['significant'] is True


# ============================================================
# 测试: bonferroni_correction() 独立函数
# ============================================================
class TestBonferroniCorrectionFunction:
    """bonferroni_correction() 独立函数测试

    验证内容:
    - 校正公式: p_adjusted = min(p × N, 1.0)
    - 上限截断: 校正后 p 值不超过 1.0
    - 批量校正: 多个 p 值同时校正
    - 594次检验中5次原始p<0.05→校正后均不显著

    需求依据: requirements.md AC-4.4, AC-4.5
    任务依据: tasks.md §4.2 单元测试
    """

    def test_basic_correction(self):
        """基本校正: p_adjusted = p × N"""
        p_values = [0.01, 0.02, 0.03]
        result = bonferroni_correction(p_values, 10)
        assert result == [pytest.approx(0.1), pytest.approx(0.2), pytest.approx(0.3)]

    def test_capped_at_one(self):
        """校正后 p 值上限为 1.0"""
        p_values = [0.5, 0.8, 0.9]
        result = bonferroni_correction(p_values, 100)
        assert result == [1.0, 1.0, 1.0]

    def test_single_p_value(self):
        """单个 p 值校正"""
        result = bonferroni_correction([0.023], 594)
        expected = min(0.023 * 594, 1.0)
        assert result[0] == pytest.approx(expected, rel=1e-10)

    def test_empty_list(self):
        """空列表返回空列表"""
        assert bonferroni_correction([], 594) == []

    def test_zero_test_count_raises(self):
        """检验次数为0抛出 ValueError"""
        with pytest.raises(ValueError, match="检验次数必须大于0"):
            bonferroni_correction([0.05], 0)

    def test_negative_test_count_raises(self):
        """检验次数为负数抛出 ValueError"""
        with pytest.raises(ValueError, match="检验次数必须大于0"):
            bonferroni_correction([0.05], -1)

    def test_594_tests_5_significant_become_insufficient(self):
        """594次检验中5次原始p<0.05→校正后均不显著

        需求依据: requirements.md 统计检验测试案例
        任务依据: tasks.md §4.2 单元测试
        """
        # 5个原始p值略低于0.05
        p_values = [0.04, 0.03, 0.02, 0.01, 0.045]
        test_count = 594
        adjusted = bonferroni_correction(p_values, test_count)

        # 校正后所有p值均 > 0.05（不显著）
        for p_adj in adjusted:
            assert p_adj > 0.05, f"校正后p值 {p_adj} 仍显著，不符合预期"

        # 验证公式: p_adjusted = min(p * N, 1.0)
        for orig, adj in zip(p_values, adjusted):
            expected = min(orig * test_count, 1.0)
            assert adj == pytest.approx(expected, rel=1e-10)

    def test_correction_with_calculate_test_count(self):
        """bonferroni_correction 与 calculate_test_count 联合使用"""
        test_count = calculate_test_count('ssq', 'A', 'red', 'dun_ju')
        assert test_count == 594

        p_values = [0.04, 0.03, 0.02, 0.01, 0.045]
        adjusted = bonferroni_correction(p_values, test_count)

        for p_adj in adjusted:
            assert p_adj > 0.05

    def test_preserves_already_significant(self):
        """极小p值校正后仍可能显著"""
        # p = 0.00001, test_count = 594 → p_adj = 0.00594 < 0.05
        result = bonferroni_correction([0.00001], 594)
        assert result[0] < 0.05
        assert result[0] == pytest.approx(0.00594, rel=1e-6)

    def test_negative_p_value_raises(self):
        """负数 p 值抛出 ValueError"""
        with pytest.raises(ValueError, match="p 值必须在"):
            bonferroni_correction([-0.01], 10)

    def test_p_value_above_one_raises(self):
        """p 值 > 1.0 抛出 ValueError"""
        with pytest.raises(ValueError, match="p 值必须在"):
            bonferroni_correction([1.5], 10)

    def test_p_value_zero_passes(self):
        """p = 0.0 校正后仍为 0.0"""
        result = bonferroni_correction([0.0], 594)
        assert result[0] == 0.0

    def test_p_value_one_capped(self):
        """p = 1.0 校正后截断为 1.0"""
        result = bonferroni_correction([1.0], 594)
        assert result[0] == 1.0


# ============================================================
# 测试: calculate_test_count() 检验次数计算
# ============================================================
class TestCalculateTestCount:
    """calculate_test_count() 检验次数计算测试

    验证内容:
    - design.md §4.2 规定的所有组合
    - requirements.md AC-4.11 验收标准
    - 九星/八门/八神/三奇六仪维度
    - 参数校验

    需求依据: requirements.md AC-4.11
    设计依据: design.md §4.2
    """

    # ---- dun_ju 维度（design.md 明确指定的8个组合）----

    def test_ssq_scheme_a_red(self):
        """双色球红球方案A: 18×33=594"""
        assert calculate_test_count('ssq', 'A', 'red', 'dun_ju') == 594

    def test_ssq_scheme_b_red(self):
        """双色球红球方案B: 18×5=90"""
        assert calculate_test_count('ssq', 'B', 'red', 'dun_ju') == 90

    def test_ssq_scheme_a_blue(self):
        """双色球蓝球方案A: 18×16=288"""
        assert calculate_test_count('ssq', 'A', 'blue', 'dun_ju') == 288

    def test_ssq_scheme_b_blue(self):
        """双色球蓝球方案B: 18×5=90"""
        assert calculate_test_count('ssq', 'B', 'blue', 'dun_ju') == 90

    def test_lotto_scheme_a_red(self):
        """大乐透前区方案A: 18×35=630"""
        assert calculate_test_count('lotto', 'A', 'red', 'dun_ju') == 630

    def test_lotto_scheme_b_red(self):
        """大乐透前区方案B: 18×5=90"""
        assert calculate_test_count('lotto', 'B', 'red', 'dun_ju') == 90

    def test_lotto_scheme_a_blue(self):
        """大乐透后区方案A: 18×12=216"""
        assert calculate_test_count('lotto', 'A', 'blue', 'dun_ju') == 216

    def test_lotto_scheme_b_blue(self):
        """大乐透后区方案B: 18×5=90"""
        assert calculate_test_count('lotto', 'B', 'blue', 'dun_ju') == 90

    # ---- 九星/八门/八神/三奇六仪维度 ----

    def test_star_dimension_ssq_a_red(self):
        """九星维度双色球方案A红球: 9×33=297"""
        assert calculate_test_count('ssq', 'A', 'red', 'star') == 9 * 33

    def test_door_dimension_ssq_a_red(self):
        """八门维度双色球方案A红球: 8×33=264"""
        assert calculate_test_count('ssq', 'A', 'red', 'door') == 8 * 33

    def test_god_dimension_ssq_a_red(self):
        """八神维度双色球方案A红球: 9×33=297"""
        assert calculate_test_count('ssq', 'A', 'red', 'god') == 9 * 33

    def test_qi_yi_dimension_ssq_a_red(self):
        """三奇六仪维度双色球方案A红球: 9×33=297"""
        assert calculate_test_count('ssq', 'A', 'red', 'qi_yi') == 9 * 33

    def test_star_dimension_ssq_b_red(self):
        """九星维度双色球方案B红球: 9×5=45"""
        assert calculate_test_count('ssq', 'B', 'red', 'star') == 9 * 5

    def test_door_dimension_ssq_b_red(self):
        """八门维度双色球方案B红球: 8×5=40"""
        assert calculate_test_count('ssq', 'B', 'red', 'door') == 8 * 5

    def test_all_dimensions_lotto_a_red(self):
        """大乐透方案A前区所有维度"""
        assert calculate_test_count('lotto', 'A', 'red', 'dun_ju') == 18 * 35
        assert calculate_test_count('lotto', 'A', 'red', 'star') == 9 * 35
        assert calculate_test_count('lotto', 'A', 'red', 'door') == 8 * 35
        assert calculate_test_count('lotto', 'A', 'red', 'god') == 9 * 35
        assert calculate_test_count('lotto', 'A', 'red', 'qi_yi') == 9 * 35

    # ---- 默认参数 ----

    def test_default_parameters(self):
        """默认参数: number_type='red', label_dimension='dun_ju'"""
        assert calculate_test_count('ssq', 'A') == 594
        assert calculate_test_count('lotto', 'B') == 90

    # ---- 参数校验 ----

    def test_invalid_lottery_type_raises(self):
        """无效彩种抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            calculate_test_count('invalid', 'A')

    def test_invalid_scheme_raises(self):
        """无效映射方案抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的映射方案"):
            calculate_test_count('ssq', 'C')

    def test_invalid_number_type_raises(self):
        """无效号码类型抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的号码类型"):
            calculate_test_count('ssq', 'A', 'green')

    def test_invalid_label_dimension_raises(self):
        """无效标签维度抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的标签维度"):
            calculate_test_count('ssq', 'A', 'red', 'invalid')


# ============================================================
# 测试: 边界条件
# ============================================================
class TestEdgeCases:
    """边界条件测试"""

    def test_empty_records(self):
        """空记录返回数据不足警告"""
        result = chi_square_test([], 'dun_ju', 'A', 'ssq', 'red')
        assert 'warning' in result
        assert result['n'] == 0

    def test_single_label_value(self):
        """单一标签值返回数据不足"""
        records = _make_labeled_records(
            ['阳遁1'],
            [[['01', '05', '12', '18', '25', '33']]],
        )
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')
        assert 'warning' in result

    def test_missing_qimen_field(self):
        """缺少 qimen 字段的记录被跳过"""
        records = [
            {'date': '2026-01-01', 'no': '2026001', 'red': ['01', '05', '12'], 'blue': ['07']},
            {'date': '2026-01-02', 'no': '2026002', 'red': ['02', '07', '14'], 'blue': ['08'],
             'qimen': {'dun_ju': '阳遁1'}},
        ]
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')
        # 仅1条有效标签值，数据不足
        assert 'warning' in result

    def test_result_format(self):
        """返回格式与 design.md 定义一致"""
        records = _make_labeled_records(
            ['阳遁1', '阳遁2'],
            [
                [['01', '05', '12', '18', '25', '33'],
                 ['02', '07', '14', '19', '27', '30']],
                [['03', '08', '15', '20', '28', '33'],
                 ['04', '09', '16', '22', '26', '31']],
            ],
        )
        result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        # 验证所有必需字段存在
        required_keys = {'label_dimension', 'mapping_scheme', 'chi2', 'df', 'p_value', 'p_adjusted',
                         'significant', 'cramers_v', 'test_count', 'n'}
        assert required_keys.issubset(set(result.keys()))

        # 验证 mapping_scheme 自动携带
        assert result['mapping_scheme'] == 'A'

        # 验证类型
        assert isinstance(result['chi2'], float)
        assert isinstance(result['df'], int)
        assert isinstance(result['p_value'], float)
        assert isinstance(result['p_adjusted'], float)
        assert isinstance(result['significant'], bool)
        assert isinstance(result['cramers_v'], float)
        assert isinstance(result['test_count'], int)
        assert isinstance(result['n'], int)


# ============================================================
# 测试: DB 持久化
# ============================================================
class TestDBPersistence:
    """卡方检验结果持久化测试"""

    def test_save_and_load(self, temp_db):
        """保存后查询结果一致"""
        results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 123.45,
                'df': 17,
                'p_value': 0.023,
                'p_adjusted': 0.46,
                'significant': False,
                'cramers_v': 0.03,
                'test_count': 594,
            },
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'B',
                'chi2': 45.67,
                'df': 4,
                'p_value': 0.001,
                'p_adjusted': 0.09,
                'significant': False,
                'cramers_v': 0.02,
                'test_count': 90,
            },
        ]

        saved_count = save_chi_square_results(results, 'ssq', db_path=temp_db)
        assert saved_count == 2

        loaded = load_chi_square_results('ssq', db_path=temp_db)
        assert len(loaded) == 2

        # 验证方案A结果
        result_a = [r for r in loaded if r['mapping_scheme'] == 'A'][0]
        assert result_a['chi2'] == pytest.approx(123.45)
        assert result_a['df'] == 17
        assert result_a['p_value'] == pytest.approx(0.023)
        assert result_a['p_adjusted'] == pytest.approx(0.46)
        assert result_a['significant'] is False
        assert result_a['cramers_v'] == pytest.approx(0.03)
        assert result_a['test_count'] == 594

    def test_save_idempotent(self, temp_db):
        """重复保存（INSERT OR REPLACE）幂等性"""
        results = [{
            'label': 'dun_ju',
            'mapping_scheme': 'A',
            'chi2': 100.0,
            'df': 17,
            'p_value': 0.05,
            'p_adjusted': 1.0,
            'significant': False,
            'cramers_v': 0.02,
            'test_count': 594,
        }]

        save_chi_square_results(results, 'ssq', db_path=temp_db)
        save_chi_square_results(results, 'ssq', db_path=temp_db)

        loaded = load_chi_square_results('ssq', 'A', db_path=temp_db)
        assert len(loaded) == 1  # 不应重复

    def test_load_by_scheme(self, temp_db):
        """按映射方案查询"""
        results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 100.0, 'df': 17, 'p_value': 0.05,
                'p_adjusted': 1.0, 'significant': False,
                'cramers_v': 0.02, 'test_count': 594,
            },
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'B',
                'chi2': 50.0, 'df': 4, 'p_value': 0.001,
                'p_adjusted': 0.09, 'significant': False,
                'cramers_v': 0.01, 'test_count': 90,
            },
        ]

        save_chi_square_results(results, 'ssq', db_path=temp_db)

        loaded_a = load_chi_square_results('ssq', 'A', db_path=temp_db)
        assert len(loaded_a) == 1
        assert loaded_a[0]['mapping_scheme'] == 'A'

        loaded_b = load_chi_square_results('ssq', 'B', db_path=temp_db)
        assert len(loaded_b) == 1
        assert loaded_b[0]['mapping_scheme'] == 'B'

    def test_save_empty_results(self, temp_db):
        """空结果列表不写入"""
        count = save_chi_square_results([], 'ssq', db_path=temp_db)
        assert count == 0

    def test_save_auto_creates_tables(self):
        """表不存在时 db_connection 自动创建表，保存成功"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            count = save_chi_square_results(
                [{'label': 'dun_ju', 'mapping_scheme': 'A', 'chi2': 1.0,
                  'df': 1, 'p_value': 0.5, 'p_adjusted': 1.0,
                  'significant': False, 'cramers_v': 0.0, 'test_count': 1}],
                'ssq', db_path=path,
            )
            assert count == 1
            # 验证数据已写入
            conn = sqlite3.connect(path)
            cursor = conn.execute(
                "SELECT COUNT(*) FROM chi_square_results WHERE lottery_type = 'ssq'"
            )
            assert cursor.fetchone()[0] == 1
            conn.close()
        finally:
            os.unlink(path)

    def test_different_lottery_types(self, temp_db):
        """不同彩种独立存储"""
        results_ssq = [{
            'label': 'dun_ju', 'mapping_scheme': 'A',
            'chi2': 100.0, 'df': 17, 'p_value': 0.05,
            'p_adjusted': 1.0, 'significant': False,
            'cramers_v': 0.02, 'test_count': 594,
        }]
        results_lotto = [{
            'label': 'dun_ju', 'mapping_scheme': 'A',
            'chi2': 200.0, 'df': 17, 'p_value': 0.01,
            'p_adjusted': 0.5, 'significant': False,
            'cramers_v': 0.04, 'test_count': 630,
        }]

        save_chi_square_results(results_ssq, 'ssq', db_path=temp_db)
        save_chi_square_results(results_lotto, 'lotto', db_path=temp_db)

        loaded_ssq = load_chi_square_results('ssq', 'A', db_path=temp_db)
        loaded_lotto = load_chi_square_results('lotto', 'A', db_path=temp_db)

        assert len(loaded_ssq) == 1
        assert len(loaded_lotto) == 1
        assert loaded_ssq[0]['chi2'] == pytest.approx(100.0)
        assert loaded_lotto[0]['chi2'] == pytest.approx(200.0)

    def test_save_skips_missing_mapping_scheme(self, temp_db):
        """缺少 mapping_scheme 的条目被跳过并发出警告"""
        results = [
            {
                'label_dimension': 'dun_ju', 'mapping_scheme': 'A',
                'chi2': 100.0, 'df': 17, 'p_value': 0.05,
                'p_adjusted': 1.0, 'significant': False,
                'cramers_v': 0.02, 'test_count': 594,
            },
            {
                'label_dimension': 'star_1',  # 缺少 mapping_scheme
                'chi2': 50.0, 'df': 8, 'p_value': 0.1,
                'p_adjusted': 1.0, 'significant': False,
                'cramers_v': 0.01, 'test_count': 594,
            },
        ]

        saved_count = save_chi_square_results(results, 'ssq', db_path=temp_db)
        assert saved_count == 1  # 仅1条有效

        loaded = load_chi_square_results('ssq', 'A', db_path=temp_db)
        assert len(loaded) == 1
        assert loaded[0]['label_dimension'] == 'dun_ju'

    def test_load_returns_label_dimension(self, temp_db):
        """load 返回值包含 label_dimension 字段"""
        results = [{
            'label_dimension': 'dun_ju', 'mapping_scheme': 'A',
            'chi2': 100.0, 'df': 17, 'p_value': 0.05,
            'p_adjusted': 1.0, 'significant': False,
            'cramers_v': 0.02, 'test_count': 594,
        }]

        save_chi_square_results(results, 'ssq', db_path=temp_db)
        loaded = load_chi_square_results('ssq', 'A', db_path=temp_db)

        assert len(loaded) == 1
        assert 'label_dimension' in loaded[0]
        assert loaded[0]['label_dimension'] == 'dun_ju'
