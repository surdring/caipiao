"""频次统计模块

统计各维度下的号码出现频次，生成高频/低频号码排名，
并将结果持久化到 statistics_baseline 表。

设计依据: design.md §4.4 频次统计
任务依据: tasks.md §4.4 频次统计
需求依据: requirements.md AC-4.12~4.15

核心函数:
- calculate_frequency_by_ju(): 按局数统计频次
- get_top_bottom_numbers(): Top 5 / Bottom 5 高频低频号码
- calculate_frequency_by_star(): 各九星所在宫位对应的号码频次
- calculate_frequency_by_door(): 各八门所在宫位对应的号码频次
- calculate_frequency_by_god(): 各八神所在宫位对应的号码频次
- calculate_frequency_by_qi_yi(): 各宫位三奇六仪对应的号码频次
- calculate_frequency_by_wuxing(): 五行类别在不同局数下的出现次数对比表
- save_frequency_to_baseline(): 持久化到 statistics_baseline 表
- load_frequency_from_baseline(): 从 statistics_baseline 表加载频次数据
"""

import sqlite3
import json
import os
from datetime import date
from typing import Optional

from analysis.mapping import (
    map_numbers_scheme_b,
    get_all_wuxing_categories,
    get_numbers_for_palace,
)
from scipy.stats import norm

from analysis.chi_square import calculate_expected_frequency
from analysis.z_score import calculate_z_score
from qimen.star_plate import STAR_BASE_PALACE
from qimen.door_plate import DOOR_BASE_PALACE

from utils.logger import get_logger

logger = get_logger(__name__)

# 默认数据库路径
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# 号码范围常量
_NUMBER_RANGES = {
    'ssq': {'red': 33, 'blue': 16},
    'lotto': {'red': 35, 'blue': 12},
}

# 排盘引擎本位宫映射（直接使用 qimen 模块常量，保证与排盘层一致）

# 合法参数值
_VALID_LOTTERY_TYPES = {'ssq', 'lotto'}
_VALID_NUMBER_TYPES = {'red', 'blue'}


def _validate_lottery_type(lottery_type: str) -> None:
    """校验彩种类型"""
    if lottery_type not in _VALID_LOTTERY_TYPES:
        raise ValueError(f"无效的彩种类型: {lottery_type}，仅支持 {sorted(_VALID_LOTTERY_TYPES)}")


def _validate_number_type(number_type: str) -> None:
    """校验号码类型"""
    if number_type not in _VALID_NUMBER_TYPES:
        raise ValueError(f"无效的号码类型: {number_type}，仅支持 {sorted(_VALID_NUMBER_TYPES)}")


def _get_labeled_records_from_db(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> list[dict]:
    """从数据库读取带排盘标签的开奖记录

    通过 SQL JOIN qimen_labels 和开奖表，获取标签+号码关联数据。

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        带排盘标签的记录列表
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        if lottery_type == 'ssq':
            cursor.execute("""
                SELECT s.red_1, s.red_2, s.red_3, s.red_4, s.red_5, s.red_6, s.blue,
                       q.dun_ju, q.star_1, q.star_2, q.star_3, q.star_4, q.star_5,
                       q.star_6, q.star_7, q.star_8, q.star_9,
                       q.door_1, q.door_2, q.door_3, q.door_4, q.door_5,
                       q.door_6, q.door_7, q.door_8, q.door_9,
                       q.god_1, q.god_2, q.god_3, q.god_4, q.god_5,
                       q.god_6, q.god_7, q.god_8, q.god_9,
                       q.qi_yi_1, q.qi_yi_2, q.qi_yi_3, q.qi_yi_4, q.qi_yi_5,
                       q.qi_yi_6, q.qi_yi_7, q.qi_yi_8, q.qi_yi_9
                FROM ssq s
                JOIN qimen_labels q ON s.no = q.draw_date AND q.lottery_type = 'ssq'
            """)
        else:
            cursor.execute("""
                SELECT l.red_1, l.red_2, l.red_3, l.red_4, l.red_5, l.blue_1, l.blue_2,
                       q.dun_ju, q.star_1, q.star_2, q.star_3, q.star_4, q.star_5,
                       q.star_6, q.star_7, q.star_8, q.star_9,
                       q.door_1, q.door_2, q.door_3, q.door_4, q.door_5,
                       q.door_6, q.door_7, q.door_8, q.door_9,
                       q.god_1, q.god_2, q.god_3, q.god_4, q.god_5,
                       q.god_6, q.god_7, q.god_8, q.god_9,
                       q.qi_yi_1, q.qi_yi_2, q.qi_yi_3, q.qi_yi_4, q.qi_yi_5,
                       q.qi_yi_6, q.qi_yi_7, q.qi_yi_8, q.qi_yi_9
                FROM lotto l
                JOIN qimen_labels q ON l.lotteryDrawTime = q.draw_date AND q.lottery_type = 'lotto'
            """)

        rows = cursor.fetchall()

    records = []
    for row in rows:
        if lottery_type == 'ssq':
            red = [str(row[f'red_{i}']).zfill(2) for i in range(1, 7)]
            blue = [str(row['blue']).zfill(2)]
        else:
            red = [str(row[f'red_{i}']).zfill(2) for i in range(1, 6)]
            blue = [str(row[f'blue_{i}']).zfill(2) for i in range(1, 3)]

        qimen = {
            'dun_ju': row['dun_ju'] or '',
        }
        for i in range(1, 10):
            qimen[f'star_{i}'] = row[f'star_{i}'] or ''
        for i in range(1, 10):
            qimen[f'door_{i}'] = row[f'door_{i}'] or ''
        for i in range(1, 10):
            qimen[f'god_{i}'] = row[f'god_{i}'] or ''
        for i in range(1, 10):
            qimen[f'qi_yi_{i}'] = row[f'qi_yi_{i}'] or ''

        records.append({
            'red': red,
            'blue': blue,
            'qimen': qimen,
        })

    logger.info("从数据库读取 %s 带标签记录 %d 条", lottery_type, len(records))
    return records


def calculate_frequency_by_ju(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """按局数统计频次

    对每个 dun_ju 标签值（如"阳遁1"），统计每个号码的出现频次。

    需求依据: requirements.md AC-4.12

    Args:
        lottery_type: 彩种类型（'ssq' / 'lotto'）
        number_type: 号码类型（'red' / 'blue'）
        db_path: 数据库路径

    Returns:
        频次字典 {label_value: {number: count}}
        如 {"阳遁1": {"01": 45, "02": 38, ...}, ...}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    # 确定号码范围
    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        label_value = qimen.get('dun_ju', '')
        if not label_value:
            continue

        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        if label_value not in frequency:
            frequency[label_value] = {n: 0 for n in all_numbers}

        for num in numbers:
            if num in frequency[label_value]:
                frequency[label_value][num] += 1

    logger.info("按局数频次统计完成: %s/%s, %d 个标签值",
                lottery_type, number_type, len(frequency))
    return frequency


def get_top_bottom_numbers(
    frequencies: dict[str, int],
    n: int = 5,
) -> tuple[list[dict], list[dict]]:
    """获取高频/低频号码排名

    需求依据: requirements.md AC-4.12

    Args:
        frequencies: 单个标签值下的频次字典 {number: count}
        n: 排名数量，默认5

    Returns:
        (top_list, bottom_list)
        - top_list: 高频号码 [{number, frequency}]，按频次降序
        - bottom_list: 低频号码 [{number, frequency}]，按频次升序
    """
    if not frequencies:
        return [], []

    sorted_items = sorted(frequencies.items(), key=lambda x: x[1], reverse=True)

    top = [{'number': num, 'frequency': cnt} for num, cnt in sorted_items[:n]]
    bottom = [{'number': num, 'frequency': cnt} for num, cnt in sorted_items[-n:]]

    return top, bottom


def calculate_frequency_by_star(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """各九星所在宫位对应的号码频次

    按九星名称分组统计：某星落在某宫位时，统计该宫位对应的号码频次。
    实际按 qimen_labels 中 star_1~star_9 字段值分组，
    每个宫位的星名作为标签值。

    需求依据: requirements.md AC-4.13

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        频次字典 {star_name: {number: count}}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        # 遍历九宫，按宫位五行属性过滤号码
        for palace in range(1, 10):
            star_name = qimen.get(f'star_{palace}', '')
            if not star_name:
                continue

            # 仅统计属于该宫位五行属性对应的号码
            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)

            if star_name not in frequency:
                frequency[star_name] = {n: 0 for n in all_numbers}

            for num in numbers:
                if num in palace_numbers and num in frequency[star_name]:
                    frequency[star_name][num] += 1

    logger.info("按九星频次统计完成: %s/%s, %d 个星名",
                lottery_type, number_type, len(frequency))
    return frequency


def calculate_frequency_by_door(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """各八门所在宫位对应的号码频次

    按八门名称分组统计：某门落在某宫位时，统计该宫位对应的号码频次。
    5宫无门（door_5 为空），跳过。

    需求依据: requirements.md AC-4.14

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        频次字典 {door_name: {number: count}}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        # 遍历九宫，按宫位五行属性过滤号码（5宫跳过）
        for palace in range(1, 10):
            if palace == 5:
                continue  # 5宫无门
            door_name = qimen.get(f'door_{palace}', '')
            if not door_name:
                continue

            # 仅统计属于该宫位五行属性对应的号码
            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)

            if door_name not in frequency:
                frequency[door_name] = {n: 0 for n in all_numbers}

            for num in numbers:
                if num in palace_numbers and num in frequency[door_name]:
                    frequency[door_name][num] += 1

    logger.info("按八门频次统计完成: %s/%s, %d 个门名",
                lottery_type, number_type, len(frequency))
    return frequency


def calculate_frequency_by_wuxing(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """五行类别在不同局数下的出现次数对比表

    将号码映射到五行类别后，按 dun_ju 标签分组统计五行出现次数。

    需求依据: requirements.md AC-4.15

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        频次字典 {label_value: {wuxing: count}}
        如 {"阳遁1": {"水": 120, "火": 95, ...}, ...}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    wuxing_categories = get_all_wuxing_categories()

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        label_value = qimen.get('dun_ju', '')
        if not label_value:
            continue

        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        # 映射号码到五行类别
        mapped = map_numbers_scheme_b(numbers, lottery_type, number_type)

        if label_value not in frequency:
            frequency[label_value] = {w: 0 for w in wuxing_categories}

        for wuxing in mapped:
            if wuxing in frequency[label_value]:
                frequency[label_value][wuxing] += 1

    logger.info("按五行频次统计完成: %s/%s, %d 个标签值",
                lottery_type, number_type, len(frequency))
    return frequency


def calculate_frequency_by_god(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """各八神所在宫位对应的号码频次

    按八神名称分组统计：某神落在某宫位时，统计该宫位对应的号码频次。
    5宫不落神（god_5 通常为空），自动跳过。

    需求依据: requirements.md AC-4.16

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        频次字典 {god_name: {number: count}}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        for palace in range(1, 10):
            god_name = qimen.get(f'god_{palace}', '')
            if not god_name:
                continue

            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)

            if god_name not in frequency:
                frequency[god_name] = {n: 0 for n in all_numbers}

            for num in numbers:
                if num in palace_numbers and num in frequency[god_name]:
                    frequency[god_name][num] += 1

    logger.info("按八神频次统计完成: %s/%s, %d 个神名",
                lottery_type, number_type, len(frequency))
    return frequency


def calculate_frequency_by_qi_yi(
    lottery_type: str,
    number_type: str = 'red',
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """各宫位三奇六仪对应的号码频次

    按三奇六仪名称分组统计：某仪落在某宫位时，统计该宫位对应的号码频次。

    需求依据: requirements.md AC-4.17

    Args:
        lottery_type: 彩种类型
        number_type: 号码类型
        db_path: 数据库路径

    Returns:
        频次字典 {qi_yi_name: {number: count}}
    """
    _validate_lottery_type(lottery_type)
    _validate_number_type(number_type)

    records = _get_labeled_records_from_db(lottery_type, number_type, db_path)

    max_num = _NUMBER_RANGES[lottery_type][number_type]
    all_numbers = [f'{i:02d}' for i in range(1, max_num + 1)]

    frequency: dict[str, dict[str, int]] = {}

    for rec in records:
        qimen = rec.get('qimen', {})
        numbers = rec.get(number_type, [])
        if not numbers:
            continue

        for palace in range(1, 10):
            qi_yi_name = qimen.get(f'qi_yi_{palace}', '')
            if not qi_yi_name:
                continue

            palace_numbers = get_numbers_for_palace(palace, lottery_type, number_type)

            if qi_yi_name not in frequency:
                frequency[qi_yi_name] = {n: 0 for n in all_numbers}

            for num in numbers:
                if num in palace_numbers and num in frequency[qi_yi_name]:
                    frequency[qi_yi_name][num] += 1

    logger.info("按三奇六仪频次统计完成: %s/%s, %d 个仪名",
                lottery_type, number_type, len(frequency))
    return frequency


def save_frequency_to_baseline(
    lottery_type: str,
    label_dimension: str,
    frequency_data: dict[str, dict[str, int]],
    db_path: Optional[str] = None,
    skip_zscore: bool = False,
) -> int:
    """持久化频次统计结果到 statistics_baseline 表

    默认同时计算 Z-Score 并写入 z_score_data 字段。
    当 skip_zscore=True 时仅保存频次，z_score_data 写入空 JSON（用于增量更新场景，
    Z-Score 由 save_zscore_to_baseline 显式保存）。
    使用 INSERT OR REPLACE 保证幂等性
    （UNIQUE: lottery_type + label_dimension + label_value）。

    Args:
        lottery_type: 彩种类型
        label_dimension: 标签维度（'dun_ju' / 'dun_ju_blue' / 'star' / 'door' / 'wuxing' / 'wuxing_blue' / 'god' / 'qi_yi'）
        frequency_data: 频次数据 {label_value: {number_or_category: count}}
        db_path: 数据库路径
        skip_zscore: 是否跳过 Z-Score 计算（增量更新时设为 True）

    Returns:
        实际插入/更新的行数

    Raises:
        TypeError: frequency_data 不是 dict 类型
        RuntimeError: statistics_baseline 表不存在
    """
    _validate_lottery_type(lottery_type)

    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not frequency_data:
        logger.info("无频次数据需要保存 (%s/%s)", lottery_type, label_dimension)
        return 0

    # 格式校验：frequency_data 必须是 dict[str, dict[str, int]]，杜绝 list 等脏数据入库
    if not isinstance(frequency_data, dict):
        raise TypeError(
            f"frequency_data 必须是 dict 类型，收到 {type(frequency_data).__name__} "
            f"({lottery_type}/{label_dimension})"
        )

    with sqlite3.connect(db_path) as conn:
        # 表存在性检查
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='statistics_baseline'"
        ).fetchone()
        if not table_exists:
            raise RuntimeError("statistics_baseline 表不存在，请先调用 create_all_tables()")

        today = date.today().isoformat()
        rows = []

        for label_value, freq_dict in frequency_data.items():
            # 逐行格式校验：freq_dict 必须是 dict[str, int]
            if not isinstance(freq_dict, dict):
                logger.warning(
                    "跳过脏数据行: %s/%s label_value=%r freq_dict 类型为 %s（期望 dict）",
                    lottery_type, label_dimension, label_value, type(freq_dict).__name__,
                )
                continue
            if not all(isinstance(v, int) for v in freq_dict.values()):
                logger.warning(
                    "跳过脏数据行: %s/%s label_value=%r freq_dict 值含非int类型",
                    lottery_type, label_dimension, label_value,
                )
                continue

            total_count = sum(freq_dict.values())
            category_count = len(freq_dict)

            # 计算 Z-Score（含 p_value 和 direction）
            z_score_data = {}
            if not skip_zscore and total_count > 0 and category_count > 0:
                expected = calculate_expected_frequency(total_count, category_count)
                for item, observed in freq_dict.items():
                    z = round(calculate_z_score(observed, expected), 4)
                    direction = 'over' if z > 0 else ('under' if z < 0 else 'normal')
                    p_value = round(float(norm.sf(abs(z)) * 2), 6)
                    z_score_data[item] = {'z_score': z, 'p_value': p_value, 'direction': direction}

            row = (
                lottery_type,
                label_dimension,
                label_value,
                json.dumps(freq_dict, ensure_ascii=False),
                json.dumps(z_score_data, ensure_ascii=False),
                total_count,
                today,
            )
            rows.append(row)

        try:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR REPLACE INTO statistics_baseline
                (lottery_type, label_dimension, label_value,
                 frequency_data, z_score_data, total_count, last_update)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, rows)
            conn.commit()
            logger.info("频次统计结果保存完成: %s/%s, %d 条写入 statistics_baseline 表",
                        lottery_type, label_dimension, len(rows))
            return len(rows)
        except Exception as e:
            conn.rollback()
            logger.error("保存频次统计结果失败 (%s/%s): %s", lottery_type, label_dimension, e)
            raise


def load_frequency_from_baseline(
    lottery_type: str,
    label_dimension: str,
    db_path: Optional[str] = None,
) -> dict[str, dict[str, int]]:
    """从 statistics_baseline 表加载频次数据

    Args:
        lottery_type: 彩种类型
        label_dimension: 标签维度
        db_path: 数据库路径

    Returns:
        频次字典 {label_value: {number_or_category: count}}
    """
    _validate_lottery_type(lottery_type)

    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    with sqlite3.connect(db_path) as conn:
        # 表存在性检查
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='statistics_baseline'"
        ).fetchone()
        if not table_exists:
            raise RuntimeError("statistics_baseline 表不存在，请先调用 create_all_tables()")

        cursor = conn.cursor()
        cursor.execute(
            "SELECT label_value, frequency_data FROM statistics_baseline "
            "WHERE lottery_type = ? AND label_dimension = ?",
            (lottery_type, label_dimension),
        )
        rows = cursor.fetchall()

    result = {}
    skipped = 0
    for label_value, freq_json in rows:
        if not freq_json:
            continue
        try:
            parsed = json.loads(freq_json)
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(
                "跳过无法解析的频次数据: %s/%s label_value=%r, 错误=%s",
                lottery_type, label_dimension, label_value, e,
            )
            skipped += 1
            continue
        if not isinstance(parsed, dict):
            logger.warning(
                "跳过非dict频次数据: %s/%s label_value=%r, 实际类型=%s",
                lottery_type, label_dimension, label_value, type(parsed).__name__,
            )
            skipped += 1
            continue
        result[label_value] = parsed

    if skipped:
        logger.warning("加载频次数据: %s/%s, %d 条有效, %d 条跳过（脏数据）",
                        lottery_type, label_dimension, len(result), skipped)
    logger.info("加载频次数据: %s/%s, %d 条",
                lottery_type, label_dimension, len(result))
    return result
