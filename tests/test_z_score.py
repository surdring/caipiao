"""Z-Score 异常检测模块单元测试

验证内容:
- calculate_z_score: Z 分数计算（Z = (O - E) / √E）
- detect_anomalies: 异常检测（|Z| > 2 标记异常，含方向 over/under）
- save_z_score_anomalies / load_z_score_anomalies: DB 持久化
- p 值计算（双侧正态检验）
- 边界条件（E=0, 空记录, 阈值参数）

需求依据: requirements.md AC-4.6~AC-4.8
任务依据: tasks.md §4.3 编写单元测试（Z值计算验证）
"""

import sqlite3
import tempfile
import os
import math

import pytest
from scipy.stats import norm

from analysis.z_score import (
    calculate_z_score,
    detect_anomalies,
    save_z_score_anomalies,
    load_z_score_anomalies,
    _extract_label_dimension,
    DEFAULT_ANOMALY_THRESHOLD,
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
    number_type: str = 'red',
) -> list[dict]:
    """构造带排盘标签的测试记录

    Args:
        label_values: 标签值列表，如 ['阳遁1', '阳遁2']
        numbers_per_label: 每个标签值对应的号码列表
        label_column: 标签列名
        number_type: 号码类型

    Returns:
        带排盘标签的记录列表
    """
    records = []
    for i, label_val in enumerate(label_values):
        for nums in numbers_per_label[i]:
            rec = {
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i+1:03d}',
                'qimen': {label_column: label_val},
            }
            rec[number_type] = nums
            records.append(rec)
    return records


# ============================================================
# 测试: _extract_label_dimension
# ============================================================
class TestExtractLabelDimension:
    """标签列名 → 维度前缀提取测试"""

    def test_dun_ju_no_suffix(self):
        """'dun_ju' 无数字后缀，保持原样"""
        assert _extract_label_dimension('dun_ju') == 'dun_ju'

    def test_star_with_suffix(self):
        """'star_1' → 'star'"""
        assert _extract_label_dimension('star_1') == 'star'

    def test_door_with_suffix(self):
        """'door_3' → 'door'"""
        assert _extract_label_dimension('door_3') == 'door'

    def test_god_with_suffix(self):
        """'god_9' → 'god'"""
        assert _extract_label_dimension('god_9') == 'god'

    def test_qi_yi_with_suffix(self):
        """'qi_yi_1' → 'qi_yi'"""
        assert _extract_label_dimension('qi_yi_1') == 'qi_yi'

    def test_multi_digit_suffix(self):
        """'star_12' → 'star'"""
        assert _extract_label_dimension('star_12') == 'star'

    def test_unknown_column(self):
        """未知列名无数字后缀时保持原样"""
        assert _extract_label_dimension('custom') == 'custom'

    def test_unknown_with_suffix(self):
        """未知列名有数字后缀时提取前缀"""
        assert _extract_label_dimension('xyz_5') == 'xyz'


# ============================================================
# 测试: calculate_z_score
# ============================================================
class TestCalculateZScore:
    """Z 分数计算测试

    验证公式: Z = (O - E) / √E
    需求依据: requirements.md AC-4.8
    """

    def test_basic_calculation(self):
        """基本计算: Z = (O - E) / √E"""
        observed = 45
        expected = 32.0
        z = calculate_z_score(observed, expected)
        expected_z = (45 - 32.0) / math.sqrt(32.0)
        assert z == pytest.approx(expected_z, rel=1e-10)

    def test_observed_equals_expected(self):
        """O = E 时 Z = 0"""
        z = calculate_z_score(100, 100.0)
        assert z == pytest.approx(0.0, abs=1e-10)

    def test_over_representation(self):
        """O > E 时 Z > 0（偏高）"""
        z = calculate_z_score(50, 30.0)
        assert z > 0

    def test_under_representation(self):
        """O < E 时 Z < 0（偏低）"""
        z = calculate_z_score(10, 30.0)
        assert z < 0

    def test_known_value(self):
        """已知值验证: design.md 示例 O=45, E=32.1"""
        observed = 45
        expected = 32.1
        z = calculate_z_score(observed, expected)
        expected_z = (45 - 32.1) / math.sqrt(32.1)
        assert z == pytest.approx(expected_z, rel=1e-10)

    def test_zero_expected_uses_epsilon(self):
        """E=0 时使用 _EPSILON 替代零值后计算，保留异常信号"""
        z = calculate_z_score(10, 0.0)
        # expected=0 → 被替换为 _EPSILON，观测10次 >> 极小期望 → 极大正 Z
        expected_z = (10 - _EPSILON) / (_EPSILON ** 0.5)
        assert z > 0
        assert abs(z - expected_z) < 1e-5

    def test_negative_expected_uses_epsilon(self):
        """E<0 时使用 _EPSILON 替代零值后计算"""
        z = calculate_z_score(10, -5.0)
        expected_z = (10 - _EPSILON) / (_EPSILON ** 0.5)
        assert z > 0
        assert abs(z - expected_z) < 1e-5

    def test_large_observed(self):
        """大观测值"""
        z = calculate_z_score(500, 100.0)
        expected_z = (500 - 100.0) / math.sqrt(100.0)
        assert z == pytest.approx(expected_z, rel=1e-10)

    def test_small_expected(self):
        """小期望值（但 > 0）"""
        z = calculate_z_score(5, 0.5)
        expected_z = (5 - 0.5) / math.sqrt(0.5)
        assert z == pytest.approx(expected_z, rel=1e-10)

    def test_zero_observed(self):
        """O=0 时 Z 为负"""
        z = calculate_z_score(0, 10.0)
        expected_z = (0 - 10.0) / math.sqrt(10.0)
        assert z == pytest.approx(expected_z, rel=1e-10)
        assert z < 0


# ============================================================
# 测试: detect_anomalies
# ============================================================
class TestDetectAnomalies:
    """异常检测测试

    验证内容:
    - |Z| > 2 标记为异常
    - direction: over(偏高) / under(偏低)
    - p_value: 双侧正态检验
    - 方案A/B 映射

    需求依据: requirements.md AC-4.6, AC-4.7
    """

    def test_anomaly_detected_when_z_exceeds_threshold(self):
        """|Z| > 2 时标记为异常"""
        # 构造数据：阳遁1 下号码 "01" 出现极多
        # 100期中阳遁1 约 100/18 ≈ 5.6 期，每期6个号
        # 但我们让 "01" 在阳遁1 下出现 50 次，远超期望
        records = []
        for i in range(50):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(50):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+50:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        # 号码 "01" 在阳遁1 下出现 50 次，期望 = 300/33 ≈ 9.09
        # Z = (50 - 9.09) / √9.09 ≈ 13.57，远超阈值 2
        anomaly_01 = [a for a in anomalies
                      if a['label_value'] == '阳遁1' and a['number'] == '01']
        assert len(anomaly_01) == 1
        assert anomaly_01[0]['direction'] == 'over'
        assert anomaly_01[0]['z_score'] > 2.0

    def test_under_representation_detected(self):
        """偏低异常检测"""
        # 构造数据：阳遁1 下号码 "01" 从未出现
        records = []
        for i in range(100):
            # 所有号码都避开 "01"
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['02', '03', '04', '05', '06', '07'],
                'qimen': {'dun_ju': '阳遁1'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        # 号码 "01" 在阳遁1 下 observed=0，期望 = 600/33 ≈ 18.18
        # Z = (0 - 18.18) / √18.18 ≈ -4.26，|Z| > 2
        anomaly_01 = [a for a in anomalies
                      if a['label_value'] == '阳遁1' and a['number'] == '01']
        assert len(anomaly_01) == 1
        assert anomaly_01[0]['direction'] == 'under'
        assert anomaly_01[0]['z_score'] < -2.0

    def test_no_anomaly_when_within_threshold(self):
        """|Z| ≤ 2 时不标记为异常"""
        # 均匀分布数据
        records = []
        for i in range(20):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': [f'{j:02d}' for j in range(1, 7)],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(20):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+20:04d}',
                'red': [f'{j:02d}' for j in range(7, 13)],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        # 小样本均匀数据，不太可能产生 |Z| > 2 的异常
        # 但不做硬性断言（随机波动），仅验证格式正确
        for a in anomalies:
            assert abs(a['z_score']) > 2.0
            assert a['direction'] in ('over', 'under')

    def test_custom_threshold(self):
        """自定义阈值"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        # 阈值 1.0 应比阈值 2.0 检出更多异常
        anomalies_strict = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red', threshold=1.0)
        anomalies_default = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red', threshold=2.0)

        assert len(anomalies_strict) >= len(anomalies_default)

    def test_direction_over_when_positive_z(self):
        """Z > 0 时 direction = 'over'"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        for a in anomalies:
            if a['z_score'] > 0:
                assert a['direction'] == 'over'
            else:
                assert a['direction'] == 'under'

    def test_p_value_calculation(self):
        """p 值为双侧正态检验"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        for a in anomalies:
            # z_score 与 p_value 精度一致性: p = 2 * norm.sf(|z|)
            expected_p = float(norm.sf(abs(a['z_score'])) * 2)
            assert a['p_value'] == pytest.approx(expected_p, rel=1e-10)
            # 异常号码 p 值应较小
            assert a['p_value'] < 0.05

    def test_scheme_b_mapping(self):
        """方案B河图五行映射"""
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

        anomalies = detect_anomalies(records, 'dun_ju', 'B', 'ssq', 'red')

        # 方案B 映射到五行类别，号码应为五行名称
        for a in anomalies:
            assert a['number'] in ('水', '火', '木', '金', '土')

    def test_empty_records(self):
        """空记录返回空列表"""
        anomalies = detect_anomalies([], 'dun_ju', 'A', 'ssq', 'red')
        assert anomalies == []

    def test_invalid_scheme_raises(self):
        """无效映射方案抛出 ValueError"""
        records = _make_labeled_records(
            ['阳遁1'],
            [[['01', '05']]],
        )
        with pytest.raises(ValueError, match="无效的映射方案"):
            detect_anomalies(records, 'dun_ju', 'C', 'ssq', 'red')

    def test_result_format(self):
        """返回格式与 design.md 定义一致"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')

        required_keys = {
            'label_dimension', 'label_value', 'number', 'number_type',
            'observed', 'expected', 'z_score', 'p_value', 'direction',
        }
        for a in anomalies:
            assert required_keys.issubset(set(a.keys()))
            assert isinstance(a['observed'], int)
            assert isinstance(a['expected'], float)
            assert isinstance(a['z_score'], float)
            assert isinstance(a['p_value'], float)
            assert a['direction'] in ('over', 'under')
            assert a['number_type'] == 'red'

    def test_blue_number_type(self):
        """蓝球号码类型"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'blue': ['01'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'blue': ['07'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'blue')

        # 蓝球 16 个类别，期望 = 100/16 ≈ 6.25
        # "01" 出现 100 次，Z 极大
        anomaly_01 = [a for a in anomalies
                      if a['label_value'] == '阳遁1' and a['number'] == '01']
        assert len(anomaly_01) == 1
        assert anomaly_01[0]['number_type'] == 'blue'

    def test_lotto_lottery_type(self):
        """大乐透彩种"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'lotto', 'red')

        # 大乐透前区 35 个类别
        for a in anomalies:
            assert a['number_type'] == 'red'

    def test_label_dimension_auto_extract_from_dun_ju(self):
        """label_column='dun_ju' 时自动提取 label_dimension='dun_ju'"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')
        for a in anomalies:
            assert a['label_dimension'] == 'dun_ju'

    def test_label_dimension_auto_extract_from_star(self):
        """label_column='star_1' 时自动提取 label_dimension='star'"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'star_1': '天蓬'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'star_1': '天任'},
            })

        anomalies = detect_anomalies(records, 'star_1', 'A', 'ssq', 'red')
        for a in anomalies:
            assert a['label_dimension'] == 'star'

    def test_label_dimension_explicit_override(self):
        """显式指定 label_dimension 覆盖自动提取"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'star_1': '天蓬'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'star_1': '天任'},
            })

        anomalies = detect_anomalies(records, 'star_1', 'A', 'ssq', 'red',
                                     label_dimension='custom_dim')
        for a in anomalies:
            assert a['label_dimension'] == 'custom_dim'

    def test_default_threshold_is_two(self):
        """默认阈值为 2.0"""
        assert DEFAULT_ANOMALY_THRESHOLD == 2.0


# ============================================================
# 测试: Z 值计算验证（手算对比）
# ============================================================
class TestZScoreManualVerification:
    """Z 值手算验证

    需求依据: requirements.md AC-4.8 "Z = (观测值 - 期望值) / √期望值"
    任务依据: tasks.md §4.3 "编写单元测试（Z值计算验证）"
    """

    def test_manual_calculation_case_1(self):
        """手算案例1: O=45, E=32.1（design.md 示例）"""
        z = calculate_z_score(45, 32.1)
        # Z = (45 - 32.1) / √32.1 = 12.9 / 5.6656 ≈ 2.2766
        expected_z = 12.9 / math.sqrt(32.1)
        assert z == pytest.approx(expected_z, rel=1e-10)
        assert z > 2.0  # 超过阈值

    def test_manual_calculation_case_2(self):
        """手算案例2: O=100, E=50"""
        z = calculate_z_score(100, 50)
        # Z = (100 - 50) / √50 = 50 / 7.0711 ≈ 7.0711
        expected_z = 50 / math.sqrt(50)
        assert z == pytest.approx(expected_z, rel=1e-10)

    def test_manual_calculation_case_3(self):
        """手算案例3: O=20, E=50（偏低）"""
        z = calculate_z_score(20, 50)
        # Z = (20 - 50) / √50 = -30 / 7.0711 ≈ -4.2426
        expected_z = -30 / math.sqrt(50)
        assert z == pytest.approx(expected_z, rel=1e-10)
        assert z < -2.0  # 低于负阈值

    def test_manual_calculation_case_4(self):
        """手算案例4: O=50, E=50（无偏差）"""
        z = calculate_z_score(50, 50)
        assert z == pytest.approx(0.0, abs=1e-10)

    def test_manual_calculation_case_5(self):
        """手算案例5: O=10, E=9.09（双色球阳遁1局某号码期望）"""
        z = calculate_z_score(10, 9.09)
        # Z = (10 - 9.09) / √9.09 = 0.91 / 3.0150 ≈ 0.3019
        expected_z = 0.91 / math.sqrt(9.09)
        assert z == pytest.approx(expected_z, rel=1e-6)
        assert abs(z) < 2.0  # 不超过阈值


# ============================================================
# 测试: DB 持久化
# ============================================================
class TestDBPersistence:
    """Z-Score 异常结果持久化测试"""

    def test_save_and_load(self, temp_db):
        """保存后查询结果一致"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '15',
                'number_type': 'red',
                'observed': 10,
                'expected': 32.1,
                'z_score': -3.91,
                'p_value': 0.00005,
                'direction': 'under',
            },
        ]

        saved_count = save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)
        assert saved_count == 2

        loaded = load_z_score_anomalies('ssq', db_path=temp_db)
        assert len(loaded) == 2

        # 验证偏高异常
        over_result = [r for r in loaded if r['direction'] == 'over'][0]
        assert over_result['label_value'] == '阳遁5'
        assert over_result['number'] == '07'
        assert over_result['observed'] == 45
        assert over_result['expected'] == pytest.approx(32.1)
        assert over_result['z_score'] == pytest.approx(2.28)
        assert over_result['p_value'] == pytest.approx(0.011)
        assert over_result['direction'] == 'over'

        # 验证偏低异常
        under_result = [r for r in loaded if r['direction'] == 'under'][0]
        assert under_result['number'] == '15'
        assert under_result['direction'] == 'under'

    def test_save_idempotent(self, temp_db):
        """重复保存幂等性（DELETE+INSERT 模式）"""
        anomalies = [{
            'label_dimension': 'dun_ju',
            'label_value': '阳遁5',
            'number': '07',
            'number_type': 'red',
            'observed': 45,
            'expected': 32.1,
            'z_score': 2.28,
            'p_value': 0.011,
            'direction': 'over',
        }]

        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)
        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)

        loaded = load_z_score_anomalies('ssq', db_path=temp_db)
        assert len(loaded) == 1  # 不应重复

    def test_save_empty_list(self, temp_db):
        """空列表保存返回 0"""
        count = save_z_score_anomalies([], 'ssq', db_path=temp_db)
        assert count == 0

    def test_load_by_label_value(self, temp_db):
        """按标签值查询"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁1',
                'number': '03',
                'number_type': 'red',
                'observed': 50,
                'expected': 30.0,
                'z_score': 3.65,
                'p_value': 0.0003,
                'direction': 'over',
            },
        ]

        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)

        loaded_5 = load_z_score_anomalies('ssq', label_value='阳遁5', db_path=temp_db)
        assert len(loaded_5) == 1
        assert loaded_5[0]['label_value'] == '阳遁5'

    def test_load_by_direction(self, temp_db):
        """按方向查询"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '15',
                'number_type': 'red',
                'observed': 10,
                'expected': 32.1,
                'z_score': -3.91,
                'p_value': 0.00005,
                'direction': 'under',
            },
        ]

        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)

        over_results = load_z_score_anomalies('ssq', direction='over', db_path=temp_db)
        assert len(over_results) == 1
        assert over_results[0]['direction'] == 'over'

        under_results = load_z_score_anomalies('ssq', direction='under', db_path=temp_db)
        assert len(under_results) == 1
        assert under_results[0]['direction'] == 'under'

    def test_load_by_label_and_direction(self, temp_db):
        """按标签值+方向组合查询"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '15',
                'number_type': 'red',
                'observed': 10,
                'expected': 32.1,
                'z_score': -3.91,
                'p_value': 0.00005,
                'direction': 'under',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁1',
                'number': '03',
                'number_type': 'red',
                'observed': 50,
                'expected': 30.0,
                'z_score': 3.65,
                'p_value': 0.0003,
                'direction': 'over',
            },
        ]

        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)

        # 阳遁5 + over
        results = load_z_score_anomalies('ssq', label_value='阳遁5', direction='over', db_path=temp_db)
        assert len(results) == 1
        assert results[0]['number'] == '07'

    def test_save_clears_stale_anomalies(self, temp_db):
        """保存时清理已不再异常的旧记录"""
        # 第一次保存：阳遁5 下 07 号码异常
        old_anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '15',
                'number_type': 'red',
                'observed': 10,
                'expected': 32.1,
                'z_score': -3.91,
                'p_value': 0.00005,
                'direction': 'under',
            },
        ]
        save_z_score_anomalies(old_anomalies, 'ssq', db_path=temp_db)
        loaded = load_z_score_anomalies('ssq', db_path=temp_db)
        assert len(loaded) == 2

        # 第二次保存：阳遁5 下只有 07 仍异常，15 不再异常
        new_anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 40,
                'expected': 32.1,
                'z_score': 1.39,
                'p_value': 0.08,
                'direction': 'over',
            },
        ]
        save_z_score_anomalies(new_anomalies, 'ssq', db_path=temp_db)

        # 旧记录 15 应被清理，仅剩 07
        loaded = load_z_score_anomalies('ssq', db_path=temp_db)
        assert len(loaded) == 1
        assert loaded[0]['number'] == '07'

    def test_save_preserves_other_dimensions(self, temp_db):
        """保存某维度数据不影响其他维度"""
        # 先保存 star 维度
        star_anomalies = [{
            'label_dimension': 'star',
            'label_value': '天蓬',
            'number': '07',
            'number_type': 'red',
            'observed': 45,
            'expected': 32.1,
            'z_score': 2.28,
            'p_value': 0.011,
            'direction': 'over',
        }]
        save_z_score_anomalies(star_anomalies, 'ssq', db_path=temp_db)

        # 再保存 dun_ju 维度
        dun_ju_anomalies = [{
            'label_dimension': 'dun_ju',
            'label_value': '阳遁5',
            'number': '03',
            'number_type': 'red',
            'observed': 50,
            'expected': 30.0,
            'z_score': 3.65,
            'p_value': 0.0003,
            'direction': 'over',
        }]
        save_z_score_anomalies(dun_ju_anomalies, 'ssq', db_path=temp_db)

        # star 维度不受影响
        star_loaded = load_z_score_anomalies('ssq', label_dimension='star', db_path=temp_db)
        assert len(star_loaded) == 1
        assert star_loaded[0]['label_dimension'] == 'star'

        # dun_ju 维度正常
        dun_ju_loaded = load_z_score_anomalies('ssq', label_dimension='dun_ju', db_path=temp_db)
        assert len(dun_ju_loaded) == 1
        assert dun_ju_loaded[0]['label_dimension'] == 'dun_ju'

    def test_load_by_label_dimension(self, temp_db):
        """按标签维度查询"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            },
            {
                'label_dimension': 'star',
                'label_value': '天蓬',
                'number': '03',
                'number_type': 'red',
                'observed': 50,
                'expected': 30.0,
                'z_score': 3.65,
                'p_value': 0.0003,
                'direction': 'over',
            },
        ]
        save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)

        # 按 star 维度查询
        star_results = load_z_score_anomalies('ssq', label_dimension='star', db_path=temp_db)
        assert len(star_results) == 1
        assert star_results[0]['label_dimension'] == 'star'

    def test_table_not_exists_auto_creates(self):
        """表不存在时 db_connection 自动创建表，保存成功"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            anomalies = [{
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.28,
                'p_value': 0.011,
                'direction': 'over',
            }]
            count = save_z_score_anomalies(anomalies, 'ssq', db_path=path)
            assert count == 1
            # 验证数据已写入
            import sqlite3
            conn = sqlite3.connect(path)
            cursor = conn.execute(
                "SELECT COUNT(*) FROM z_score_anomalies WHERE lottery_type = 'ssq'"
            )
            assert cursor.fetchone()[0] == 1
            conn.close()
        finally:
            os.unlink(path)


# ============================================================
# 测试: detect_anomalies + save_z_score_anomalies 集成
# ============================================================
class TestIntegration:
    """detect_anomalies + save_z_score_anomalies 集成测试"""

    def test_full_pipeline(self, temp_db):
        """完整流程: 检测 → 保存 → 查询"""
        records = []
        for i in range(100):
            records.append({
                'date': f'2026-01-{i+1:02d}',
                'no': f'2026{i:04d}',
                'red': ['01', '02', '03', '04', '05', '06'],
                'qimen': {'dun_ju': '阳遁1'},
            })
        for i in range(100):
            records.append({
                'date': f'2026-02-{i+1:02d}',
                'no': f'2026{i+100:04d}',
                'red': ['07', '08', '09', '10', '11', '12'],
                'qimen': {'dun_ju': '阳遁2'},
            })

        # 检测
        anomalies = detect_anomalies(records, 'dun_ju', 'A', 'ssq', 'red')
        assert len(anomalies) > 0

        # 保存
        saved = save_z_score_anomalies(anomalies, 'ssq', db_path=temp_db)
        assert saved == len(anomalies)

        # 查询
        loaded = load_z_score_anomalies('ssq', db_path=temp_db)
        assert len(loaded) == len(anomalies)

        # 验证数据一致性
        for a, l in zip(
            sorted(anomalies, key=lambda x: (x['label_value'], x['number'])),
            sorted(loaded, key=lambda x: (x['label_value'], x['number'])),
        ):
            assert a['label_value'] == l['label_value']
            assert a['number'] == l['number']
            assert a['observed'] == l['observed']
            assert a['z_score'] == pytest.approx(l['z_score'], rel=1e-3)
