"""
爬虫集成模块 - 供主系统在推演前自动补充开奖数据

设计依据: design.md §模块10 爬虫集成模块
任务依据: tasks.md §8.2 爬虫集成模块

核心函数:
- update_data(): 自动初始化数据库并补充下载新数据
- auto_update_before_query(): 推演前自动检查并更新数据
- check_need_update(): 判断数据是否需要更新
- determine_today_lottery_types(): 根据星期几判断当日彩种
- fetch_latest_draw(): 获取最新一条开奖数据（系统内部格式）
- check_draw_available(): 检查当日开奖数据是否已公布

数据格式转换:
- 日期统一为 YYYY-MM-DD
- 号码统一为两位数字符串（如 "01"）
- 双色球: {date, no, red: [6个], blue: [1个]}
- 大乐透: {date, no, red: [5个], blue: [2个]}

错误处理:
- 爬取失败: 重试3次，间隔30秒
- 数据未公布: 记录日志，跳过当日触发
- 数据格式异常: 记录警告，跳过该条记录
"""

import sys
import os
import sqlite3
import time
import functools
from datetime import datetime, timezone, timedelta
from typing import Optional

# 添加项目根目录和Crawlers目录到路径
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _PROJECT_ROOT)
sys.path.insert(0, os.path.join(_PROJECT_ROOT, 'Crawlers'))

from Two_color_ball import (
    update_data as _update_ssq_raw,
    get_db_connection as _get_ssq_conn,
    get_latest_date as _get_ssq_latest_raw,
    init_db as _init_ssq_db,
)
from Lotto import (
    update_data as _update_lotto_raw,
    get_db_connection as _get_lotto_conn,
    get_latest_date as _get_lotto_latest_raw,
    init_db as _init_lotto_db,
)

from utils.logger import get_logger
from utils.db import db_connection, get_connection

logger = get_logger(__name__)

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'caipiao.db')

# 重试配置
MAX_RETRIES = 3
RETRY_INTERVAL = 30  # 秒

# 东八区时区（开奖时间 21:15/21:25 均在 UTC+8）
_TZ_CN = timezone(timedelta(hours=8))



# ============================================================
# 重试装饰器
# ============================================================
def _retry_on_failure(max_retries=MAX_RETRIES, interval=RETRY_INTERVAL):
    """
    重试装饰器：爬取失败时重试指定次数，间隔指定秒数。

    Args:
        max_retries: 最大重试次数
        interval: 重试间隔（秒）
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            "%s 第 %d 次尝试失败: %s，%d 秒后重试",
                            func.__name__, attempt, str(e), interval,
                        )
                        time.sleep(interval)
                    else:
                        logger.error(
                            "%s 连续 %d 次尝试均失败: %s",
                            func.__name__, max_retries, str(e),
                        )
            # 所有重试失败后返回失败结果
            return {
                'success': False,
                'inserted': 0,
                'total': 0,
                'message': f'连续 {max_retries} 次尝试失败: {str(last_exception)}',
            }
        return wrapper
    return decorator


# ============================================================
# 数据格式转换
# ============================================================
def _normalize_number(num, max_value: Optional[int] = None) -> Optional[str]:
    """
    将号码统一为两位数字符串格式，可选范围校验。

    Args:
        num: 号码值（可能是 int、str）
        max_value: 号码最大值（如 35 for 红球, 16 for 双色球蓝球），
                   为 None 时跳过范围校验

    Returns:
        两位数字符串，如 "01"；格式或范围异常时返回 None
    """
    s = str(num).strip()
    if len(s) < 2:
        s = s.zfill(2)

    # 范围校验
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
    """
    将日期统一为 YYYY-MM-DD 格式。

    支持输入格式: YYYY-MM-DD, YYYY/MM/DD, YYYY年MM月DD日

    Args:
        date_str: 日期字符串

    Returns:
        YYYY-MM-DD 格式日期字符串

    Raises:
        ValueError: 日期格式无法解析
    """
    for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
        try:
            dt = datetime.strptime(date_str.strip(), fmt)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue
    raise ValueError(f"无法解析日期格式: '{date_str}'")


def _convert_ssq_record(row: tuple) -> Optional[dict]:
    """
    将 ssq 表原始行转换为系统内部格式。

    注意: ssq 表字段顺序为 red_1~red_6, blue, no, date
    但实际数据中 no 和 date 字段含义互换:
    - no 字段实际存储日期 (如 "2026-04-19")
    - date 字段实际存储期号 (如 "2026043")

    Args:
        row: 数据库原始行 (red_1, red_2, red_3, red_4, red_5, red_6, blue, no, date)

    Returns:
        系统内部格式 {date, no, red, blue}，格式异常时返回 None
    """
    try:
        if len(row) < 9:
            logger.warning("双色球记录字段不足 9 个，跳过: %s", str(row))
            return None

        red = [_normalize_number(row[i], max_value=33) for i in range(6)]
        blue = [_normalize_number(row[6], max_value=16)]

        # 号码范围校验失败时返回 None
        if None in red or None in blue:
            logger.warning("双色球号码范围校验失败，跳过: %s", str(row))
            return None

        # no 字段实际存储日期，date 字段实际存储期号
        raw_date = str(row[7])  # no 字段 → 实际日期
        draw_no = str(row[8])   # date 字段 → 实际期号

        date = _normalize_date(raw_date)

        return {
            'date': date,
            'no': draw_no,
            'red': red,
            'blue': blue,
        }
    except (ValueError, IndexError, TypeError) as e:
        logger.warning("双色球记录格式异常，跳过: %s (错误: %s)", str(row), str(e))
        return None


def _convert_lotto_record(row: tuple) -> Optional[dict]:
    """
    将 lotto 表原始行转换为系统内部格式。

    lotto 表字段顺序: red_1~red_5, blue_1, blue_2, lotteryDrawNum, lotteryDrawTime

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

        # 号码范围校验失败时返回 None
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


# ============================================================
# 数据库辅助函数
# ============================================================
def _get_db_connection() -> sqlite3.Connection:
    """获取数据库连接（复用线程局部单例）"""
    return get_connection(DB_PATH)


def _get_ssq_latest_date(conn: sqlite3.Connection) -> Optional[str]:
    """
    获取 ssq 表最新开奖日期（已标准化为 YYYY-MM-DD）。

    ssq 表 no 字段实际存储日期，取 MAX(no) 获取最新日期。
    全量下载(force_full)后，更早记录的 no 字段可能暂存期号格式（如'2003001'），
    需用 WHERE no LIKE '____-__-__' 过滤，确保只取日期格式记录。

    Args:
        conn: 数据库连接

    Returns:
        YYYY-MM-DD 格式日期字符串，无数据时返回 None
    """
    cursor = conn.cursor()
    # no 字段实际存储日期，过滤期号格式只保留 YYYY-MM-DD
    cursor.execute("SELECT MAX(no) FROM ssq WHERE no LIKE '____-__-__'")
    result = cursor.fetchone()
    cursor.close()
    if result and result[0]:
        try:
            return _normalize_date(str(result[0]))
        except ValueError:
            logger.warning("ssq 最新日期格式异常: %s", result[0])
            return None
    return None


def _get_lotto_latest_date(conn: sqlite3.Connection) -> Optional[str]:
    """
    获取 lotto 表最新开奖日期（已标准化为 YYYY-MM-DD）。

    Args:
        conn: 数据库连接

    Returns:
        YYYY-MM-DD 格式日期字符串，无数据时返回 None
    """
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(lotteryDrawTime) FROM lotto")
    result = cursor.fetchone()
    cursor.close()
    if result and result[0]:
        try:
            return _normalize_date(str(result[0]))
        except ValueError:
            logger.warning("lotto 最新日期格式异常: %s", result[0])
            return None
    return None


# ============================================================
# 核心函数
# ============================================================
def determine_today_lottery_types() -> list[str]:
    """
    根据星期几判断今日开奖的彩种。

    开奖时间表 (design.md §模块10):
    - 周一: 大乐透
    - 周二: 双色球
    - 周三: 大乐透
    - 周四: 双色球
    - 周五: 无
    - 周六: 大乐透
    - 周日: 双色球

    Returns:
        彩种列表: ['ssq'] 或 ['lotto'] 或 ['ssq', 'lotto'] 或 []
    """
    weekday = datetime.now(_TZ_CN).weekday()  # 0=周一, 1=周二, ... 6=周日

    lottery_map = {
        0: ['lotto'],      # 周一
        1: ['ssq'],        # 周二
        2: ['lotto'],      # 周三
        3: ['ssq'],        # 周四
        4: [],             # 周五
        5: ['lotto'],      # 周六
        6: ['ssq'],        # 周日
    }

    return lottery_map.get(weekday, [])


def check_need_update(lottery_type: str, max_days: int = 7) -> bool:
    """
    检查是否需要更新数据。

    判定逻辑：数据库最新日期距今超过 max_days 天则判定为需要更新。

    Args:
        lottery_type: 'ssq' 或 'lotto'
        max_days: 超过多少天未更新则判定为需要更新

    Returns:
        是否需要更新
    """
    try:
        with db_connection(DB_PATH) as conn:
            if lottery_type == 'ssq':
                latest_date = _get_ssq_latest_date(conn)
            elif lottery_type == 'lotto':
                latest_date = _get_lotto_latest_date(conn)
            else:
                logger.warning("无效的彩种类型: %s", lottery_type)
                return True

        if not latest_date:
            logger.info("%s 数据库无数据，需要更新", lottery_type)
            return True

        latest_dt = datetime.strptime(latest_date, '%Y-%m-%d')
        days_diff = (datetime.now(_TZ_CN).replace(tzinfo=None) - latest_dt).days
        need = days_diff >= max_days
        logger.info(
            "%s 最新日期 %s，距今 %d 天，%s",
            lottery_type, latest_date, days_diff,
            "需要更新" if need else "无需更新",
        )
        return need

    except Exception as e:
        logger.warning("检查更新状态时出错: %s，保守判定为需要更新", str(e))
        return True


def update_data(lottery_type: str = 'all', force_full: bool = False) -> dict:
    """
    自动初始化数据库并补充下载新数据。

    流程:
    1. 初始化数据库表（如不存在则创建）
    2. 调用对应爬虫的补充下载模式（或全量下载）
    3. 包含重试机制（3次，间隔30秒）

    Args:
        lottery_type: 'ssq', 'lotto', 'all' 或 'today'
        force_full: True 时双色球使用500.com全量接口（3400+期），
                    大乐透无影响（分页机制天然支持任意间隔）

    Returns:
        更新结果 {success, message, results}
    """
    # 确定要更新的彩种列表
    if lottery_type == 'today':
        types_to_update = determine_today_lottery_types()
        if not types_to_update:
            return {
                'success': True,
                'message': '今日无开奖彩种（周五）',
                'results': {},
            }
    elif lottery_type == 'all':
        types_to_update = ['ssq', 'lotto']
    elif lottery_type in ('ssq', 'lotto'):
        types_to_update = [lottery_type]
    else:
        return {
            'success': False,
            'message': f'无效的彩种类型: {lottery_type}',
            'results': {},
        }

    results = {}

    for lt_type in types_to_update:
        logger.info("正在更新 %s 数据...", '双色球' if lt_type == 'ssq' else '大乐透')

        # 初始化数据库表
        try:
            if lt_type == 'ssq':
                _init_ssq_db()
            else:
                _init_lotto_db()
        except Exception as e:
            logger.warning("初始化数据库表时出错: %s", str(e))

        # 带重试的爬取
        if lt_type == 'ssq':
            results['ssq'] = _retry_ssq_update(force_full=force_full)
        elif lt_type == 'lotto':
            results['lotto'] = _retry_lotto_update()

    # 汇总结果
    all_success = all(r.get('success', False) for r in results.values())
    total_inserted = sum(r.get('inserted', 0) for r in results.values())

    if all_success:
        return {
            'success': True,
            'message': f'数据更新完成，共新增 {total_inserted} 条记录',
            'results': results,
        }
    else:
        errors = [
            f"{k}: {r.get('message', '')}"
            for k, r in results.items()
            if not r.get('success', False)
        ]
        return {
            'success': False,
            'message': f"部分更新失败: {'; '.join(errors)}",
            'results': results,
        }


@_retry_on_failure(MAX_RETRIES, RETRY_INTERVAL)
def _retry_ssq_update(force_full=False) -> dict:
    """带重试的双色球数据更新

    Args:
        force_full: True 时全量下载（500.com，3400+期），
                    False 时仅补充最新数据（福彩网50期）。

    检查爬虫返回值 success 字段，False 时抛异常以触发装饰器重试。
    """
    result = _update_ssq_raw(force_full=force_full)
    if not result.get('success', False):
        raise RuntimeError(f"双色球更新失败: {result.get('message', '未知错误')}")
    return result


@_retry_on_failure(MAX_RETRIES, RETRY_INTERVAL)
def _retry_lotto_update() -> dict:
    """带重试的大乐透数据更新

    检查爬虫返回值 success 字段，False 时抛异常以触发装饰器重试。
    """
    result = _update_lotto_raw()
    if not result.get('success', False):
        raise RuntimeError(f"大乐透更新失败: {result.get('message', '未知错误')}")
    return result


def auto_update_before_query(
    lottery_type: Optional[str] = None,
    max_days: int = 1,
    force_full: bool = False,
) -> dict:
    """
    推演前自动检查并更新数据。

    流程:
    1. 确定需要检查的彩种列表（不指定时检查所有彩种）
    2. 对每个彩种检查是否需要更新（数据过期则补充）
    3. 需要更新时调用 update_data() 补充下载（或全量下载）
    4. 数据未公布时记录日志

    Args:
        lottery_type: 指定彩种（默认检查所有彩种是否需要补充）
        max_days: 数据超过多少天未更新则触发更新（默认1天）
        force_full: True 时触发全量下载（双色球→500.com，3400+期）

    Returns:
        更新结果 {success, message, results}
    """
    if lottery_type:
        types_to_check = [lottery_type]
    else:
        # 不指定时检查所有彩种，确保非开奖日也能补充缺失数据
        types_to_check = ['ssq', 'lotto']

    results = {}
    for lt_type in types_to_check:
        if not check_need_update(lt_type, max_days):
            results[lt_type] = {
                'success': True,
                'inserted': 0,
                'message': '数据已是最新，无需更新',
            }
            continue

        # 始终尝试补充下载（包括历史缺失数据）
        # 开奖时间仅影响"0条新增"的解读，不阻止补充
        logger.info("%s 数据需要更新，正在补充下载（全量=%s）...", lt_type, force_full)
        update_result = update_data(lt_type, force_full=force_full)
        # 提取该彩种的更新结果
        lt_result = update_result.get('results', {}).get(lt_type, {
            'success': False,
            'inserted': 0,
            'message': '未找到该彩种的更新结果',
        })
        results[lt_type] = lt_result

        # 数据未公布（新增0条）时记录日志
        if lt_result.get('success', False) and lt_result.get('inserted', 0) == 0:
            logger.info("%s 数据已爬取但无新增记录，可能尚未公布", lt_type)

    return {
        'success': True,
        'message': '自动更新检查完成',
        'results': results,
    }


def fetch_latest_draw(lottery_type: str) -> Optional[dict]:
    """
    获取最新一条开奖数据（系统内部格式）。

    从数据库读取最新一条记录，转换为系统内部格式
    （日期 YYYY-MM-DD，号码两位数字符串）。

    Args:
        lottery_type: 'ssq' 或 'lotto'

    Returns:
        系统内部格式 {date, no, red, blue}，无数据或异常时返回 None
    """
    try:
        with db_connection(DB_PATH) as conn:
            cursor = conn.cursor()

            if lottery_type == 'ssq':
                # ssq 表 no 字段实际存储日期，按 no DESC 排序获取最新
                cursor.execute("SELECT red_1, red_2, red_3, red_4, red_5, red_6, blue, no, date FROM ssq ORDER BY no DESC LIMIT 1")
                row = cursor.fetchone()
                result = _convert_ssq_record(row) if row else None
            elif lottery_type == 'lotto':
                cursor.execute("SELECT red_1, red_2, red_3, red_4, red_5, blue_1, blue_2, lotteryDrawNum, lotteryDrawTime FROM lotto ORDER BY lotteryDrawTime DESC LIMIT 1")
                row = cursor.fetchone()
                result = _convert_lotto_record(row) if row else None
            else:
                logger.warning("无效的彩种类型: %s", lottery_type)
                result = None

            cursor.close()
            return result

    except Exception as e:
        logger.error("获取最新开奖数据失败: %s", str(e))
        return None


def check_draw_available(lottery_type: str, target_date: Optional[str] = None) -> bool:
    """
    检查当日开奖数据是否已存在于数据库。

    Args:
        lottery_type: 'ssq' 或 'lotto'
        target_date: 目标日期（YYYY-MM-DD），默认为今天

    Returns:
        数据是否已存在
    """
    if target_date is None:
        target_date = datetime.now(_TZ_CN).strftime('%Y-%m-%d')

    try:
        with db_connection(DB_PATH) as conn:
            cursor = conn.cursor()

            if lottery_type == 'ssq':
                # ssq 表 no 字段实际存储日期
                cursor.execute("SELECT COUNT(*) FROM ssq WHERE no = ?", (target_date,))
            elif lottery_type == 'lotto':
                cursor.execute("SELECT COUNT(*) FROM lotto WHERE lotteryDrawTime = ?", (target_date,))
            else:
                logger.warning("无效的彩种类型: %s", lottery_type)
                return False

            count = cursor.fetchone()[0]
            cursor.close()

        available = count > 0
        logger.info(
            "%s %s 开奖数据%s",
            lottery_type, target_date,
            "已存在" if available else "尚未公布",
        )
        return available

    except Exception as e:
        logger.error("检查开奖数据可用性失败: %s", str(e))
        return False


if __name__ == '__main__':
    # 测试：更新今日开奖彩种数据
    result = update_data('today')
    print(result['message'])
    for k, v in result.get('results', {}).items():
        print(f"  {k}: {v['message']}")
