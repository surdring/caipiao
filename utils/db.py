"""数据库连接管理模块

提供单例连接获取和上下文管理器，避免频繁打开关闭 SQLite 连接。
同时提供 VACUUM 和重试机制。

设计依据: design.md §性能优化策略 — 数据库连接池
任务依据: tasks.md §11.1-3 数据库连接池、§11.1-6 定期VACUUM

核心函数:
- get_connection(): 获取单例数据库连接（线程局部存储）
- db_connection(): 上下文管理器，自动复用连接
- close_all_connections(): 关闭所有缓存的连接
- vacuum_database(): 执行 VACUUM 优化数据库
- retry_db_operation(): 数据库操作重试装饰器

SQLite 特性说明:
- SQLite 为文件级锁，单写者模型，传统连接池意义有限
- 本模块采用"线程局部单例"模式：每个线程每个 DB 路径只持有一个连接
- 读取操作使用 WAL 模式允许并发读
- 写入操作仍需串行，由调用方保证
"""

import sqlite3
import threading
import time
import functools
import os
from typing import Optional, Callable

from utils.logger import get_logger

logger = get_logger(__name__)

# 线程局部存储：每个线程持有独立的连接字典 {db_path: connection}
# 线程隔离天然无竞争，无需额外锁（CPython GIL 保证 dict 操作线程安全）
_thread_local = threading.local()

# 重试配置
_DEFAULT_MAX_RETRIES = 3
_DEFAULT_RETRY_INTERVAL = 1  # 秒


def _enable_wal_mode(conn: sqlite3.Connection) -> None:
    """启用 WAL 模式，允许并发读取

    WAL 模式下，读操作不会阻塞写操作，写操作不会阻塞读操作。
    仅在首次创建连接时设置。

    :param conn: SQLite 连接
    """
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")  # 写锁等待5秒
        logger.debug("已启用 WAL 模式和 busy_timeout=5000ms")
    except sqlite3.OperationalError as e:
        logger.warning("设置 WAL 模式失败: %s（不影响功能，使用默认模式）", e)


def get_connection(db_path: str = "caipiao.db") -> sqlite3.Connection:
    """获取线程局部的单例数据库连接

    同一线程对同一 db_path 始终返回同一连接对象，
    避免频繁创建和销毁连接的开销。

    连接创建失败时自动重试 3 次（间隔 1 秒），用于应对偶发文件锁冲突。

    :param db_path: 数据库文件路径
    :return: SQLite 连接对象
    :raises sqlite3.OperationalError: 连续 3 次重试后仍无法建立连接
    """
    if not hasattr(_thread_local, 'connections'):
        _thread_local.connections = {}

    if db_path not in _thread_local.connections:
        last_error = None
        for attempt in range(1, 4):
            try:
                conn = sqlite3.connect(db_path, check_same_thread=False)
                _enable_wal_mode(conn)
                _thread_local.connections[db_path] = conn
                logger.debug("创建新连接: %s (线程: %s)", db_path, threading.current_thread().name)
                break
            except sqlite3.OperationalError as e:
                last_error = e
                if attempt < 3:
                    logger.warning(
                        "数据库连接失败，第 %d 次重试: %s，1 秒后重试",
                        attempt, str(e),
                    )
                    time.sleep(1)
                else:
                    logger.error(
                        "数据库连接连续 %d 次失败: %s",
                        3, str(e),
                    )
        else:
            raise last_error  # type: ignore[misc]

    return _thread_local.connections[db_path]


class db_connection:
    """数据库连接上下文管理器

    复用线程局部单例连接，退出时不关闭连接（供后续复用）。
    发生异常时回滚事务。

    用法:
        with db_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(...)
            conn.commit()
    """

    def __init__(self, db_path: str = "caipiao.db"):
        self._db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None

    def __enter__(self) -> sqlite3.Connection:
        self._conn = get_connection(self._db_path)
        # 自动检查核心统计表是否存在，缺失时自动创建（避免 query 等入口未显式初始化）
        try:
            # 避免递归: create_all_tables() 内部也使用 db_connection 上下文管理器
            if getattr(_thread_local, '_auto_creating_tables', False):
                return self._conn

            _thread_local._auto_creating_tables = True
            try:
                cursor = self._conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='qimen_labels'"
                )
                if cursor.fetchone() is None:
                    # 惰性导入，避免循环依赖
                    from analysis.db_schema import create_all_tables
                    logger.info("检测到统计表缺失，自动创建...")
                    create_all_tables(self._db_path)
                    logger.info("统计表自动创建完成")
            finally:
                _thread_local._auto_creating_tables = False
        except Exception as e:
            # 表检查失败不阻塞连接返回，由下游步骤报告更具体的错误
            logger.warning("自动建表检查失败: %s", str(e))
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None and self._conn is not None:
            try:
                self._conn.rollback()
                logger.debug("事务已回滚: %s", self._db_path)
            except Exception:
                pass
        # 不关闭连接，供后续复用
        return False


def close_connection(db_path: str = "caipiao.db") -> None:
    """关闭指定数据库的线程局部连接

    :param db_path: 数据库文件路径
    """
    if not hasattr(_thread_local, 'connections'):
        return

    conn = _thread_local.connections.pop(db_path, None)
    if conn is not None:
        try:
            conn.close()
            logger.debug("连接已关闭: %s", db_path)
        except Exception as e:
            logger.warning("关闭连接失败: %s, 错误: %s", db_path, e)


def close_all_connections() -> None:
    """关闭当前线程的所有缓存连接

    通常在程序退出时调用。
    注意：仅关闭当前线程的连接，无法关闭其他工作线程的连接。
    ThreadPoolExecutor 工作线程应在任务函数内自行调用此方法。
    """
    if not hasattr(_thread_local, 'connections'):
        return

    for db_path, conn in list(_thread_local.connections.items()):
        try:
            conn.close()
            logger.debug("连接已关闭: %s", db_path)
        except Exception as e:
            logger.warning("关闭连接失败: %s, 错误: %s", db_path, e)

    _thread_local.connections.clear()
    logger.info("所有数据库连接已关闭")


def vacuum_database(db_path: str = "caipiao.db") -> bool:
    """执行 VACUUM 优化数据库

    VACUUM 重建数据库文件，消除碎片，回收空间，优化查询性能。
    注意：VACUUM 需要独占锁，执行期间其他连接无法访问数据库。

    建议在以下时机调用：
    - 初始化模式完成后（大量写入后）
    - 累计增量更新超过阈值时

    :param db_path: 数据库文件路径
    :return: 是否执行成功
    """
    # VACUUM 前关闭所有缓存的连接（需要独占锁）
    close_all_connections()

    try:
        # 获取数据库文件大小（VACUUM 前）
        size_before = os.path.getsize(db_path) if os.path.exists(db_path) else 0

        conn = sqlite3.connect(db_path)
        try:
            logger.info("开始 VACUUM: %s (当前大小: %.1f MB)",
                        db_path, size_before / (1024 * 1024))
            conn.execute("VACUUM")
            conn.commit()

            size_after = os.path.getsize(db_path)
            saved = size_before - size_after
            logger.info("VACUUM 完成: %s (优化后: %.1f MB, 回收: %.1f MB)",
                        db_path, size_after / (1024 * 1024), saved / (1024 * 1024))
            return True
        finally:
            conn.close()

    except Exception as e:
        logger.error("VACUUM 失败: %s, 错误: %s", db_path, e)
        return False


def retry_db_operation(
    max_retries: int = _DEFAULT_MAX_RETRIES,
    interval: float = _DEFAULT_RETRY_INTERVAL,
) -> Callable:
    """数据库操作重试装饰器

    SQLite 在并发写入时可能返回 SQLITE_BUSY，
    此装饰器自动重试失败的数据库操作。

    :param max_retries: 最大重试次数
    :param interval: 重试间隔（秒）
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as e:
                    last_exception = e
                    if "locked" in str(e).lower() or "busy" in str(e).lower():
                        if attempt < max_retries:
                            logger.warning(
                                "数据库锁冲突，第 %d 次重试: %s，%.1f 秒后重试",
                                attempt, str(e), interval,
                            )
                            time.sleep(interval)
                        else:
                            logger.error(
                                "数据库操作连续 %d 次锁冲突: %s",
                                max_retries, str(e),
                            )
                    else:
                        # 非锁相关错误，不重试
                        raise
                except sqlite3.Error as e:
                    last_exception = e
                    logger.error("数据库操作失败: %s", str(e))
                    raise
            # 所有重试失败
            raise last_exception  # type: ignore[misc]
        return wrapper
    return decorator
