"""Z-Score 异常检测模块

计算号码在特定奇门标签下的偏离程度，标记统计异常号码，
并将异常结果持久化到 z_score_anomalies 表。

设计依据: design.md §4.3 Z-Score 异常检测
任务依据: tasks.md §4.3 Z-Score 异常检测
需求依据: requirements.md §需求4 统计检验模块 AC-4.6~AC-4.8

核心函数:
- calculate_z_score(): 计算 Z 分数，Z = (O - E) / √E
- detect_anomalies(): 检测异常号码（|Z| > 阈值标记为统计异常，含方向 over/under）
- save_z_score_anomalies(): 持久化异常结果到 z_score_anomalies 表
- load_z_score_anomalies(): 从 z_score_anomalies 表查询异常结果

算法:
- Z = (观测频次 - 期望频次) / √期望频次
- 期望频次 E = 该标签下总出现次数 / 号码类别数
- |Z| > 2 视为统计异常（默认阈值）
- direction: over(偏高, Z > 0) / under(偏低, Z < 0)
- p_value: 双侧正态检验 p 值
"""

import sqlite3
import os
import math
import re
from datetime import date
from typing import Optional

from scipy.stats import norm

from analysis.chi_square import calculate_expected_frequency
from analysis.mapping import map_numbers_scheme_b, get_all_wuxing_categories

from utils.logger import get_logger
from utils.db import db_connection

logger = get_logger(__name__)

# 默认数据库路径
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# 除零保护小常数
_EPSILON = 1e-10

# 默认异常阈值
DEFAULT_ANOMALY_THRESHOLD = 2.0

# z_score_anomalies 表列名（与 db_schema.py 对齐）
_ZSA_COLUMNS = [
    'lottery_type', 'label_dimension', 'label_value',
    'number', 'number_type',
    'observed', 'expected', 'z_score', 'p_value', 'direction',
    'last_update',
]

# INSERT OR REPLACE 语句
# UNIQUE: (lottery_type, label_dimension, label_value, number, number_type)
_ZSA_INSERT_SQL = f"""
INSERT OR REPLACE INTO z_score_anomalies ({', '.join(_ZSA_COLUMNS)})
VALUES ({', '.join(['?'] * len(_ZSA_COLUMNS))})
"""


def calculate_z_score(observed: int, expected: float) -> float:
    """计算 Z 分数

    Z = (O - E) / √E

    需求依据: requirements.md AC-4.8
    设计依据: design.md §4.3

    Args:
        observed: 观测频次
        expected: 期望频次

    Returns:
        Z 分数值。expected <= 0 时使用小常数 _EPSILON 替代零值后继续计算，
        避免除零错误并保留观测频次的异常信号
    """
    if expected <= 0:
        logger.warning(
            "期望频次非正数(%.4f)，使用小常数 %.0e 替代零值后计算Z分数",
            expected, _EPSILON,
        )
        expected = _EPSILON
    return (observed - expected) / math.sqrt(expected)


def _extract_label_dimension(label_column: str) -> str:
    """从标签列名提取维度前缀

    将 'star_1' 提取为 'star'，'dun_ju' 保持 'dun_ju'（无数字后缀）。
    与 db_schema.py 中 label_dimension 的语义对齐：dun_ju / star / door / god / qi_yi。

    Args:
        label_column: 标签列名

    Returns:
        维度前缀
    """
    m = re.match(r'^(.+?)(?:_\d+)?$', label_column)
    return m.group(1) if m else label_column


def detect_anomalies(
    labeled_records: list[dict],
    label_column: str,
    mapping_scheme: str,
    lottery_type: str,
    number_type: str = 'red',
    threshold: float = DEFAULT_ANOMALY_THRESHOLD,
    label_dimension: Optional[str] = None,
) -> list[dict]:
    """检测异常号码

    对指定标签列和号码数据，按标签值分组统计号码频次，
    计算每个号码的 Z 分数，|Z| > threshold 标记为统计异常。

    需求依据: requirements.md AC-4.6, AC-4.7
    设计依据: design.md §4.3

    Args:
        labeled_records: 带排盘标签的记录列表（含 qimen 字段）
        label_column: 标签列名（如 'dun_ju', 'star_1' 等）
        mapping_scheme: 映射方案（'A' 直接统计 / 'B' 河图五行映射）
        lottery_type: 彩种类型（'ssq' / 'lotto'）
        number_type: 号码类型（'red' / 'blue'）
        threshold: 异常阈值，默认 2.0
        label_dimension: 标签维度（如 'dun_ju', 'star'），为 None 时从 label_column 自动提取

    Returns:
        异常号码列表，每条记录格式:
        {
            "label_dimension": "dun_ju",
            "label_value": "阳遁5",
            "number": "07",
            "number_type": "red",
            "observed": 45,
            "expected": 32.1,
            "z_score": 2.2766,
            "p_value": 0.01126,
            "direction": "over"
        }
    """
    if not labeled_records:
        logger.info("无记录可检测异常: label=%s, scheme=%s, lottery=%s",
                     label_column, mapping_scheme, lottery_type)
        return []

    # 确定号码类别数
    if mapping_scheme == 'B':
        category_count = len(get_all_wuxing_categories())
    elif mapping_scheme == 'A':
        if lottery_type == 'ssq':
            category_count = 33 if number_type == 'red' else 16
        else:
            category_count = 35 if number_type == 'red' else 12
    else:
        raise ValueError(f"无效的映射方案: {mapping_scheme}，仅支持 'A' 或 'B'")

    # 确定所有可能的号码/五行类别（用于补全 observed=0 的项）
    if mapping_scheme == 'B':
        all_categories = get_all_wuxing_categories()
    else:
        if lottery_type == 'ssq':
            max_num = 33 if number_type == 'red' else 16
        else:
            max_num = 35 if number_type == 'red' else 12
        all_categories = [f'{i:02d}' for i in range(1, max_num + 1)]

    # 按标签值分组统计号码频次
    label_number_freq: dict[str, dict[str, int]] = {}

    for rec in labeled_records:
        qimen = rec.get('qimen', {})
        if not qimen:
            continue

        label_value = qimen.get(label_column, '')
        if not label_value:
            continue

        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        # 应用映射方案
        if mapping_scheme == 'A':
            mapped = numbers
        else:
            mapped = map_numbers_scheme_b(numbers, lottery_type, number_type)

        if label_value not in label_number_freq:
            label_number_freq[label_value] = {}

        for item in mapped:
            label_number_freq[label_value][item] = (
                label_number_freq[label_value].get(item, 0) + 1
            )

    # 补全未出现的号码/类别（observed=0）
    for label_value, freq_dict in label_number_freq.items():
        for cat in all_categories:
            if cat not in freq_dict:
                freq_dict[cat] = 0

    if not label_number_freq:
        logger.info("无有效标签-号码数据: label=%s", label_column)
        return []

    # 计算每个标签值下每个号码的 Z 分数
    anomalies = []

    for label_value, freq_dict in sorted(label_number_freq.items()):
        # 该标签下总出现次数
        total_count = sum(freq_dict.values())

        # 期望频次
        expected = calculate_expected_frequency(total_count, category_count)

        for number, observed in sorted(freq_dict.items()):
            z = calculate_z_score(observed, expected)

            if abs(z) > threshold:
                # 双侧检验 p 值
                p_value = float(norm.sf(abs(z)) * 2)

                direction = 'over' if z > 0 else 'under'

                anomalies.append({
                    'label_dimension': label_dimension or _extract_label_dimension(label_column),
                    'label_value': label_value,
                    'number': number,
                    'number_type': number_type,
                    'observed': observed,
                    'expected': expected,
                    'z_score': z,
                    'p_value': p_value,
                    'direction': direction,
                })

    logger.info("Z-Score异常检测完成: label=%s, scheme=%s, lottery=%s, type=%s, "
                "阈值=%.1f, 异常数=%d",
                label_column, mapping_scheme, lottery_type, number_type,
                threshold, len(anomalies))

    return anomalies


def save_z_score_anomalies(
    anomalies: list[dict],
    lottery_type: str,
    db_path: Optional[str] = None,
) -> int:
    """持久化异常结果到 z_score_anomalies 表

    使用 INSERT OR REPLACE 保证幂等性
    （UNIQUE: lottery_type + label_dimension + label_value + number + number_type）。

    Args:
        anomalies: detect_anomalies() 返回的异常列表
        lottery_type: 彩种类型
        db_path: 数据库文件路径

    Returns:
        实际插入/更新的行数

    Raises:
        RuntimeError: z_score_anomalies 表不存在
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not anomalies:
        logger.info("无异常结果需要保存 (%s)", lottery_type)
        return 0

    with db_connection(db_path) as conn:
        # 表存在性检查
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='z_score_anomalies'"
        ).fetchone()
        if not table_exists:
            raise RuntimeError("z_score_anomalies 表不存在，请先调用 create_all_tables()")

        # 按 lottery_type + label_dimension 分组清理旧数据
        # 确保从异常变为非异常的号码旧记录被删除
        dimensions = set(a.get('label_dimension', '') for a in anomalies)
        for dim in dimensions:
            conn.execute(
                "DELETE FROM z_score_anomalies WHERE lottery_type = ? AND label_dimension = ?",
                (lottery_type, dim),
            )
        logger.info("清理旧数据: %s, 维度=%s, 删除 %d 个维度组",
                    lottery_type, dimensions, len(dimensions))

        today = date.today().isoformat()
        rows = []

        for anomaly in anomalies:
            row = (
                lottery_type,
                anomaly.get('label_dimension', ''),
                anomaly.get('label_value', ''),
                anomaly.get('number', ''),
                anomaly.get('number_type', 'red'),
                anomaly.get('observed', 0),
                anomaly.get('expected', 0.0),
                anomaly.get('z_score', 0.0),
                anomaly.get('p_value', 1.0),
                anomaly.get('direction', ''),
                today,
            )
            rows.append(row)

        try:
            cursor = conn.cursor()
            cursor.executemany(_ZSA_INSERT_SQL, rows)
            conn.commit()
            logger.info("Z-Score异常结果保存完成: %s, %d 条写入 z_score_anomalies 表",
                        lottery_type, len(rows))
            return len(rows)
        except Exception as e:
            conn.rollback()
            logger.error("保存Z-Score异常结果失败 (%s): %s", lottery_type, e)
            raise


def load_z_score_anomalies(
    lottery_type: str,
    label_dimension: Optional[str] = None,
    label_value: Optional[str] = None,
    direction: Optional[str] = None,
    db_path: Optional[str] = None,
) -> list[dict]:
    """从 z_score_anomalies 表查询异常结果

    Args:
        lottery_type: 彩种类型
        label_dimension: 标签维度（如 'dun_ju', 'star'），为 None 时查询所有
        label_value: 标签值（如 '阳遁5'），为 None 时查询所有
        direction: 方向（'over' / 'under'），为 None 时查询所有
        db_path: 数据库文件路径

    Returns:
        异常结果字典列表
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        conditions = ["lottery_type = ?"]
        params = [lottery_type]

        if label_dimension is not None:
            conditions.append("label_dimension = ?")
            params.append(label_dimension)

        if label_value is not None:
            conditions.append("label_value = ?")
            params.append(label_value)

        if direction is not None:
            conditions.append("direction = ?")
            params.append(direction)

        where_clause = " AND ".join(conditions)

        cursor.execute(
            f"SELECT lottery_type, label_dimension, label_value, "
            f"number, number_type, observed, expected, z_score, p_value, direction, last_update "
            f"FROM z_score_anomalies WHERE {where_clause}",
            params,
        )

        rows = cursor.fetchall()
        results = []
        for row in rows:
            results.append({
                'lottery_type': row[0],
                'label_dimension': row[1],
                'label_value': row[2],
                'number': row[3],
                'number_type': row[4],
                'observed': row[5],
                'expected': row[6],
                'z_score': row[7],
                'p_value': row[8],
                'direction': row[9],
                'last_update': row[10],
            })

        logger.info("查询Z-Score异常结果: %s, label_value=%s, direction=%s, %d 条",
                    lottery_type, label_value, direction, len(results))
        return results
