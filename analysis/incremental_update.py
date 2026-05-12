"""增量更新算法模块

每日触发模式下，增量更新统计基线，避免全量重算。

设计依据: design.md §4.5 增量更新算法
任务依据: tasks.md §4.5 增量更新算法
需求依据: requirements.md §需求8 每日触发模式

核心函数:
- load_statistics_baseline(): 从 DB 加载统计基线
- incremental_update_frequency(): O(1) 频次增量更新
- incremental_update_zscore(): 重算受影响标签 Z-Score
- incremental_update_chi_square(): 重算受影响维度卡方检验
- save_updated_baseline(): 将更新后基线写回 DB

数据结构:
- StatisticsBaseline: 统计基线数据类
"""

import sqlite3
import json
import os
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import numpy as np
from scipy.stats import norm, chi2_contingency

from analysis.chi_square import (
    calculate_expected_frequency,
    calculate_cramers_v,
    calculate_test_count,
    bonferroni_correction,
    save_chi_square_results,
    load_chi_square_results,
)
from analysis.z_score import (
    calculate_z_score,
    save_z_score_anomalies,
    load_z_score_anomalies,
)
from analysis.frequency import save_frequency_to_baseline
from analysis.mapping import (
    get_all_wuxing_categories,
    get_numbers_for_palace,
    get_wuxing_map,
)
from analysis.db_schema import create_all_tables

from utils.logger import get_logger
from utils.db import db_connection

logger = get_logger(__name__)

_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# ============================================================
# 模块级基线缓存（tasks.md §11.1-5 结果缓存机制）
# 避免同一进程内重复调用 load_statistics_baseline 时反复读 DB
# 缓存键: (lottery_type, db_path) → StatisticsBaseline
# 调用 invalidate_baseline_cache() 可强制失效
# ============================================================
_NUMBER_RANGES = {
    'ssq': {'red': 33, 'blue': 16},
    'lotto': {'red': 35, 'blue': 12},
}

# 标签维度列表（与 statistics_baseline 表 label_dimension 对齐）
_LABEL_DIMENSIONS = ['dun_ju', 'star', 'door', 'god', 'qi_yi']


@dataclass
class StatisticsBaseline:
    """统计基线数据结构

    设计依据: design.md §4.5 统计基线数据结构

    Attributes:
        lottery_type: 彩种类型
        last_update: 最后更新日期
        total_records: 总记录数
        frequencies: 各维度频次数据 {label_dimension: {label_value: {number: count}}}
        z_scores: 各维度 Z-Score 数据 {label_dimension: {label_value: {number: {z_score, p_value, direction}}}}
        chi_square_results: 卡方检验结果列表
        anomalies: Z-Score 异常号码列表
    """
    lottery_type: str
    last_update: str = ''
    total_records: int = 0
    frequencies: dict[str, dict[str, dict[str, int]]] = field(default_factory=dict)
    z_scores: dict[str, dict[str, dict[str, dict]]] = field(default_factory=dict)
    chi_square_results: list[dict] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)


# 模块级基线缓存（定义在 StatisticsBaseline 之后，避免前向引用错误）
# 线程安全说明（🟢2）：当前仅主线程写入、工作线程只读，CPython GIL 保证 dict 读操作线程安全；
# 若未来改为多线程写入需加锁（threading.Lock）。
_baseline_cache: dict[tuple[str, str], StatisticsBaseline] = {}


def invalidate_baseline_cache(lottery_type: Optional[str] = None) -> None:
    """使基线缓存失效

    指定 lottery_type 时仅清除该彩种的缓存，否则清除全部。
    在增量更新后调用，确保下次加载时读取最新数据。

    :param lottery_type: 彩种类型，None 时清除全部
    """
    if lottery_type is None:
        _baseline_cache.clear()
        logger.debug("基线缓存已全部清除")
    else:
        keys_to_remove = [k for k in _baseline_cache if k[0] == lottery_type]
        for k in keys_to_remove:
            del _baseline_cache[k]
        logger.debug("基线缓存已清除: %s", lottery_type)


def load_statistics_baseline(
    lottery_type: str,
    db_path: Optional[str] = None,
    use_cache: bool = True,
) -> StatisticsBaseline:
    """从 statistics_baseline 表加载统计基线

    从三张表（statistics_baseline / chi_square_results / z_score_anomalies）
    加载全部数据，组装为 StatisticsBaseline 对象。

    性能优化（tasks.md §11.1-5）：
    - 默认启用模块级缓存，同一进程内重复调用直接返回缓存
    - 增量更新后应调用 invalidate_baseline_cache() 使缓存失效
    - use_cache=False 时强制从 DB 重新加载

    Args:
        lottery_type: 彩种类型
        db_path: 数据库路径
        use_cache: 是否使用缓存，默认 True

    Returns:
        StatisticsBaseline 对象
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    # 缓存命中检查
    cache_key = (lottery_type, db_path)
    if use_cache and cache_key in _baseline_cache:
        logger.debug("基线缓存命中: %s", lottery_type)
        return _baseline_cache[cache_key]

    baseline = StatisticsBaseline(lottery_type=lottery_type)

    with db_connection(db_path) as conn:
        # 检查表是否存在
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='statistics_baseline'"
        ).fetchone()
        if not table_exists:
            logger.warning("statistics_baseline 表不存在，返回空基线")
            return baseline

        # 加载各维度频次和 Z-Score
        cursor = conn.cursor()
        cursor.execute(
            "SELECT label_dimension, label_value, frequency_data, z_score_data, total_count, last_update "
            "FROM statistics_baseline WHERE lottery_type = ?",
            (lottery_type,),
        )
        rows = cursor.fetchall()

        max_total = 0
        latest_update = ''

        for row in rows:
            label_dim, label_val, freq_json, z_json, total_cnt, last_upd = row

            # 频次
            if label_dim not in baseline.frequencies:
                baseline.frequencies[label_dim] = {}
            if freq_json:
                baseline.frequencies[label_dim][label_val] = json.loads(freq_json)

            # Z-Score
            if label_dim not in baseline.z_scores:
                baseline.z_scores[label_dim] = {}
            if z_json:
                baseline.z_scores[label_dim][label_val] = json.loads(z_json)

            # 累计总记录数（取最大的 total_count 作为整体记录数）
            if total_cnt and total_cnt > max_total:
                max_total = total_cnt
            if last_upd and last_upd > latest_update:
                latest_update = last_upd

        baseline.total_records = max_total
        baseline.last_update = latest_update

    # 加载卡方检验结果
    baseline.chi_square_results = load_chi_square_results(lottery_type, db_path=db_path)

    # 加载 Z-Score 异常
    baseline.anomalies = load_z_score_anomalies(lottery_type, db_path=db_path)

    # 写入缓存
    _baseline_cache[cache_key] = baseline

    logger.info("加载统计基线: %s, 总记录=%d, 维度数=%d, 卡方结果=%d条, 异常=%d条",
                lottery_type, baseline.total_records, len(baseline.frequencies),
                len(baseline.chi_square_results), len(baseline.anomalies))
    return baseline


def incremental_update_frequency(
    baseline: StatisticsBaseline,
    new_record: dict,
    lottery_type: str,
    number_type: str = 'red',
) -> set[str]:
    """增量更新频次统计

    新频次 = 旧频次 + 1，O(1) 复杂度。

    频次增量逻辑与 frequency.py 各 calculate_frequency_by_* 函数对齐：
    - dun_ju: 所有号码直接计入该局数标签值下
    - star/door/god/qi_yi: 按宫位五行属性过滤，仅计入属于该宫位五行的号码

    Args:
        baseline: 统计基线对象（会被原地修改）
        new_record: 新增开奖记录，含 qimen 标签和号码
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        受影响的标签维度集合
    """
    qimen = new_record.get('qimen', {})
    numbers = new_record.get(number_type, [])
    if not numbers or not qimen:
        return set()

    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    affected_dimensions = set()

    # ---- dun_ju: 所有号码直接计入 ----
    label_val = qimen.get('dun_ju', '')
    if label_val:
        affected_dimensions.add('dun_ju')
        if 'dun_ju' not in baseline.frequencies:
            baseline.frequencies['dun_ju'] = {}
        if label_val not in baseline.frequencies['dun_ju']:
            baseline.frequencies['dun_ju'][label_val] = {n: 0 for n in all_numbers}
        for num in numbers:
            if num in baseline.frequencies['dun_ju'][label_val]:
                baseline.frequencies['dun_ju'][label_val][num] += 1

    # ---- star/door/god/qi_yi: 宫位五行过滤 ----
    for dim in ('star', 'door', 'god', 'qi_yi'):
        for palace in range(1, 10):
            if dim == 'door' and palace == 5:
                continue  # 5宫无门
            label_val = qimen.get(f'{dim}_{palace}', '')
            if not label_val:
                continue

            affected_dimensions.add(dim)
            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)

            if dim not in baseline.frequencies:
                baseline.frequencies[dim] = {}
            if label_val not in baseline.frequencies[dim]:
                baseline.frequencies[dim][label_val] = {n: 0 for n in all_numbers}

            for num in numbers:
                if num in palace_numbers and num in baseline.frequencies[dim][label_val]:
                    baseline.frequencies[dim][label_val][num] += 1

    # 更新总记录数
    baseline.total_records += 1
    baseline.last_update = date.today().isoformat()

    logger.info("频次增量更新: %s/%s, 受影响维度=%s",
                lottery_type, number_type, affected_dimensions)
    return affected_dimensions


def incremental_update_zscore(
    baseline: StatisticsBaseline,
    affected_dimensions: set[str],
    lottery_type: str,
    number_type: str = 'red',
) -> None:
    """增量更新 Z-Score

    新期望 E' = (旧总次数 + 新增次数) / 类别数
    重算受影响标签下所有号码的 Z-Score。

    Args:
        baseline: 统计基线对象（会被原地修改）
        affected_dimensions: 受影响的标签维度集合
        lottery_type: 彩种类型
        number_type: 号码类型
    """
    for dim in affected_dimensions:
        freq_dict = baseline.frequencies.get(dim, {})
        if dim not in baseline.z_scores:
            baseline.z_scores[dim] = {}

        for label_val, number_freqs in freq_dict.items():
            total_count = sum(number_freqs.values())
            category_count = len(number_freqs)

            if total_count <= 0 or category_count <= 0:
                continue

            expected = calculate_expected_frequency(total_count, category_count)

            z_data = {}
            for item, observed in number_freqs.items():
                z = round(calculate_z_score(observed, expected), 4)
                direction = 'over' if z > 0 else ('under' if z < 0 else 'normal')
                p_value = round(float(norm.sf(abs(z)) * 2), 6)
                z_data[item] = {'z_score': z, 'p_value': p_value, 'direction': direction}

            baseline.z_scores[dim][label_val] = z_data

    logger.info("Z-Score增量更新: %s/%s, 维度=%s",
                lottery_type, number_type, affected_dimensions)


def incremental_update_chi_square(
    baseline: StatisticsBaseline,
    affected_dimensions: set[str],
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> list[dict]:
    """增量更新卡方检验

    使用更新后频次数据重建列联表，重新计算卡方检验。
    只重算受影响标签维度的检验，无需重算所有维度。

    Args:
        baseline: 统计基线对象
        affected_dimensions: 受影响的标签维度集合
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        更新后的卡方检验结果列表
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    updated_results = []

    for dim in affected_dimensions:
        freq_dict = baseline.frequencies.get(dim, {})
        if not freq_dict:
            continue

        # 对方案A和方案B分别重算
        for scheme in ['A', 'B']:
            # 从频次数据重建列联表

            # 构建列联表
            if scheme == 'B':
                col_labels = get_all_wuxing_categories()
                # 将号码频次映射为五行频次
                row_labels_sorted = sorted(freq_dict.keys())
                table_data = []
                for label_val in row_labels_sorted:
                    number_freqs = freq_dict[label_val]
                    wuxing_freqs = _map_freq_to_wuxing(number_freqs, lottery_type, number_type)
                    row = [wuxing_freqs.get(w, 0) for w in col_labels]
                    table_data.append(row)
            else:
                # 方案A：号码直接作为列
                all_nums = set()
                for number_freqs in freq_dict.values():
                    all_nums.update(number_freqs.keys())
                col_labels = sorted(all_nums)
                row_labels_sorted = sorted(freq_dict.keys())
                table_data = []
                for label_val in row_labels_sorted:
                    number_freqs = freq_dict[label_val]
                    row = [number_freqs.get(c, 0) for c in col_labels]
                    table_data.append(row)

            table = np.array(table_data, dtype=np.float64)

            # 移除全零行/列
            row_sums = table.sum(axis=1)
            col_sums = table.sum(axis=0)
            if np.any(row_sums == 0) or np.any(col_sums == 0):
                nonzero_rows = row_sums > 0
                nonzero_cols = col_sums > 0
                table = table[nonzero_rows][:, nonzero_cols]
                row_labels_sorted = [r for r, nz in zip(row_labels_sorted, nonzero_rows) if nz]
                col_labels = [c for c, nz in zip(col_labels, nonzero_cols) if nz]

            if table.size == 0 or len(row_labels_sorted) < 2 or len(col_labels) < 2:
                result = {
                    'label_dimension': dim,
                    'mapping_scheme': scheme,
                    'chi2': 0.0, 'df': 0, 'p_value': 1.0, 'p_adjusted': 1.0,
                    'significant': False, 'cramers_v': 0.0,
                    'test_count': calculate_test_count(lottery_type, scheme, number_type, dim),
                    'n': 0,
                    'warning': '数据不足，无法执行卡方检验',
                }
                updated_results.append(result)
                continue

            n = int(table.sum())
            test_count = calculate_test_count(lottery_type, scheme, number_type, dim)

            try:
                chi2_val, p_value, dof, _ = chi2_contingency(table, correction=False)
            except ValueError:
                result = {
                    'label_dimension': dim,
                    'mapping_scheme': scheme,
                    'chi2': 0.0, 'df': 0, 'p_value': 1.0, 'p_adjusted': 1.0,
                    'significant': False, 'cramers_v': 0.0,
                    'test_count': test_count, 'n': n,
                    'warning': '卡方检验计算失败',
                }
                updated_results.append(result)
                continue

            p_adjusted = bonferroni_correction([p_value], test_count)[0]
            r, c = table.shape
            min_dim = min(r - 1, c - 1)
            cramers_v = calculate_cramers_v(chi2_val, n, min_dim)
            significant = bool(p_adjusted < 0.05)

            result = {
                'label_dimension': dim,
                'mapping_scheme': scheme,
                'chi2': float(chi2_val),
                'df': int(dof),
                'p_value': float(p_value),
                'p_adjusted': float(p_adjusted),
                'significant': significant,
                'cramers_v': float(cramers_v),
                'test_count': test_count,
                'n': n,
            }
            updated_results.append(result)

    # 更新 baseline 中的卡方结果
    if updated_results:
        # 替换受影响维度的旧结果
        affected_dims = set(r['label_dimension'] for r in updated_results)
        baseline.chi_square_results = [
            r for r in baseline.chi_square_results
            if r.get('label_dimension', '') not in affected_dims
        ]
        baseline.chi_square_results.extend(updated_results)

    logger.info("卡方增量更新: %s/%s, 维度=%s, 更新%d条结果",
                lottery_type, number_type, affected_dimensions, len(updated_results))
    return updated_results


def incremental_update_anomalies(
    baseline: StatisticsBaseline,
    affected_dimensions: set[str],
    lottery_type: str,
    number_type: str = 'red',
    threshold: float = 2.0,
) -> list[dict]:
    """增量更新 Z-Score 异常列表

    基于更新后的 Z-Score 数据，重新检测异常号码。

    Args:
        baseline: 统计基线对象（会被原地修改）
        affected_dimensions: 受影响的标签维度集合
        lottery_type: 彩种类型
        number_type: 号码类型
        threshold: 异常阈值

    Returns:
        更新后的异常号码列表
    """
    anomalies = []

    for dim in affected_dimensions:
        z_data = baseline.z_scores.get(dim, {})
        for label_val, number_zscores in z_data.items():
            for item, z_info in number_zscores.items():
                z = z_info.get('z_score', 0.0)
                if abs(z) > threshold:
                    # 获取观测频次和期望频次
                    freq = baseline.frequencies.get(dim, {}).get(label_val, {})
                    observed = freq.get(item, 0)
                    total = sum(freq.values())
                    cat_count = len(freq)
                    expected = calculate_expected_frequency(total, cat_count) if cat_count > 0 else 0.0

                    anomalies.append({
                        'label_dimension': dim,
                        'label_value': label_val,
                        'number': item,
                        'number_type': number_type,
                        'observed': observed,
                        'expected': round(expected, 4),
                        'z_score': z,
                        'p_value': z_info.get('p_value', 1.0),
                        'direction': z_info.get('direction', 'normal'),
                    })

    # 更新 baseline 中的异常列表（替换受影响维度的旧异常）
    if affected_dimensions:
        baseline.anomalies = [
            a for a in baseline.anomalies
            if a.get('label_dimension', '') not in affected_dimensions
        ]
        baseline.anomalies.extend(anomalies)

    logger.info("异常增量更新: %s/%s, 维度=%s, 异常数=%d",
                lottery_type, number_type, affected_dimensions, len(anomalies))
    return anomalies


def save_updated_baseline(
    baseline: StatisticsBaseline,
    affected_dimensions: set[str],
    lottery_type: str,
    db_path: Optional[str] = None,
) -> None:
    """将更新后基线写回 DB

    只保存受影响维度的频次/Z-Score，以及卡方结果和异常列表。

    Args:
        baseline: 统计基线对象
        affected_dimensions: 受影响的标签维度集合
        lottery_type: 彩种类型
        db_path: 数据库路径
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    # 保存频次（跳过 Z-Score 重算，Z-Score 由下方显式保存）
    for dim in affected_dimensions:
        freq_data = baseline.frequencies.get(dim, {})
        if freq_data:
            save_frequency_to_baseline(lottery_type, dim, freq_data, db_path=db_path, skip_zscore=True)

    # 显式保存 Z-Score（使用 incremental_update_zscore 已计算的结果）
    for dim in affected_dimensions:
        z_score_data = baseline.z_scores.get(dim, {})
        if z_score_data:
            save_zscore_to_baseline(lottery_type, dim, z_score_data, db_path=db_path)

    # 保存卡方结果
    chi_results = [r for r in baseline.chi_square_results
                   if r.get('label_dimension', '') in affected_dimensions]
    if chi_results:
        save_chi_square_results(chi_results, lottery_type, db_path=db_path)

    # 保存异常结果
    dim_anomalies = [a for a in baseline.anomalies
                     if a.get('label_dimension', '') in affected_dimensions]
    if dim_anomalies:
        save_z_score_anomalies(dim_anomalies, lottery_type, db_path=db_path)

    logger.info("基线保存完成: %s, 维度=%s", lottery_type, affected_dimensions)


def save_zscore_to_baseline(
    lottery_type: str,
    label_dimension: str,
    z_score_data: dict[str, dict[str, dict]],
    db_path: Optional[str] = None,
) -> int:
    """显式保存 Z-Score 数据到 statistics_baseline 表的 z_score_data 字段

    使用 UPDATE 语句更新已有记录的 z_score_data 字段，
    而非依赖 save_frequency_to_baseline 的隐式重算。

    Args:
        lottery_type: 彩种类型
        label_dimension: 标签维度
        z_score_data: Z-Score 数据 {label_value: {number: {z_score, p_value, direction}}}
        db_path: 数据库路径

    Returns:
        实际更新的行数
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not z_score_data:
        logger.info("无Z-Score数据需要保存 (%s/%s)", lottery_type, label_dimension)
        return 0

    with db_connection(db_path) as conn:
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='statistics_baseline'"
        ).fetchone()
        if not table_exists:
            raise RuntimeError("statistics_baseline 表不存在，请先调用 create_all_tables()")

        today = date.today().isoformat()
        updated = 0

        for label_value, z_data in z_score_data.items():
            cursor = conn.execute(
                "UPDATE statistics_baseline SET z_score_data = ?, last_update = ? "
                "WHERE lottery_type = ? AND label_dimension = ? AND label_value = ?",
                (json.dumps(z_data, ensure_ascii=False), today,
                 lottery_type, label_dimension, label_value),
            )
            updated += cursor.rowcount

        conn.commit()
        # 保存后使缓存失效
        invalidate_baseline_cache(lottery_type)
        logger.info("Z-Score显式保存完成: %s/%s, %d 条更新",
                    lottery_type, label_dimension, updated)
        return updated


def _map_freq_to_wuxing(
    number_freqs: dict[str, int],
    lottery_type: str,
    number_type: str = 'red',
) -> dict[str, int]:
    """将号码频次映射为五行频次

    Args:
        number_freqs: 号码频次 {number: count}
        lottery_type: 彩种类型
        number_type: 号码类型

    Returns:
        五行频次 {wuxing: count}
    """
    wuxing_map = get_wuxing_map(lottery_type, number_type)

    # 构建号码→五行反向映射
    num_to_wuxing = {}
    for wuxing, nums in wuxing_map.items():
        for num in nums:
            num_to_wuxing[num] = wuxing

    wuxing_freqs = {w: 0 for w in get_all_wuxing_categories()}
    for num, count in number_freqs.items():
        wuxing = num_to_wuxing.get(num)
        if wuxing and wuxing in wuxing_freqs:
            wuxing_freqs[wuxing] += count

    return wuxing_freqs
