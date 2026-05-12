"""数据同步模块测试 — 覆盖 _latest_raw、_step1_crawl 核心分支

测试目标:
- _latest_raw: 日期格式过滤、lotto 日期、空数据库
- _step1_crawl: 数据已最新、过期补充、空库(999天)、ssq超60天触发全量、异常分支
- 60天阈值边界: 59/60/61 天行为差异
"""

import sqlite3
import tempfile
import os
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

from api.data_sync import (
    _count_raw,
    _latest_raw,
    _baseline_last,
    _baseline_max_total,
    _step1_crawl,
)
from utils.db import close_all_connections


@pytest.fixture
def temp_db():
    """创建包含 ssq / lotto / qimen_labels / statistics_baseline 的临时数据库"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    conn = sqlite3.connect(path)
    cursor = conn.cursor()

    # ssq 表（字段顺序: red_1~red_6, blue, no, date）
    cursor.execute('''
        CREATE TABLE ssq (
            red_1 TEXT, red_2 TEXT, red_3 TEXT,
            red_4 TEXT, red_5 TEXT, red_6 TEXT,
            blue TEXT, no TEXT, date TEXT,
            UNIQUE(no)
        )
    ''')

    # lotto 表
    cursor.execute('''
        CREATE TABLE lotto (
            red_1 TEXT, red_2 TEXT, red_3 TEXT,
            red_4 TEXT, red_5 TEXT,
            blue_1 TEXT, blue_2 TEXT,
            lotteryDrawNum TEXT, lotteryDrawTime TEXT,
            UNIQUE(lotteryDrawNum)
        )
    ''')

    # qimen_labels 表
    cursor.execute('''
        CREATE TABLE qimen_labels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lottery_type TEXT,
            draw_date TEXT,
            ju_number INTEGER,
            dun_type TEXT,
            labels TEXT
        )
    ''')

    # statistics_baseline 表
    cursor.execute('''
        CREATE TABLE statistics_baseline (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lottery_type TEXT,
            dimension TEXT,
            last_update TEXT,
            total_count INTEGER,
            frequency_data TEXT
        )
    ''')

    conn.commit()
    conn.close()
    close_all_connections()
    yield path
    close_all_connections()
    os.unlink(path)


@pytest.fixture
def populated_db(temp_db):
    """填充测试数据"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

    today = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
    yesterday = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=1)).strftime('%Y-%m-%d')

    # ssq: 两条记录，最新是昨天
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('01', '02', '03', '04', '05', '06', '07', yesterday, '2026042')
    )
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('06', '09', '14', '16', '25', '32', '16', today, '2026043')
    )

    # lotto: 一条记录
    cursor.execute(
        "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('05', '11', '18', '23', '31', '02', '07', '26041', yesterday)
    )

    conn.commit()
    conn.close()
    return temp_db


# ============================================================
# _count_raw
# ============================================================
class TestCountRaw:
    def test_ssq_count(self, populated_db):
        assert _count_raw('ssq', populated_db) == 2

    def test_lotto_count(self, populated_db):
        assert _count_raw('lotto', populated_db) == 1


# ============================================================
# _latest_raw
# ============================================================
class TestLatestRaw:
    def test_ssq_latest_date(self, populated_db):
        result = _latest_raw('ssq', populated_db)
        today = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
        assert result == today

    def test_lotto_latest_date(self, populated_db):
        result = _latest_raw('lotto', populated_db)
        yesterday = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=1)).strftime('%Y-%m-%d')
        assert result == yesterday

    def test_ssq_mixed_format(self, temp_db):
        """混合格式时过滤期号，只返回日期"""
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '2003001', '2003001')
        )
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
        )
        conn.commit()
        conn.close()
        result = _latest_raw('ssq', temp_db)
        assert result == '2026-04-19'

    def test_empty_db(self, temp_db):
        assert _latest_raw('ssq', temp_db) is None
        assert _latest_raw('lotto', temp_db) is None


# ============================================================
# _baseline_last / _baseline_max_total
# ============================================================
class TestBaseline:
    def test_baseline_last_empty(self, temp_db):
        assert _baseline_last('ssq', temp_db) is None

    def test_baseline_max_total_empty(self, temp_db):
        assert _baseline_max_total('ssq', temp_db) == 0


# ============================================================
# _step1_crawl
# ============================================================
class TestStep1Crawl:
    def test_data_already_fresh(self, populated_db):
        """最新数据距今0天，无需补充"""
        # patch 今天日期为 ssq 最新日期
        today = datetime.now(timezone(timedelta(hours=8)))
        with patch('api.data_sync.datetime') as mock_dt:
            mock_dt.now.return_value = today
            mock_dt.strptime = datetime.strptime
            result = _step1_crawl('ssq', populated_db)
        assert "已是最新" in result

    def test_data_needs_supplement(self, temp_db):
        """空数据库 → days=999 → 触发补充"""
        mock_res = {
            'success': True,
            'results': {'ssq': {'success': True, 'inserted': 5, 'total': 10}},
        }
        with patch('crawler_integration.auto_update_before_query', return_value=mock_res):
            result = _step1_crawl('ssq', temp_db)
        assert "数据补充" in result
        assert "5" in result

    def test_crawler_module_unavailable(self, temp_db):
        """爬虫模块不可用时降级"""
        # 局部导入路径: api.data_sync -> crawler_integration
        with patch.dict('sys.modules', {'crawler_integration': MagicMock()}):
            import sys
            sys.modules['crawler_integration'] = MagicMock()
            sys.modules['crawler_integration'].auto_update_before_query = MagicMock(side_effect=ImportError)
            result = _step1_crawl('ssq', temp_db)
        assert "不可用" in result

    def test_crawl_failure_raises(self, temp_db):
        """数据补充失败抛 RuntimeError"""
        with patch('crawler_integration.auto_update_before_query', side_effect=Exception("网络错误")):
            with pytest.raises(RuntimeError, match="数据补充失败"):
                _step1_crawl('ssq', temp_db)

    def test_ssq_61_days_triggers_force_full(self, temp_db):
        """ssq 超过60天(61天)触发 force_full=True"""
        # 插入61天前的记录
        old_date = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=61)).strftime('%Y-%m-%d')
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', old_date, '2025001')
        )
        conn.commit()
        conn.close()

        def mock_auto_update(lottery_type, max_days=1, force_full=False):
            # 断言 force_full=True
            assert force_full is True
            assert lottery_type == 'ssq'
            return {
                'success': True,
                'results': {'ssq': {'success': True, 'inserted': 10, 'total': 20}},
            }

        with patch('crawler_integration.auto_update_before_query', side_effect=mock_auto_update):
            result = _step1_crawl('ssq', temp_db)
        assert "全量" in result or "新增" in result

    def test_ssq_60_days_not_force_full(self, temp_db):
        """ssq 刚好60天不触发 force_full"""
        old_date = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=60)).strftime('%Y-%m-%d')
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', old_date, '2025001')
        )
        conn.commit()
        conn.close()

        def mock_auto_update(lottery_type, max_days=1, force_full=False):
            assert force_full is False
            return {
                'success': True,
                'results': {'ssq': {'success': True, 'inserted': 3, 'total': 20}},
            }

        with patch('crawler_integration.auto_update_before_query', side_effect=mock_auto_update):
            result = _step1_crawl('ssq', temp_db)
        assert "数据补充" in result

    def test_lotto_61_days_no_force_full(self, temp_db):
        """lotto 超过60天不触发 force_full（仅 ssq 触发）"""
        old_date = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=61)).strftime('%Y-%m-%d')
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '26001', old_date)
        )
        conn.commit()
        conn.close()

        def mock_auto_update(lottery_type, max_days=1, force_full=False):
            assert force_full is False  # lotto 不受 force_full
            return {
                'success': True,
                'results': {'lotto': {'success': True, 'inserted': 3, 'total': 20}},
            }

        with patch('crawler_integration.auto_update_before_query', side_effect=mock_auto_update):
            result = _step1_crawl('lotto', temp_db)
        assert "数据补充" in result


class TestEndToEndForceFull:
    """端到端集成测试：60天降级链路数据一致性"""

    @patch('requests.Session.get')
    def test_force_full_no_duplicates(self, mock_get, temp_db):
        """全量下载后无重复记录，_latest_raw 过滤期号"""
        from Crawlers.Two_color_ball import pparser
        mock_get.side_effect = [
            MagicMock(json=lambda: {'state': 0, 'result': [{'code': '2026002'}]}),
            MagicMock(text='<tr class="t_tr1"><td>26001</td>' + '<td>01</td>'*6 + '<td>07</td></tr>'
                '<tr class="t_tr1"><td>26002</td>' + '<td>06</td>'*6 + '<td>16</td></tr>',
                raise_for_status=lambda: None),
            MagicMock(json=lambda: {'state': 0, 'result': [
                {'code': '2026001', 'date': '2026-04-01(一)'},
                {'code': '2026002', 'date': '2026-04-02(二)'},
            ]}),
        ]
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 预插入一条同 date=2026001 的历史残留（会被 DELETE 清理后重新插入）
        cursor.execute(
            "INSERT INTO ssq VALUES (?,?,?,?,?,?,?,?,?)",
            ('01','02','03','04','05','06','07','2026-04-01','2026001'))
        conn.commit()
        pparser(conn=conn, force_full=True)
        conn.commit()
        cursor.execute("SELECT COUNT(*) FROM ssq")
        total = cursor.fetchone()[0]
        assert total == 2, f"期望2条记录，实际{total}条"
        latest = _latest_raw('ssq', temp_db)
        assert latest == '2026-04-02'
        conn.close()

    @patch('requests.Session.get')
    def test_force_full_integrity_error_skipped(self, mock_get, temp_db):
        """CWL补充IntegrityError被逐条跳过，单条失败不终止流程"""
        from Crawlers.Two_color_ball import pparser
        mock_get.side_effect = [
            MagicMock(json=lambda: {'state': 0, 'result': [{'code': '2026002'}]}),
            MagicMock(text='<tr class="t_tr1"><td>26001</td>' + '<td>01</td>'*6 + '<td>07</td></tr>'
                '<tr class="t_tr1"><td>26002</td>' + '<td>06</td>'*6 + '<td>16</td></tr>',
                raise_for_status=lambda: None),
            MagicMock(json=lambda: {'state': 0, 'result': [
                {'code': '2026001', 'date': '2026-04-01(一)'},
                {'code': '2026002', 'date': '2026-04-02(二)'},
            ]}),
        ]
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 预占 no='2026-04-01'（CWL 更新 2026001 时触发冲突跳过）
        # date 设为不与 500.com 数据冲突的值，确保不被 DELETE
        cursor.execute(
            "INSERT INTO ssq VALUES (?,?,?,?,?,?,?,?,?)",
            ('99','99','99','99','99','99','99','2026-04-01','some_other'))
        conn.commit()
        inserted, total = pparser(conn=conn, force_full=True)
        conn.commit()
        # 预插入(1条) + 500.com 插入(2条) = 3条
        assert total == 3
        # 验证：2026001 因 no='2026-04-01' 被预占而冲突跳过，no 仍为期号格式
        cursor.execute("SELECT no FROM ssq WHERE date = '2026001'")
        assert cursor.fetchone()[0] == '2026001'
        # 验证：2026002 更新成功，no 为日期格式
        cursor.execute("SELECT no FROM ssq WHERE date = '2026002'")
        assert cursor.fetchone()[0] == '2026-04-02'
        conn.close()
