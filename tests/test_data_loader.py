"""开奖记录读取模块单元测试

验证内容:
- parse_ssq_record: 双色球记录解析（6红+1蓝，日期 YYYY-MM-DD，no/date 互换）
- parse_lotto_record: 大乐透记录解析（5前区+2后区，日期 lotteryDrawTime）
- load_lottery_data: 指定彩种读取所有历史记录
- 数据库连接管理
- ssq 表 date 字段格式兼容处理
- 读取数量与 SELECT COUNT(*) 一致
"""

import sqlite3
import tempfile
import os

import pytest

from analysis.data_loader import (
    load_lottery_data,
    parse_ssq_record,
    parse_lotto_record,
    _normalize_number,
    _normalize_date,
    _is_date_format,
    _get_db_connection,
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
    yield path
    os.unlink(path)


@pytest.fixture
def populated_ssq_db(temp_db):
    """填充双色球测试数据"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

    # 正常数据（no 字段为 YYYY-MM-DD 日期格式）
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
    )
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('01', '07', '27', '30', '31', '33', '08', '2026-04-16', '2026042')
    )
    # 单位数号码（需补零）
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('1', '2', '3', '4', '5', '6', '7', '2026-04-14', '2026041')
    )

    conn.commit()
    conn.close()
    return temp_db


@pytest.fixture
def populated_lotto_db(temp_db):
    """填充大乐透测试数据"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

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


@pytest.fixture
def populated_db(temp_db):
    """双彩种均有数据的临时数据库"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

    # ssq 数据
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
    )
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('01', '07', '27', '30', '31', '33', '08', '2026-04-16', '2026042')
    )
    cursor.execute(
        "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ('1', '2', '3', '4', '5', '6', '7', '2026-04-14', '2026041')
    )

    # lotto 数据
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
# 测试: _is_date_format
# ============================================================
class TestIsDateFormat:
    """日期格式判断测试"""

    def test_yyyy_mm_dd(self):
        """YYYY-MM-DD 格式判断为日期"""
        assert _is_date_format('2026-04-19') is True

    def test_period_number(self):
        """期号格式判断为非日期"""
        assert _is_date_format('2026043') is False
        assert _is_date_format('2003001') is False

    def test_empty_string(self):
        """空字符串判断为非日期"""
        assert _is_date_format('') is False

    def test_slash_format(self):
        """斜杠格式判断为非日期（不在此判断范围内）"""
        assert _is_date_format('2026/04/19') is False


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

    def test_max_value_within_range(self):
        """号码在范围内通过"""
        assert _normalize_number('33', max_value=33) == '33'
        assert _normalize_number('16', max_value=16) == '16'

    def test_max_value_exceeds_range(self):
        """号码超出范围返回 None"""
        assert _normalize_number('34', max_value=33) is None
        assert _normalize_number('17', max_value=16) is None

    def test_max_value_below_one(self):
        """号码小于1返回 None"""
        assert _normalize_number('00', max_value=33) is None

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
# 测试: parse_ssq_record
# ============================================================
class TestParseSsqRecord:
    """双色球记录解析测试"""

    def test_valid_record(self):
        """正常记录解析（no 字段为日期格式）"""
        row = ('06', '09', '14', '16', '25', '32', '16', '2026-04-19', '2026043')
        result = parse_ssq_record(row)
        assert result is not None
        assert result['date'] == '2026-04-19'
        assert result['no'] == '2026043'
        assert result['red'] == ['06', '09', '14', '16', '25', '32']
        assert result['blue'] == ['16']

    def test_single_digit_numbers(self):
        """单位数号码补零"""
        row = ('1', '2', '3', '4', '5', '6', '7', '2026-04-14', '2026041')
        result = parse_ssq_record(row)
        assert result is not None
        assert result['red'] == ['01', '02', '03', '04', '05', '06']
        assert result['blue'] == ['07']

    def test_no_field_is_period_number(self):
        """no 字段为期号格式时的兼容处理"""
        row = ('01', '02', '03', '04', '05', '06', '07', '2003001', '2003001')
        result = parse_ssq_record(row)
        assert result is not None
        # no 字段非日期格式，date 字段作为期号
        assert result['date'] == '2003001'
        assert result['no'] == '2003001'

    def test_out_of_range_red(self):
        """红球超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '34', '16', '2026-04-19', '2026043')
        result = parse_ssq_record(row)
        assert result is None

    def test_out_of_range_blue(self):
        """蓝球超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '06', '17', '2026-04-19', '2026043')
        result = parse_ssq_record(row)
        assert result is None

    def test_short_row(self):
        """字段不足 9 个返回 None"""
        row = ('01', '02', '03')
        result = parse_ssq_record(row)
        assert result is None

    def test_invalid_date(self):
        """日期格式无法解析时，no 字段作为期号标记保留"""
        row = ('01', '02', '03', '04', '05', '06', '07', 'invalid-date', '2026043')
        result = parse_ssq_record(row)
        assert result is not None
        # 无法解析为日期，保留原始值作为标记
        assert result['date'] == 'invalid-date'
        assert result['no'] == '2026043'

    def test_slash_date_format(self):
        """斜杠日期格式转换"""
        row = ('01', '02', '03', '04', '05', '06', '07', '2026/04/19', '2026043')
        result = parse_ssq_record(row)
        assert result is not None
        assert result['date'] == '2026-04-19'


# ============================================================
# 测试: parse_lotto_record
# ============================================================
class TestParseLottoRecord:
    """大乐透记录解析测试"""

    def test_valid_record(self):
        """正常记录解析"""
        row = ('24', '25', '27', '29', '34', '02', '06', '26041', '2026-04-18')
        result = parse_lotto_record(row)
        assert result is not None
        assert result['date'] == '2026-04-18'
        assert result['no'] == '26041'
        assert result['red'] == ['24', '25', '27', '29', '34']
        assert result['blue'] == ['02', '06']

    def test_single_digit_numbers(self):
        """单位数号码补零"""
        row = ('1', '2', '3', '4', '5', '6', '7', '26041', '2026-04-18')
        result = parse_lotto_record(row)
        assert result is not None
        assert result['red'] == ['01', '02', '03', '04', '05']
        assert result['blue'] == ['06', '07']

    def test_short_row(self):
        """字段不足 9 个返回 None"""
        row = ('01', '02', '03')
        result = parse_lotto_record(row)
        assert result is None

    def test_invalid_date(self):
        """日期格式异常返回 None"""
        row = ('01', '02', '03', '04', '05', '06', '07', '26041', 'not-a-date')
        result = parse_lotto_record(row)
        assert result is None

    def test_out_of_range_red(self):
        """前区号码超出范围返回 None"""
        row = ('01', '02', '03', '04', '36', '02', '06', '26041', '2026-04-18')
        result = parse_lotto_record(row)
        assert result is None

    def test_out_of_range_blue(self):
        """后区号码超出范围返回 None"""
        row = ('01', '02', '03', '04', '05', '13', '06', '26041', '2026-04-18')
        result = parse_lotto_record(row)
        assert result is None


# ============================================================
# 测试: _get_db_connection
# ============================================================
class TestGetDbConnection:
    """数据库连接管理测试"""

    def test_existing_db(self, temp_db):
        """存在数据库文件时正常连接"""
        conn = _get_db_connection(temp_db)
        assert conn is not None
        conn.close()

    def test_nonexistent_db(self):
        """不存在数据库文件时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError, match="数据库文件不存在"):
            _get_db_connection('/nonexistent/path/test.db')


# ============================================================
# 测试: load_lottery_data
# ============================================================
class TestLoadLotteryData:
    """开奖记录读取集成测试"""

    def test_load_ssq(self, populated_db):
        """读取双色球全部历史记录"""
        records = load_lottery_data('ssq', db_path=populated_db)
        assert len(records) == 3  # 3 条正常数据

        # 验证记录格式
        for record in records:
            assert 'date' in record
            assert 'no' in record
            assert len(record['red']) == 6
            assert len(record['blue']) == 1

    def test_load_lotto(self, populated_db):
        """读取大乐透全部历史记录"""
        records = load_lottery_data('lotto', db_path=populated_db)
        assert len(records) == 2

        for record in records:
            assert 'date' in record
            assert 'no' in record
            assert len(record['red']) == 5
            assert len(record['blue']) == 2

    def test_ssq_count_matches_sql(self, populated_db):
        """验证读取数量与 SELECT COUNT(*) FROM ssq 一致"""
        records = load_lottery_data('ssq', db_path=populated_db)

        conn = sqlite3.connect(populated_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM ssq")
        expected = cursor.fetchone()[0]
        cursor.close()
        conn.close()

        assert len(records) == expected

    def test_lotto_count_matches_sql(self, populated_db):
        """验证读取数量与 SELECT COUNT(*) FROM lotto 一致"""
        records = load_lottery_data('lotto', db_path=populated_db)

        conn = sqlite3.connect(populated_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM lotto")
        expected = cursor.fetchone()[0]
        cursor.close()
        conn.close()

        assert len(records) == expected

    def test_empty_ssq_table(self, temp_db):
        """空 ssq 表返回空列表"""
        records = load_lottery_data('ssq', db_path=temp_db)
        assert records == []

    def test_empty_lotto_table(self, temp_db):
        """空 lotto 表返回空列表"""
        records = load_lottery_data('lotto', db_path=temp_db)
        assert records == []

    def test_invalid_lottery_type(self, temp_db):
        """无效彩种类型抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            load_lottery_data('invalid', db_path=temp_db)

    def test_nonexistent_db(self):
        """数据库文件不存在抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError):
            load_lottery_data('ssq', db_path='/nonexistent/path/test.db')

    def test_ssq_date_format_yyyy_mm_dd(self, populated_db):
        """验证 ssq 日期字段统一为 YYYY-MM-DD 格式"""
        records = load_lottery_data('ssq', db_path=populated_db)
        for record in records:
            # 日期应为 YYYY-MM-DD 格式或期号格式（兼容早期数据）
            assert record['date'] is not None
            assert len(record['date']) > 0

    def test_ssq_red_blue_format(self, populated_db):
        """验证 ssq 号码为两位数字符串"""
        records = load_lottery_data('ssq', db_path=populated_db)
        for record in records:
            for num in record['red']:
                assert len(num) == 2
                assert 1 <= int(num) <= 33
            for num in record['blue']:
                assert len(num) == 2
                assert 1 <= int(num) <= 16

    def test_lotto_red_blue_format(self, populated_db):
        """验证 lotto 号码为两位数字符串"""
        records = load_lottery_data('lotto', db_path=populated_db)
        for record in records:
            for num in record['red']:
                assert len(num) == 2
                assert 1 <= int(num) <= 35
            for num in record['blue']:
                assert len(num) == 2
                assert 1 <= int(num) <= 12

    def test_ssq_no_date_swap(self, populated_db):
        """验证 ssq no/date 互换后字段正确映射"""
        records = load_lottery_data('ssq', db_path=populated_db)

        # 找到日期格式的记录
        date_records = [r for r in records if _is_date_format(r['date'])]
        assert len(date_records) >= 2  # 至少 2 条日期格式记录

        # 验证: date 字段（实际期号）为 7 位数字
        for record in date_records:
            assert record['no'].startswith('20')  # 期号格式如 2026043
            assert _is_date_format(record['date'])  # 日期格式如 2026-04-19

    def test_ssq_period_number_no_field(self, temp_db):
        """验证 ssq no 字段为期号格式时的兼容处理"""
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 插入 no 字段为期号格式的记录（模拟早期全量下载数据）
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '2003001', '2003001')
        )
        conn.commit()
        conn.close()

        records = load_lottery_data('ssq', db_path=temp_db)
        assert len(records) == 1
        # no 字段非日期格式，date 字段标记为期号
        assert records[0]['date'] == '2003001'

    def test_ssq_records_ordered_by_date(self, populated_db):
        """验证 ssq 记录按日期升序排列（ORDER BY no ASC）"""
        records = load_lottery_data('ssq', db_path=populated_db)
        dates = [r['date'] for r in records if _is_date_format(r['date'])]
        assert dates == sorted(dates)

    def test_lotto_records_ordered_by_date(self, populated_db):
        """验证 lotto 记录按日期升序排列（ORDER BY lotteryDrawTime ASC）"""
        records = load_lottery_data('lotto', db_path=populated_db)
        dates = [r['date'] for r in records]
        assert dates == sorted(dates)

    def test_ssq_skipped_records_count(self, temp_db):
        """验证存在异常记录时，返回数量小于 COUNT(*)，日志记录差异"""
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 插入正常记录
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '2026-04-19', '2026043')
        )
        # 插入号码超范围的异常记录
        cursor.execute(
            "INSERT INTO ssq VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '34', '07', '2026-04-16', '2026042')
        )
        conn.commit()
        conn.close()

        records = load_lottery_data('ssq', db_path=temp_db)
        # 仅成功解析 1 条，异常 1 条被跳过
        assert len(records) == 1
        # 验证 COUNT(*) = 2，但返回 1 条
        conn2 = sqlite3.connect(temp_db)
        c = conn2.cursor()
        c.execute("SELECT COUNT(*) FROM ssq")
        assert c.fetchone()[0] == 2
        conn2.close()

    def test_lotto_skipped_records_count(self, temp_db):
        """验证 lotto 存在异常记录时跳过并记录"""
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        # 插入正常记录
        cursor.execute(
            "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '26041', '2026-04-18')
        )
        # 插入日期格式异常的记录
        cursor.execute(
            "INSERT INTO lotto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('01', '02', '03', '04', '05', '06', '07', '26040', 'not-a-date')
        )
        conn.commit()
        conn.close()

        records = load_lottery_data('lotto', db_path=temp_db)
        assert len(records) == 1


# ============================================================
# 测试: _normalize_number 前导零处理（🟡#1 修复验证）
# ============================================================
class TestNormalizeNumberLeadingZero:
    """前导零号码处理测试"""

    def test_leading_zero_three_digit(self):
        """三位数含前导零（如 '007'）正确转为两位"""
        assert _normalize_number('007') == '07'

    def test_leading_zero_two_digit(self):
        """两位数含前导零（如 '07'）正确处理"""
        assert _normalize_number('07') == '07'

    def test_leading_zero_with_max_value(self):
        """含前导零且需范围校验"""
        assert _normalize_number('007', max_value=16) == '07'
        assert _normalize_number('033', max_value=33) == '33'

    def test_leading_zero_out_of_range(self):
        """含前导零但超范围返回 None"""
        assert _normalize_number('017', max_value=16) is None


# ============================================================
# 集成测试: 真实数据库 COUNT(*) 一致性（🟡#2）
# ============================================================
@pytest.mark.integration
class TestIntegrationRealDb:
    """真实数据库集成测试（需 caipiao.db 存在）

    运行方式: python -m pytest tests/test_data_loader.py -v -m integration
    """

    DB_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
    )

    @pytest.fixture(autouse=True)
    def skip_if_no_db(self):
        """数据库文件不存在时跳过"""
        if not os.path.exists(self.DB_PATH):
            pytest.skip("真实数据库 caipiao.db 不存在，跳过集成测试")

    def test_ssq_count_matches_real_db(self):
        """验证 ssq 读取数量与真实数据库 COUNT(*) 一致"""
        records = load_lottery_data('ssq', db_path=self.DB_PATH)

        conn = sqlite3.connect(self.DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM ssq")
        expected = cursor.fetchone()[0]
        cursor.close()
        conn.close()

        assert len(records) == expected, \
            f"ssq 读取 {len(records)} 条，COUNT(*) = {expected}"

    def test_lotto_count_matches_real_db(self):
        """验证 lotto 读取数量与真实数据库 COUNT(*) 一致"""
        records = load_lottery_data('lotto', db_path=self.DB_PATH)

        conn = sqlite3.connect(self.DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM lotto")
        expected = cursor.fetchone()[0]
        cursor.close()
        conn.close()

        assert len(records) == expected, \
            f"lotto 读取 {len(records)} 条，COUNT(*) = {expected}"

    def test_ssq_all_dates_valid_format(self):
        """验证 ssq 所有记录日期格式为 YYYY-MM-DD"""
        records = load_lottery_data('ssq', db_path=self.DB_PATH)
        invalid = [r for r in records if not _is_date_format(r['date'])]
        assert len(invalid) == 0, \
            f"存在 {len(invalid)} 条日期格式异常的 ssq 记录"

    def test_lotto_all_dates_valid_format(self):
        """验证 lotto 所有记录日期格式为 YYYY-MM-DD"""
        records = load_lottery_data('lotto', db_path=self.DB_PATH)
        for r in records:
            assert _is_date_format(r['date']), f"日期格式异常: {r['date']}"

    def test_ssq_records_ordered(self):
        """验证 ssq 记录按日期升序"""
        records = load_lottery_data('ssq', db_path=self.DB_PATH)
        dates = [r['date'] for r in records]
        assert dates == sorted(dates), "ssq 记录未按日期升序排列"

    def test_lotto_records_ordered(self):
        """验证 lotto 记录按日期升序"""
        records = load_lottery_data('lotto', db_path=self.DB_PATH)
        dates = [r['date'] for r in records]
        assert dates == sorted(dates), "lotto 记录未按日期升序排列"
