"""数据库表结构创建模块单元测试

验证5张表和索引的创建、字段完整性、约束有效性。
"""

import sqlite3
import tempfile
import os

import pytest

from analysis.db_schema import create_all_tables, get_table_names, get_index_names


@pytest.fixture
def temp_db():
    """创建临时数据库文件，测试结束后清理"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield path
    os.unlink(path)


@pytest.fixture
def initialized_db(temp_db):
    """已初始化的临时数据库"""
    create_all_tables(temp_db)
    return temp_db


def _get_columns(db_path: str, table_name: str) -> list[str]:
    """获取指定表的所有列名"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        return [row[1] for row in cursor.fetchall()]
    finally:
        conn.close()


class TestCreateAllTables:
    """测试建表函数"""

    def test_creates_five_tables(self, initialized_db):
        """验证5张表全部创建"""
        tables = get_table_names(initialized_db)
        expected = {"qimen_labels", "statistics_baseline", "chi_square_results", "z_score_anomalies", "saved_predictions"}
        assert set(tables) == expected

    def test_idempotent_creation(self, initialized_db):
        """验证重复建表不会报错（幂等性）"""
        create_all_tables(initialized_db)  # 第二次调用
        tables = get_table_names(initialized_db)
        assert len(tables) == 5

    def test_creates_indexes(self, initialized_db):
        """验证所有索引创建"""
        indexes = get_index_names(initialized_db)
        expected_indexes = {
            "idx_ql_ju_number",
            "idx_ql_dun_ju",
            "idx_ql_solar_term",
            "idx_csr_lottery_mapping",
            "idx_zsa_lottery_value_dir",
            "idx_zsa_lottery_dim",
            "idx_sp_date_lottery",
        }
        assert set(indexes) == expected_indexes

    def test_auto_creates_db_file(self):
        """验证数据库文件不存在时自动创建"""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)  # 删除文件
        assert not os.path.exists(path)
        create_all_tables(path)
        assert os.path.exists(path)
        os.unlink(path)


class TestQimenLabelsTable:
    """测试 qimen_labels 表结构"""

    EXPECTED_COLUMNS = [
        "draw_date", "lottery_type", "draw_no", "dun_type", "ju_number",
        "dun_ju", "yuan", "solar_term", "day_gan", "day_zhi",
        "star_1", "star_2", "star_3", "star_4", "star_5",
        "star_6", "star_7", "star_8", "star_9",
        "door_1", "door_2", "door_3", "door_4", "door_5",
        "door_6", "door_7", "door_8", "door_9",
        "god_1", "god_2", "god_3", "god_4", "god_5",
        "god_6", "god_7", "god_8", "god_9",
        "qi_yi_1", "qi_yi_2", "qi_yi_3", "qi_yi_4", "qi_yi_5",
        "qi_yi_6", "qi_yi_7", "qi_yi_8", "qi_yi_9",
    ]

    def test_all_columns_exist(self, initialized_db):
        """验证所有列存在"""
        actual_cols = _get_columns(initialized_db, "qimen_labels")
        for col in self.EXPECTED_COLUMNS:
            assert col in actual_cols, f"缺少列: {col}"

    def test_primary_key_constraint(self, initialized_db):
        """验证主键约束 (draw_date, lottery_type)"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO qimen_labels (draw_date, lottery_type) VALUES (?, ?)",
                ("2026-04-20", "ssq"),
            )
            conn.commit()
            with pytest.raises(sqlite3.IntegrityError):
                cursor.execute(
                    "INSERT INTO qimen_labels (draw_date, lottery_type) VALUES (?, ?)",
                    ("2026-04-20", "ssq"),
                )
            cursor.execute(
                "INSERT INTO qimen_labels (draw_date, lottery_type) VALUES (?, ?)",
                ("2026-04-20", "lotto"),
            )
            conn.commit()
        finally:
            conn.close()

    def test_ju_number_index_works(self, initialized_db):
        """验证 ju_number 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO qimen_labels (draw_date, lottery_type, ju_number) VALUES (?, ?, ?)",
                ("2026-04-20", "ssq", 5),
            )
            conn.commit()
            cursor.execute("SELECT * FROM qimen_labels WHERE ju_number = ?", (5,))
            assert len(cursor.fetchall()) == 1
        finally:
            conn.close()

    def test_dun_ju_index_works(self, initialized_db):
        """验证 dun_ju 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO qimen_labels (draw_date, lottery_type, dun_ju) VALUES (?, ?, ?)",
                ("2026-04-20", "ssq", "阳遁5"),
            )
            conn.commit()
            cursor.execute("SELECT * FROM qimen_labels WHERE dun_ju = ?", ("阳遁5",))
            assert len(cursor.fetchall()) == 1
        finally:
            conn.close()

    def test_solar_term_index_works(self, initialized_db):
        """验证 solar_term 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO qimen_labels (draw_date, lottery_type, solar_term) VALUES (?, ?, ?)",
                ("2026-04-20", "ssq", "谷雨"),
            )
            conn.commit()
            cursor.execute("SELECT * FROM qimen_labels WHERE solar_term = ?", ("谷雨",))
            assert len(cursor.fetchall()) == 1
        finally:
            conn.close()


class TestStatisticsBaselineTable:
    """测试 statistics_baseline 表结构"""

    EXPECTED_COLUMNS = [
        "id", "lottery_type", "label_dimension", "label_value",
        "frequency_data", "z_score_data", "total_count", "last_update",
    ]

    def test_all_columns_exist(self, initialized_db):
        """验证所有列存在（含id主键）"""
        actual_cols = _get_columns(initialized_db, "statistics_baseline")
        for col in self.EXPECTED_COLUMNS:
            assert col in actual_cols, f"缺少列: {col}"

    def test_id_autoincrement(self, initialized_db):
        """验证 id 字段自增"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value) VALUES (?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1"),
            )
            cursor.execute(
                "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value) VALUES (?, ?, ?)",
                ("ssq", "dun_ju", "阳遁2"),
            )
            conn.commit()
            cursor.execute("SELECT id FROM statistics_baseline ORDER BY id")
            ids = [row[0] for row in cursor.fetchall()]
            assert ids == [1, 2]
        finally:
            conn.close()

    def test_unique_constraint(self, initialized_db):
        """验证唯一约束 (lottery_type, label_dimension, label_value)"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value) VALUES (?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1"),
            )
            conn.commit()
            with pytest.raises(sqlite3.IntegrityError):
                cursor.execute(
                    "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value) VALUES (?, ?, ?)",
                    ("ssq", "dun_ju", "阳遁1"),
                )
            cursor.execute(
                "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value) VALUES (?, ?, ?)",
                ("ssq", "dun_ju", "阳遁2"),
            )
            conn.commit()
        finally:
            conn.close()

    def test_json_fields(self, initialized_db):
        """验证 JSON 字段可存储和读取"""
        import json
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            freq_data = {"01": 45, "02": 38}
            z_data = {"01": 1.2, "02": -0.5}
            cursor.execute(
                "INSERT INTO statistics_baseline (lottery_type, label_dimension, label_value, frequency_data, z_score_data, total_count, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", json.dumps(freq_data), json.dumps(z_data), 180, "2026-04-20"),
            )
            conn.commit()
            cursor.execute(
                "SELECT frequency_data, z_score_data, total_count FROM statistics_baseline WHERE label_value = '阳遁1'"
            )
            row = cursor.fetchone()
            assert json.loads(row[0]) == freq_data
            assert json.loads(row[1]) == z_data
            assert row[2] == 180
        finally:
            conn.close()


class TestChiSquareResultsTable:
    """测试 chi_square_results 表结构"""

    EXPECTED_COLUMNS = [
        "id", "lottery_type", "label_dimension", "mapping_scheme",
        "chi2", "df", "p_value", "p_adjusted", "significant",
        "cramers_v", "test_count", "last_update",
    ]

    def test_all_columns_exist(self, initialized_db):
        """验证所有列存在（含id主键）"""
        actual_cols = _get_columns(initialized_db, "chi_square_results")
        for col in self.EXPECTED_COLUMNS:
            assert col in actual_cols, f"缺少列: {col}"

    def test_id_autoincrement(self, initialized_db):
        """验证 id 字段自增"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                ("ssq", "dun_ju", "A", "2026-04-20"),
            )
            cursor.execute(
                "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                ("ssq", "dun_ju", "B", "2026-04-20"),
            )
            conn.commit()
            cursor.execute("SELECT id FROM chi_square_results ORDER BY id")
            ids = [row[0] for row in cursor.fetchall()]
            assert ids == [1, 2]
        finally:
            conn.close()

    def test_unique_constraint(self, initialized_db):
        """验证唯一约束 (lottery_type, label_dimension, mapping_scheme)"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                ("ssq", "dun_ju", "A", "2026-04-20"),
            )
            conn.commit()
            with pytest.raises(sqlite3.IntegrityError):
                cursor.execute(
                    "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                    ("ssq", "dun_ju", "A", "2026-04-20"),
                )
            # 不同mapping_scheme可以插入
            cursor.execute(
                "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                ("ssq", "dun_ju", "B", "2026-04-20"),
            )
            conn.commit()
        finally:
            conn.close()

    def test_insert_and_query(self, initialized_db):
        """验证数据插入和查询"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, chi2, df, p_value, p_adjusted, significant, cramers_v, test_count, last_update) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "A", 123.45, 17, 0.023, 0.46, 0, 0.03, 594, "2026-04-20"),
            )
            conn.commit()
            cursor.execute(
                "SELECT chi2, significant, cramers_v FROM chi_square_results WHERE lottery_type = 'ssq' AND mapping_scheme = 'A'"
            )
            row = cursor.fetchone()
            assert row[0] == pytest.approx(123.45)
            assert row[1] == 0
            assert row[2] == pytest.approx(0.03)
        finally:
            conn.close()

    def test_lottery_mapping_index(self, initialized_db):
        """验证 (lottery_type, mapping_scheme) 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            for scheme in ["A", "B"]:
                cursor.execute(
                    "INSERT INTO chi_square_results (lottery_type, label_dimension, mapping_scheme, last_update) VALUES (?, ?, ?, ?)",
                    ("ssq", "dun_ju", scheme, "2026-04-20"),
                )
            conn.commit()
            cursor.execute(
                "SELECT mapping_scheme FROM chi_square_results WHERE lottery_type = ? AND mapping_scheme = ?",
                ("ssq", "A"),
            )
            assert cursor.fetchone()[0] == "A"
        finally:
            conn.close()


class TestZScoreAnomaliesTable:
    """测试 z_score_anomalies 表结构"""

    EXPECTED_COLUMNS = [
        "id", "lottery_type", "label_dimension", "label_value",
        "number", "number_type", "observed", "expected",
        "z_score", "p_value", "direction", "last_update",
    ]

    def test_all_columns_exist(self, initialized_db):
        """验证所有列存在（含id主键）"""
        actual_cols = _get_columns(initialized_db, "z_score_anomalies")
        for col in self.EXPECTED_COLUMNS:
            assert col in actual_cols, f"缺少列: {col}"

    def test_id_autoincrement(self, initialized_db):
        """验证 id 字段自增"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "03", "red", "over", "2026-04-20"),
            )
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "15", "red", "under", "2026-04-20"),
            )
            conn.commit()
            cursor.execute("SELECT id FROM z_score_anomalies ORDER BY id")
            ids = [row[0] for row in cursor.fetchall()]
            assert ids == [1, 2]
        finally:
            conn.close()

    def test_unique_constraint(self, initialized_db):
        """验证唯一约束 (lottery_type, label_dimension, label_value, number, number_type)"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "03", "red", "over", "2026-04-20"),
            )
            conn.commit()
            with pytest.raises(sqlite3.IntegrityError):
                cursor.execute(
                    "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("ssq", "dun_ju", "阳遁1", "03", "red", "under", "2026-04-20"),
                )
            # 不同number可以插入
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "07", "red", "over", "2026-04-20"),
            )
            conn.commit()
        finally:
            conn.close()

    def test_insert_and_query(self, initialized_db):
        """验证数据插入和查询"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, observed, expected, z_score, p_value, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁5", "07", "red", 45, 32.1, 2.28, 0.011, "over", "2026-04-20"),
            )
            conn.commit()
            cursor.execute(
                "SELECT number, direction, z_score FROM z_score_anomalies WHERE label_value = '阳遁5'"
            )
            row = cursor.fetchone()
            assert row[0] == "07"
            assert row[1] == "over"
            assert row[2] == pytest.approx(2.28)
        finally:
            conn.close()

    def test_lottery_value_direction_index(self, initialized_db):
        """验证 (lottery_type, label_value, direction) 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "03", "red", "over", "2026-04-20"),
            )
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("ssq", "dun_ju", "阳遁1", "15", "blue", "under", "2026-04-20"),
            )
            conn.commit()
            cursor.execute(
                "SELECT number FROM z_score_anomalies WHERE lottery_type = ? AND label_value = ? AND direction = ?",
                ("ssq", "阳遁1", "over"),
            )
            assert cursor.fetchone()[0] == "03"
        finally:
            conn.close()

    def test_lottery_dimension_index(self, initialized_db):
        """验证 (lottery_type, label_dimension) 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO z_score_anomalies (lottery_type, label_dimension, label_value, number, number_type, direction, last_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("lotto", "star", "天蓬", "07", "red", "over", "2026-04-20"),
            )
            conn.commit()
            cursor.execute(
                "SELECT label_value FROM z_score_anomalies WHERE lottery_type = ? AND label_dimension = ?",
                ("lotto", "star"),
            )
            assert cursor.fetchone()[0] == "天蓬"
        finally:
            conn.close()


class TestSavedPredictionsTable:
    """测试 saved_predictions 表结构"""

    EXPECTED_COLUMNS = [
        "id", "date", "lottery_type", "qimen_data",
        "strategies", "stats", "saved_at",
    ]

    def test_all_columns_exist(self, initialized_db):
        """验证所有列存在（含id主键）"""
        actual_cols = _get_columns(initialized_db, "saved_predictions")
        for col in self.EXPECTED_COLUMNS:
            assert col in actual_cols, f"缺少列: {col}"

    def test_id_autoincrement(self, initialized_db):
        """验证 id 字段自增"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-30", "ssq", "{}", "[]", "{}", "2026-04-30T12:00:00"),
            )
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-05-01", "lotto", "{}", "[]", "{}", "2026-05-01T12:00:00"),
            )
            conn.commit()
            cursor.execute("SELECT id FROM saved_predictions ORDER BY id")
            ids = [row[0] for row in cursor.fetchall()]
            assert ids == [1, 2]
        finally:
            conn.close()

    def test_unique_constraint(self, initialized_db):
        """验证唯一约束 (date, lottery_type)"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-30", "ssq", "{}", "[]", "{}", "2026-04-30T12:00:00"),
            )
            conn.commit()
            with pytest.raises(sqlite3.IntegrityError):
                cursor.execute(
                    "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ("2026-04-30", "ssq", '{"dun_type":"阳遁"}', "[]", "{}", "2026-04-30T13:00:00"),
                )
            # 不同彩种可以插入
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-30", "lotto", "{}", "[]", "{}", "2026-04-30T12:00:00"),
            )
            conn.commit()
        finally:
            conn.close()

    def test_insert_and_query(self, initialized_db):
        """验证数据插入和查询"""
        import json
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            qimen = {"dun_type": "阳遁", "ju_number": 5, "yuan": "中元"}
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-30", "ssq", json.dumps(qimen), "[]", "{}", "2026-04-30T12:00:00"),
            )
            conn.commit()
            cursor.execute("SELECT qimen_data FROM saved_predictions WHERE date = '2026-04-30'")
            row = cursor.fetchone()
            parsed = json.loads(row[0])
            assert parsed["dun_type"] == "阳遁"
            assert parsed["ju_number"] == 5
        finally:
            conn.close()

    def test_date_lottery_index(self, initialized_db):
        """验证 (date DESC, lottery_type) 索引可用"""
        conn = sqlite3.connect(initialized_db)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-28", "ssq", "{}", "[]", "{}", "2026-04-28T12:00:00"),
            )
            cursor.execute(
                "INSERT INTO saved_predictions (date, lottery_type, qimen_data, strategies, stats, saved_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("2026-04-30", "ssq", "{}", "[]", "{}", "2026-04-30T12:00:00"),
            )
            conn.commit()
            cursor.execute(
                "SELECT date FROM saved_predictions ORDER BY date DESC"
            )
            dates = [row[0] for row in cursor.fetchall()]
            assert dates == ["2026-04-30", "2026-04-28"]
        finally:
            conn.close()
