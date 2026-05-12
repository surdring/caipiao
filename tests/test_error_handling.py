"""错误处理完善专项测试

验证 tasks.md §11.2 四大类错误处理路径：
- 排盘引擎错误: tyme4py 调用失败 → 捕获异常 + 记录日期
- 节气查询失败: tyme4py 获取节气失败 → 备用方法（公历近似节气表）
- 数据库错误: 连接失败 → 重试 3 次 / 表不存在 → 自动创建
- 统计计算错误: 样本量不足 / scipy 失败 / 除零（已在 chi_square/z_score 中覆盖，此处仅回归）
"""

import sqlite3
import tempfile
import os
import time
from datetime import datetime
from unittest.mock import patch, MagicMock

import pytest

from qimen.qimen_engine import get_day_gan_zhi, get_hour_gan_zhi
from qimen.solar_term_dunner import get_solar_term, _get_solar_term_fallback
from utils.db import get_connection, db_connection, close_all_connections


# ============================================================
# 排盘引擎错误: tyme4py 调用失败 → 捕获异常 + 记录错误日期
# ============================================================
class TestQimenEngineErrorHandling:
    """排盘引擎 tyme4py 调用失败的异常捕获测试"""

    def test_get_day_gan_zhi_tyme4py_failure_raises_and_logs(self, caplog):
        """tyme4py 获取日干支失败时应抛出 RuntimeError 并记录含日期的错误日志"""
        test_date = datetime(2026, 4, 20)

        with patch("qimen.qimen_engine.SolarDay") as mock_solar_day:
            mock_solar_day.side_effect = RuntimeError("mock tyme4py error")
            with pytest.raises(RuntimeError) as exc_info:
                get_day_gan_zhi(test_date)

        assert "2026-04-20" in str(exc_info.value)
        # 日志中应包含日期和错误提示
        log_messages = " ".join([r.message for r in caplog.records])
        assert "排盘引擎异常" in log_messages
        assert "2026-04-20" in log_messages
        assert "日干支计算失败" in log_messages

    def test_get_hour_gan_zhi_tyme4py_failure_raises_and_logs(self, caplog):
        """tyme4py 获取时干支失败时应抛出 RuntimeError 并记录含日期时间的错误日志"""
        test_date = datetime(2026, 4, 20, 21, 15)

        with patch("qimen.qimen_engine.SolarTime") as mock_solar_time:
            mock_solar_time.side_effect = RuntimeError("mock tyme4py error")
            with pytest.raises(RuntimeError) as exc_info:
                get_hour_gan_zhi(test_date)

        assert "2026-04-20 21:15" in str(exc_info.value)
        log_messages = " ".join([r.message for r in caplog.records])
        assert "排盘引擎异常" in log_messages
        assert "时干支计算失败" in log_messages


# ============================================================
# 节气查询失败: tyme4py 失败 → 备用方法（公历近似节气表）
# ============================================================
class TestSolarTermFallback:
    """节气查询备用方法（公历近似节气表）测试"""

    @pytest.mark.parametrize("test_date,expected", [
        (datetime(2026, 1, 5), "小寒"),
        (datetime(2026, 1, 20), "大寒"),
        (datetime(2026, 2, 4), "立春"),
        (datetime(2026, 2, 19), "雨水"),
        (datetime(2026, 3, 5), "惊蛰"),
        (datetime(2026, 3, 20), "春分"),
        (datetime(2026, 4, 5), "清明"),
        (datetime(2026, 4, 20), "谷雨"),
        (datetime(2026, 5, 5), "立夏"),
        (datetime(2026, 5, 21), "小满"),
        (datetime(2026, 6, 5), "芒种"),
        (datetime(2026, 6, 21), "夏至"),
        (datetime(2026, 7, 7), "小暑"),
        (datetime(2026, 7, 22), "大暑"),
        (datetime(2026, 8, 7), "立秋"),
        (datetime(2026, 8, 23), "处暑"),
        (datetime(2026, 9, 7), "白露"),
        (datetime(2026, 9, 23), "秋分"),
        (datetime(2026, 10, 8), "寒露"),
        (datetime(2026, 10, 23), "霜降"),
        (datetime(2026, 11, 7), "立冬"),
        (datetime(2026, 11, 22), "小雪"),
        (datetime(2026, 12, 7), "大雪"),
        (datetime(2026, 12, 21), "冬至"),
    ])
    def test_fallback_known_dates(self, test_date, expected):
        """备用方法对24个典型节气日期应返回正确的节气名（精度±2天）"""
        result = _get_solar_term_fallback(test_date)
        assert result == expected

    def test_fallback_cross_year_boundary(self):
        """跨年边界（12月下旬至1月初）应返回冬至"""
        assert _get_solar_term_fallback(datetime(2026, 12, 25)) == "冬至"
        assert _get_solar_term_fallback(datetime(2026, 12, 31)) == "冬至"
        assert _get_solar_term_fallback(datetime(2026, 1, 1)) == "冬至"
        assert _get_solar_term_fallback(datetime(2026, 1, 5)) == "小寒"

    def test_get_solar_term_uses_fallback_on_tyme4py_failure(self, caplog):
        """tyme4py 调用失败时应降级使用备用方法并记录警告日志"""
        test_date = datetime(2026, 4, 20)

        with patch("qimen.solar_term_dunner.SolarDay") as mock_solar_day:
            mock_solar_day.side_effect = RuntimeError("mock tyme4py error")
            result = get_solar_term(test_date)

        assert result == "谷雨"
        log_messages = " ".join([r.message for r in caplog.records])
        assert "已启用备用方法" in log_messages
        assert "精度±2天" in log_messages


# ============================================================
# 数据库错误: 连接失败 → 重试3次 / 表不存在 → 自动创建
# ============================================================
class TestDatabaseErrorHandling:
    """数据库连接重试和自动建表测试"""

    def setup_method(self):
        """清理线程局部连接缓存，确保测试间隔离"""
        close_all_connections()

    def teardown_method(self):
        """测试结束后清理连接缓存"""
        close_all_connections()

    def test_get_connection_retries_on_operational_error(self):
        """数据库连接创建失败时应重试 3 次，最后一次成功后返回连接"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)

        # 保存原始 connect 引用，避免递归
        real_sqlite3_connect = sqlite3.connect

        call_count = 0

        def mock_connect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise sqlite3.OperationalError("database is locked")
            return real_sqlite3_connect(*args, **kwargs)

        # 必须先清除已存在的连接缓存
        close_all_connections()

        with patch("utils.db.sqlite3.connect", side_effect=mock_connect):
            # 第一次应触发重试逻辑
            conn = get_connection(path)
            assert conn is not None

        # 第1次失败 + 第2次失败 + 第3次成功 = 3 次调用
        assert call_count == 3

        os.unlink(path)

    def test_get_connection_raises_after_3_retries(self):
        """连续 3 次连接失败后应抛出 OperationalError"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)

        close_all_connections()

        call_count = 0

        def mock_connect_always_fail(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise sqlite3.OperationalError("unable to open database file")

        with patch("utils.db.sqlite3.connect", side_effect=mock_connect_always_fail):
            with pytest.raises(sqlite3.OperationalError):
                get_connection(path)

        assert call_count == 3

    def test_db_connection_auto_creates_tables(self):
        """db_connection 上下文管理器在检测到核心表缺失时应自动创建"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)

        close_all_connections()

        # 确保数据库文件存在但无统计表
        assert os.path.exists(path)

        with db_connection(path) as conn:
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='qimen_labels'"
            )
            assert cursor.fetchone() is not None, "qimen_labels 表应被自动创建"

            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='chi_square_results'"
            )
            assert cursor.fetchone() is not None, "chi_square_results 表应被自动创建"

        os.unlink(path)
        close_all_connections()

    def test_db_connection_does_not_recreate_existing_tables(self):
        """数据库已有统计表时不应重复创建（幂等性）"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)

        close_all_connections()

        # 预先手动创建表（模拟已有表的场景）
        from analysis.db_schema import create_all_tables
        create_all_tables(path)
        close_all_connections()

        # 第二次使用 db_connection 不应报错（幂等创建）
        with db_connection(path) as conn:
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='qimen_labels'"
            )
            assert cursor.fetchone() is not None

        os.unlink(path)
        close_all_connections()


# ============================================================
# 统计计算错误: 回归验证（样本量不足 / 除零 / scipy 失败）
# ============================================================
class TestStatisticsErrorHandling:
    """统计计算错误路径回归测试"""

    def test_chi_square_empty_records_returns_warning(self):
        """空数据应返回带 warning 的降级结果，不抛出异常"""
        from analysis.chi_square import chi_square_test
        result = chi_square_test([], "dun_ju", "A", "ssq", "red", test_count=1)
        assert result["chi2"] == 0.0
        assert result["warning"] == "数据不足，无法执行卡方检验"

    def test_z_score_expected_zero_uses_epsilon(self):
        """期望频次为 0 时使用 _EPSILON 替代零值后计算，保留异常信号"""
        from analysis.z_score import calculate_z_score, _EPSILON
        z = calculate_z_score(10, 0.0)
        # expected=0 → 被替换为 _EPSILON=1e-10，观测10次 >> 极小期望 → 极大正 Z
        expected_z = (10 - _EPSILON) / (_EPSILON ** 0.5)
        assert z > 0
        assert abs(z - expected_z) < 1e-5

    def test_chi_square_expected_frequency_zero_category(self):
        """类别数为 0 时使用 _EPSILON 替代零值，避免除零错误"""
        from analysis.chi_square import calculate_expected_frequency, _EPSILON
        result = calculate_expected_frequency(100, 0)
        # 100 / _EPSILON = 1e12（极大值，标记数据异常但不中断流程）
        assert result == 100.0 / _EPSILON

    def test_chi_square_scipy_valueerror_returns_warning(self):
        """scipy 抛出 ValueError 时降级返回含 warning 的结果"""
        from analysis.chi_square import chi_square_test
        from unittest.mock import patch

        # 提供足够多的不同标签和号码，确保通过数据量检查
        records = [
            {"qimen": {"dun_ju": "阳遁5"}, "red": ["01", "02", "03", "04", "05", "06"]},
            {"qimen": {"dun_ju": "阳遁6"}, "red": ["01", "02", "03", "04", "05", "06"]},
            {"qimen": {"dun_ju": "阳遁5"}, "red": ["07", "08", "09", "10", "11", "12"]},
        ]

        with patch("analysis.chi_square.chi2_contingency") as mock_scipy:
            mock_scipy.side_effect = ValueError("mock scipy failure")
            result = chi_square_test(records, "dun_ju", "A", "ssq", "red", test_count=1)

        assert result["chi2"] == 0.0
        assert result["p_value"] == 1.0
        assert result["p_adjusted"] == 1.0
        assert result["significant"] is False
        assert result["warning"] == "卡方检验计算失败"
