"""端到端集成测试

验证三种运行模式的完整数据流，覆盖 tasks.md §9.2 全部交付项：
- 初始化模式完整流程测试（加载数据→排盘→统计→报告→图表）
- 单次查询模式完整流程测试（排盘→查询基线→号码生成→报告）
- 数据库完整性验证（qimen_labels行数 / statistics_baseline数据 / chi_square_results / z_score_anomalies）
- 报告文件完整性验证
- 数据流验证（按 design.md 三种模式数据流图验证）

设计依据: design.md §模块8 三种模式数据流图
需求依据: requirements.md §需求8 系统运行模式
任务依据: tasks.md §9.2 集成测试
"""

import json
import os
import sqlite3
import sys
import tempfile
import time

import pytest

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from main import mode_init, mode_query


# ============================================================
# 公共 fixture
# ============================================================

@pytest.fixture(scope="module")
def prod_db():
    """生产数据库路径"""
    return os.path.join(_PROJECT_ROOT, "caipiao.db")


@pytest.fixture(scope="module")
def config(prod_db):
    """测试用配置字典"""
    return {
        "database": {"path": prod_db},
        "output": {
            "dir": os.path.join(_PROJECT_ROOT, "output"),
            "charts_dir": os.path.join(_PROJECT_ROOT, "output", "charts"),
            "reports_dir": os.path.join(_PROJECT_ROOT, "output", "reports"),
        },
        "logging": {
            "level": "WARNING",
            "file": os.path.join(_PROJECT_ROOT, "logs", "test_integration.log"),
            "retention_days": 30,
        },
    }


def _db_table_count(db_path: str, table: str) -> int:
    """查询指定表行数"""
    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return count
    finally:
        conn.close()


def _db_table_exists(db_path: str, table: str) -> bool:
    """检查表是否存在"""
    conn = sqlite3.connect(db_path)
    try:
        result = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        return result is not None
    finally:
        conn.close()


def _find_latest_report(reports_dir: str, prefix: str) -> str | None:
    """查找最新生成的报告文件"""
    if not os.path.isdir(reports_dir):
        return None
    candidates = [
        os.path.join(reports_dir, f)
        for f in os.listdir(reports_dir)
        if f.startswith(prefix) and f.endswith(".md")
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return candidates[0]


# ============================================================
# §9.2 初始化模式完整流程测试
# ============================================================

@pytest.mark.slow
@pytest.mark.integration
class TestModeInitIntegration:
    """初始化模式端到端集成测试

    验证: 加载数据→排盘→统计→报告→图表 完整数据流
    依据: tasks.md §9.2 第1项
    """

    def test_mode_init_completes_without_error(self, config, prod_db):
        """初始化模式执行完成不崩溃"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在，跳过集成测试")
        mode_init(config)

    def test_qimen_labels_has_data(self, prod_db):
        """初始化后 qimen_labels 表有数据"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        count = _db_table_count(prod_db, "qimen_labels")
        assert count > 0, "qimen_labels 表无数据，初始化可能未完成排盘步骤"

    def test_statistics_baseline_has_data(self, prod_db):
        """初始化后 statistics_baseline 表有数据"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        if not _db_table_exists(prod_db, "statistics_baseline"):
            pytest.skip("statistics_baseline 表不存在")
        count = _db_table_count(prod_db, "statistics_baseline")
        assert count > 0, "statistics_baseline 表无数据，频次统计步骤可能未执行"

    def test_chi_square_results_has_data(self, prod_db):
        """初始化后 chi_square_results 表有数据"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        if not _db_table_exists(prod_db, "chi_square_results"):
            pytest.skip("chi_square_results 表不存在")
        count = _db_table_count(prod_db, "chi_square_results")
        assert count > 0, "chi_square_results 表无数据，卡方检验步骤可能未执行"

    def test_z_score_anomalies_has_data(self, prod_db):
        """初始化后 z_score_anomalies 表有数据"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        if not _db_table_exists(prod_db, "z_score_anomalies"):
            pytest.skip("z_score_anomalies 表不存在")
        count = _db_table_count(prod_db, "z_score_anomalies")
        assert count > 0, "z_score_anomalies 表无数据，Z-Score异常检测步骤可能未执行"

    def test_report_file_exists(self, config):
        """初始化后报告文件存在且非空"""
        reports_dir = config["output"]["reports_dir"]
        report_path = _find_latest_report(reports_dir, "ssq_report_")
        assert report_path is not None, "未找到双色球报告文件"
        content = open(report_path, encoding="utf-8").read()
        assert len(content) > 100, "报告文件内容过短，可能生成失败"

    def test_report_contains_required_sections(self, config):
        """报告包含7个必需章节标题"""
        reports_dir = config["output"]["reports_dir"]
        report_path = _find_latest_report(reports_dir, "ssq_report_")
        if report_path is None:
            pytest.skip("未找到报告文件")
        content = open(report_path, encoding="utf-8").read()
        required_sections = [
            "实验概述",
            "数据概况",
            "排盘标签分布",
            "卡方检验结果",
            "Z-Score 异常号码",
            "频次统计排名",
            "科学结论",
        ]
        for section in required_sections:
            assert section in content, f"报告缺少必需章节: {section}"

    def test_report_contains_disclaimer(self, config):
        """报告包含免责声明关键词"""
        reports_dir = config["output"]["reports_dir"]
        report_path = _find_latest_report(reports_dir, "ssq_report_")
        if report_path is None:
            pytest.skip("未找到报告文件")
        content = open(report_path, encoding="utf-8").read()
        assert "免责声明" in content, "报告缺少免责声明"
        assert "随机事件" in content, "免责声明缺少关键措辞"


# ============================================================
# §9.2 单次查询模式完整流程测试
# ============================================================

@pytest.mark.slow
@pytest.mark.integration
class TestModeQueryIntegration:
    """单次查询模式端到端集成测试

    验证: 排盘→查询基线→号码生成→报告 完整数据流
    依据: tasks.md §9.2 第3项
    """

    def test_mode_query_completes_without_error(self, config, prod_db):
        """单次查询模式执行完成不崩溃"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在，跳过集成测试")
        mode_query("2026-04-20", "ssq", config)

    def test_query_report_file_exists(self, config):
        """查询后报告文件存在且非空"""
        reports_dir = config["output"]["reports_dir"]
        report_path = _find_latest_report(reports_dir, "report_ssq_")
        assert report_path is not None, "未找到查询报告文件"
        content = open(report_path, encoding="utf-8").read()
        assert len(content) > 100, "查询报告内容过短"


# ============================================================
# §9.2 数据库完整性验证
# ============================================================

@pytest.mark.slow
@pytest.mark.integration
class TestDbIntegrity:
    """数据库完整性端到端验证

    验证: qimen_labels行数 / statistics_baseline数据 / chi_square_results / z_score_anomalies
    依据: tasks.md §9.2 第4项
    """

    def test_statistics_baseline_json_fields_parseable(self, prod_db):
        """statistics_baseline 表的 frequency_data 和 z_score_data JSON字段可正确解析"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        conn = sqlite3.connect(prod_db)
        try:
            rows = conn.execute(
                "SELECT frequency_data, z_score_data FROM statistics_baseline "
                "WHERE frequency_data IS NOT NULL LIMIT 5"
            ).fetchall()
            for freq_json, z_json in rows:
                if freq_json:
                    parsed = json.loads(freq_json)
                    assert isinstance(parsed, dict), f"frequency_data 不是有效JSON字典: {type(parsed)}"
                if z_json:
                    parsed = json.loads(z_json)
                    assert isinstance(parsed, dict), f"z_score_data 不是有效JSON字典: {type(parsed)}"
        finally:
            conn.close()

    def test_chi_square_results_values_reasonable(self, prod_db):
        """chi_square_results 表的 p_adjusted 和 cramers_v 字段值合理"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        conn = sqlite3.connect(prod_db)
        try:
            rows = conn.execute(
                "SELECT p_adjusted, cramers_v FROM chi_square_results "
                "WHERE p_adjusted IS NOT NULL LIMIT 10"
            ).fetchall()
            for p_adj, cramers_v in rows:
                assert 0 <= p_adj <= 1.0, f"p_adjusted 超出合理范围: {p_adj}"
                assert 0 <= cramers_v <= 1.0, f"cramers_v 超出合理范围: {cramers_v}"
        finally:
            conn.close()

    def test_z_score_anomalies_direction_valid(self, prod_db):
        """z_score_anomalies 表的 direction 字段仅为 over/under"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        conn = sqlite3.connect(prod_db)
        try:
            invalid = conn.execute(
                "SELECT COUNT(*) FROM z_score_anomalies "
                "WHERE direction NOT IN ('over', 'under')"
            ).fetchone()[0]
            assert invalid == 0, f"z_score_anomalies 存在 {invalid} 条 direction 非法记录"
        finally:
            conn.close()


# ============================================================
# §9.2 数据流验证
# ============================================================

@pytest.mark.slow
@pytest.mark.integration
class TestDataFlow:
    """数据流验证（按 design.md 三种模式数据流图验证）

    验证: 五层架构间数据流转正确性
    依据: tasks.md §9.2 第6项
    """

    def test_qimen_chart_output_consumable_by_label_generator(self, prod_db):
        """排盘引擎输出格式可被标签生成模块正确消费"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        from qimen.qimen_engine import generate_qimen_chart
        from datetime import datetime

        chart = generate_qimen_chart(datetime(2026, 4, 20, 21, 15))

        # 验证排盘输出包含标签生成所需的关键字段
        required_keys = [
            "dun_type", "ju_number", "solar_term", "yuan", "xun_shou",
            "day_gan", "day_zhi", "earth_plate", "star_plate",
            "door_plate", "god_plate",
        ]
        for key in required_keys:
            assert key in chart, f"排盘输出缺少标签生成所需字段: {key}"

        # 验证九宫数据结构为 dict[int, str]
        # 地盘和天盘覆盖9宫(1-9)；人盘(八门)和神盘(八神)仅覆盖8宫（中宫5无门无神）
        for plate_name in ["earth_plate", "star_plate"]:
            plate = chart[plate_name]
            assert isinstance(plate, dict), f"{plate_name} 不是字典类型"
            for palace in range(1, 10):
                assert palace in plate, f"{plate_name} 缺少宫位 {palace}"

        for plate_name in ["door_plate", "god_plate"]:
            plate = chart[plate_name]
            assert isinstance(plate, dict), f"{plate_name} 不是字典类型"
            assert len(plate) == 8, f"{plate_name} 应有8个宫位（中宫无门/神），实际 {len(plate)}"

    def test_label_db_write_read_roundtrip(self, prod_db):
        """排盘输出→标签生成→DB写入→DB读取的往返一致性"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        conn = sqlite3.connect(prod_db)
        try:
            # 验证 qimen_labels 中有数据且关键字段非空
            row = conn.execute(
                "SELECT draw_date, lottery_type, dun_type, ju_number, dun_ju, solar_term "
                "FROM qimen_labels LIMIT 1"
            ).fetchone()
            assert row is not None, "qimen_labels 表无数据"
            draw_date, lt, dun_type, ju_number, dun_ju, solar_term = row
            assert draw_date, "draw_date 为空"
            assert lt in ("ssq", "lotto"), f"lottery_type 值异常: {lt}"
            assert dun_type in ("阳遁", "阴遁"), f"dun_type 值异常: {dun_type}"
            assert 1 <= ju_number <= 9, f"ju_number 超出范围: {ju_number}"
            assert dun_ju, "dun_ju 为空"
            assert solar_term, "solar_term 为空"
        finally:
            conn.close()

    def test_baseline_format_consumable_by_number_generator(self, prod_db):
        """号码生成器依赖的基线数据格式与 load_statistics_baseline() 返回格式一致"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        from analysis.incremental_update import load_statistics_baseline

        baseline = load_statistics_baseline("ssq", prod_db)

        # 验证基线数据结构
        assert hasattr(baseline, "lottery_type")
        assert hasattr(baseline, "total_records")
        assert hasattr(baseline, "frequencies")
        assert hasattr(baseline, "z_scores")
        assert hasattr(baseline, "chi_square_results")
        assert hasattr(baseline, "anomalies")

        # 验证 frequencies 结构: {label_dimension: {label_value: {number: count}}}
        if baseline.frequencies:
            for dim, dim_data in baseline.frequencies.items():
                assert isinstance(dim_data, dict), f"frequencies[{dim}] 不是字典"
                for label_val, num_counts in dim_data.items():
                    assert isinstance(num_counts, dict), f"frequencies[{dim}][{label_val}] 不是字典"

        # 验证 anomalies 结构: list[dict] 且含关键字段
        if baseline.anomalies:
            for a in baseline.anomalies[:5]:
                assert "number" in a, "anomaly 缺少 number 字段"
                assert "z_score" in a, "anomaly 缺少 z_score 字段"
                assert "direction" in a, "anomaly 缺少 direction 字段"

    def test_chi_square_output_consumable_by_report(self, prod_db):
        """统计层输出→报告层输入的格式兼容性"""
        if not os.path.exists(prod_db):
            pytest.skip("生产数据库不存在")
        conn = sqlite3.connect(prod_db)
        try:
            row = conn.execute(
                "SELECT lottery_type, label_dimension, mapping_scheme, "
                "chi2, df, p_value, p_adjusted, significant, cramers_v "
                "FROM chi_square_results LIMIT 1"
            ).fetchone()
            if row is None:
                pytest.skip("chi_square_results 无数据")
            lt, dim, scheme, chi2, df, p_value, p_adj, sig, cramers_v = row
            # 验证报告生成所需字段均存在且类型正确
            assert isinstance(chi2, (int, float)), f"chi2 类型异常: {type(chi2)}"
            assert isinstance(df, int), f"df 类型异常: {type(df)}"
            assert isinstance(p_value, float), f"p_value 类型异常: {type(p_value)}"
            assert isinstance(p_adj, float), f"p_adjusted 类型异常: {type(p_adj)}"
            assert isinstance(sig, int), f"significant 类型异常: {type(sig)}"
            assert isinstance(cramers_v, float), f"cramers_v 类型异常: {type(cramers_v)}"
        finally:
            conn.close()
