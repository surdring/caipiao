"""排盘标签生成模块测试

测试依据: tasks.md §3.3
验收标准: requirements.md AC-2.4 ~ AC-2.8

测试内容:
- create_qimen_labels_table() 幂等性
- generate_labels_for_records() 标签生成正确性
- save_labels_to_db() 批量插入与幂等性
- LRU 缓存功能
- 性能测试（3180条双色球<60秒，2859条大乐透<60秒）
- qimen_labels 行数 = ssq行数 + lotto行数
"""

import os
import sqlite3
import tempfile
import time
from datetime import datetime
from unittest.mock import patch, MagicMock

import pytest

# 项目根目录
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 测试用数据库路径（临时文件）
@pytest.fixture
def tmp_db(tmp_path):
    """创建临时数据库并复制 caipiao.db 的 ssq/lotto 表数据"""
    db_path = str(tmp_path / "test_caipiao.db")

    # 复制生产数据库结构（仅建表，不复制数据，用于单元测试）
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 创建 ssq 表（最小结构，用于测试）
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ssq (
            red_1 TEXT, red_2 TEXT, red_3 TEXT, red_4 TEXT, red_5 TEXT, red_6 TEXT,
            blue TEXT, no TEXT, date TEXT
        )
    """)
    # 创建 lotto 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lotto (
            red_1 TEXT, red_2 TEXT, red_3 TEXT, red_4 TEXT, red_5 TEXT,
            blue_1 TEXT, blue_2 TEXT,
            lotteryDrawNum TEXT, lotteryDrawTime TEXT
        )
    """)

    # 插入少量测试数据
    cursor.execute(
        "INSERT INTO ssq VALUES ('01','05','12','18','25','33','07','2026-04-19','2026043')"
    )
    cursor.execute(
        "INSERT INTO ssq VALUES ('03','08','15','22','27','30','11','2026-04-16','2026042')"
    )
    cursor.execute(
        "INSERT INTO lotto VALUES ('02','07','14','20','29','04','09','26041','2026-04-20')"
    )

    conn.commit()
    conn.close()

    yield db_path

    # 清理
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def prod_db():
    """使用生产数据库路径（用于集成/性能测试）"""
    return os.path.join(_PROJECT_ROOT, 'caipiao.db')


# ============================================================
# 单元测试
# ============================================================

class TestCreateQimenLabelsTable:
    """测试 create_qimen_labels_table()"""

    def test_creates_table_idempotent(self, tmp_db):
        """建表幂等性：连续调用两次不报错"""
        from analysis.label_generator import create_qimen_labels_table

        create_qimen_labels_table(tmp_db)
        create_qimen_labels_table(tmp_db)

        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='qimen_labels'"
        )
        result = cursor.fetchone()
        conn.close()

        assert result is not None, "qimen_labels 表应存在"

    def test_table_has_correct_columns(self, tmp_db):
        """表结构包含所有必要列"""
        from analysis.label_generator import create_qimen_labels_table

        create_qimen_labels_table(tmp_db)

        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(qimen_labels)")
        columns = {row[1] for row in cursor.fetchall()}
        conn.close()

        # 检查关键列
        required_cols = {
            'draw_date', 'lottery_type', 'draw_no',
            'dun_type', 'ju_number', 'dun_ju', 'yuan', 'solar_term',
            'day_gan', 'day_zhi',
            'star_1', 'star_9', 'door_1', 'door_9',
            'god_1', 'god_9', 'qi_yi_1', 'qi_yi_9',
        }
        assert required_cols.issubset(columns), f"缺少列: {required_cols - columns}"


class TestGenerateLabelsForRecords:
    """测试 generate_labels_for_records()"""

    def test_generates_labels_for_valid_records(self, tmp_db):
        """合法记录应成功生成排盘标签"""
        from analysis.label_generator import generate_labels_for_records

        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'red': ['01', '05', '12', '18', '25', '33'],
                'blue': ['07'],
            },
        ]

        result = generate_labels_for_records(records, 'ssq')

        assert len(result) == 1
        assert 'qimen' in result[0]
        qimen = result[0]['qimen']
        assert 'dun_type' in qimen
        assert 'ju_number' in qimen
        assert 'dun_ju' in qimen, "内存 qimen 字典应包含 dun_ju 字段"
        assert 'star_plate' in qimen
        assert 'door_plate' in qimen
        assert 'god_plate' in qimen
        assert 'earth_plate' in qimen

    def test_skips_invalid_date_records(self, tmp_db):
        """非日期格式记录应被跳过"""
        from analysis.label_generator import generate_labels_for_records

        records = [
            {'date': '2003001', 'no': '2003001', 'red': ['01'], 'blue': ['07']},
            {'date': '2026-04-19', 'no': '2026043', 'red': ['01', '05', '12', '18', '25', '33'], 'blue': ['07']},
        ]

        result = generate_labels_for_records(records, 'ssq')

        # 只有合法日期的记录被处理
        assert len(result) == 1
        assert result[0]['date'] == '2026-04-19'

    def test_label_contains_dun_ju(self, tmp_db):
        """标签应包含组合标签 dun_ju（如"阳遁5"）"""
        from analysis.label_generator import generate_labels_for_records

        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'red': ['01', '05', '12', '18', '25', '33'],
                'blue': ['07'],
            },
        ]

        result = generate_labels_for_records(records, 'ssq')
        qimen = result[0]['qimen']

        dun_type = qimen.get('dun_type', '')
        ju_number = qimen.get('ju_number', 0)
        dun_ju = qimen.get('dun_ju', '')
        # dun_ju 应为 "阳遁5" 或 "阴遁9" 等格式
        assert dun_type in ('阳遁', '阴遁')
        assert 1 <= ju_number <= 9
        assert dun_ju == f"{dun_type}{ju_number}", f"dun_ju 应为 {dun_type}{ju_number}，实际为 {dun_ju}"


class TestSaveLabelsToDb:
    """测试 save_labels_to_db()"""

    def test_saves_labels_correctly(self, tmp_db):
        """标签应正确写入数据库"""
        from analysis.label_generator import (
            create_qimen_labels_table, generate_labels_for_records,
            save_labels_to_db,
        )

        create_qimen_labels_table(tmp_db)

        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'red': ['01', '05', '12', '18', '25', '33'],
                'blue': ['07'],
            },
        ]
        labeled = generate_labels_for_records(records, 'ssq')
        inserted = save_labels_to_db(labeled, 'ssq', tmp_db)

        assert inserted == 1

        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM qimen_labels WHERE lottery_type='ssq'")
        count = cursor.fetchone()[0]
        conn.close()

        assert count == 1

    def test_idempotent_insert(self, tmp_db):
        """重复插入应幂等（INSERT OR REPLACE）"""
        from analysis.label_generator import (
            create_qimen_labels_table, generate_labels_for_records,
            save_labels_to_db,
        )

        create_qimen_labels_table(tmp_db)

        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'red': ['01', '05', '12', '18', '25', '33'],
                'blue': ['07'],
            },
        ]
        labeled = generate_labels_for_records(records, 'ssq')

        # 第一次插入
        save_labels_to_db(labeled, 'ssq', tmp_db)
        # 第二次插入（应替换，不重复）
        save_labels_to_db(labeled, 'ssq', tmp_db)

        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM qimen_labels WHERE lottery_type='ssq'")
        count = cursor.fetchone()[0]
        conn.close()

        assert count == 1, "重复插入后行数应仍为1"

    def test_batch_insert_multiple_records(self, tmp_db):
        """批量插入多条记录"""
        from analysis.label_generator import (
            create_qimen_labels_table, generate_labels_for_records,
            save_labels_to_db,
        )

        create_qimen_labels_table(tmp_db)

        # 构造多条记录（使用不同日期）
        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'red': ['01', '05', '12', '18', '25', '33'],
                'blue': ['07'],
            },
            {
                'date': '2026-04-16',
                'no': '2026042',
                'red': ['03', '08', '15', '22', '27', '30'],
                'blue': ['11'],
            },
        ]
        labeled = generate_labels_for_records(records, 'ssq')
        inserted = save_labels_to_db(labeled, 'ssq', tmp_db)

        assert inserted == 2

        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM qimen_labels")
        count = cursor.fetchone()[0]
        conn.close()

        assert count == 2


class TestLRUCache:
    """测试 LRU 缓存功能"""

    def test_cache_returns_same_result(self):
        """同一日期的缓存结果应一致"""
        from analysis.label_generator import _cached_chart_impl

        # 清空缓存
        _cached_chart_impl.cache_clear()

        result1 = _cached_chart_impl('2026-04-19')
        result2 = _cached_chart_impl('2026-04-19')

        assert result1 is not None
        assert result1 == result2

        # 验证缓存命中
        info = _cached_chart_impl.cache_info()
        assert info.hits >= 1, f"缓存应命中，实际 hits={info.hits}"

    def test_cache_different_dates(self):
        """不同日期应产生不同排盘结果"""
        from analysis.label_generator import _cached_chart_impl

        _cached_chart_impl.cache_clear()

        result_a = _cached_chart_impl('2026-04-19')
        result_b = _cached_chart_impl('2026-04-20')

        # 两个不同日期排盘结果应不同（至少日期不同）
        if result_a and result_b:
            assert result_a.get('date') != result_b.get('date')

    def test_cache_invalid_date_returns_none(self):
        """无效日期应返回 None"""
        from analysis.label_generator import _cached_generate_qimen_chart, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        result = _cached_generate_qimen_chart('2003001')
        assert result is None

    def test_cache_does_not_cache_none(self):
        """排盘失败的 None 结果不应被缓存"""
        from analysis.label_generator import _cached_generate_qimen_chart, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        # 用 mock 让排盘先失败再成功
        with patch('analysis.label_generator._cached_chart_impl') as mock_impl:
            mock_impl.cache_info.return_value = MagicMock(hits=0, misses=1)
            mock_impl.return_value = None
            result1 = _cached_generate_qimen_chart('2099-01-01')
            assert result1 is None

            # 恢复正常排盘
            mock_impl.return_value = {'dun_type': '阳遁', 'ju_number': 1}
            result2 = _cached_generate_qimen_chart('2099-01-01')
            assert result2 is not None


# ============================================================
# 错误分支测试
# ============================================================

class TestErrorBranches:
    """错误分支测试：覆盖 DB 写入失败、排盘异常、空列表等场景"""

    def test_save_to_nonexistent_table_raises(self, tmp_db):
        """保存到不存在的表应抛出 RuntimeError"""
        from analysis.label_generator import save_labels_to_db

        records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'qimen': {'dun_type': '阳遁', 'ju_number': 5,
                          'yuan': '中元', 'solar_term': '谷雨',
                          'day_gan': '庚', 'day_zhi': '申',
                          'earth_plate': {}, 'star_plate': {},
                          'door_plate': {}, 'god_plate': {}},
            },
        ]

        # 不创建表，直接保存
        with pytest.raises(RuntimeError, match="qimen_labels 表不存在"):
            save_labels_to_db(records, 'ssq', tmp_db)

    def test_generate_labels_handles_chart_exception(self, tmp_db):
        """排盘异常时应跳过该记录并继续处理"""
        from analysis.label_generator import generate_labels_for_records, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        records = [
            {'date': '2026-04-19', 'no': '2026043', 'red': ['01'], 'blue': ['07']},
            {'date': '2026-04-20', 'no': '2026044', 'red': ['02'], 'blue': ['08']},
        ]

        # Mock generate_qimen_chart：第一个日期抛异常，第二个正常
        call_count = 0
        original_fn = None

        def mock_chart(dt):
            nonlocal call_count, original_fn
            call_count += 1
            if call_count == 1:
                raise ValueError("模拟排盘异常")
            return original_fn(dt)

        from qimen import qimen_engine
        original_fn = qimen_engine.generate_qimen_chart

        with patch('qimen.qimen_engine.generate_qimen_chart', side_effect=mock_chart):
            _cached_chart_impl.cache_clear()
            result = generate_labels_for_records(records, 'ssq')

        # 第一个日期排盘失败应被跳过，第二个应正常
        assert len(result) >= 1
        assert any(r['date'] == '2026-04-20' for r in result)

    def test_empty_records_list(self, tmp_db):
        """空记录列表应返回空列表"""
        from analysis.label_generator import generate_labels_for_records, save_labels_to_db

        result = generate_labels_for_records([], 'ssq')
        assert result == []

        inserted = save_labels_to_db([], 'ssq', tmp_db)
        assert inserted == 0

    def test_flatten_incomplete_chart_skipped(self, tmp_db):
        """不完整的排盘结果在展平时应被跳过"""
        from analysis.label_generator import (
            create_qimen_labels_table, save_labels_to_db,
        )

        create_qimen_labels_table(tmp_db)

        # 缺少 star_plate 字段
        incomplete_records = [
            {
                'date': '2026-04-19',
                'no': '2026043',
                'qimen': {'dun_type': '阳遁', 'ju_number': 5,
                          'yuan': '中元', 'solar_term': '谷雨',
                          'day_gan': '庚', 'day_zhi': '申',
                          'earth_plate': {}, 'door_plate': {}, 'god_plate': {}},
            },
        ]

        inserted = save_labels_to_db(incomplete_records, 'ssq', tmp_db)
        assert inserted == 0, "不完整排盘结果不应被写入数据库"


# ============================================================
# 集成测试（使用生产数据库，标记为 slow）
# ============================================================

@pytest.mark.slow
class TestIntegrationWithProdDb:
    """集成测试：使用生产数据库验证完整流程"""

    def test_ssq_label_generation(self, prod_db):
        """双色球标签生成集成测试"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")

        from analysis.data_loader import load_lottery_data
        from analysis.label_generator import generate_labels_for_records, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        records = load_lottery_data('ssq', prod_db)
        assert len(records) > 0, "ssq 应有数据"

        # 只取前 10 条做集成验证
        sample = records[:10]
        labeled = generate_labels_for_records(sample, 'ssq')

        assert len(labeled) > 0, "应生成标签"
        for rec in labeled:
            assert 'qimen' in rec
            qimen = rec['qimen']
            assert qimen.get('dun_type') in ('阳遁', '阴遁')
            assert 1 <= qimen.get('ju_number', 0) <= 9

    def test_lotto_label_generation(self, prod_db):
        """大乐透标签生成集成测试"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")

        from analysis.data_loader import load_lottery_data
        from analysis.label_generator import generate_labels_for_records, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        records = load_lottery_data('lotto', prod_db)
        assert len(records) > 0, "lotto 应有数据"

        sample = records[:10]
        labeled = generate_labels_for_records(sample, 'lotto')

        assert len(labeled) > 0
        for rec in labeled:
            assert 'qimen' in rec


@pytest.mark.slow
class TestPerformance:
    """性能测试：3180条双色球<60秒，2859条大乐透<60秒"""

    def test_ssq_performance(self, prod_db):
        """双色球 3180 条排盘应在 60 秒内完成"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")

        from analysis.data_loader import load_lottery_data
        from analysis.label_generator import generate_labels_for_records, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        records = load_lottery_data('ssq', prod_db)
        logger_info = f"实际 ssq 记录数: {len(records)}"

        start = time.time()
        labeled = generate_labels_for_records(records, 'ssq')
        elapsed = time.time() - start

        assert elapsed < 60, f"双色球排盘耗时 {elapsed:.1f} 秒，超过 60 秒限制。{logger_info}"

    def test_lotto_performance(self, prod_db):
        """大乐透 2859 条排盘应在 60 秒内完成"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")

        from analysis.data_loader import load_lottery_data
        from analysis.label_generator import generate_labels_for_records, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        records = load_lottery_data('lotto', prod_db)
        logger_info = f"实际 lotto 记录数: {len(records)}"

        start = time.time()
        labeled = generate_labels_for_records(records, 'lotto')
        elapsed = time.time() - start

        assert elapsed < 60, f"大乐透排盘耗时 {elapsed:.1f} 秒，超过 60 秒限制。{logger_info}"


@pytest.mark.slow
class TestRowCountVerification:
    """验证 qimen_labels 表行数 = ssq行数 + lotto行数"""

    def test_row_count_matches(self, prod_db):
        """qimen_labels 行数应等于 ssq合法日期数 + lotto行数"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")

        from analysis.label_generator import generate_and_save_labels, _cached_chart_impl

        _cached_chart_impl.cache_clear()

        # 先运行标签生成
        ssq_inserted = generate_and_save_labels('ssq', prod_db)
        lotto_inserted = generate_and_save_labels('lotto', prod_db)

        conn = sqlite3.connect(prod_db)
        cursor = conn.cursor()

        ssq_count = cursor.execute("SELECT COUNT(*) FROM ssq").fetchone()[0]
        lotto_count = cursor.execute("SELECT COUNT(*) FROM lotto").fetchone()[0]

        # 统计 ssq 中日期格式合法的记录数（ssq 表中 no 列存日期，date 列存期号）
        ssq_valid = cursor.execute(
            "SELECT COUNT(*) FROM ssq WHERE no LIKE '____-__-__'"
        ).fetchone()[0]

        ql_count = cursor.execute("SELECT COUNT(*) FROM qimen_labels").fetchone()[0]
        conn.close()

        # 精确断言：qimen_labels 行数 = ssq合法日期数 + lotto行数
        expected_valid_total = ssq_valid + lotto_count
        assert ql_count == expected_valid_total, (
            f"qimen_labels 行数({ql_count}) != ssq合法日期({ssq_valid}) + lotto({lotto_count}) = {expected_valid_total}"
        )
        # 可排盘记录数应与插入数一致
        assert ql_count == ssq_inserted + lotto_inserted, (
            f"qimen_labels 行数({ql_count}) != ssq插入({ssq_inserted}) + lotto插入({lotto_inserted})"
        )
