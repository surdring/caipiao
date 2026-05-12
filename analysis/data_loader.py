"""开奖记录读取模块

从 SQLite 数据库读取历史开奖记录，转换为系统内部统一格式。

设计依据: design.md §2.1 开奖记录读取
任务依据: tasks.md §3.2 开奖记录读取

核心函数:
- load_lottery_data(): 读取指定彩种的所有历史记录
- parse_ssq_record(): 解析双色球记录（6红+1蓝，日期 YYYY-MM-DD）
- parse_lotto_record(): 解析大乐透记录（5前区+2后区，日期 lotteryDrawTime）

数据格式转换:
- 日期统一为 YYYY-MM-DD
- 号码统一为两位数字符串（如 "01"）
- 双色球: {date, no, red: [6个], blue: [1个]}
- 大乐透: {date, no, red: [5个], blue: [2个]}

ssq 表字段互换说明:
- no 字段实际存储开奖日期（如 '2026-04-19'，YYYY-MM-DD 格式）
- date 字段实际存储期号（如 '2026043'）
- 早期全量下载记录中 no 可能暂存期号（如 '2003001'），需判断格式
"""

import sqlite3
import os
import re
import logging
from typing import Optional

from utils.logger import get_logger
from utils.db import db_connection, get_connection

logger = get_logger(__name__)

# 默认数据库路径（项目根目录下的 caipiao.db）
_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

# 日期格式正则（YYYY-MM-DD）
_DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _is_date_format(value: str) -> bool:
    """判断字符串是否为 YYYY-MM-DD 日期格式

    Args:
        value: 待判断的字符串

    Returns:
        是否为日期格式
    """
    return bool(_DATE_PATTERN.match(value))


def _normalize_number(num, max_value: Optional[int] = None) -> Optional[str]:
    """将号码统一为两位数字符串格式，可选范围校验

    Args:
        num: 号码值（可能是 int、str）
        max_value: 号码最大值，为 None 时跳过范围校验

    Returns:
        两位数字符串，如 "01"；格式或范围异常时返回 None
    """
    s = str(num).strip()
    try:
        s = str(int(s))
    except ValueError:
        logger.warning("号码非数字: %s", s)
        return None
    s = s.zfill(2)

    if max_value is not None:
        try:
            val = int(s)
            if val < 1 or val > max_value:
                logger.warning("号码超出范围: %s (最大值: %d)", s, max_value)
                return None
        except ValueError:
            logger.warning("号码非数字: %s", s)
            return None

    return s


def _normalize_date(date_str: str) -> str:
    """将日期统一为 YYYY-MM-DD 格式

    支持输入格式: YYYY-MM-DD, YYYY/MM/DD, YYYY年MM月DD日

    Args:
        date_str: 日期字符串

    Returns:
        YYYY-MM-DD 格式日期字符串

    Raises:
        ValueError: 日期格式无法解析
    """
    from datetime import datetime as _dt

    for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
        try:
            dt = _dt.strptime(date_str.strip(), fmt)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue
    raise ValueError(f"无法解析日期格式: '{date_str}'")


def _get_db_connection(db_path: str) -> sqlite3.Connection:
    """获取数据库连接（复用线程局部单例）

    Args:
        db_path: 数据库文件路径

    Returns:
        SQLite 连接对象

    Raises:
        FileNotFoundError: 数据库文件不存在
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")
    return get_connection(db_path)


def parse_ssq_record(row: tuple) -> Optional[dict]:
    """解析双色球记录

    ssq 表字段顺序: red_1, red_2, red_3, red_4, red_5, red_6, blue, no, date
    注意: no 字段实际存储日期，date 字段实际存储期号（字段名与含义互换）

    兼容处理:
    - no 字段为 YYYY-MM-DD 格式 → 作为开奖日期
    - no 字段为期号格式（如 '2003001'）→ 日期标记为该期号，需下游注意

    Args:
        row: 数据库原始行

    Returns:
        系统内部格式 {date, no, red, blue}，格式异常时返回 None
    """
    try:
        if len(row) < 9:
            logger.warning("双色球记录字段不足 9 个，跳过: %s", str(row))
            return None

        red = [_normalize_number(row[i], max_value=33) for i in range(6)]
        blue = [_normalize_number(row[6], max_value=16)]

        if None in red or None in blue:
            logger.warning("双色球号码范围校验失败，跳过: %s", str(row))
            return None

        # no 字段实际存储日期，date 字段实际存储期号
        raw_no = str(row[7])   # no 字段 → 实际日期或期号
        draw_no = str(row[8])  # date 字段 → 实际期号

        # 兼容处理: 判断 no 字段是日期还是期号
        if _is_date_format(raw_no):
            date = _normalize_date(raw_no)
        else:
            # 尝试标准化非 YYYY-MM-DD 的日期格式（如 YYYY/MM/DD）
            try:
                date = _normalize_date(raw_no)
            except ValueError:
                # no 字段为期号格式（早期全量下载记录），日期不可用
                # 使用期号作为日期标记，下游排盘时需注意
                date = raw_no
                logger.warning("ssq no 字段非日期格式: %s，日期标记为期号，下游排盘可能跳过", raw_no)

        return {
            'date': date,
            'no': draw_no,
            'red': red,
            'blue': blue,
        }
    except (ValueError, IndexError, TypeError) as e:
        logger.warning("双色球记录格式异常，跳过: %s (错误: %s)", str(row), str(e))
        return None


def parse_lotto_record(row: tuple) -> Optional[dict]:
    """解析大乐透记录

    lotto 表字段顺序: red_1, red_2, red_3, red_4, red_5, blue_1, blue_2,
                      lotteryDrawNum, lotteryDrawTime

    Args:
        row: 数据库原始行

    Returns:
        系统内部格式 {date, no, red, blue}，格式异常时返回 None
    """
    try:
        if len(row) < 9:
            logger.warning("大乐透记录字段不足 9 个，跳过: %s", str(row))
            return None

        red = [_normalize_number(row[i], max_value=35) for i in range(5)]
        blue = [_normalize_number(row[5], max_value=12), _normalize_number(row[6], max_value=12)]

        if None in red or None in blue:
            logger.warning("大乐透号码范围校验失败，跳过: %s", str(row))
            return None

        draw_no = str(row[7])   # lotteryDrawNum
        raw_date = str(row[8])  # lotteryDrawTime

        date = _normalize_date(raw_date)

        return {
            'date': date,
            'no': draw_no,
            'red': red,
            'blue': blue,
        }
    except (ValueError, IndexError, TypeError) as e:
        logger.warning("大乐透记录格式异常，跳过: %s (错误: %s)", str(row), str(e))
        return None


def load_lottery_data(lottery_type: str, db_path: Optional[str] = None) -> list[dict]:
    """读取指定彩种的所有历史开奖记录

    从 SQLite 数据库读取全部记录，转换为系统内部统一格式。
    日期统一为 YYYY-MM-DD，号码统一为两位数字符串。

    Args:
        lottery_type: 彩种类型，'ssq'（双色球）或 'lotto'（大乐透）
        db_path: 数据库文件路径，默认使用项目根目录下的 caipiao.db

    Returns:
        记录列表，每条记录格式为 {date, no, red, blue}
        - 双色球: red 为 6 个红球，blue 为 1 个蓝球
        - 大乐透: red 为 5 个前区号码，blue 为 2 个后区号码

    Raises:
        ValueError: 彩种类型无效
        FileNotFoundError: 数据库文件不存在
    """
    if lottery_type not in ('ssq', 'lotto'):
        raise ValueError(f"无效的彩种类型: {lottery_type}，仅支持 'ssq' 或 'lotto'")

    if db_path is None:
        db_path = _DEFAULT_DB_PATH

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"数据库文件不存在: {db_path}")

    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        if lottery_type == 'ssq':
            cursor.execute(
                "SELECT red_1, red_2, red_3, red_4, red_5, red_6, blue, no, date FROM ssq ORDER BY no ASC"
            )
            parse_fn = parse_ssq_record
        else:
            cursor.execute(
                "SELECT red_1, red_2, red_3, red_4, red_5, blue_1, blue_2, "
                "lotteryDrawNum, lotteryDrawTime FROM lotto ORDER BY lotteryDrawTime ASC"
            )
            parse_fn = parse_lotto_record

        rows = cursor.fetchall()
        cursor.close()

        records = []
        skipped = 0
        for row in rows:
            record = parse_fn(row)
            if record is not None:
                records.append(record)
            else:
                skipped += 1

        total_in_db = len(rows)
        if skipped > 0:
            logger.warning("%s 读取完成，数据库 %d 条，成功解析 %d 条，跳过异常记录 %d 条",
                           lottery_type, total_in_db, len(records), skipped)
        else:
            logger.info("%s 读取完成，共 %d 条记录", lottery_type, len(records))

        return records
