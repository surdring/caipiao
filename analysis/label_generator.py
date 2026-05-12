"""排盘标签生成模块

为每条开奖记录生成奇门排盘标签并持久化到 qimen_labels 表。

设计依据: design.md §2.2 排盘标签生成
任务依据: tasks.md §3.3 排盘标签生成

核心函数:
- create_qimen_labels_table(): 创建 qimen_labels 表
- generate_labels_for_records(): 批量生成排盘标签
- save_labels_to_db(): 保存标签到数据库

性能优化:
- tyme4py 计算结果按日期 LRU 缓存（缓存大小 1000 条）
- executemany 批量插入（每批次 1000 条）
"""

import sqlite3
import os
import re
from datetime import datetime
from functools import lru_cache
from typing import Optional

from qimen.qimen_engine import generate_qimen_chart
from qimen.xun_shou import get_xun_shou_palace, get_xun_shou_qi_yi
from qimen.star_plate import get_zhi_fu_star
from qimen.door_plate import get_zhi_shi_door
from analysis.db_schema import create_all_tables, SQL_CREATE_QIMEN_LABELS
from utils.logger import get_logger
from utils.db import db_connection, get_connection

logger = get_logger(__name__)


class _ChartCalculationError(Exception):
    """排盘计算失败异常

    lru_cache 不缓存异常抛出，用于确保排盘失败的日期不会被缓存。
    外层 _cached_generate_qimen_chart 捕获此异常并返回 None。
    """
    pass


# 默认数据库路径
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# 日期格式正则（YYYY-MM-DD）
_DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')

# 批量插入批次大小
_BATCH_SIZE = 1000

# qimen_labels 表列名列表（与 db_schema.py SQL_CREATE_QIMEN_LABELS 对齐）
_LABEL_COLUMNS = [
    'draw_date', 'lottery_type', 'draw_no',
    'dun_type', 'ju_number', 'dun_ju', 'yuan', 'solar_term',
    'day_gan', 'day_zhi',
] + [f'star_{i}' for i in range(1, 10)] \
  + [f'door_{i}' for i in range(1, 10)] \
  + [f'god_{i}' for i in range(1, 10)] \
  + [f'qi_yi_{i}' for i in range(1, 10)]

# INSERT OR REPLACE 语句（PRIMARY KEY = draw_date + lottery_type，支持幂等重跑）
_INSERT_SQL = f"""
INSERT OR REPLACE INTO qimen_labels ({', '.join(_LABEL_COLUMNS)})
VALUES ({', '.join(['?'] * len(_LABEL_COLUMNS))})
"""


@lru_cache(maxsize=1000)
def _cached_chart_impl(date_str: str) -> dict:
    """排盘计算内部实现（被 LRU 缓存包裹）

    排盘失败时抛出 _ChartCalculationError，lru_cache 不缓存异常，
    避免失败结果被永久缓存。外层 _cached_generate_qimen_chart 捕获异常并返回 None。

    :param date_str: 日期字符串，格式 YYYY-MM-DD
    :return: 排盘结果字典
    :raises _ChartCalculationError: 排盘计算失败
    """
    try:
        dt = datetime.strptime(date_str, '%Y-%m-%d')
        # 统一使用亥时（21:15）排盘
        dt_hai = dt.replace(hour=21, minute=15, second=0)
        result = generate_qimen_chart(dt_hai)
        if result is None:
            raise _ChartCalculationError(date_str, "generate_qimen_chart 返回 None")
        return result
    except _ChartCalculationError:
        raise  # 向上抛出，lru_cache 不缓存
    except Exception as e:
        logger.error("排盘失败: %s, 原因: %s", date_str, e)
        raise _ChartCalculationError(date_str, str(e)) from e


def _cached_generate_qimen_chart(date_str: str) -> Optional[dict]:
    """按日期缓存排盘结果（LRU 缓存大小 1000 条）

    同一日期的 ssq 和 lotto 共享缓存（开奖日可能重叠）。
    日期格式不合法时返回 None（不缓存）。
    排盘失败时 _cached_chart_impl 抛出异常（lru_cache 不缓存异常），
    由本函数捕获并返回 None，避免失败结果被永久缓存。

    :param date_str: 日期字符串，格式 YYYY-MM-DD
    :return: 排盘结果字典，日期无效或排盘失败时返回 None
    """
    if not _DATE_PATTERN.match(date_str):
        logger.warning("日期格式不合法，跳过排盘: %s", date_str)
        return None

    try:
        return _cached_chart_impl(date_str)
    except _ChartCalculationError:
        return None


def create_qimen_labels_table(db_path: Optional[str] = None) -> None:
    """创建 qimen_labels 表及相关索引（幂等操作）

    委托 db_schema.create_all_tables() 完成，该方法会创建全部统计相关表
   （qimen_labels、statistics_baseline、chi_square_results、z_score_anomalies），
    不重复造轮子。

    :param db_path: 数据库文件路径，默认使用项目根目录下的 caipiao.db
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH
    create_all_tables(db_path)
    logger.info("qimen_labels 表已就绪")


# 排盘结果必要字段（完整性校验用）
_REQUIRED_CHART_FIELDS = {'dun_type', 'ju_number', 'yuan', 'solar_term',
                           'day_gan', 'day_zhi',
                           'earth_plate', 'star_plate', 'door_plate', 'god_plate'}


def _flatten_chart_to_row(date_str: str, lottery_type: str, draw_no: str,
                           chart: dict) -> Optional[tuple]:
    """将排盘结果展平为 qimen_labels 表行元组

    排盘结果缺少必要字段时记录 WARNING 并返回 None（该记录将被跳过）。

    :param date_str: 开奖日期 YYYY-MM-DD
    :param lottery_type: 彩种类型 ssq/lotto
    :param draw_no: 期号
    :param chart: generate_qimen_chart() 返回的排盘结果
    :return: 与 _LABEL_COLUMNS 对应的元组，不完整时返回 None
    """
    # 完整性校验
    missing = _REQUIRED_CHART_FIELDS - set(chart.keys())
    if missing:
        logger.warning("排盘结果不完整，跳过: date=%s, no=%s, 缺少字段=%s",
                       date_str, draw_no, missing)
        return None

    earth_plate = chart.get('earth_plate', {})
    star_plate = chart.get('star_plate', {})
    door_plate = chart.get('door_plate', {})
    god_plate = chart.get('god_plate', {})

    dun_type = chart.get('dun_type', '')
    ju_number = chart.get('ju_number', 0)

    values = [
        date_str,
        lottery_type,
        draw_no,
        dun_type,
        ju_number,
        f"{dun_type}{ju_number}",
        chart.get('yuan', ''),
        chart.get('solar_term', ''),
        chart.get('day_gan', ''),
        chart.get('day_zhi', ''),
    ]

    # 九宫九星
    for i in range(1, 10):
        values.append(star_plate.get(i, ''))
    # 九宫八门
    for i in range(1, 10):
        values.append(door_plate.get(i, ''))
    # 九宫八神
    for i in range(1, 10):
        values.append(god_plate.get(i, ''))
    # 九宫三奇六仪（从地盘提取）
    for i in range(1, 10):
        values.append(earth_plate.get(i, ''))

    return tuple(values)


def _add_aggregate_labels(chart: dict) -> dict:
    """为排盘结果补充聚合标签字段，供下游单字段标签统计使用。

    从九宮分散字段中聚合出当值（值符/值使）维度：
    - zhi_fu_star : 值符星名称（由旬首宫位推导）
    - zhi_shi_door: 值使门名称（由旬首宫位推导）
    - zhi_fu_god  : 值符神名称（值符星所在宫位对应的八神）
    - zhi_fu_qi_yi: 值符宫三奇六仪（值符星所在宫位对应的地盘仪）

    :param chart: generate_qimen_chart() 返回的排盘字典
    :return: 聚合字段已补充的原字典（原地修改）
    """
    earth_plate = chart.get('earth_plate', {})
    star_plate = chart.get('star_plate', {})
    door_plate = chart.get('door_plate', {})
    god_plate = chart.get('god_plate', {})
    xun_shou = chart.get('xun_shou', '')

    if not xun_shou or not earth_plate or not star_plate:
        return chart

    try:
        xun_shou_zhi = xun_shou[1:]
        xun_shou_gan = '甲'
        qi_yi = get_xun_shou_qi_yi(xun_shou_zhi)
        xun_shou_palace = get_xun_shou_palace(xun_shou_gan, xun_shou_zhi, earth_plate)

        # 5宫寄坤2宫，与 qimen_engine.generate_qimen_chart 保持一致
        if xun_shou_palace == 5:
            xun_shou_palace = 2

        # 值符星
        zhi_fu_star = get_zhi_fu_star(xun_shou_palace)
        chart['star'] = zhi_fu_star

        # 值符星在天盘中的实际宫位
        zhi_fu_star_palace = None
        for palace, star in star_plate.items():
            if star == zhi_fu_star:
                zhi_fu_star_palace = palace
                break

        if zhi_fu_star_palace is not None:
            # 值使门
            zhi_shi_door = get_zhi_shi_door(xun_shou_palace)
            chart['door'] = zhi_shi_door

            # 值符神（值符星所在宫位对应的八神）
            chart['god'] = god_plate.get(zhi_fu_star_palace, '')

            # 值符宫三奇六仪（值符星所在宫位对应的地盘仪）
            chart['qi_yi'] = earth_plate.get(zhi_fu_star_palace, '')
    except Exception as e:
        logger.warning("聚合标签计算失败: xun_shou=%s, error=%s", xun_shou, e)

    return chart


def generate_labels_for_records(records: list[dict],
                                 lottery_type: str) -> list[dict]:
    """批量生成排盘标签

    对每条开奖记录，使用亥时排盘生成完整奇门标签。
    日期格式不合法的记录跳过并记录日志。

    性能优化（tasks.md §11.1-2）：
    - 预去重日期，先批量预热 LRU 缓存，减少重复日期格式校验
    - 同一日期的 ssq/lotto 共享缓存，去重后实际排盘调用次数大幅减少

    :param records: 开奖记录列表，格式见 data_loader.py 输出
    :param lottery_type: 彩种类型 'ssq' 或 'lotto'
    :return: 带排盘标签的记录列表，每条记录增加 'qimen' 字段
    """
    # ---- 阶段1：预去重日期，批量预热缓存 ----
    unique_dates = set()
    for rec in records:
        date_str = rec.get('date', '')
        if _DATE_PATTERN.match(date_str):
            unique_dates.add(date_str)

    logger.info("%s 预去重: %d 条记录 → %d 个唯一日期", lottery_type, len(records), len(unique_dates))

    # 批量预热缓存（排盘计算集中执行，后续映射阶段全部命中缓存）
    preheat_ok = 0
    preheat_fail = 0
    for date_str in sorted(unique_dates):
        chart = _cached_generate_qimen_chart(date_str)
        if chart is not None:
            preheat_ok += 1
        else:
            preheat_fail += 1

    logger.info("%s 缓存预热完成: 成功 %d, 失败 %d", lottery_type, preheat_ok, preheat_fail)

    # ---- 阶段2：逐条映射记录（全部命中缓存） ----
    labeled = []
    skipped_invalid_date = 0
    skipped_chart_failed = 0

    for idx, rec in enumerate(records):
        date_str = rec.get('date', '')

        # 日期格式校验
        if not _DATE_PATTERN.match(date_str):
            skipped_invalid_date += 1
            if skipped_invalid_date <= 5:
                logger.warning("跳过非日期格式记录: date=%s, no=%s", date_str, rec.get('no', ''))
            continue

        chart = _cached_generate_qimen_chart(date_str)
        if chart is None:
            skipped_chart_failed += 1
            continue

        labeled_rec = dict(rec)
        # 🟠修复: 补充 dun_ju 字段到内存 qimen 字典，与 SPEC 输出格式对齐
        # 🟡2 安全说明：使用 dict() 浅拷贝而非 deepcopy，因为 _add_aggregate_labels
        # 仅添加新的顶层键（dun_ju/zhi_fu_star 等），不修改嵌套字典（earth_plate/star_plate 等）。
        # 若未来需要修改嵌套字典，必须改用 copy.deepcopy(chart)。
        chart_copy = dict(chart)
        chart_copy['dun_ju'] = f"{chart_copy.get('dun_type', '')}{chart_copy.get('ju_number', '')}"
        # 🟠修复: 补充聚合标签字段（zhi_fu_star/zhi_shi_door/zhi_fu_god/zhi_fu_qi_yi）
        # 供下游 chi_square_test / detect_anomalies 作为单字段 label_column 使用
        _add_aggregate_labels(chart_copy)
        labeled_rec['qimen'] = chart_copy
        labeled.append(labeled_rec)

        # 进度日志（每 500 条输出一次）
        if (idx + 1) % 500 == 0:
            logger.info("%s 排盘进度: %d/%d", lottery_type, idx + 1, len(records))

    skipped_total = skipped_invalid_date + skipped_chart_failed
    logger.info("%s 排盘完成: 成功 %d 条, 跳过 %d 条 (日期格式不合法 %d, 排盘失败 %d)",
                lottery_type, len(labeled), skipped_total,
                skipped_invalid_date, skipped_chart_failed)

    # 🟢修复: 记录缓存命中率统计
    cache_info = _cached_chart_impl.cache_info()
    total_requests = cache_info.hits + cache_info.misses
    if total_requests > 0:
        hit_rate = cache_info.hits / total_requests * 100
        logger.info("%s 缓存统计: 命中=%d, 未命中=%d, 命中率=%.1f%%",
                    lottery_type, cache_info.hits, cache_info.misses, hit_rate)

    return labeled


def save_labels_to_db(labeled_records: list[dict],
                       lottery_type: str,
                       db_path: Optional[str] = None) -> int:
    """保存标签到 qimen_labels 表

    使用 executemany 批量插入，每批次 1000 条。
    INSERT OR REPLACE 保证幂等性（PRIMARY KEY = draw_date + lottery_type）。

    :param labeled_records: 带排盘标签的记录列表（generate_labels_for_records 返回值）
    :param lottery_type: 彩种类型 'ssq' 或 'lotto'
    :param db_path: 数据库文件路径
    :return: 实际插入的行数
    """
    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not labeled_records:
        logger.info("无标签数据需要保存 (%s)", lottery_type)
        return 0

    # 🟢修复: 表存在性检查
    with db_connection(db_path) as conn_check:
        table_exists = conn_check.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='qimen_labels'"
        ).fetchone()

    if not table_exists:
        raise RuntimeError(f"qimen_labels 表不存在，请先调用 create_qimen_labels_table()")

    # 展平为行元组列表
    rows = []
    skipped_flatten = 0
    for rec in labeled_records:
        date_str = rec.get('date', '')
        draw_no = rec.get('no', '')
        chart = rec.get('qimen', {})
        if not chart:
            continue
        row = _flatten_chart_to_row(date_str, lottery_type, draw_no, chart)
        if row is None:
            skipped_flatten += 1
            continue
        rows.append(row)

    if skipped_flatten > 0:
        logger.warning("%s 展平跳过 %d 条不完整排盘结果", lottery_type, skipped_flatten)

    if not rows:
        logger.warning("无可保存的标签行 (%s)", lottery_type)
        return 0

    with db_connection(db_path) as conn:
        try:
            cursor = conn.cursor()

            # 批量插入
            total_inserted = 0
            for batch_start in range(0, len(rows), _BATCH_SIZE):
                batch = rows[batch_start:batch_start + _BATCH_SIZE]
                cursor.executemany(_INSERT_SQL, batch)
                total_inserted += len(batch)
                logger.debug("%s 标签批量插入: %d-%d/%d",
                             lottery_type, batch_start + 1,
                             batch_start + len(batch), len(rows))

            conn.commit()
            logger.info("%s 标签保存完成: %d 条写入 qimen_labels 表", lottery_type, total_inserted)
            return total_inserted

        except Exception as e:
            conn.rollback()
            logger.error("保存标签失败 (%s): %s", lottery_type, e)
            raise


def generate_and_save_labels(lottery_type: str,
                              db_path: Optional[str] = None) -> int:
    """一键生成并保存排盘标签（便捷入口）

    流程: 读取数据 → 生成标签 → 保存到数据库

    :param lottery_type: 彩种类型 'ssq' 或 'lotto'
    :param db_path: 数据库文件路径
    :return: 实际插入的行数
    """
    from analysis.data_loader import load_lottery_data

    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    logger.info("开始生成 %s 排盘标签", lottery_type)

    # 1. 确保表存在
    create_qimen_labels_table(db_path)

    # 2. 读取历史数据
    records = load_lottery_data(lottery_type, db_path)
    logger.info("%s 读取完成: %d 条记录", lottery_type, len(records))

    # 3. 生成排盘标签
    labeled = generate_labels_for_records(records, lottery_type)

    # 4. 保存到数据库
    inserted = save_labels_to_db(labeled, lottery_type, db_path)

    return inserted
