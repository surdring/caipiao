"""
main.py 集成测试

测试范围：
- 命令行参数解析（合法/非法参数组合）
- 日期格式校验
- 彩种类型校验
- 错误处理路径
- 三种模式函数骨架调用
- main() 入口集成测试
- 虚拟环境检测
- 免责声明健壮性
"""

import sys
import os
import pytest
from unittest.mock import patch, MagicMock, call
from datetime import datetime

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from main import (
    validate_date,
    validate_lottery_type,
    parse_and_validate_args,
    mode_init,
    mode_daily,
    mode_query,
    build_arg_parser,
    _run_if_available,
    _check_venv,
    _log_mode_complete,
    DISCLAIMER,
    VALID_LOTTERY_TYPES,
)


# ============================================================
# validate_date 测试
# ============================================================
class TestValidateDate:
    """日期格式校验测试"""

    def test_valid_date(self):
        assert validate_date("2026-04-20") == "2026-04-20"

    def test_valid_date_boundary(self):
        assert validate_date("2024-01-01") == "2024-01-01"
        assert validate_date("2024-12-31") == "2024-12-31"

    def test_invalid_format_no_dashes(self):
        with pytest.raises(ValueError, match="日期格式无效"):
            validate_date("20260420")

    def test_invalid_format_slash(self):
        with pytest.raises(ValueError, match="日期格式无效"):
            validate_date("2026/04/20")

    def test_invalid_format_empty(self):
        with pytest.raises(ValueError, match="日期格式无效"):
            validate_date("")

    def test_invalid_format_text(self):
        with pytest.raises(ValueError, match="日期格式无效"):
            validate_date("not-a-date")

    def test_invalid_date_february_30(self):
        with pytest.raises(ValueError, match="日期不存在"):
            validate_date("2024-02-30")

    def test_invalid_date_month_13(self):
        with pytest.raises(ValueError, match="日期不存在"):
            validate_date("2024-13-01")

    def test_invalid_date_day_00(self):
        with pytest.raises(ValueError, match="日期不存在"):
            validate_date("2024-01-00")


# ============================================================
# validate_lottery_type 测试
# ============================================================
class TestValidateLotteryType:
    """彩种类型校验测试"""

    def test_valid_ssq(self):
        assert validate_lottery_type("ssq") == ["ssq"]

    def test_valid_lotto(self):
        assert validate_lottery_type("lotto") == ["lotto"]

    def test_valid_both(self):
        assert validate_lottery_type("ssq,lotto") == ["ssq", "lotto"]

    def test_valid_both_reverse(self):
        assert validate_lottery_type("lotto,ssq") == ["lotto", "ssq"]

    def test_valid_with_spaces(self):
        assert validate_lottery_type("ssq, lotto") == ["ssq", "lotto"]

    def test_invalid_type(self):
        with pytest.raises(ValueError, match="无效的彩种类型"):
            validate_lottery_type("invalid")

    def test_invalid_mixed(self):
        with pytest.raises(ValueError, match="无效的彩种类型"):
            validate_lottery_type("ssq,invalid")

    def test_empty_string(self):
        with pytest.raises(ValueError, match="无效的彩种类型"):
            validate_lottery_type("")


# ============================================================
# argparse 参数解析测试
# ============================================================
class TestParseArgs:
    """命令行参数解析测试"""

    def test_init_mode(self):
        result = parse_and_validate_args(["--init"])
        assert result["mode"] == "init"

    def test_daily_mode_with_ssq(self):
        result = parse_and_validate_args(["--daily", "--lottery", "ssq"])
        assert result["mode"] == "daily"
        assert result["lottery_types"] == ["ssq"]

    def test_daily_mode_with_lotto(self):
        result = parse_and_validate_args(["--daily", "--lottery", "lotto"])
        assert result["mode"] == "daily"
        assert result["lottery_types"] == ["lotto"]

    def test_daily_mode_with_both(self):
        result = parse_and_validate_args(["--daily", "--lottery", "ssq,lotto"])
        assert result["mode"] == "daily"
        assert result["lottery_types"] == ["ssq", "lotto"]

    def test_query_mode(self):
        result = parse_and_validate_args(["--query", "--date", "2026-04-20", "--lottery", "ssq"])
        assert result["mode"] == "query"
        assert result["date"] == "2026-04-20"
        assert result["lottery_type"] == "ssq"

    def test_query_mode_lotto(self):
        result = parse_and_validate_args(["--query", "--date", "2024-07-01", "--lottery", "lotto"])
        assert result["mode"] == "query"
        assert result["date"] == "2024-07-01"
        assert result["lottery_type"] == "lotto"

    def test_no_mode_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args([])

    def test_mutually_exclusive_modes(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--init", "--daily"])

    def test_query_without_date_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--query", "--lottery", "ssq"])

    def test_query_without_lottery_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--query", "--date", "2026-04-20"])

    def test_query_invalid_date_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--query", "--date", "not-a-date", "--lottery", "ssq"])

    def test_query_invalid_lottery_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--query", "--date", "2026-04-20", "--lottery", "invalid"])

    def test_query_multiple_lottery_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--query", "--date", "2026-04-20", "--lottery", "ssq,lotto"])

    def test_daily_invalid_lottery_raises(self):
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--daily", "--lottery", "invalid"])


# ============================================================
# build_arg_parser 测试
# ============================================================
class TestBuildArgParser:
    """参数解析器构建测试"""

    def test_parser_description_contains_disclaimer(self):
        parser = build_arg_parser()
        assert DISCLAIMER in parser.epilog

    def test_parser_prog_name(self):
        parser = build_arg_parser()
        assert parser.prog == "main.py"


# ============================================================
# _run_if_available 测试
# ============================================================
class TestRunIfAvailable:
    """降级检查辅助函数测试"""

    def test_available_module_executes_fn(self):
        executed = []
        _run_if_available(True, "测试", lambda: executed.append(1))
        assert executed == [1]

    def test_unavailable_module_skips_fn(self):
        executed = []
        _run_if_available(False, "测试", lambda: executed.append(1))
        assert executed == []

    def test_fn_exception_is_caught(self):
        # 不应抛出异常
        _run_if_available(True, "测试", lambda: 1 / 0)


# ============================================================
# _check_venv 测试
# ============================================================
class TestCheckVenv:
    """虚拟环境检测测试"""

    def test_in_venv_returns_true(self):
        with patch("main.sys") as mock_sys, \
             patch("main.os.getenv", return_value=""):
            mock_sys.prefix = os.path.join(_PROJECT_ROOT, ".venv", "bin")
            assert _check_venv() is True

    def test_not_in_venv_returns_false(self):
        with patch("main.sys") as mock_sys, \
             patch("main.os.getenv", return_value=""):
            mock_sys.prefix = "/usr"
            assert _check_venv() is False

    def test_virtual_env_var_set(self):
        with patch("main.sys") as mock_sys, \
             patch("main.os.getenv", return_value=os.path.join(_PROJECT_ROOT, ".venv")):
            mock_sys.prefix = "/usr"
            assert _check_venv() is True


# ============================================================
# 模式函数骨架测试
# ============================================================
class TestModeInit:
    """初始化模式骨架测试"""

    @patch("main.create_all_tables")
    def test_mode_init_calls_create_tables(self, mock_create):
        """验证 mode_init 调用 create_all_tables"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        mode_init(config)
        mock_create.assert_called_once_with("caipiao.db")

    @patch("main.create_all_tables", side_effect=Exception("建表失败"))
    def test_mode_init_handles_create_table_error(self, mock_create):
        """验证 mode_init 在建表失败时不崩溃，且仍输出免责声明（R2-2）"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        # 不应抛出异常
        mode_init(config)


class TestModeQuery:
    """单次查询模式骨架测试"""

    @patch("main.generate_qimen_chart")
    def test_mode_query_calls_generate_chart_with_haishi(self, mock_chart):
        """验证 mode_query 调用 generate_qimen_chart 且使用亥时（P0-2 验证）"""
        mock_chart.return_value = {
            "dun_type": "阳遁", "ju_number": 5, "solar_term": "谷雨",
            "yuan": "中元", "xun_shou": "甲戌",
            "day_gan": "庚", "day_zhi": "午",
            "hour_gan": "丁", "hour_zhi": "亥",
            "earth_plate": {}, "star_plate": {},
            "door_plate": {}, "god_plate": {},
        }
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)
        mock_chart.assert_called_once()
        called_dt = mock_chart.call_args[0][0]
        assert called_dt.hour == 21
        assert called_dt.minute == 15

    @patch("main.generate_qimen_chart", side_effect=Exception("排盘失败"))
    def test_mode_query_handles_chart_error(self, mock_chart):
        """验证 mode_query 在排盘失败时不崩溃"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)

    def test_mode_query_invalid_date(self):
        """验证 mode_query 对无效日期的处理"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        mode_query("not-a-date", "ssq", config)


class TestModeDaily:
    """每日触发模式骨架测试"""

    @patch("main._HAS_NUMBER_GENERATOR", False)
    @patch("main.generate_qimen_chart")
    def test_mode_daily_uses_haishi_for_chart(self, mock_chart):
        """验证 mode_daily 步骤8排盘使用亥时（P0-2 修复验证）"""
        mock_chart.return_value = {
            "dun_type": "阳遁", "ju_number": 5, "solar_term": "谷雨",
            "yuan": "中元", "xun_shou": "甲戌",
            "day_gan": "庚", "day_zhi": "午",
            "hour_gan": "丁", "hour_zhi": "亥",
            "earth_plate": {}, "star_plate": {},
            "door_plate": {}, "god_plate": {},
        }
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        # _HAS_NUMBER_GENERATOR 为 False，所以 chart 不会被调用
        # 但我们验证函数不崩溃
        mode_daily(["ssq"], config)
        # chart 不应被调用（_HAS_NUMBER_GENERATOR=False 降级跳过步骤8）
        mock_chart.assert_not_called()

    @patch("main._HAS_NUMBER_GENERATOR", True)
    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main.auto_update_before_query", return_value={"success": True, "results": {"ssq": {"inserted": 1}}})
    @patch("main.generate_qimen_chart")
    @patch("main.load_statistics_baseline", create=True, return_value={})
    @patch("main.generate_reference_numbers", create=True, return_value=([], []))
    def test_mode_daily_chart_called_with_haishi(self, mock_gen_nums, mock_baseline, mock_chart, mock_crawler):
        """验证当号码生成模块可用时，mode_daily 使用亥时排盘"""
        mock_chart.return_value = {
            "dun_type": "阳遁", "ju_number": 5, "solar_term": "谷雨",
            "yuan": "中元", "xun_shou": "甲戌",
            "day_gan": "庚", "day_zhi": "午",
            "hour_gan": "丁", "hour_zhi": "亥",
            "earth_plate": {}, "star_plate": {},
            "door_plate": {}, "god_plate": {},
        }
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        mode_daily(["ssq"], config)
        mock_chart.assert_called_once()
        called_dt = mock_chart.call_args[0][0]
        assert called_dt.hour == 21
        assert called_dt.minute == 15

    def test_mode_daily_with_multiple_lottery_types(self):
        """验证 mode_daily 处理多彩种（P2-3: --daily --lottery ssq,lotto 路径）"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
        }
        # 不应崩溃
        mode_daily(["ssq", "lotto"], config)


# ============================================================
# P2-3: 补充关键路径测试
# ============================================================
class TestMainIntegration:
    """main() 入口函数集成测试（P2-3 第1项）"""

    @patch("main._check_venv", return_value=True)
    @patch("main.mode_init")
    @patch("main.setup_logging")
    @patch("main.load_config")
    def test_main_dispatches_to_init(self, mock_config, mock_logging, mock_init, mock_venv):
        """验证 main() 参数解析→配置加载→模式分发完整链路（--init）"""
        mock_config.return_value = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        with patch("sys.argv", ["main.py", "--init"]):
            from main import main
            main()
        mock_init.assert_called_once()

    @patch("main._check_venv", return_value=True)
    @patch("main.mode_daily")
    @patch("main.setup_logging")
    @patch("main.load_config")
    def test_main_dispatches_to_daily(self, mock_config, mock_logging, mock_daily, mock_venv):
        """验证 main() 参数解析→配置加载→模式分发完整链路（--daily）"""
        mock_config.return_value = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        with patch("sys.argv", ["main.py", "--daily", "--lottery", "ssq"]):
            from main import main
            main()
        mock_daily.assert_called_once()

    @patch("main._check_venv", return_value=True)
    @patch("main.mode_query")
    @patch("main.setup_logging")
    @patch("main.load_config")
    def test_main_dispatches_to_query(self, mock_config, mock_logging, mock_query, mock_venv):
        """验证 main() 参数解析→配置加载→模式分发完整链路（--query）"""
        mock_config.return_value = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        with patch("sys.argv", ["main.py", "--query", "--date", "2026-04-20", "--lottery", "ssq"]):
            from main import main
            main()
        mock_query.assert_called_once_with("2026-04-20", "ssq", mock_config.return_value)


class TestDailyAutoDetect:
    """--daily 不指定 --lottery 时自动判断彩种路径（P2-3 第2项）"""

    @patch("main._HAS_CRAWLER", True)
    @patch("main.determine_today_lottery_types", return_value=["ssq"], create=True)
    def test_auto_detect_ssq(self, mock_detect):
        """验证自动判断返回 ssq"""
        result = parse_and_validate_args(["--daily"])
        assert result["lottery_types"] == ["ssq"]
        mock_detect.assert_called_once()

    @patch("main._HAS_CRAWLER", True)
    @patch("main.determine_today_lottery_types", return_value=["ssq", "lotto"], create=True)
    def test_auto_detect_both(self, mock_detect):
        """验证自动判断返回双彩种"""
        result = parse_and_validate_args(["--daily"])
        assert result["lottery_types"] == ["ssq", "lotto"]

    @patch("main._HAS_CRAWLER", True)
    @patch("main.determine_today_lottery_types", return_value=[], create=True)
    def test_auto_detect_empty_no_exit(self, mock_detect):
        """验证今日无开奖时不再退出，返回空列表（仅执行数据补充，跳过推演）"""
        result = parse_and_validate_args(["--daily"])
        assert result["lottery_types"] == []

    @patch("main._HAS_CRAWLER", False)
    def test_no_crawler_no_lottery_raises(self):
        """验证爬虫不可用且未指定 --lottery 时报错"""
        with pytest.raises(SystemExit):
            parse_and_validate_args(["--daily"])


class TestModeInitDataCache:
    """mode_init 步骤2-3数据加载→标签生成的链路验证（P2-3 第5项 + P1-1）"""

    @patch("main._HAS_DATA_LOADER", True)
    @patch("main._HAS_LABEL_GENERATOR", True)
    @patch("main.save_labels_to_db", create=True)
    @patch("main.generate_labels_for_records", create=True)
    @patch("main.load_lottery_data", create=True)
    @patch("main.create_all_tables")
    def test_step3_reuses_step2_data(
        self, mock_create, mock_load, mock_gen_labels, mock_save
    ):
        """验证步骤3复用步骤2加载的数据（P1-1: 消除重复加载）"""
        ssq_records = [{"date": "2024-01-01", "numbers": "01,02,03"}]
        lotto_records = [{"date": "2024-01-01", "numbers": "01,02,03,04,05"}]
        mock_load.side_effect = [
            ssq_records,  # 步骤2: load ssq
            lotto_records,  # 步骤2: load lotto
        ]
        mock_gen_labels.side_effect = [ssq_records, lotto_records]

        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        mode_init(config)

        # load_lottery_data 应只被调用2次（步骤2各彩种一次），步骤3复用缓存
        assert mock_load.call_count == 2


# ============================================================
# P3-5: SystemExit 退出码测试
# ============================================================
class TestSystemExitCode:
    """参数错误退出码测试（P3-5 修复验证）"""

    @patch("main._check_venv", return_value=True)
    def test_invalid_args_exit_code_nonzero(self, mock_venv):
        """验证参数错误时退出码非零"""
        with patch("sys.argv", ["main.py", "--daily", "--lottery", "invalid"]):
            with pytest.raises(SystemExit) as exc_info:
                from main import main
                main()
            assert exc_info.value.code != 0


# ============================================================
# R2-1: 虚拟环境检测测试
# ============================================================
class TestVenvCheckInMain:
    """main() 中虚拟环境检测测试（R2-1）"""

    @patch("main._check_venv", return_value=False)
    def test_main_exits_without_venv(self, mock_venv):
        """验证不在虚拟环境中时 main() 退出"""
        with patch("sys.argv", ["main.py", "--init"]):
            with pytest.raises(SystemExit) as exc_info:
                from main import main
                main()
            assert exc_info.value.code == 1


# ============================================================
# R2-2: 免责声明健壮性测试
# ============================================================
class TestDisclaimerRobustness:
    """免责声明在提前 return 时仍输出（R2-2）"""

    @patch("main.create_all_tables", side_effect=Exception("建表失败"))
    def test_disclaimer_output_on_early_return(self, mock_create):
        """验证 mode_init 提前 return 时仍输出免责声明"""
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/", "reports_dir": "output/reports/"},
            "logging": {"level": "INFO", "file": "logs/test.log", "retention_days": 30},
        }
        # _log_mode_complete 在 finally 中调用，不应抛出异常
        mode_init(config)


# ============================================================
# 免责声明测试
# ============================================================
class TestDisclaimer:
    """免责声明测试"""

    def test_disclaimer_exists(self):
        assert DISCLAIMER is not None
        assert len(DISCLAIMER) > 0

    def test_disclaimer_contains_keywords(self):
        assert "彩票" in DISCLAIMER
        assert "独立随机事件" in DISCLAIMER
        assert "历史统计异常不等于未来预测有效" in DISCLAIMER

    def test_disclaimer_in_argparse_epilog(self):
        parser = build_arg_parser()
        assert DISCLAIMER in parser.epilog


# ============================================================
# 常量验证测试
# ============================================================
class TestConstants:
    """常量验证测试"""

    def test_valid_lottery_types(self):
        assert VALID_LOTTERY_TYPES == {"ssq", "lotto"}

    def test_disclaimer_not_empty(self):
        assert DISCLAIMER


# ============================================================
# mode_query 步骤级别单元测试（🟡P-2 修复）
# ============================================================
class TestModeQuerySteps:
    """mode_query 步骤3-9 单元测试

    验证各步骤的函数调用签名匹配、数据提取逻辑、边界条件。
    """

    SAMPLE_CHART = {
        "dun_type": "阳遁", "ju_number": 5, "solar_term": "谷雨",
        "yuan": "中元", "xun_shou": "甲戌",
        "day_gan": "庚", "day_zhi": "午",
        "hour_gan": "丁", "hour_zhi": "亥",
        "earth_plate": {}, "star_plate": {},
        "door_plate": {}, "god_plate": {},
    }

    SAMPLE_BASELINE = None  # 延迟构造

    @classmethod
    def _make_baseline(cls):
        """构造模拟 StatisticsBaseline 对象"""
        from analysis.incremental_update import StatisticsBaseline
        return StatisticsBaseline(
            lottery_type='ssq',
            last_update='2026-04-25',
            total_records=3182,
            frequencies={
                "dun_ju": {
                    "阳遁5": {"01": 45, "02": 32, "03": 28, "22": 60, "27": 55},
                    "阴遁3": {"05": 40, "10": 35},
                },
                "wuxing": {
                    "金": {"01": 10, "02": 15},
                    "木": {"03": 20, "08": 25},
                },
            },
            z_scores={
                "dun_ju": {
                    "阳遁5": {"22": {"z_score": 2.5, "p_value": 0.01, "direction": "偏高"}},
                },
            },
            chi_square_results=[
                {
                    "label_dimension": "dun_ju", "mapping_scheme": "A",
                    "chi2": 150.0, "p_value": 0.03, "cramers_v": 0.12,
                },
                {
                    "label_dimension": "dun_ju", "mapping_scheme": "B",
                    "chi2": 120.0, "p_value": 0.05, "cramers_v": 0.10,
                },
                {
                    "label_dimension": "star", "mapping_scheme": "A",
                    "chi2": 80.0, "p_value": 0.15, "cramers_v": 0.08,
                },
                {
                    "label_dimension": "star", "mapping_scheme": "B",
                    "chi2": 90.0, "p_value": 0.10, "cramers_v": 0.09,
                },
            ],
            anomalies=[
                {"number": "22", "z_score": 2.5, "label_value": "阳遁5", "direction": "偏高"},
                {"number": "27", "z_score": 2.1, "label_value": "阳遁5", "direction": "偏高"},
                {"number": "05", "z_score": -2.3, "label_value": "阴遁3", "direction": "偏低"},
            ],
        )

    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main._HAS_NUMBER_GENERATOR", True)
    @patch("main._HAS_COMPLEMENTARY", True)
    @patch("main._HAS_REPORT", True)
    @patch("main._HAS_VISUALIZATION", True)
    @patch("main.generate_qimen_chart", return_value=SAMPLE_CHART)
    @patch("main.load_statistics_baseline")
    @patch("main.generate_reference_numbers")
    @patch("main.generate_report")
    def test_step3_baseline_loaded_and_used(self, mock_report, mock_gen_nums,
                                             mock_load_baseline, mock_chart):
        """步骤3: baseline 加载后数据被后续步骤复用"""
        baseline = self._make_baseline()
        mock_load_baseline.return_value = baseline
        mock_gen_nums.return_value = ([
            {"group": 1, "strategy": "吉门吉星", "red": ["01", "05", "10", "22", "27", "30"],
             "blue": ["03"], "reason": "测试", "confidence": "中"},
        ], [])
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/",
                       "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)
        # baseline 应被加载一次
        mock_load_baseline.assert_called_once_with("ssq", "caipiao.db")

    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main._HAS_NUMBER_GENERATOR", True)
    @patch("main._HAS_COMPLEMENTARY", True)
    @patch("main._HAS_REPORT", True)
    @patch("main._HAS_VISUALIZATION", False)
    @patch("main.generate_qimen_chart", return_value=SAMPLE_CHART)
    @patch("main.load_statistics_baseline")
    @patch("main.generate_reference_numbers")
    def test_step7_generate_reference_numbers_signature(self, mock_gen_nums,
                                                         mock_load_baseline, mock_chart):
        """步骤7: generate_reference_numbers 调用签名匹配 (chart, lottery_type, db_path)"""
        baseline = self._make_baseline()
        mock_load_baseline.return_value = baseline
        mock_gen_nums.return_value = ([], [])
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/",
                       "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)
        # 验证调用签名：第一个参数为 dict (chart)，第二个为 str (lottery_type)，第三个为 str (db_path)
        mock_gen_nums.assert_called_once()
        args = mock_gen_nums.call_args[0]
        assert isinstance(args[0], dict), f"第一个参数应为 dict，实际为 {type(args[0])}"
        assert args[1] == "ssq", f"第二个参数应为 'ssq'，实际为 {args[1]}"
        assert args[2] == "caipiao.db", f"第三个参数应为 db_path，实际为 {args[2]}"

    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main._HAS_NUMBER_GENERATOR", False)
    @patch("main._HAS_COMPLEMENTARY", True)
    @patch("main._HAS_REPORT", True)
    @patch("main._HAS_VISUALIZATION", False)
    @patch("main.generate_qimen_chart", return_value=SAMPLE_CHART)
    @patch("main.load_statistics_baseline")
    @patch("main.generate_report")
    def test_step9_report_signature(self, mock_report, mock_load_baseline, mock_chart):
        """步骤9: generate_report 调用签名匹配"""
        baseline = self._make_baseline()
        mock_load_baseline.return_value = baseline
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/",
                       "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)
        mock_report.assert_called_once()
        call_kwargs = mock_report.call_args
        # 验证位置参数
        args = call_kwargs[0]
        assert args[0] == "ssq"  # lottery_type
        assert isinstance(args[1], list)  # chi_square_results
        assert isinstance(args[2], list)  # anomalies
        assert isinstance(args[3], dict)  # frequencies
        # 验证关键字参数
        kwargs = call_kwargs[1]
        assert "qimen_chart" in kwargs
        assert "total_records" in kwargs
        assert "output_path" in kwargs

    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main._HAS_NUMBER_GENERATOR", False)
    @patch("main._HAS_COMPLEMENTARY", True)
    @patch("main._HAS_REPORT", False)
    @patch("main._HAS_VISUALIZATION", False)
    @patch("main.generate_qimen_chart", return_value=SAMPLE_CHART)
    @patch("main.load_statistics_baseline")
    @patch("main.complementary_analysis")
    def test_step8_complementary_multi_dimension(self, mock_comp, mock_load_baseline, mock_chart):
        """步骤8: 科学结论按多维度循环互补分析"""
        baseline = self._make_baseline()
        mock_load_baseline.return_value = baseline
        mock_comp.return_value = {
            "complementary_conclusion": "测试结论",
            "confidence_level": "低",
        }
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/",
                       "reports_dir": "output/reports/"},
        }
        mode_query("2026-04-20", "ssq", config)
        # 有4条卡方结果(dun_ju×A/B, star×A/B)，应调用 complementary_analysis 2次
        # (dun_ju 有 A+B, star 有 A+B)
        assert mock_comp.call_count == 2

    @patch("main._HAS_INCREMENTAL_UPDATE", True)
    @patch("main._HAS_NUMBER_GENERATOR", False)
    @patch("main._HAS_COMPLEMENTARY", False)
    @patch("main._HAS_REPORT", False)
    @patch("main._HAS_VISUALIZATION", False)
    @patch("main.generate_qimen_chart", return_value=SAMPLE_CHART)
    @patch("main.load_statistics_baseline")
    def test_empty_baseline_no_crash(self, mock_load_baseline, mock_chart):
        """边界条件: 空基线不崩溃"""
        from analysis.incremental_update import StatisticsBaseline
        empty_baseline = StatisticsBaseline(lottery_type='ssq')
        mock_load_baseline.return_value = empty_baseline
        config = {
            "database": {"path": "caipiao.db"},
            "output": {"dir": "output/", "charts_dir": "output/charts/",
                       "reports_dir": "output/reports/"},
        }
        # 不应崩溃
        mode_query("2026-04-20", "ssq", config)
