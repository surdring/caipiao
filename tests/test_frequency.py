"""频次统计模块单元测试

验证内容:
- calculate_frequency_by_ju: 按局数统计频次
- get_top_bottom_numbers: 高频/低频号码排名
- calculate_frequency_by_star: 九星宫位号码频次
- calculate_frequency_by_door: 八门宫位号码频次
- calculate_frequency_by_wuxing: 五行类别局数对比表
- save_frequency_to_baseline / load_frequency_from_baseline: DB 持久化
"""

import sqlite3
import tempfile
import os
import json

import pytest

from analysis.frequency import (
    calculate_frequency_by_ju,
    get_top_bottom_numbers,
    calculate_frequency_by_star,
    calculate_frequency_by_door,
    calculate_frequency_by_wuxing,
    save_frequency_to_baseline,
    load_frequency_from_baseline,
    _get_labeled_records_from_db,
    _validate_lottery_type,
    _validate_number_type,
)
from qimen.star_plate import STAR_BASE_PALACE
from qimen.door_plate import DOOR_BASE_PALACE
from analysis.db_schema import create_all_tables


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture
def temp_db():
    """创建临时数据库文件，初始化表结构并插入测试数据"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    create_all_tables(path)
    _populate_test_data(path)
    yield path
    os.unlink(path)


def _populate_test_data(db_path: str) -> None:
    """向临时数据库插入测试数据（ssq 开奖记录 + qimen_labels）"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()

        # 创建 ssq 表（create_all_tables 不包含此表）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ssq (
                red_1 TEXT, red_2 TEXT, red_3 TEXT, red_4 TEXT, red_5 TEXT, red_6 TEXT,
                blue TEXT, no TEXT, date TEXT, UNIQUE(no)
            )
        """)

        # 插入 ssq 开奖记录——模拟生产环境字段互换
        # 生产环境: no 存日期(YYYY-MM-DD), date 存期号
        ssq_data = [
            ('2026-01-01', '2026001', 1, 5, 12, 18, 25, 33, 7),
            ('2026-01-03', '2026002', 2, 7, 14, 19, 27, 30, 11),
            ('2026-01-05', '2026003', 3, 8, 15, 20, 28, 31, 3),
            ('2026-01-07', '2026004', 1, 5, 12, 22, 26, 33, 7),
            ('2026-01-10', '2026005', 4, 9, 16, 23, 29, 32, 14),
        ]
        cursor.executemany(
            "INSERT OR REPLACE INTO ssq (no, date, red_1, red_2, red_3, red_4, red_5, red_6, blue) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ssq_data,
        )

        # 插入 qimen_labels
        # qimen_labels PRIMARY KEY = (draw_date, lottery_type)
        qimen_data = [
            ('2026-01-01', 'ssq', '2026001', '阳遁1', '天蓬', '天芮', '天冲', '天辅', '天禽',
             '天心', '天柱', '天任', '天英',
             '休门', '死门', '伤门', '杜门', '', '开门', '惊门', '生门', '景门',
             '戊', '己', '庚', '辛', '壬', '癸', '丁', '丙', '乙'),
            ('2026-01-03', 'ssq', '2026002', '阳遁2', '天芮', '天冲', '天辅', '天禽', '天心',
             '天柱', '天任', '天英', '天蓬',
             '死门', '伤门', '杜门', '', '', '惊门', '生门', '景门', '休门',
             '己', '庚', '辛', '壬', '癸', '丁', '丙', '乙', '戊'),
            ('2026-01-05', 'ssq', '2026003', '阴遁1', '天冲', '天辅', '天禽', '天心', '天柱',
             '天任', '天英', '天蓬', '天芮',
             '伤门', '杜门', '', '', '', '生门', '景门', '休门', '死门',
             '庚', '辛', '壬', '癸', '丁', '丙', '乙', '戊', '己'),
            ('2026-01-07', 'ssq', '2026004', '阳遁1', '天辅', '天禽', '天心', '天柱', '天任',
             '天英', '天蓬', '天芮', '天冲',
             '杜门', '', '', '', '', '景门', '休门', '死门', '伤门',
             '辛', '壬', '癸', '丁', '丙', '乙', '戊', '己', '庚'),
            ('2026-01-10', 'ssq', '2026005', '阴遁3', '天禽', '天心', '天柱', '天任', '天英',
             '天蓬', '天芮', '天冲', '天辅',
             '', '', '', '', '', '休门', '死门', '伤门', '杜门',
             '壬', '癸', '丁', '丙', '乙', '戊', '己', '庚', '辛'),
        ]

        # 构建列名
        qimen_cols = [
            'draw_date', 'lottery_type', 'draw_no', 'dun_ju',
        ] + [f'star_{i}' for i in range(1, 10)] \
          + [f'door_{i}' for i in range(1, 10)] \
          + [f'qi_yi_{i}' for i in range(1, 10)]

        insert_sql = f"INSERT OR REPLACE INTO qimen_labels ({', '.join(qimen_cols)}) " \
                     f"VALUES ({', '.join(['?'] * len(qimen_cols))})"
        cursor.executemany(insert_sql, qimen_data)

        conn.commit()
    finally:
        conn.close()


def _populate_lotto_test_data(db_path: str) -> None:
    """向临时数据库插入 lotto 测试数据"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()

        # 创建 lotto 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS lotto (
                red_1 TEXT, red_2 TEXT, red_3 TEXT, red_4 TEXT, red_5 TEXT,
                blue_1 TEXT, blue_2 TEXT,
                lotteryDrawNum TEXT, lotteryDrawTime TEXT,
                UNIQUE(lotteryDrawNum)
            )
        """)

        # 插入 lotto 开奖记录
        lotto_data = [
            ('2026-01-01', '2026001', 1, 5, 12, 18, 25, 3, 7),
            ('2026-01-03', '2026002', 2, 7, 14, 19, 27, 5, 11),
            ('2026-01-05', '2026003', 3, 8, 15, 20, 28, 2, 9),
        ]
        cursor.executemany(
            "INSERT OR REPLACE INTO lotto (lotteryDrawTime, lotteryDrawNum, "
            "red_1, red_2, red_3, red_4, red_5, blue_1, blue_2) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            lotto_data,
        )

        # 插入 qimen_labels（lotto）
        qimen_data = [
            ('2026-01-01', 'lotto', '2026001', '阳遁1', '天蓬', '天芮', '天冲', '天辅', '天禽',
             '天心', '天柱', '天任', '天英',
             '休门', '死门', '伤门', '杜门', '', '开门', '惊门', '生门', '景门',
             '戊', '己', '庚', '辛', '壬', '癸', '丁', '丙', '乙'),
            ('2026-01-03', 'lotto', '2026002', '阳遁2', '天芮', '天冲', '天辅', '天禽', '天心',
             '天柱', '天任', '天英', '天蓬',
             '死门', '伤门', '杜门', '开门', '', '惊门', '生门', '景门', '休门',
             '己', '庚', '辛', '壬', '癸', '丁', '丙', '乙', '戊'),
            ('2026-01-05', 'lotto', '2026003', '阴遁1', '天冲', '天辅', '天禽', '天心', '天柱',
             '天任', '天英', '天蓬', '天芮',
             '伤门', '杜门', '开门', '惊门', '', '生门', '景门', '休门', '死门',
             '庚', '辛', '壬', '癸', '丁', '丙', '乙', '戊', '己'),
        ]

        qimen_cols = [
            'draw_date', 'lottery_type', 'draw_no', 'dun_ju',
        ] + [f'star_{i}' for i in range(1, 10)] \
          + [f'door_{i}' for i in range(1, 10)] \
          + [f'qi_yi_{i}' for i in range(1, 10)]

        insert_sql = f"INSERT OR REPLACE INTO qimen_labels ({', '.join(qimen_cols)}) " \
                     f"VALUES ({', '.join(['?'] * len(qimen_cols))})"
        cursor.executemany(insert_sql, qimen_data)

        conn.commit()
    finally:
        conn.close()


# ============================================================
# 测试: _get_labeled_records_from_db
# ============================================================
class TestGetLabeledRecordsFromDB:
    """数据库读取带标签记录测试"""

    def test_returns_records(self, temp_db):
        """能正确读取带标签记录"""
        records = _get_labeled_records_from_db('ssq', 'red', temp_db)
        assert len(records) == 5

    def test_record_has_qimen_field(self, temp_db):
        """记录包含 qimen 字段"""
        records = _get_labeled_records_from_db('ssq', 'red', temp_db)
        for rec in records:
            assert 'qimen' in rec
            assert 'dun_ju' in rec['qimen']

    def test_record_has_numbers(self, temp_db):
        """记录包含号码字段"""
        records = _get_labeled_records_from_db('ssq', 'red', temp_db)
        for rec in records:
            assert 'red' in rec
            assert len(rec['red']) == 6

    def test_blue_numbers(self, temp_db):
        """蓝球号码字段"""
        records = _get_labeled_records_from_db('ssq', 'blue', temp_db)
        for rec in records:
            assert 'blue' in rec
            assert len(rec['blue']) == 1


# ============================================================
# 测试: calculate_frequency_by_ju
# ============================================================
class TestCalculateFrequencyByJu:
    """按局数统计频次测试"""

    def test_returns_dict_of_dicts(self, temp_db):
        """返回格式为 {label_value: {number: count}}"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        assert isinstance(freq, dict)
        for label_val, num_dict in freq.items():
            assert isinstance(label_val, str)
            assert isinstance(num_dict, dict)

    def test_has_expected_label_values(self, temp_db):
        """包含预期的标签值"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        assert '阳遁1' in freq
        assert '阳遁2' in freq
        assert '阴遁1' in freq

    def test_frequency_counts_correct(self, temp_db):
        """频次计数正确"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        # 阳遁1 有2期: [01,05,12,18,25,33] + [01,05,12,22,26,33]
        ju1 = freq.get('阳遁1', {})
        assert ju1.get('01', 0) == 2  # 出现2次
        assert ju1.get('05', 0) == 2
        assert ju1.get('12', 0) == 2
        assert ju1.get('33', 0) == 2
        assert ju1.get('22', 0) == 1
        assert ju1.get('02', 0) == 0  # 不在阳遁1中出现

    def test_total_count_per_label(self, temp_db):
        """每个标签值下号码总频次 = 期数 × 6（红球）"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        for label_val, num_dict in freq.items():
            total = sum(num_dict.values())
            assert total == 6 * len([r for r in _get_labeled_records_from_db('ssq', 'red', temp_db)
                                     if r['qimen'].get('dun_ju') == label_val])

    def test_all_numbers_present(self, temp_db):
        """每个标签值下包含全部号码（含频次0）"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        for label_val, num_dict in freq.items():
            assert len(num_dict) == 33  # 双色球红球01-33

    def test_blue_ball_frequency(self, temp_db):
        """蓝球频次统计"""
        freq = calculate_frequency_by_ju('ssq', 'blue', temp_db)
        assert isinstance(freq, dict)
        for label_val, num_dict in freq.items():
            assert len(num_dict) == 16  # 双色球蓝球01-16


# ============================================================
# 测试: get_top_bottom_numbers
# ============================================================
class TestGetTopBottomNumbers:
    """高频/低频号码排名测试"""

    def test_basic_top_bottom(self):
        """基本排名功能"""
        freq = {'01': 100, '02': 80, '03': 60, '04': 40, '05': 20,
                '06': 10, '07': 5, '08': 3, '09': 2, '10': 1}
        top, bottom = get_top_bottom_numbers(freq, 3)
        assert len(top) == 3
        assert len(bottom) == 3
        assert top[0]['number'] == '01'
        assert top[0]['frequency'] == 100
        # bottom 是升序排列的最后3个
        assert bottom[-1]['frequency'] == 1  # 最低频

    def test_default_n_is_5(self):
        """默认 n=5"""
        freq = {f'{i:02d}': i for i in range(1, 20)}
        top, bottom = get_top_bottom_numbers(freq)
        assert len(top) == 5
        assert len(bottom) == 5

    def test_empty_frequencies(self):
        """空频次字典返回空列表"""
        top, bottom = get_top_bottom_numbers({})
        assert top == []
        assert bottom == []

    def test_n_larger_than_data(self):
        """n 大于数据量时返回全部"""
        freq = {'01': 10, '02': 5}
        top, bottom = get_top_bottom_numbers(freq, 5)
        assert len(top) == 2
        assert len(bottom) == 2

    def test_single_item(self):
        """单条数据"""
        freq = {'01': 42}
        top, bottom = get_top_bottom_numbers(freq, 5)
        assert len(top) == 1
        assert top[0]['number'] == '01'
        assert top[0]['frequency'] == 42

    def test_tie_breaking(self):
        """频次相同时按号码排序"""
        freq = {'03': 50, '01': 50, '02': 50}
        top, bottom = get_top_bottom_numbers(freq, 3)
        # sorted 稳定排序，同频次按 key 顺序
        assert all(item['frequency'] == 50 for item in top)

    def test_result_format(self):
        """返回格式包含 number 和 frequency 字段"""
        freq = {'01': 100, '02': 50}
        top, bottom = get_top_bottom_numbers(freq, 2)
        for item in top + bottom:
            assert 'number' in item
            assert 'frequency' in item


# ============================================================
# 测试: calculate_frequency_by_star
# ============================================================
class TestCalculateFrequencyByStar:
    """九星宫位号码频次测试"""

    def test_returns_dict_of_dicts(self, temp_db):
        """返回格式为 {star_name: {number: count}}"""
        freq = calculate_frequency_by_star('ssq', 'red', temp_db)
        assert isinstance(freq, dict)
        for star_name, num_dict in freq.items():
            assert isinstance(star_name, str)
            assert isinstance(num_dict, dict)

    def test_has_star_names(self, temp_db):
        """包含九星名称"""
        freq = calculate_frequency_by_star('ssq', 'red', temp_db)
        # 测试数据中包含天蓬、天芮等九星
        assert len(freq) > 0
        for star_name in freq.keys():
            assert star_name in STAR_BASE_PALACE or star_name != ''

    def test_all_numbers_present(self, temp_db):
        """每个星名下包含全部号码"""
        freq = calculate_frequency_by_star('ssq', 'red', temp_db)
        for star_name, num_dict in freq.items():
            assert len(num_dict) == 33

    def test_frequency_non_negative(self, temp_db):
        """频次非负"""
        freq = calculate_frequency_by_star('ssq', 'red', temp_db)
        for star_name, num_dict in freq.items():
            for count in num_dict.values():
                assert count >= 0


# ============================================================
# 测试: calculate_frequency_by_door
# ============================================================
class TestCalculateFrequencyByDoor:
    """八门宫位号码频次测试"""

    def test_returns_dict_of_dicts(self, temp_db):
        """返回格式为 {door_name: {number: count}}"""
        freq = calculate_frequency_by_door('ssq', 'red', temp_db)
        assert isinstance(freq, dict)
        for door_name, num_dict in freq.items():
            assert isinstance(door_name, str)
            assert isinstance(num_dict, dict)

    def test_has_door_names(self, temp_db):
        """包含八门名称"""
        freq = calculate_frequency_by_door('ssq', 'red', temp_db)
        assert len(freq) > 0
        for door_name in freq.keys():
            assert door_name in DOOR_BASE_PALACE or door_name != ''

    def test_no_palace_5_door(self, temp_db):
        """5宫无门，door_5 字段为空"""
        records = _get_labeled_records_from_db('ssq', 'red', temp_db)
        for rec in records:
            assert rec['qimen'].get('door_5', '') == ''

    def test_all_numbers_present(self, temp_db):
        """每个门名下包含全部号码"""
        freq = calculate_frequency_by_door('ssq', 'red', temp_db)
        for door_name, num_dict in freq.items():
            assert len(num_dict) == 33


# ============================================================
# 测试: calculate_frequency_by_wuxing
# ============================================================
class TestCalculateFrequencyByWuxing:
    """五行类别局数对比表测试"""

    def test_returns_dict_of_dicts(self, temp_db):
        """返回格式为 {label_value: {wuxing: count}}"""
        freq = calculate_frequency_by_wuxing('ssq', 'red', temp_db)
        assert isinstance(freq, dict)
        for label_val, wuxing_dict in freq.items():
            assert isinstance(label_val, str)
            assert isinstance(wuxing_dict, dict)

    def test_has_five_wuxing_categories(self, temp_db):
        """每个标签值下包含五行类别"""
        freq = calculate_frequency_by_wuxing('ssq', 'red', temp_db)
        expected_wuxing = ['水', '火', '木', '金', '土']
        for label_val, wuxing_dict in freq.items():
            for w in expected_wuxing:
                assert w in wuxing_dict

    def test_wuxing_counts_sum_to_ball_count(self, temp_db):
        """五行频次总和 = 期数 × 6（红球）"""
        freq = calculate_frequency_by_wuxing('ssq', 'red', temp_db)
        records = _get_labeled_records_from_db('ssq', 'red', temp_db)
        for label_val, wuxing_dict in freq.items():
            period_count = sum(1 for r in records if r['qimen'].get('dun_ju') == label_val)
            total = sum(wuxing_dict.values())
            assert total == period_count * 6

    def test_has_expected_label_values(self, temp_db):
        """包含预期的标签值"""
        freq = calculate_frequency_by_wuxing('ssq', 'red', temp_db)
        assert '阳遁1' in freq


# ============================================================
# 测试: DB 持久化
# ============================================================
class TestDBPersistence:
    """频次统计结果持久化测试"""

    def test_save_and_load_ju_frequency(self, temp_db):
        """保存并加载局数频次数据"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        saved = save_frequency_to_baseline('ssq', 'dun_ju', freq, temp_db)
        assert saved > 0

        loaded = load_frequency_from_baseline('ssq', 'dun_ju', temp_db)
        assert len(loaded) > 0

        # 验证数据一致性
        for label_val in freq:
            if label_val in loaded:
                assert freq[label_val] == loaded[label_val]

    def test_save_and_load_star_frequency(self, temp_db):
        """保存并加载九星频次数据"""
        freq = calculate_frequency_by_star('ssq', 'red', temp_db)
        saved = save_frequency_to_baseline('ssq', 'star', freq, temp_db)
        assert saved > 0

        loaded = load_frequency_from_baseline('ssq', 'star', temp_db)
        assert len(loaded) > 0

    def test_save_and_load_door_frequency(self, temp_db):
        """保存并加载八门频次数据"""
        freq = calculate_frequency_by_door('ssq', 'red', temp_db)
        saved = save_frequency_to_baseline('ssq', 'door', freq, temp_db)
        assert saved > 0

        loaded = load_frequency_from_baseline('ssq', 'door', temp_db)
        assert len(loaded) > 0

    def test_save_and_load_wuxing_frequency(self, temp_db):
        """保存并加载五行频次数据"""
        freq = calculate_frequency_by_wuxing('ssq', 'red', temp_db)
        saved = save_frequency_to_baseline('ssq', 'wuxing', freq, temp_db)
        assert saved > 0

        loaded = load_frequency_from_baseline('ssq', 'wuxing', temp_db)
        assert len(loaded) > 0

    def test_save_empty_data(self, temp_db):
        """空频次数据不写入"""
        saved = save_frequency_to_baseline('ssq', 'dun_ju', {}, temp_db)
        assert saved == 0

    def test_save_idempotent(self, temp_db):
        """重复保存（INSERT OR REPLACE）幂等性"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        save_frequency_to_baseline('ssq', 'dun_ju', freq, temp_db)
        save_frequency_to_baseline('ssq', 'dun_ju', freq, temp_db)

        loaded = load_frequency_from_baseline('ssq', 'dun_ju', temp_db)
        # 应不重复
        assert len(loaded) == len(freq), f"幂等性失败: 期望{len(freq)}条, 实际{len(loaded)}条"

    def test_z_score_data_stored(self, temp_db):
        """持久化时同时计算并存储 Z-Score（含 direction）"""
        freq = calculate_frequency_by_ju('ssq', 'red', temp_db)
        save_frequency_to_baseline('ssq', 'dun_ju', freq, temp_db)

        # 直接查询 z_score_data 字段
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT z_score_data FROM statistics_baseline "
            "WHERE lottery_type = 'ssq' AND label_dimension = 'dun_ju' LIMIT 1"
        )
        row = cursor.fetchone()
        conn.close()

        assert row is not None
        z_data = json.loads(row[0])
        assert isinstance(z_data, dict)
        assert len(z_data) > 0
        # 验证 Z-Score 数据包含 z_score、p_value 和 direction 字段
        first_item = next(iter(z_data.values()))
        assert 'z_score' in first_item
        assert 'p_value' in first_item
        assert 'direction' in first_item
        assert first_item['direction'] in ('over', 'under', 'normal')
        assert 0 <= first_item['p_value'] <= 1

    def test_table_not_exist_raises(self):
        """表不存在时抛出 RuntimeError"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with pytest.raises(RuntimeError, match="statistics_baseline 表不存在"):
                save_frequency_to_baseline('ssq', 'dun_ju', {'阳遁1': {'01': 5}}, path)
        finally:
            os.unlink(path)

    def test_load_table_not_exist_raises(self):
        """加载时表不存在抛出 RuntimeError"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with pytest.raises(RuntimeError, match="statistics_baseline 表不存在"):
                load_frequency_from_baseline('ssq', 'dun_ju', path)
        finally:
            os.unlink(path)

    def test_db_file_not_exist_raises(self):
        """数据库文件不存在时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError, match="数据库文件不存在"):
            _get_labeled_records_from_db('ssq', 'red', '/nonexistent/path.db')

    def test_load_db_file_not_exist_raises(self):
        """加载数据库文件不存在时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError, match="数据库文件不存在"):
            load_frequency_from_baseline('ssq', 'dun_ju', '/nonexistent/path.db')

    def test_load_empty_db(self):
        """空数据库加载返回空字典"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        create_all_tables(path)
        try:
            result = load_frequency_from_baseline('ssq', 'dun_ju', path)
            assert result == {}
        finally:
            os.unlink(path)


# ============================================================
# 测试: 常量校验
# ============================================================
class TestConstants:
    """常量映射校验"""

    def test_star_base_palace_count(self):
        """九星本位宫映射包含9颗星"""
        assert len(STAR_BASE_PALACE) == 9

    def test_door_base_palace_count(self):
        """八门本位宫映射包含8个门"""
        assert len(DOOR_BASE_PALACE) == 8

    def test_star_names(self):
        """九星名称完整"""
        expected = {'天蓬', '天芮', '天冲', '天辅', '天禽', '天心', '天柱', '天任', '天英'}
        assert set(STAR_BASE_PALACE.keys()) == expected

    def test_door_names(self):
        """八门名称完整"""
        expected = {'休门', '死门', '伤门', '杜门', '景门', '开门', '惊门', '生门'}
        assert set(DOOR_BASE_PALACE.keys()) == expected


# ============================================================
# 测试: 参数校验
# ============================================================
class TestParameterValidation:
    """输入参数校验测试"""

    def test_invalid_lottery_type_raises(self):
        """无效彩种抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            calculate_frequency_by_ju('invalid', 'red')

    def test_invalid_number_type_raises(self):
        """无效号码类型抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的号码类型"):
            calculate_frequency_by_ju('ssq', 'green')

    def test_invalid_lottery_type_star(self):
        """九星统计无效彩种"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            calculate_frequency_by_star('invalid', 'red')

    def test_invalid_number_type_door(self):
        """八门统计无效号码类型"""
        with pytest.raises(ValueError, match="无效的号码类型"):
            calculate_frequency_by_door('ssq', 'green')

    def test_invalid_lottery_type_wuxing(self):
        """五行统计无效彩种"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            calculate_frequency_by_wuxing('invalid', 'red')

    def test_save_invalid_lottery_type_raises(self):
        """持久化函数无效彩种抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            save_frequency_to_baseline('invalid', 'dun_ju', {'阳遁1': {'01': 5}})

    def test_load_invalid_lottery_type_raises(self):
        """加载函数无效彩种抛出 ValueError"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            load_frequency_from_baseline('invalid', 'dun_ju')


# ============================================================
# 测试: 蓝球频次统计
# ============================================================
class TestBlueBallFrequency:
    """蓝球号码类型九星/八门/五行频次测试"""

    def test_star_blue_frequency(self, temp_db):
        """九星蓝球频次统计"""
        freq = calculate_frequency_by_star('ssq', 'blue', temp_db)
        assert isinstance(freq, dict)
        for star_name, num_dict in freq.items():
            assert len(num_dict) == 16  # 双色球蓝球01-16

    def test_door_blue_frequency(self, temp_db):
        """八门蓝球频次统计"""
        freq = calculate_frequency_by_door('ssq', 'blue', temp_db)
        assert isinstance(freq, dict)
        for door_name, num_dict in freq.items():
            assert len(num_dict) == 16

    def test_wuxing_blue_frequency(self, temp_db):
        """五行蓝球频次统计"""
        freq = calculate_frequency_by_wuxing('ssq', 'blue', temp_db)
        assert isinstance(freq, dict)
        for label_val, wuxing_dict in freq.items():
            for w in ['水', '火', '木', '金', '土']:
                assert w in wuxing_dict


# ============================================================
# 测试: lotto 彩种
# ============================================================
class TestLottoFrequency:
    """大乐透彩种频次统计测试"""

    @pytest.fixture
    def lotto_db(self):
        """创建含 lotto 数据的临时数据库"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        create_all_tables(path)
        _populate_lotto_test_data(path)
        yield path
        os.unlink(path)

    def test_lotto_ju_frequency(self, lotto_db):
        """大乐透按局数频次统计"""
        freq = calculate_frequency_by_ju('lotto', 'red', lotto_db)
        assert isinstance(freq, dict)
        for label_val, num_dict in freq.items():
            assert len(num_dict) == 35  # 大乐透前区01-35

    def test_lotto_star_frequency(self, lotto_db):
        """大乐透九星频次统计"""
        freq = calculate_frequency_by_star('lotto', 'red', lotto_db)
        assert isinstance(freq, dict)

    def test_lotto_door_frequency(self, lotto_db):
        """大乐透八门频次统计"""
        freq = calculate_frequency_by_door('lotto', 'red', lotto_db)
        assert isinstance(freq, dict)

    def test_lotto_wuxing_frequency(self, lotto_db):
        """大乐透五行频次统计"""
        freq = calculate_frequency_by_wuxing('lotto', 'red', lotto_db)
        assert isinstance(freq, dict)

    def test_lotto_blue_frequency(self, lotto_db):
        """大乐透后区频次统计"""
        freq = calculate_frequency_by_ju('lotto', 'blue', lotto_db)
        assert isinstance(freq, dict)
        for label_val, num_dict in freq.items():
            assert len(num_dict) == 12  # 大乐透后区01-12
