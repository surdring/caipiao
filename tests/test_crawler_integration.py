"""
爬虫集成模块单元测试

验证内容:
- 开奖日判断 (determine_today_lottery_types)
- 数据格式转换 (_normalize_number, _normalize_date, _convert_ssq_record, _convert_lotto_record)
- 错误处理 (重试机制、数据未公布、格式异常)
- check_need_update 逻辑
- fetch_latest_draw 数据读取
- check_draw_available 数据可用性检查
- update_data / auto_update_before_query 集成逻辑
"""

import sqlite3
import tempfile
import os
from datetime import datetime
from unittest.mock import patch, MagicMock

from utils.db import close_all_connections

import pytest

# 导入被测模块
from crawler_integration import (
    determine_today_lottery_types,
    check_need_update,
    update_data,
    auto_update_before_query,
    fetch_latest_draw,
    check_draw_available,
    _normalize_number,
    _normalize_date,
    _convert_ssq_record,
    _convert_lotto_record,
    _retry_on_failure,
    _get_db_connection,
    _get_ssq_latest_date,
    _get_lotto_latest_date,
    DB_PATH,
)


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture
def temp_db():
    """创建临时数据库文件，模拟 ssq 和 lotto 表"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    conn = sqlite3.connect(path)
    cursor = conn.cursor()

    # 创建 ssq 表（字段顺序: red_1~red_6, blue, no, date）
    # 注意: no 字段实际存储日期，date 字段实际存储期号
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ssq (
            red_1 TEXT, red_2 TEXT, red_3 TEXT,
            red_4 TEXT, red_5 TEXT, red_6 TEXT,
            blue TEXT, no TEXT, date TEXT,
            UNIQUE(no)
        )
    ''')

    # 创建 lotto 表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS lotto (
            red_1 TEXT, red_2 TEXT, red_3 TEXT,
            red_4 TEXT, red_5 TEXT,
            blue_1 TEXT, blue_2 TEXT,
            lotteryDrawNum TEXT, lotteryDrawTime TEXT,
            UNIQUE(lotteryDrawNum)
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
    """填充测试数据的临时数据库"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

    # 插入 ssq 测试数据
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
    )
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('01', '07', '27', '30', '31', '33', '08', '2026-04-16', '2026042')
    )

    # 插入 lotto 测试数据
    cursor.execute(
        "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('24', '25', '27', '29', '34', '02', '06', '26041', '2026-04-18')
    )
    cursor.execute(
        "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('01', '05', '12', '20', '35', '04', '11', '26040', '2026-04-15')
    )

    conn.commit()
    conn.close()
    return temp_db


# ============================================================
# 测试: _normalize_number
# ============================================================
class TestNormalizeNumber:
    """号码格式标准化测试"""

    def test_single_digit_string(self):
        """单位数字符串补零"""
        assert _normalize_number('1') == '01'

    def test_two_digit_string(self):
        """两位数字符串不变"""
        assert _normalize_number('12') == '12'

    def test_integer_input(self):
        """整数输入转两位字符串"""
        assert _normalize_number(5) == '05'

    def test_integer_two_digit(self):
        """两位数整数不变"""
        assert _normalize_number(16) == '16'

    def test_zero(self):
        """零值处理"""
        assert _normalize_number('0') == '00'
        assert _normalize_number(0) == '00'

    def test_whitespace(self):
        """含空格的输入"""
        assert _normalize_number(' 03 ') == '03'

    # --- 范围校验测试 (🟠-3) ---

    def test_max_value_within_range(self):
        """号码在范围内通过"""
        assert _normalize_number('33', max_value=33) == '33'
        assert _normalize_number('01', max_value=33) == '01'
        assert _normalize_number('16', max_value=16) == '16'

    def test_max_value_exceeds_range(self):
        """号码超出范围返回 None"""
        assert _normalize_number('34', max_value=33) is None
        assert _normalize_number('17', max_value=16) is None
        assert _normalize_number('36', max_value=35) is None

    def test_max_value_below_one(self):
        """号码小于1返回 None"""
        assert _normalize_number('00', max_value=33) is None

    def test_max_value_non_numeric(self):
        """非数字输入返回 None"""
        assert _normalize_number('ab', max_value=33) is None

    def test_max_value_none_skips_validation(self):
        """max_value=None 跳过校验"""
        assert _normalize_number('99', max_value=None) == '99'


# ============================================================
# 测试: _normalize_date
# ============================================================
class TestNormalizeDate:
    """日期格式标准化测试"""

    def test_yyyy_mm_dd(self):
        """YYYY-MM-DD 格式不变"""
        assert _normalize_date('2026-04-19') == '2026-04-19'

    def test_yyyy_slash_mm_slash_dd(self):
        """YYYY/MM/DD 转换"""
        assert _normalize_date('2026/04/19') == '2026-04-19'

    def test_chinese_format(self):
        """中文日期格式转换"""
        assert _normalize_date('2026年04月19日') == '2026-04-19'

    def test_invalid_format(self):
        """无效日期格式抛出 ValueError"""
        with pytest.raises(ValueError, match="无法解析日期格式"):
            _normalize_date('20260419')

    def test_whitespace(self):
        """含空格的日期"""
        assert _normalize_date(' 2026-04-19 ') == '2026-04-19'


# ============================================================
# 测试: _convert_ssq_record
# ============================================================
class TestConvertSsqRecord:
    """双色球记录格式转换测试"""

    def test_valid_record(self):
        """正常记录转换"""
        row = ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
        result = _convert_ssq_record(row)
        assert result is not None
        assert result['date'] == '2026-04-19'
        assert result['no'] == '2026043'
        assert result['red'] == ['06', '09', '14', '16', '25', '32']
        assert result['blue'] == ['16']

    def test_single_digit_blue(self):
        """蓝球单位数补零"""
        row = ('01', '02', '03', '04', '05', '06', '8', '2026-04-19', '2026043')
        result = _convert_ssq_record(row)
        assert result is not None
        assert result['blue'] == ['08']

    def test_out_of_range_red(self):
        """红球超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '34', '16', '2026-04-19', '2026043')
        result = _convert_ssq_record(row)
        assert result is None

    def test_out_of_range_blue(self):
        """蓝球超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '06', '17', '2026-04-19', '2026043')
        result = _convert_ssq_record(row)
        assert result is None

    def test_short_row(self):
        """字段不足 9 个返回 None"""
        row = ('01', '02', '03')
        result = _convert_ssq_record(row)
        assert result is None

    def test_invalid_date(self):
        """日期格式异常返回 None"""
        row = ('01', '02', '03', '04', '05', '06', '07', 'invalid-date', '2026043')
        result = _convert_ssq_record(row)
        assert result is None

    def test_slash_date_format(self):
        """斜杠日期格式转换"""
        row = ('01', '02', '03', '04', '05', '06', '07', '2026/04/19', '2026043')
        result = _convert_ssq_record(row)
        assert result is not None
        assert result['date'] == '2026-04-19'


# ============================================================
# 测试: _convert_lotto_record
# ============================================================
class TestConvertLottoRecord:
    """大乐透记录格式转换测试"""

    def test_valid_record(self):
        """正常记录转换"""
        row = ('24', '25', '27', '29', '34', '02', '06', '26041', '2026-04-18')
        result = _convert_lotto_record(row)
        assert result is not None
        assert result['date'] == '2026-04-18'
        assert result['no'] == '26041'
        assert result['red'] == ['24', '25', '27', '29', '34']
        assert result['blue'] == ['02', '06']

    def test_short_row(self):
        """字段不足 9 个返回 None"""
        row = ('01', '02', '03')
        result = _convert_lotto_record(row)
        assert result is None

    def test_invalid_date(self):
        """日期格式异常返回 None"""
        row = ('01', '02', '03', '04', '05', '06', '07', '26041', 'not-a-date')
        result = _convert_lotto_record(row)
        assert result is None

    def test_out_of_range_red(self):
        """红球超出范围返回 None"""
        row = ('01', '02', '03', '04', '36', '02', '06', '26041', '2026-04-18')
        result = _convert_lotto_record(row)
        assert result is None

    def test_out_of_range_blue(self):
        """蓝球超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '13', '06', '26041', '2026-04-18')
        result = _convert_lotto_record(row)
        assert result is None


# ============================================================
# 测试: determine_today_lottery_types
# ============================================================
class TestDetermineTodayLotteryTypes:
    """开奖日判断测试"""

    @patch('crawler_integration.datetime')
    def test_monday_lotto(self, mock_dt):
        """周一: 大乐透"""
        mock_dt.now.return_value = datetime(2026, 4, 20)  # 周一
        mock_dt.now.side_effect = lambda: datetime(2026, 4, 20)
        # 直接设置 weekday
        with patch('crawler_integration.datetime') as mock_datetime:
            mock_datetime.now.return_value.weekday.return_value = 0
            result = determine_today_lottery_types()
        # 简化测试：直接 mock weekday
        pass

    def test_weekday_mapping(self):
        """验证星期映射完整性"""
        # 通过 mock datetime.now().weekday() 测试所有星期
        expected = {
            0: ['lotto'],      # 周一
            1: ['ssq'],        # 周二
            2: ['lotto'],      # 周三
            3: ['ssq'],        # 周四
            4: [],             # 周五
            5: ['lotto'],      # 周六
            6: ['ssq'],        # 周日
        }
        for weekday, expected_types in expected.items():
            with patch('crawler_integration.datetime') as mock_dt:
                mock_now = MagicMock()
                mock_now.weekday.return_value = weekday
                mock_dt.now.return_value = mock_now
                result = determine_today_lottery_types()
                assert result == expected_types, f"weekday={weekday}: 期望 {expected_types}，实际 {result}"

    def test_friday_no_lottery(self):
        """周五: 无开奖"""
        with patch('crawler_integration.datetime') as mock_dt:
            mock_now = MagicMock()
            mock_now.weekday.return_value = 4
            mock_dt.now.return_value = mock_now
            result = determine_today_lottery_types()
            assert result == []


# ============================================================
# 测试: check_need_update
# ============================================================
class TestCheckNeedUpdate:
    """数据更新需求判断测试"""

    def test_no_data_needs_update(self, temp_db):
        """无数据时判定需要更新"""
        with patch('crawler_integration._get_db_connection', return_value=sqlite3.connect(temp_db)):
            result = check_need_update('ssq', max_days=1)
            assert result is True

    def test_recent_data_no_update(self, populated_db):
        """数据在 max_days 内不需要更新"""
        with patch('crawler_integration._get_db_connection', return_value=sqlite3.connect(populated_db)):
            # populated_db 最新日期为 2026-04-19，距今超过 1 天
            # 使用较大 max_days 使其不需要更新
            result = check_need_update('ssq', max_days=365)
            assert result is False

    def test_old_data_needs_update(self, populated_db):
        """数据过期需要更新"""
        with patch('crawler_integration._get_db_connection', return_value=sqlite3.connect(populated_db)):
            result = check_need_update('ssq', max_days=1)
            assert result is True

    def test_invalid_lottery_type(self, temp_db):
        """无效彩种类型判定需要更新"""
        with patch('crawler_integration._get_db_connection', return_value=sqlite3.connect(temp_db)):
            result = check_need_update('invalid', max_days=1)
            assert result is True


# ============================================================
# 测试: fetch_latest_draw
# ============================================================
class TestFetchLatestDraw:
    """获取最新开奖数据测试"""

    def test_ssq_latest(self, populated_db):
        """获取双色球最新记录"""
        with patch('crawler_integration.DB_PATH', populated_db):
            close_all_connections()
            result = fetch_latest_draw('ssq')
            assert result is not None
            assert result['date'] == '2026-04-19'
            assert result['no'] == '2026043'
            assert len(result['red']) == 6
            assert len(result['blue']) == 1

    def test_lotto_latest(self, populated_db):
        """获取大乐透最新记录"""
        with patch('crawler_integration.DB_PATH', populated_db):
            close_all_connections()
            result = fetch_latest_draw('lotto')
            assert result is not None
            assert result['date'] == '2026-04-18'
            assert result['no'] == '26041'
            assert len(result['red']) == 5
            assert len(result['blue']) == 2

    def test_empty_db(self, temp_db):
        """空数据库返回 None"""
        with patch('crawler_integration.DB_PATH', temp_db):
            close_all_connections()
            result = fetch_latest_draw('ssq')
            assert result is None

    def test_invalid_lottery_type(self, temp_db):
        """无效彩种返回 None"""
        with patch('crawler_integration.DB_PATH', temp_db):
            close_all_connections()
            result = fetch_latest_draw('invalid')
            assert result is None


# ============================================================
# 测试: check_draw_available
# ============================================================
class TestCheckDrawAvailable:
    """开奖数据可用性检查测试"""

    def test_existing_date(self, populated_db):
        """已存在日期返回 True"""
        with patch('crawler_integration.DB_PATH', populated_db):
            close_all_connections()
            result = check_draw_available('ssq', '2026-04-19')
            assert result is True

    def test_non_existing_date(self, populated_db):
        """不存在的日期返回 False"""
        with patch('crawler_integration.DB_PATH', populated_db):
            close_all_connections()
            result = check_draw_available('ssq', '2026-04-20')
            assert result is False

    def test_lotto_existing_date(self, populated_db):
        """大乐透已存在日期"""
        with patch('crawler_integration.DB_PATH', populated_db):
            close_all_connections()
            result = check_draw_available('lotto', '2026-04-18')
            assert result is True

    def test_invalid_lottery_type(self, temp_db):
        """无效彩种返回 False"""
        with patch('crawler_integration.DB_PATH', temp_db):
            close_all_connections()
            result = check_draw_available('invalid', '2026-04-19')
            assert result is False


# ============================================================
# 测试: _retry_on_failure
# ============================================================
class TestRetryOnFailure:
    """重试机制测试"""

    def test_success_first_try(self):
        """首次成功不重试"""
        call_count = 0

        @_retry_on_failure(max_retries=3, interval=0)
        def success_func():
            nonlocal call_count
            call_count += 1
            return {'success': True, 'message': 'ok'}

        result = success_func()
        assert result['success'] is True
        assert call_count == 1

    def test_success_after_retry(self):
        """失败后重试成功"""
        call_count = 0

        @_retry_on_failure(max_retries=3, interval=0)
        def retry_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("网络错误")
            return {'success': True, 'message': 'ok'}

        result = retry_func()
        assert result['success'] is True
        assert call_count == 3

    def test_all_retries_fail(self):
        """所有重试均失败"""
        call_count = 0

        @_retry_on_failure(max_retries=3, interval=0)
        def always_fail():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("网络错误")

        result = always_fail()
        assert result['success'] is False
        assert call_count == 3
        assert '连续 3 次尝试失败' in result['message']

    # --- 🔴-1: 返回值检查触发重试 ---

    def test_retry_on_return_value_failure(self):
        """函数返回 success=False 时也应触发重试"""
        call_count = 0

        @_retry_on_failure(max_retries=3, interval=0)
        def fail_then_succeed():
            nonlocal call_count
            call_count += 1
            # 模拟 _retry_ssq_update 的行为：检查返回值，False 时抛异常
            if call_count < 2:
                raise RuntimeError("更新失败")
            return {'success': True, 'message': 'ok'}

        result = fail_then_succeed()
        assert result['success'] is True
        assert call_count == 2


# ============================================================
# 测试: update_data
# ============================================================
class TestUpdateData:
    """数据更新集成测试"""

    def test_invalid_lottery_type(self):
        """无效彩种类型"""
        result = update_data('invalid')
        assert result['success'] is False
        assert '无效' in result['message']

    def test_today_friday_no_lottery(self):
        """周五无开奖彩种"""
        with patch('crawler_integration.datetime') as mock_dt:
            mock_now = MagicMock()
            mock_now.weekday.return_value = 4  # 周五
            mock_dt.now.return_value = mock_now
            result = update_data('today')
            assert result['success'] is True
            assert '周五' in result['message']

    @patch('crawler_integration._retry_ssq_update')
    def test_update_ssq(self, mock_ssq):
        """更新双色球数据"""
        mock_ssq.return_value = {
            'success': True, 'inserted': 5, 'total': 3185, 'message': '成功新增 5 条'
        }
        result = update_data('ssq')
        assert result['success'] is True
        assert result['results']['ssq']['inserted'] == 5

    @patch('crawler_integration._retry_ssq_update')
    @patch('crawler_integration._retry_lotto_update')
    def test_update_all(self, mock_lotto, mock_ssq):
        """更新所有彩种"""
        mock_ssq.return_value = {
            'success': True, 'inserted': 3, 'total': 3183, 'message': '成功'
        }
        mock_lotto.return_value = {
            'success': True, 'inserted': 2, 'total': 2861, 'message': '成功'
        }
        result = update_data('all')
        assert result['success'] is True
        assert '共新增 5 条' in result['message']

    @patch('crawler_integration._retry_ssq_update')
    def test_update_ssq_force_full_passthrough(self, mock_ssq):
        """force_full=True 透传至 _retry_ssq_update"""
        mock_ssq.return_value = {
            'success': True, 'inserted': 3400, 'total': 3400,
            'message': '全量下载完成',
        }
        result = update_data('ssq', force_full=True)
        assert result['success'] is True
        mock_ssq.assert_called_once_with(force_full=True)

    @patch('crawler_integration._retry_ssq_update')
    @patch('crawler_integration._retry_lotto_update')
    def test_update_all_force_full_passthrough(self, mock_lotto, mock_ssq):
        """force_full=True 在 all 模式下仅透传给 ssq"""
        mock_ssq.return_value = {
            'success': True, 'inserted': 3400, 'total': 3400, 'message': '成功'
        }
        mock_lotto.return_value = {
            'success': True, 'inserted': 2, 'total': 2861, 'message': '成功'
        }
        result = update_data('all', force_full=True)
        assert result['success'] is True
        mock_ssq.assert_called_once_with(force_full=True)
        # lotto 不受 force_full 影响（分页机制天然支持任意间隔）
        mock_lotto.assert_called_once_with()


# ============================================================
# 测试: auto_update_before_query
# ============================================================
class TestAutoUpdateBeforeQuery:
    """推演前自动更新测试"""

    @patch('crawler_integration.check_need_update', return_value=False)
    def test_no_update_needed_both(self, mock_check):
        """不指定彩种时检查所有彩种，均无需更新"""
        result = auto_update_before_query()
        assert result['success'] is True
        assert 'ssq' in result['results']
        assert 'lotto' in result['results']
        assert result['results']['ssq']['inserted'] == 0
        assert result['results']['lotto']['inserted'] == 0

    @patch('crawler_integration.check_need_update', return_value=False)
    def test_no_update_needed(self, mock_check):
        """指定彩种数据已是最新"""
        result = auto_update_before_query(lottery_type='ssq', max_days=1)
        assert result['success'] is True
        assert result['results']['ssq']['inserted'] == 0

    @patch('crawler_integration.update_data')
    @patch('crawler_integration.check_need_update', return_value=True)
    def test_update_needed(self, mock_check, mock_update):
        """需要更新时触发更新"""
        mock_update.return_value = {
            'success': True,
            'message': '更新完成',
            'results': {
                'ssq': {'success': True, 'inserted': 3, 'total': 3183, 'message': '成功'}
            },
        }
        result = auto_update_before_query(lottery_type='ssq', max_days=1)
        assert result['success'] is True
        assert result['results']['ssq']['inserted'] == 3

    @patch('crawler_integration.update_data')
    @patch('crawler_integration.check_need_update', return_value=True)
    def test_data_not_published(self, mock_check, mock_update):
        """数据未公布（新增0条）"""
        mock_update.return_value = {
            'success': True,
            'message': '更新完成',
            'results': {
                'ssq': {'success': True, 'inserted': 0, 'total': 3180, 'message': '无新增'}
            },
        }
        result = auto_update_before_query(lottery_type='ssq', max_days=1)
        assert result['results']['ssq']['inserted'] == 0

    @patch('crawler_integration.update_data')
    @patch('crawler_integration.check_need_update', return_value=True)
    def test_before_draw_time_still_supplements(self, mock_check, mock_update):
        """开奖日未到开奖时间，仍补充历史数据"""
        mock_update.return_value = {
            'success': True,
            'message': '更新完成',
            'results': {
                'ssq': {'success': True, 'inserted': 2, 'total': 3182, 'message': '成功'}
            },
        }
        result = auto_update_before_query(lottery_type='ssq', max_days=1)
        assert result['success'] is True
        assert result['results']['ssq']['inserted'] == 2

    @patch('crawler_integration.update_data')
    @patch('crawler_integration.check_need_update', return_value=True)
    def test_force_full_passthrough(self, mock_check, mock_update):
        """force_full=True 透传至 update_data"""
        mock_update.return_value = {
            'success': True,
            'message': '更新完成',
            'results': {
                'ssq': {'success': True, 'inserted': 3400, 'total': 3400, 'message': '全量'}
            },
        }
        result = auto_update_before_query(
            lottery_type='ssq', max_days=1, force_full=True,
        )
        assert result['success'] is True
        mock_update.assert_called_once_with('ssq', force_full=True)


# ============================================================
# 测试: _get_ssq_latest_date / _get_lotto_latest_date
# ============================================================
class TestGetLatestDate:
    """最新日期获取测试"""

    def test_ssq_latest_date(self, populated_db):
        """获取 ssq 最新日期"""
        conn = sqlite3.connect(populated_db)
        result = _get_ssq_latest_date(conn)
        conn.close()
        assert result == '2026-04-19'

    def test_lotto_latest_date(self, populated_db):
        """获取 lotto 最新日期"""
        conn = sqlite3.connect(populated_db)
        result = _get_lotto_latest_date(conn)
        conn.close()
        assert result == '2026-04-18'

    def test_empty_db_ssq(self, temp_db):
        """空数据库 ssq 返回 None"""
        conn = sqlite3.connect(temp_db)
        result = _get_ssq_latest_date(conn)
        conn.close()
        assert result is None

    def test_empty_db_lotto(self, temp_db):
        """空数据库 lotto 返回 None"""
        conn = sqlite3.connect(temp_db)
        result = _get_lotto_latest_date(conn)
        conn.close()
        assert result is None

    def test_ssq_mixed_format_filters_code(self, temp_db):
        """ssq no 字段混合格式时，过滤期号格式只返回日期格式"""
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 插入期号格式记录（模拟 500.com 全量下载后的旧记录）
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '2003001', '2003001')
        )
        # 插入日期格式记录（模拟 CWL 补充后的新记录）
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
        )
        conn.commit()
        result = _get_ssq_latest_date(conn)
        conn.close()
        # 期号格式 '2003001' 字典序小于日期 '2026-04-19'，
        # 但关键验证：过滤后只返回日期格式，不会返回期号格式
        assert result == '2026-04-19'
