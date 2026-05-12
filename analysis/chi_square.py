"""卡方拟合优度检验模块

执行卡方检验，验证号码分布在不同奇门标签下是否均匀，
计算 Cramér's V 效应量，并将结果持久化到 chi_square_results 表。

设计依据: design.md §4.1 卡方检验
任务依据: tasks.md §4.1 卡方检验
需求依据: requirements.md §需求4 统计检验模块

核心函数:
- calculate_expected_frequency(): 计算期望频次 E = 总次数 / 类别数
- calculate_cramers_v(): 计算 Cramér's V 效应量
- chi_square_test(): 执行卡方检验（标签列+号码数据+映射方案→卡方统计量）
- save_chi_square_results(): 持久化到 chi_square_results 表
- load_chi_square_results(): 从 chi_square_results 表查询结果

算法:
- 对每个标签值，统计号码出现频次，构建列联表
- 使用 scipy.stats.chi2_contingency 计算卡方统计量
- Cramér's V = sqrt(χ² / (n × min(r-1, c-1)))
"""

import sqlite3
import json
import os
import math
from datetime import date
from typing import Optional

import numpy as np
from scipy.stats import chi2_contingency

from analysis.mapping import map_numbers_scheme_b, get_all_wuxing_categories

from utils.db import db_connection

import logging

logger = logging.getLogger(__name__)

# 用于修正自由度修正项
_CORRECTION_DF = 1

# 除零保护小常数
_EPSILON = 1e-10

# ============================================================================
# Bonferroni 校正常量
# ============================================================================

# 标签维度计数（每个维度有多少个不同的标签值）
# 依据: design.md §4.2, requirements.md AC-4.11
_LABEL_DIMENSION_COUNTS = {
    'dun_ju': 18,    # 阳遁1-9 + 阴遁1-9
    'star': 9,       # 九星（9宫各有1星）
    'door': 8,       # 八门（8宫各有1门，5宫无门）
    'god': 9,        # 八神（9神体系：阳遁8神+阴遁独有白虎=9，含太常随5宫）
    'qi_yi': 9,      # 三奇六仪（9宫各有1个）
}

# 号码类别计数（方案A：按号码数；方案B：固定5五行）
_NUMBER_CATEGORY_COUNTS = {
    'ssq': {'red': 33, 'blue': 16},
    'lotto': {'red': 35, 'blue': 12},
}

# 方案B 五行类别数
_SCHEME_B_CATEGORY_COUNT = 5

# 默认数据库路径
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# chi_square_results 表列名（与 db_schema.py 对齐）
_CSR_COLUMNS = [
    'lottery_type', 'label_dimension', 'mapping_scheme',
    'chi2', 'df', 'p_value', 'p_adjusted', 'significant',
    'cramers_v', 'test_count', 'last_update',
]

# INSERT OR REPLACE 语句（UNIQUE: lottery_type + label_dimension + mapping_scheme）
_CSR_INSERT_SQL = f"""
INSERT OR REPLACE INTO chi_square_results ({', '.join(_CSR_COLUMNS)})
VALUES ({', '.join(['?'] * len(_CSR_COLUMNS))})
"""


def bonferroni_correction(p_values: list[float], test_count: int) -> list[float]:
    """Bonferroni 多重比较校正

    校正后p值 = 原始p值 × 检验次数，上限为 1.0。

    需求依据: requirements.md AC-4.4, AC-4.5
    设计依据: design.md §4.2

    Args:
        p_values: 原始 p 值列表
        test_count: 检验次数

    Returns:
        校正后 p 值列表

    Raises:
        ValueError: test_count <= 0 或 p 值不在 [0, 1] 范围内
    """
    if test_count <= 0:
        raise ValueError(f"检验次数必须大于0，当前值: {test_count}")
    for p in p_values:
        if p < 0 or p > 1:
            raise ValueError(f"p 值必须在 [0, 1] 范围内，当前值: {p}")
    return [min(p * test_count, 1.0) for p in p_values]


def calculate_test_count(
    lottery_type: str,
    scheme: str,
    number_type: str = 'red',
    label_dimension: str = 'dun_ju',
) -> int:
    """计算 Bonferroni 校正的检验次数

    检验次数 = 标签维度计数 × 号码类别计数

    规则依据: design.md §4.2, requirements.md AC-4.11
    - 双色球红球方案A: 18×33=594
    - 双色球红球方案B: 18×5=90
    - 双色球蓝球方案A: 18×16=288
    - 双色球蓝球方案B: 18×5=90
    - 大乐透前区方案A: 18×35=630
    - 大乐透前区方案B: 18×5=90
    - 大乐透后区方案A: 18×12=216
    - 大乐透后区方案B: 18×5=90
    - 其他维度（九星/八门/八神/三奇六仪）按相同公式计算

    Args:
        lottery_type: 彩种类型（'ssq' / 'lotto'）
        scheme: 映射方案（'A' / 'B'）
        number_type: 号码类型（'red' / 'blue'）
        label_dimension: 标签维度（'dun_ju' / 'star' / 'door' / 'god' / 'qi_yi'）

    Returns:
        检验次数

    Raises:
        ValueError: 参数无效
    """
    if lottery_type not in _NUMBER_CATEGORY_COUNTS:
        raise ValueError(
            f"无效的彩种类型: {lottery_type}，仅支持 {list(_NUMBER_CATEGORY_COUNTS.keys())}"
        )
    if scheme not in ('A', 'B'):
        raise ValueError(f"无效的映射方案: {scheme}，仅支持 'A' 或 'B'")
    if number_type not in _NUMBER_CATEGORY_COUNTS[lottery_type]:
        raise ValueError(
            f"无效的号码类型: {number_type}，"
            f"彩种 {lottery_type} 仅支持 {list(_NUMBER_CATEGORY_COUNTS[lottery_type].keys())}"
        )
    if label_dimension not in _LABEL_DIMENSION_COUNTS:
        raise ValueError(
            f"无效的标签维度: {label_dimension}，"
            f"仅支持 {list(_LABEL_DIMENSION_COUNTS.keys())}"
        )

    label_count = _LABEL_DIMENSION_COUNTS[label_dimension]

    if scheme == 'A':
        category_count = _NUMBER_CATEGORY_COUNTS[lottery_type][number_type]
    else:
        category_count = _SCHEME_B_CATEGORY_COUNT

    return label_count * category_count


def calculate_expected_frequency(total_count: int, category_count: int) -> float:
    """计算期望频次

    零假设下，各号码出现概率相等，期望频次 = 总次数 / 类别数。
    类别数异常时使用小常数 _EPSILON 替代零值，避免除零错误，
    返回极大期望值以标记数据异常，但不中断流程。

    需求依据: requirements.md AC-4.2

    Args:
        total_count: 总观测次数
        category_count: 类别数（方案A为号码数，方案B为五行类别数5）

    Returns:
        期望频次 E = total_count / category_count（category_count<=0 时使用 _EPSILON 替代）
    """
    if category_count <= 0:
        logger.warning(
            "类别数非正数(%d)，使用小常数 %.0e 替代零值后计算期望频次",
            category_count, _EPSILON,
        )
        category_count = _EPSILON
    return total_count / category_count


def calculate_cramers_v(chi2: float, n: int, df: int) -> float:
    """计算 Cramér's V 效应量

    Cramér's V 衡量关联强度，取值范围 [0, 1]：
    - V < 0.1: 效应量极小，实际意义有限
    - 0.1 ≤ V < 0.3: 小效应量
    - 0.3 ≤ V < 0.5: 中等效应量
    - V ≥ 0.5: 大效应量

    需求依据: requirements.md AC-4.3

    Args:
        chi2: 卡方统计量
        n: 总样本量
        df: 自由度（列联表中 min(r-1, c-1)）

    Returns:
        Cramér's V 值，n=0 或 df=0 时返回 0.0
    """
    if n <= 0 or df <= 0:
        return 0.0
    v_squared = chi2 / (n * df)
    # 防止浮点误差导致 v_squared 微小负值
    if v_squared < 0:
        return 0.0
    return math.sqrt(v_squared)


def _build_contingency_table(
    labeled_records: list[dict],
    label_column: str,
    mapping_scheme: str,
    lottery_type: str,
    number_type: str = 'red',
) -> tuple[np.ndarray, list[str], list[str]]:
    """构建列联表（标签值 × 号码/五行类别）

    Args:
        labeled_records: 带排盘标签的记录列表（含 qimen 字段）
        label_column: 标签列名（如 'dun_ju', 'star_1' 等）
        mapping_scheme: 映射方案（'A' 直接统计 / 'B' 河图五行映射）
        lottery_type: 彩种类型
        number_type: 号码类型（'red' / 'blue'）

    Returns:
        (contingency_table, row_labels, col_labels)
        - contingency_table: 2D numpy 数组，行为标签值，列为号码/五行类别
        - row_labels: 行标签列表（标签值）
        - col_labels: 列标签列表（号码或五行类别）
    """
    # 收集所有标签值和号码
    label_number_pairs: list[tuple[str, list[str]]] = []

    for rec in labeled_records:
        qimen = rec.get('qimen', {})
        if not qimen:
            continue

        # 获取标签值
        label_value = qimen.get(label_column, '')
        if not label_value:
            continue

        # 获取号码
        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        # 应用映射方案
        if mapping_scheme == 'A':
            mapped = numbers  # 方案A：保持原号码
        elif mapping_scheme == 'B':
            mapped = map_numbers_scheme_b(numbers, lottery_type, number_type)
        else:
            raise ValueError(f"无效的映射方案: {mapping_scheme}，仅支持 'A' 或 'B'")

        label_number_pairs.append((label_value, mapped))

    if not label_number_pairs:
        return np.array([]), [], []

    # 确定行标签（标签值）和列标签（号码/五行类别）
    row_labels_sorted = sorted(set(pair[0] for pair in label_number_pairs))

    if mapping_scheme == 'A':
        # 方案A：列标签为所有出现过的号码
        all_numbers = set()
        for _, mapped in label_number_pairs:
            all_numbers.update(mapped)
        col_labels_sorted = sorted(all_numbers)
    else:
        # 方案B：列标签为五行类别（固定顺序）
        col_labels_sorted = get_all_wuxing_categories()

    # 构建列联表
    row_index = {label: i for i, label in enumerate(row_labels_sorted)}
    col_index = {label: i for i, label in enumerate(col_labels_sorted)}

    table = np.zeros((len(row_labels_sorted), len(col_labels_sorted)), dtype=np.float64)

    for label_value, mapped in label_number_pairs:
        ri = row_index[label_value]
        for item in mapped:
            ci = col_index.get(item)
            if ci is not None:
                table[ri, ci] += 1

    return table, row_labels_sorted, col_labels_sorted


def chi_square_test(
    labeled_records: list[dict],
    label_column: str,
    mapping_scheme: str,
    lottery_type: str,
    number_type: str = 'red',
    test_count: int = 1,
) -> dict:
    """执行卡方拟合优度检验

    对指定标签列和号码数据，构建列联表并使用 scipy.stats.chi2_contingency
    计算卡方统计量、p值、自由度，同时计算 Cramér's V 效应量。

    需求依据: requirements.md AC-4.1, AC-4.2, AC-4.3, AC-4.9

    Args:
        labeled_records: 带排盘标签的记录列表（含 qimen 字段）
        label_column: 标签列名（如 'dun_ju'）
        mapping_scheme: 映射方案（'A' / 'B'）
        lottery_type: 彩种类型（'ssq' / 'lotto'）
        number_type: 号码类型（'red' / 'blue'）
        test_count: 检验次数（用于 Bonferroni 校正，默认1表示不校正）

    Returns:
        检验结果字典:
        {
            "label": "dun_ju",
            "chi2": 123.45,
            "df": 17,
            "p_value": 0.023,
            "p_adjusted": 0.46,
            "significant": False,
            "cramers_v": 0.03,
            "test_count": 594,
            "n": 3180
        }

        数据不足时返回:
        {
            "label": "dun_ju",
            "chi2": 0.0,
            "df": 0,
            "p_value": 1.0,
            "p_adjusted": 1.0,
            "significant": False,
            "cramers_v": 0.0,
            "test_count": test_count,
            "n": 0,
            "warning": "数据不足，无法执行卡方检验"
        }
    """
    # 构建列联表
    table, row_labels, col_labels = _build_contingency_table(
        labeled_records, label_column, mapping_scheme, lottery_type, number_type
    )

    # 数据不足检查
    if table.size == 0 or len(row_labels) < 2 or len(col_labels) < 2:
        logger.warning("数据不足，无法执行卡方检验: label=%s, scheme=%s, lottery=%s",
                       label_column, mapping_scheme, lottery_type)
        return {
            'label_dimension': label_column,
            'mapping_scheme': mapping_scheme,
            'chi2': 0.0,
            'df': 0,
            'p_value': 1.0,
            'p_adjusted': 1.0,
            'significant': False,
            'cramers_v': 0.0,
            'test_count': test_count,
            'n': 0,
            'warning': '数据不足，无法执行卡方检验',
        }

    # 检查是否有全零行或全零列（scipy 不接受）
    row_sums = table.sum(axis=1)
    col_sums = table.sum(axis=0)
    if np.any(row_sums == 0) or np.any(col_sums == 0):
        # 移除全零行和全零列
        nonzero_rows = row_sums > 0
        nonzero_cols = col_sums > 0
        table = table[nonzero_rows][:, nonzero_cols]
        row_labels = [r for r, nz in zip(row_labels, nonzero_rows) if nz]
        col_labels = [c for c, nz in zip(col_labels, nonzero_cols) if nz]

        if table.size == 0 or len(row_labels) < 2 or len(col_labels) < 2:
            logger.warning("移除零行零列后数据不足: label=%s", label_column)
            return {
                'label_dimension': label_column,
                'mapping_scheme': mapping_scheme,
                'chi2': 0.0,
                'df': 0,
                'p_value': 1.0,
                'p_adjusted': 1.0,
                'significant': False,
                'cramers_v': 0.0,
                'test_count': test_count,
                'n': 0,
                'warning': '移除零行零列后数据不足',
            }

    n = int(table.sum())

    # 使用 scipy.stats.chi2_contingency 计算
    try:
        chi2_val, p_value, dof, expected = chi2_contingency(table, correction=False)
    except ValueError as e:
        logger.error("卡方检验计算失败: label_dimension=%s, 原因: %s", label_column, e)
        return {
            'label_dimension': label_column,
            'mapping_scheme': mapping_scheme,
            'chi2': 0.0,
            'df': 0,
            'p_value': 1.0,
            'p_adjusted': 1.0,
            'significant': False,
            'cramers_v': 0.0,
            'test_count': test_count,
            'n': n,
            'warning': '卡方检验计算失败',
        }

    # Bonferroni 校正
    p_adjusted = bonferroni_correction([p_value], test_count)[0]

    # Cramér's V
    # df = min(r-1, c-1) 用于 Cramér's V 计算
    r, c = table.shape
    min_dim = min(r - 1, c - 1)
    cramers_v = calculate_cramers_v(chi2_val, n, min_dim)

    # 显著性判断（基于校正后 p 值）
    significant = bool(p_adjusted < 0.05)

    result = {
        'label_dimension': label_column,
        'mapping_scheme': mapping_scheme,
        'chi2': float(chi2_val),
        'df': int(dof),
        'p_value': float(p_value),
        'p_adjusted': float(p_adjusted),
        'significant': significant,
        'cramers_v': float(cramers_v),
        'test_count': test_count,
        'n': n,
    }

    logger.info("卡方检验完成: label=%s, scheme=%s, χ²=%.4f, df=%d, p=%.6f, p_adj=%.6f, V=%.4f, 显著=%s",
                label_column, mapping_scheme, chi2_val, dof, p_value, p_adjusted, cramers_v, significant)

    return result


def save_chi_square_results(
    results: list[dict],
    lottery_type: str,
    db_path: Optional[str] = None,
) -> int:
    """持久化卡方检验结果到 chi_square_results 表

    使用 INSERT OR REPLACE 保证幂等性（UNIQUE: lottery_type + label_dimension + mapping_scheme）。

    Args:
        results: chi_square_test() 返回的结果字典列表
        lottery_type: 彩种类型
        db_path: 数据库文件路径

    Returns:
        实际插入/更新的行数

    Raises:
        RuntimeError: chi_square_results 表不存在
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not results:
        logger.info("无卡方检验结果需要保存 (%s)", lottery_type)
        return 0

    with db_connection(db_path) as conn:
        # 表存在性检查
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='chi_square_results'"
        ).fetchone()
        if not table_exists:
            raise RuntimeError("chi_square_results 表不存在，请先调用 create_all_tables()")

        today = date.today().isoformat()
        rows = []

        for result in results:
            label = result.get('label_dimension', '')
            mapping_scheme = result.get('mapping_scheme')
            if mapping_scheme is None:
                logger.warning("结果字典缺少 mapping_scheme 字段，跳过该条目: label=%s", label)
                continue

            row = (
                lottery_type,
                label,  # label_dimension
                mapping_scheme,
                result.get('chi2', 0.0),
                result.get('df', 0),
                result.get('p_value', 1.0),
                result.get('p_adjusted', 1.0),
                1 if result.get('significant', False) else 0,
                result.get('cramers_v', 0.0),
                result.get('test_count', 1),
                today,
            )
            rows.append(row)

        try:
            cursor = conn.cursor()
            cursor.executemany(_CSR_INSERT_SQL, rows)
            conn.commit()
            logger.info("卡方检验结果保存完成: %s, %d 条写入 chi_square_results 表",
                        lottery_type, len(rows))
            return len(rows)
        except Exception as e:
            conn.rollback()
            logger.error("保存卡方检验结果失败 (%s): %s", lottery_type, e)
            raise


def load_chi_square_results(
    lottery_type: str,
    mapping_scheme: Optional[str] = None,
    db_path: Optional[str] = None,
) -> list[dict]:
    """从 chi_square_results 表查询卡方检验结果

    Args:
        lottery_type: 彩种类型
        mapping_scheme: 映射方案（'A' / 'B'），为 None 时查询所有方案
        db_path: 数据库文件路径

    Returns:
        结果字典列表
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        if mapping_scheme is not None:
            cursor.execute(
                "SELECT lottery_type, label_dimension, mapping_scheme, "
                "chi2, df, p_value, p_adjusted, significant, cramers_v, test_count, last_update "
                "FROM chi_square_results WHERE lottery_type = ? AND mapping_scheme = ?",
                (lottery_type, mapping_scheme),
            )
        else:
            cursor.execute(
                "SELECT lottery_type, label_dimension, mapping_scheme, "
                "chi2, df, p_value, p_adjusted, significant, cramers_v, test_count, last_update "
                "FROM chi_square_results WHERE lottery_type = ?",
                (lottery_type,),
            )

        rows = cursor.fetchall()
        results = []
        for row in rows:
            results.append({
                'lottery_type': row[0],
                'label_dimension': row[1],
                'mapping_scheme': row[2],
                'chi2': row[3],
                'df': row[4],
                'p_value': row[5],
                'p_adjusted': row[6],
                'significant': bool(row[7]),
                'cramers_v': row[8],
                'test_count': row[9],
                'last_update': row[10],
            })

        logger.info("查询卡方检验结果: %s, scheme=%s, %d 条",
                    lottery_type, mapping_scheme, len(results))
        return results
