"""数据库连接管理模块测试

测试 utils/db.py 的核心功能：
- get_connection: 线程局部单例连接
- db_connection: 上下文管理器
- close_all_connections: 关闭所有连接
- vacuum_database: VACUUM 优化
- retry_db_operation: 重试装饰器
"""

import os
import sqlite3
import tempfile
import threading
import pytest

from utils.db import (
    get_connection,
    db_connection,
    close_connection,
    close_all_connections,
    vacuum_database,
    retry_db_operation,
)


@pytest.fixture
def temp_db():
    """创建临时数据库文件"""
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    # 初始化表结构
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS test_table (id INTEGER PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()
    yield path
    # 清理
    try:
        os.unlink(path)
    except OSError:
        pass
    # 清理连接缓存
    close_all_connections()


class TestGetConnection:
    """get_connection 线程局部单例测试"""

    def test_same_thread_same_connection(self, temp_db):
        """同一线程多次获取应返回同一连接"""
        conn1 = get_connection(temp_db)
        conn2 = get_connection(temp_db)
        assert conn1 is conn2

    def test_different_db_different_connection(self, temp_db):
        """不同数据库路径应返回不同连接"""
        fd2, path2 = tempfile.mkstemp(suffix='.db')
        os.close(fd2)
        try:
            conn1 = get_connection(temp_db)
            conn2 = get_connection(path2)
            assert conn1 is not conn2
        finally:
            close_connection(path2)
            os.unlink(path2)

    def test_wal_mode_enabled(self, temp_db):
        """连接应启用 WAL 模式"""
        conn = get_connection(temp_db)
        result = conn.execute("PRAGMA journal_mode").fetchone()
        assert result[0].lower() == 'wal'


class TestDbConnection:
    """db_connection 上下文管理器测试"""

    def test_basic_query(self, temp_db):
        """上下文管理器内应能执行查询"""
        with db_connection(temp_db) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM test_table")
            count = cursor.fetchone()[0]
            assert count == 0

    def test_rollback_on_exception(self, temp_db):
        """异常时应回滚事务"""
        with db_connection(temp_db) as conn:
            conn.execute("INSERT INTO test_table (name) VALUES ('test')")
            conn.commit()

        try:
            with db_connection(temp_db) as conn:
                conn.execute("INSERT INTO test_table (name) VALUES ('should_rollback')")
                raise RuntimeError("模拟异常")
        except RuntimeError:
            pass

        # 回滚后应只有1条记录
        with db_connection(temp_db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM test_table").fetchone()[0]
            assert count == 1

    def test_connection_reuse(self, temp_db):
        """多次 with 应复用同一连接"""
        with db_connection(temp_db) as conn1:
            pass
        with db_connection(temp_db) as conn2:
            assert conn1 is conn2


class TestCloseConnections:
    """连接关闭测试"""

    def test_close_specific_connection(self, temp_db):
        """关闭指定连接后应创建新连接"""
        conn1 = get_connection(temp_db)
        close_connection(temp_db)
        conn2 = get_connection(temp_db)
        assert conn1 is not conn2

    def test_close_all_connections(self, temp_db):
        """关闭所有连接后应创建新连接"""
        conn1 = get_connection(temp_db)
        close_all_connections()
        conn2 = get_connection(temp_db)
        assert conn1 is not conn2


class TestVacuumDatabase:
    """VACUUM 测试"""

    def test_vacuum_success(self, temp_db):
        """VACUUM 应成功执行"""
        # 先插入一些数据
        conn = sqlite3.connect(temp_db)
        for i in range(100):
            conn.execute("INSERT INTO test_table (name) VALUES (?)", (f"name_{i}",))
        conn.commit()
        # 删除一半
        conn.execute("DELETE FROM test_table WHERE id > 50")
        conn.commit()
        conn.close()

        # 关闭缓存连接（VACUUM 需要独占锁）
        close_all_connections()

        size_before = os.path.getsize(temp_db)
        result = vacuum_database(temp_db)
        assert result is True
        size_after = os.path.getsize(temp_db)
        # VACUUM 后文件应更小
        assert size_after <= size_before

    def test_vacuum_nonexistent_db(self):
        """不存在的数据库 VACUUM 应失败"""
        result = vacuum_database("/nonexistent/path/test.db")
        assert result is False


class TestRetryDbOperation:
    """重试装饰器测试"""

    def test_successful_operation(self, temp_db):
        """成功操作应直接返回"""
        @retry_db_operation(max_retries=3, interval=0.01)
        def read_data():
            with db_connection(temp_db) as conn:
                return conn.execute("SELECT COUNT(*) FROM test_table").fetchone()[0]

        result = read_data()
        assert result == 0

    def test_non_retryable_error(self, temp_db):
        """非锁相关错误应直接抛出"""
        @retry_db_operation(max_retries=3, interval=0.01)
        def bad_query():
            with db_connection(temp_db) as conn:
                conn.execute("SELECT * FROM nonexistent_table")
            return True

        with pytest.raises(sqlite3.OperationalError):
            bad_query()


class TestBaselineCache:
    """基线缓存测试（incremental_update 模块级缓存）"""

    def test_cache_hit(self, temp_db):
        """重复加载应命中缓存"""
        from analysis.incremental_update import (
            load_statistics_baseline,
            invalidate_baseline_cache,
            _baseline_cache,
        )

        # 确保表存在
        from analysis.db_schema import create_all_tables
        create_all_tables(temp_db)

        invalidate_baseline_cache('ssq')
        baseline1 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=True)
        baseline2 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=True)
        assert baseline1 is baseline2  # 同一对象引用

    def test_cache_invalidation(self, temp_db):
        """失效后应重新加载"""
        from analysis.incremental_update import (
            load_statistics_baseline,
            invalidate_baseline_cache,
        )

        from analysis.db_schema import create_all_tables
        create_all_tables(temp_db)

        invalidate_baseline_cache('ssq')
        baseline1 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=True)
        invalidate_baseline_cache('ssq')
        baseline2 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=True)
        assert baseline1 is not baseline2  # 不同对象

    def test_force_reload(self, temp_db):
        """use_cache=False 应强制重新加载"""
        from analysis.incremental_update import (
            load_statistics_baseline,
            invalidate_baseline_cache,
        )

        from analysis.db_schema import create_all_tables
        create_all_tables(temp_db)

        invalidate_baseline_cache('ssq')
        baseline1 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=True)
        baseline2 = load_statistics_baseline('ssq', db_path=temp_db, use_cache=False)
        assert baseline1 is not baseline2
