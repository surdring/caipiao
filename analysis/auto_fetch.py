import os
import sqlite3
import time

from Crawlers.Two_color_ball import pparser as fetch_ssq
from Crawlers.Lotto import pparser as fetch_lotto
from utils.logger import get_logger

logger = get_logger(__name__)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(_PROJECT_ROOT, 'caipiao.db')


def _get_connection():
    return sqlite3.connect(DB_PATH)


def fetch_latest_ssq():
    conn = _get_connection()
    try:
        new_count, total_count = fetch_ssq(conn=conn, force_full=False)
        conn.commit()
        logger.info('双色球数据下载完成: 新增 %d 条, 总计 %d 条', new_count, total_count)
        return new_count, total_count
    except Exception as e:
        logger.error('双色球数据下载失败: %s', e)
        raise
    finally:
        conn.close()


def fetch_latest_lotto():
    conn = _get_connection()
    try:
        new_count, total_count = fetch_lotto(conn=conn, force_full=False)
        conn.commit()
        logger.info('大乐透数据下载完成: 新增 %d 条, 总计 %d 条', new_count, total_count)
        return new_count, total_count
    except Exception as e:
        logger.error('大乐透数据下载失败: %s', e)
        raise
    finally:
        conn.close()


def fetch_with_retry(fetch_func, lottery_type_name, max_retries=3, interval_seconds=300):
    for attempt in range(1, max_retries + 1):
        logger.info('%s 数据下载: 第 %d/%d 次尝试', lottery_type_name, attempt, max_retries)
        try:
            new_count, total_count = fetch_func()
            logger.info('%s 下载成功: 新增 %d 条, 总计 %d 条', lottery_type_name, new_count, total_count)
            return new_count, total_count
        except Exception as e:
            logger.error('%s 第 %d 次尝试失败: %s', lottery_type_name, attempt, e)
            if attempt < max_retries:
                logger.info('%s 等待 %d 秒后重试...', lottery_type_name, interval_seconds)
                time.sleep(interval_seconds)
            else:
                logger.error('%s 全部 %d 次重试失败，放弃下载', lottery_type_name, max_retries)
    return 0, 0


if __name__ == '__main__':
    logger.info('开始自动下载双色球数据...')
    fetch_with_retry(fetch_latest_ssq, '双色球')

    logger.info('开始自动下载大乐透数据...')
    fetch_with_retry(fetch_latest_lotto, '大乐透')