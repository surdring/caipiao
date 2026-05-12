"""增量更新算法模块单元测试

验证内容:
- StatisticsBaseline 数据结构
- load_statistics_baseline(): 从 DB 加载基线
- incremental_update_frequency(): 频次增量更新（含宫位五行过滤）
- incremental_update_zscore(): Z-Score 增量更新
- incremental_update_chi_square(): 卡方检验增量更新
- incremental_update_anomalies(): 异常检测增量更新
- save_updated_baseline(): 基线写回 DB
- 核心验证：增量更新与全量重算结果一致

设计依据: design.md §4.5
任务依据: tasks.md §4.5
"""

import sqlite3
import tempfile
import os
import json
import math

import numpy as np
import pytest
from scipy.stats import chi2_contingency, norm

from analysis.incremental_update import (
    StatisticsBaseline,
    load_statistics_baseline,
    incremental_update_frequency,
    incremental_update_zscore,
    incremental_update_chi_square,
    incremental_update_anomalies,
    save_updated_baseline,
    save_zscore_to_baseline,
    _map_freq_to_wuxing,
)
from analysis.frequency import (
    calculate_frequency_by_ju,
    calculate_frequency_by_star,
    calculate_frequency_by_door,
    save_frequency_to_baseline,
)
from analysis.chi_square import (
    calculate_expected_frequency,
    chi_square_test,
    save_chi_square_results,
    calculate_test_count,
)
from analysis.z_score import calculate_z_score, save_z_score_anomalies
from analysis.mapping import get_numbers_for_palace, get_all_wuxing_categories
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


def _make_qimen(
    dun_ju: str = '阳遁1',
    star_names: list[str] = None,
    door_names: list[str] = None,
    god_names: list[str] = None,
    qi_yi_names: list[str] = None,
) -> dict:
    """构造排盘标签字典

    Args:
        dun_ju: 局数标签
        star_names: 九宫九星名称列表（长度9，索引0=宫1）
        door_names: 九宫八门名称列表（长度9）
        god_names: 九宫八神名称列表（长度9）
        qi_yi_names: 九宫三奇六仪名称列表（长度9）
    """
    qimen = {'dun_ju': dun_ju}
    default_stars = ['天蓬', '天芮', '天冲', '天辅', '天禽', '天心', '天柱', '天任', '天英']
    default_doors = ['休门', '死门', '伤门', '杜门', '', '开门', '惊门', '生门', '景门']
    default_gods = ['值符', '腾蛇', '太阴', '六合', '白虎', '玄武', '九地', '九天', '']
    default_qi_yi = ['戊', '己', '庚', '辛', '壬', '癸', '丁', '丙', '乙']

    for i, name in enumerate(star_names or default_stars):
        qimen[f'star_{i + 1}'] = name
    for i, name in enumerate(door_names or default_doors):
        qimen[f'door_{i + 1}'] = name
    for i, name in enumerate(god_names or default_gods):
        qimen[f'god_{i + 1}'] = name
    for i, name in enumerate(qi_yi_names or default_qi_yi):
        qimen[f'qi_yi_{i + 1}'] = name

    return qimen


def _make_record(
    red: list[str],
    blue: list[str] = None,
    dun_ju: str = '阳遁1',
    **qimen_kwargs,
) -> dict:
    """构造单条开奖记录"""
    return {
        'date': '2026-04-24',
        'no': '2026048',
        'red': red,
        'blue': blue or [red[0]] if red else ['01'],
        'qimen': _make_qimen(dun_ju=dun_ju, **qimen_kwargs),
    }


def _compute_full_frequency_dun_ju(
    records: list[dict],
    lottery_type: str = 'ssq',
    number_type: str = 'red',
) -> dict[str, dict[str, int]]:
    """全量计算 dun_ju 频次（不依赖 DB）"""
    max_num = 33 if lottery_type == 'ssq' else 35
    if number_type == 'blue':
        max_num = 16 if lottery_type == 'ssq' else 12
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    freq = {}
    for rec in records:
        qimen = rec.get('qimen', {})
        label_val = qimen.get('dun_ju', '')
        if not label_val:
            continue
        numbers = rec.get(number_type, [])
        if label_val not in freq:
            freq[label_val] = {n: 0 for n in all_numbers}
        for num in numbers:
            if num in freq[label_val]:
                freq[label_val][num] += 1
    return freq


def _compute_full_frequency_palace_dim(
    records: list[dict],
    dim: str,
    lottery_type: str = 'ssq',
    number_type: str = 'red',
) -> dict[str, dict[str, int]]:
    """全量计算九宫维度（star/door/god/qi_yi）频次（不依赖 DB）"""
    max_num = 33 if lottery_type == 'ssq' else 35
    if number_type == 'blue':
        max_num = 16 if lottery_type == 'ssq' else 12
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    freq = {}
    for rec in records:
        qimen = rec.get('qimen', {})
        numbers = rec.get(number_type, [])
        if not numbers:
            continue
        for palace in range(1, 10):
            if dim == 'door' and palace == 5:
                continue
            label_val = qimen.get(f'{dim}_{palace}', '')
            if not label_val:
                continue
            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)
            if label_val not in freq:
                freq[label_val] = {n: 0 for n in all_numbers}
            for num in numbers:
                if num in palace_numbers and num in freq[label_val]:
                    freq[label_val][num] += 1
    return freq


def _compute_full_zscore(freq: dict[str, dict[str, int]]) -> dict[str, dict[str, dict]]:
    """全量计算 Z-Score"""
    z_scores = {}
    for label_val, number_freqs in freq.items():
        total = sum(number_freqs.values())
        cat_count = len(number_freqs)
        if total <= 0 or cat_count <= 0:
            continue
        expected = calculate_expected_frequency(total, cat_count)
        z_data = {}
        for item, observed in number_freqs.items():
            z = round(calculate_z_score(observed, expected), 4)
            direction = 'over' if z > 0 else ('under' if z < 0 else 'normal')
            p_value = round(float(norm.sf(abs(z)) * 2), 6)
            z_data[item] = {'z_score': z, 'p_value': p_value, 'direction': direction}
        z_scores[label_val] = z_data
    return z_scores


# ============================================================
# 测试: StatisticsBaseline 数据结构
# ============================================================
class TestStatisticsBaseline:
    """统计基线数据结构测试"""

    def test_default_values(self):
        """默认值为空"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        assert baseline.lottery_type == 'ssq'
        assert baseline.last_update == ''
        assert baseline.total_records == 0
        assert baseline.frequencies == {}
        assert baseline.z_scores == {}
        assert baseline.chi_square_results == []
        assert baseline.anomalies == []

    def test_custom_values(self):
        """自定义初始值"""
        baseline = StatisticsBaseline(
            lottery_type='lotto',
            total_records=100,
            last_update='2026-04-24',
            frequencies={'dun_ju': {'阳遁1': {'01': 5}}},
        )
        assert baseline.lottery_type == 'lotto'
        assert baseline.total_records == 100
        assert 'dun_ju' in baseline.frequencies


# ============================================================
# 测试: incremental_update_frequency
# ============================================================
class TestIncrementalUpdateFrequency:
    """频次增量更新测试"""

    def test_dun_ju_increment(self):
        """dun_ju 维度频次 +1"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        baseline.frequencies['dun_ju'] = {
            '阳遁1': {n: 10 for n in all_numbers},
        }

        record = _make_record(['01', '05', '12', '18', '25', '33'], dun_ju='阳遁1')
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')

        assert 'dun_ju' in affected
        for num in ['01', '05', '12', '18', '25', '33']:
            assert baseline.frequencies['dun_ju']['阳遁1'][num] == 11
        assert baseline.frequencies['dun_ju']['阳遁1']['02'] == 10
        assert baseline.total_records == 1

    def test_new_label_value_initialization(self):
        """新标签值自动初始化"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        record = _make_record(['01', '05', '12'], dun_ju='阴遁9')
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')

        assert 'dun_ju' in affected
        assert '阴遁9' in baseline.frequencies['dun_ju']
        assert baseline.frequencies['dun_ju']['阴遁9']['01'] == 1
        assert baseline.frequencies['dun_ju']['阴遁9']['02'] == 0

    def test_star_dimension_palace_filtering(self):
        """star 维度宫位五行过滤"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        # 宫1=水，对应号码 01,06,11,16,21,26,31
        record = _make_record(['01', '05', '12', '18', '25', '33'])
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')

        assert 'star' in affected
        # 天蓬在宫1（水），只有 01 属于水组
        assert baseline.frequencies['star']['天蓬']['01'] == 1
        # 05 不属于水组，不应被计入天蓬
        assert baseline.frequencies['star']['天蓬']['05'] == 0

    def test_door_dimension_skip_palace_5(self):
        """door 维度跳过5宫"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        record = _make_record(['01', '05', '12'])
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')

        assert 'door' in affected
        # door_5 为空字符串，不应产生标签值
        for label_val in baseline.frequencies.get('door', {}):
            assert label_val != ''

    def test_empty_qimen(self):
        """空排盘标签返回空集合"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        record = {'red': ['01', '05'], 'qimen': {}}
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')
        assert affected == set()

    def test_empty_numbers(self):
        """空号码返回空集合"""
        baseline = StatisticsBaseline(lottery_type='ssq')
        record = _make_record([], dun_ju='阳遁1')
        affected = incremental_update_frequency(baseline, record, 'ssq', 'red')
        assert affected == set()


# ============================================================
# 测试: incremental_update_zscore
# ============================================================
class TestIncrementalUpdateZscore:
    """Z-Score 增量更新测试"""

    def test_zscore_recalculation(self):
        """Z-Score 重算受影响标签"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        freq = {'阳遁1': {n: 10 for n in all_numbers}}
        # 让 01 有偏差
        freq['阳遁1']['01'] = 20

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = freq

        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        z_data = baseline.z_scores['dun_ju']['阳遁1']
        total = sum(freq['阳遁1'].values())
        expected = calculate_expected_frequency(total, 33)
        expected_z = round(calculate_z_score(20, expected), 4)
        assert z_data['01']['z_score'] == expected_z

    def test_zscore_only_affected_dimensions(self):
        """只重算受影响维度"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {'阳遁1': {n: 10 for n in all_numbers}}
        baseline.frequencies['star'] = {'天蓬': {n: 5 for n in all_numbers}}
        baseline.z_scores['star'] = {'天蓬': {'01': {'z_score': 0.0, 'p_value': 1.0, 'direction': 'normal'}}}

        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        # star 维度不应被重算
        assert baseline.z_scores['star']['天蓬']['01']['z_score'] == 0.0
        # dun_ju 维度应被重算
        assert '阳遁1' in baseline.z_scores['dun_ju']


# ============================================================
# 测试: incremental_update_chi_square
# ============================================================
class TestIncrementalUpdateChiSquare:
    """卡方检验增量更新测试"""

    def test_chi_square_from_frequency(self):
        """从频次数据重建列联表计算卡方"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {
            '阳遁1': {n: 50 for n in all_numbers},
            '阳遁2': {n: 50 for n in all_numbers},
        }

        results = incremental_update_chi_square(baseline, {'dun_ju'}, 'ssq', 'red')

        assert len(results) == 2  # 方案A + 方案B
        schemes = {r['mapping_scheme'] for r in results}
        assert schemes == {'A', 'B'}
        for r in results:
            assert r['label_dimension'] == 'dun_ju'
            assert r['n'] > 0

    def test_chi_square_matches_scipy(self):
        """卡方结果与 scipy 直接计算一致"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        # 构造有偏差的频次
        freq_a = {n: 50 for n in all_numbers}
        freq_a['01'] = 80
        freq_b = {n: 50 for n in all_numbers}
        freq_b['01'] = 20

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {'阳遁1': freq_a, '阳遁2': freq_b}

        results = incremental_update_chi_square(baseline, {'dun_ju'}, 'ssq', 'red')
        result_a = [r for r in results if r['mapping_scheme'] == 'A'][0]

        # 用 scipy 直接验证
        row_a = [freq_a.get(c, 0) for c in all_numbers]
        row_b = [freq_b.get(c, 0) for c in all_numbers]
        table = np.array([row_a, row_b], dtype=np.float64)
        chi2_scipy, p_scipy, dof_scipy, _ = chi2_contingency(table, correction=False)

        assert result_a['chi2'] == pytest.approx(chi2_scipy, abs=0.001)
        assert result_a['p_value'] == pytest.approx(p_scipy, abs=0.001)


# ============================================================
# 测试: incremental_update_anomalies
# ============================================================
class TestIncrementalUpdateAnomalies:
    """异常检测增量更新测试"""

    def test_detect_anomalies(self):
        """检测异常号码"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        freq = {'阳遁1': {n: 10 for n in all_numbers}}
        freq['阳遁1']['01'] = 50  # 极端偏高

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = freq

        # 先算 Z-Score
        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        # 再检测异常
        anomalies = incremental_update_anomalies(baseline, {'dun_ju'}, 'ssq', 'red', threshold=2.0)

        # 01 的 Z-Score 应该超过阈值
        anomaly_01 = [a for a in anomalies if a['number'] == '01']
        assert len(anomaly_01) == 1
        assert anomaly_01[0]['direction'] == 'over'

    def test_no_anomalies_for_uniform(self):
        """均匀数据无异常"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        freq = {'阳遁1': {n: 100 for n in all_numbers}}

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = freq
        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        anomalies = incremental_update_anomalies(baseline, {'dun_ju'}, 'ssq', 'red', threshold=2.0)
        assert len(anomalies) == 0


# ============================================================
# 测试: load_statistics_baseline / save_updated_baseline
# ============================================================
class TestDBPersistence:
    """DB 持久化测试"""

    def test_save_and_load(self, temp_db):
        """保存后加载结果一致"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {
            '阳遁1': {n: 10 for n in all_numbers},
            '阳遁2': {n: 8 for n in all_numbers},
        }
        baseline.total_records = 100
        baseline.last_update = '2026-04-24'

        # 保存频次
        save_frequency_to_baseline('ssq', 'dun_ju', baseline.frequencies['dun_ju'], db_path=temp_db)

        # 保存卡方结果
        chi_results = [{
            'label_dimension': 'dun_ju', 'mapping_scheme': 'A',
            'chi2': 50.0, 'df': 32, 'p_value': 0.05,
            'p_adjusted': 1.0, 'significant': False,
            'cramers_v': 0.01, 'test_count': 594,
        }]
        save_chi_square_results(chi_results, 'ssq', db_path=temp_db)

        # 加载
        loaded = load_statistics_baseline('ssq', db_path=temp_db)
        assert loaded.lottery_type == 'ssq'
        assert 'dun_ju' in loaded.frequencies
        assert '阳遁1' in loaded.frequencies['dun_ju']
        assert loaded.frequencies['dun_ju']['阳遁1']['01'] == 10
        assert len(loaded.chi_square_results) >= 1

    def test_save_updated_baseline(self, temp_db):
        """save_updated_baseline 写回后可重新加载"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {
            '阳遁1': {n: 10 for n in all_numbers},
        }
        baseline.chi_square_results = [{
            'label_dimension': 'dun_ju', 'mapping_scheme': 'A',
            'chi2': 50.0, 'df': 32, 'p_value': 0.05,
            'p_adjusted': 1.0, 'significant': False,
            'cramers_v': 0.01, 'test_count': 594,
        }]

        save_updated_baseline(baseline, {'dun_ju'}, 'ssq', db_path=temp_db)

        loaded = load_statistics_baseline('ssq', db_path=temp_db)
        assert '阳遁1' in loaded.frequencies.get('dun_ju', {})

    def test_load_empty_db(self, temp_db):
        """空 DB 返回空基线"""
        baseline = load_statistics_baseline('ssq', db_path=temp_db)
        assert baseline.lottery_type == 'ssq'
        assert baseline.total_records == 0


# ============================================================
# 核心验证: 增量更新与全量重算结果一致
# ============================================================
class TestIncrementalVsFullRecalculation:
    """增量更新与全量重算结果一致性测试

    验证策略:
    1. 构造 N 条记录，全量计算频次/Z-Score
    2. 取前 N-1 条记录建立基线，第 N 条做增量更新
    3. 比较增量结果与全量结果
    """

    def _generate_records(self, n: int = 20) -> list[dict]:
        """生成测试记录集"""
        rng = np.random.RandomState(42)
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        ju_labels = [f'阳遁{i}' for i in range(1, 4)]

        records = []
        for i in range(n):
            chosen = sorted(rng.choice(all_numbers, size=6, replace=False).tolist())
            records.append(_make_record(chosen, dun_ju=ju_labels[i % len(ju_labels)]))
        return records

    def test_dun_ju_frequency_consistency(self):
        """dun_ju 频次: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        # 全量计算
        full_freq = _compute_full_frequency_dun_ju(records)

        # 增量计算
        baseline_freq = _compute_full_frequency_dun_ju(old_records)
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')

        # 比较
        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['dun_ju'][label_val][num] == full_freq[label_val][num], \
                    f"频次不一致: {label_val}/{num}, 增量={baseline.frequencies['dun_ju'][label_val][num]}, 全量={full_freq[label_val][num]}"

    def test_star_frequency_consistency(self):
        """star 频次: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_palace_dim(records, 'star')
        baseline_freq = _compute_full_frequency_palace_dim(old_records, 'star')

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['star'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['star'][label_val][num] == full_freq[label_val][num], \
                    f"star频次不一致: {label_val}/{num}"

    def test_door_frequency_consistency(self):
        """door 频次: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_palace_dim(records, 'door')
        baseline_freq = _compute_full_frequency_palace_dim(old_records, 'door')

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['door'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['door'][label_val][num] == full_freq[label_val][num], \
                    f"door频次不一致: {label_val}/{num}"

    def test_god_frequency_consistency(self):
        """god 频次: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_palace_dim(records, 'god')
        baseline_freq = _compute_full_frequency_palace_dim(old_records, 'god')

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['god'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['god'][label_val][num] == full_freq[label_val][num], \
                    f"god频次不一致: {label_val}/{num}"

    def test_qi_yi_frequency_consistency(self):
        """qi_yi 频次: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_palace_dim(records, 'qi_yi')
        baseline_freq = _compute_full_frequency_palace_dim(old_records, 'qi_yi')

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['qi_yi'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['qi_yi'][label_val][num] == full_freq[label_val][num], \
                    f"qi_yi频次不一致: {label_val}/{num}"

    def test_zscore_consistency(self):
        """Z-Score: 增量更新 == 全量重算"""
        records = self._generate_records(20)
        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_dun_ju(records)
        baseline_freq = _compute_full_frequency_dun_ju(old_records)

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')
        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        full_zscore = _compute_full_zscore(full_freq)

        for label_val in full_zscore:
            for num in full_zscore[label_val]:
                inc_z = baseline.z_scores['dun_ju'][label_val][num]['z_score']
                full_z = full_zscore[label_val][num]['z_score']
                assert inc_z == full_z, \
                    f"Z-Score不一致: {label_val}/{num}, 增量={inc_z}, 全量={full_z}"

    def test_chi_square_consistency(self):
        """卡方检验: 增量更新 == 全量重算"""
        records = self._generate_records(50)
        old_records = records[:-1]
        new_record = records[-1]

        baseline_freq = _compute_full_frequency_dun_ju(old_records)

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq

        incremental_update_frequency(baseline, new_record, 'ssq', 'red')
        inc_results = incremental_update_chi_square(baseline, {'dun_ju'}, 'ssq', 'red')

        # 全量卡方计算
        full_result = chi_square_test(records, 'dun_ju', 'A', 'ssq', 'red')

        inc_a = [r for r in inc_results if r['mapping_scheme'] == 'A']
        if inc_a and 'warning' not in full_result:
            assert inc_a[0]['chi2'] == pytest.approx(full_result['chi2'], abs=0.01), \
                f"卡方值不一致: 增量={inc_a[0]['chi2']}, 全量={full_result['chi2']}"

    def test_end_to_end_consistency(self):
        """端到端: 频次→Z-Score→卡方 全流程一致性"""
        records = self._generate_records(30)
        old_records = records[:-1]
        new_record = records[-1]

        # 全量计算
        full_freq = _compute_full_frequency_dun_ju(records)
        full_zscore = _compute_full_zscore(full_freq)

        # 增量计算
        baseline_freq = _compute_full_frequency_dun_ju(old_records)
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq
        baseline.total_records = len(old_records)

        affected = incremental_update_frequency(baseline, new_record, 'ssq', 'red')
        incremental_update_zscore(baseline, affected, 'ssq', 'red')

        # 验证频次
        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['dun_ju'][label_val][num] == full_freq[label_val][num]

        # 验证 Z-Score
        for label_val in full_zscore:
            for num in full_zscore[label_val]:
                inc_z = baseline.z_scores['dun_ju'][label_val][num]['z_score']
                full_z = full_zscore[label_val][num]['z_score']
                assert inc_z == full_z

        # 验证总记录数
        assert baseline.total_records == len(records)

    def test_multiple_incremental_updates(self):
        """多次增量更新与全量重算一致"""
        records = self._generate_records(30)

        # 用前10条建立基线
        baseline_freq = _compute_full_frequency_dun_ju(records[:10])
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq
        baseline.total_records = 10

        # 逐条增量更新第11~30条
        for rec in records[10:]:
            incremental_update_frequency(baseline, rec, 'ssq', 'red')

        # 全量计算
        full_freq = _compute_full_frequency_dun_ju(records)

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['dun_ju'][label_val][num] == full_freq[label_val][num], \
                    f"多次增量后频次不一致: {label_val}/{num}"

        assert baseline.total_records == 30


# ============================================================
# 测试: _map_freq_to_wuxing
# ============================================================
class TestMapFreqToWuxing:
    """号码频次→五行频次映射测试"""

    def test_basic_mapping(self):
        """基本映射"""
        freq = {'01': 5, '02': 3, '06': 2}
        result = _map_freq_to_wuxing(freq, 'ssq', 'red')
        # 01,06 属于水，02 属于火
        assert result['水'] == 7  # 5 + 2
        assert result['火'] == 3

    def test_empty_freq(self):
        """空频次返回零值"""
        result = _map_freq_to_wuxing({}, 'ssq', 'red')
        for w in get_all_wuxing_categories():
            assert result[w] == 0


# ============================================================
# 测试: blue 号码类型 + lotto 彩种
# ============================================================
class TestBlueAndLotto:
    """蓝球和大乐透增量更新测试"""

    def test_ssq_blue_frequency_increment(self):
        """双色球蓝球频次增量更新"""
        all_blue = [f'{i:02d}' for i in range(1, 17)]
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = {
            '阳遁1': {n: 5 for n in all_blue},
        }

        record = _make_record(['01', '05', '12', '18', '25', '33'], blue=['03'], dun_ju='阳遁1')
        affected = incremental_update_frequency(baseline, record, 'ssq', 'blue')

        assert 'dun_ju' in affected
        assert baseline.frequencies['dun_ju']['阳遁1']['03'] == 6
        assert baseline.frequencies['dun_ju']['阳遁1']['01'] == 5  # 红球不影响蓝球

    def test_ssq_blue_frequency_consistency(self):
        """双色球蓝球频次: 增量更新 == 全量重算"""
        rng = np.random.RandomState(42)
        all_blue = [f'{i:02d}' for i in range(1, 17)]
        ju_labels = [f'阳遁{i}' for i in range(1, 4)]

        records = []
        for i in range(20):
            chosen_red = sorted(rng.choice([f'{i:02d}' for i in range(1, 34)], size=6, replace=False).tolist())
            chosen_blue = [rng.choice(all_blue)]
            records.append(_make_record(chosen_red, blue=chosen_blue, dun_ju=ju_labels[i % len(ju_labels)]))

        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_dun_ju(records, lottery_type='ssq', number_type='blue')
        baseline_freq = _compute_full_frequency_dun_ju(old_records, lottery_type='ssq', number_type='blue')

        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'ssq', 'blue')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['dun_ju'][label_val][num] == full_freq[label_val][num], \
                    f"蓝球频次不一致: {label_val}/{num}"

    def test_lotto_red_frequency_consistency(self):
        """大乐透红球频次: 增量更新 == 全量重算"""
        rng = np.random.RandomState(42)
        all_lotto_red = [f'{i:02d}' for i in range(1, 36)]
        ju_labels = [f'阳遁{i}' for i in range(1, 4)]

        records = []
        for i in range(20):
            chosen = sorted(rng.choice(all_lotto_red, size=5, replace=False).tolist())
            records.append(_make_record(chosen, dun_ju=ju_labels[i % len(ju_labels)]))

        old_records = records[:-1]
        new_record = records[-1]

        full_freq = _compute_full_frequency_dun_ju(records, lottery_type='lotto')
        baseline_freq = _compute_full_frequency_dun_ju(old_records, lottery_type='lotto')

        baseline = StatisticsBaseline(lottery_type='lotto')
        baseline.frequencies['dun_ju'] = baseline_freq
        baseline.total_records = len(old_records)

        incremental_update_frequency(baseline, new_record, 'lotto', 'red')

        for label_val in full_freq:
            for num in full_freq[label_val]:
                assert baseline.frequencies['dun_ju'][label_val][num] == full_freq[label_val][num], \
                    f"lotto频次不一致: {label_val}/{num}"


# ============================================================
# 测试: save_zscore_to_baseline 显式保存
# ============================================================
class TestSaveZscoreToBaseline:
    """Z-Score 显式保存测试"""

    def test_save_and_load_zscore(self, temp_db):
        """显式保存 Z-Score 后加载结果一致"""
        all_numbers = [f'{i:02d}' for i in range(1, 34)]
        freq = {'阳遁1': {n: 10 for n in all_numbers}}
        freq['阳遁1']['01'] = 20

        # 先保存频次（创建 statistics_baseline 行）
        save_frequency_to_baseline('ssq', 'dun_ju', freq, db_path=temp_db)

        # 计算并显式保存 Z-Score
        baseline = StatisticsBaseline(lottery_type='ssq')
        baseline.frequencies['dun_ju'] = freq
        incremental_update_zscore(baseline, {'dun_ju'}, 'ssq', 'red')

        z_score_data = baseline.z_scores['dun_ju']
        save_zscore_to_baseline('ssq', 'dun_ju', z_score_data, db_path=temp_db)

        # 加载验证
        loaded = load_statistics_baseline('ssq', db_path=temp_db)
        assert 'dun_ju' in loaded.z_scores
        assert '阳遁1' in loaded.z_scores['dun_ju']
        assert loaded.z_scores['dun_ju']['阳遁1']['01']['z_score'] == baseline.z_scores['dun_ju']['阳遁1']['01']['z_score']

    def test_save_zscore_empty_data(self, temp_db):
        """空 Z-Score 数据不报错"""
        result = save_zscore_to_baseline('ssq', 'dun_ju', {}, db_path=temp_db)
        assert result == 0
