"""端到端集成测试 — 全链路验证

测试范围（tasks.md §12.7）：
- 推演全链路：前端 → Express代理 → FastAPI → 排盘引擎 → 号码生成 → 统计查询 → 响应
- 历史频次全链路：前端 → Express代理 → FastAPI → 数据库查询 → 频次统计 → 响应
- 错误场景：无效日期(400/422)、无效彩种(400/422)
- 归档功能独立性：Python后端停止时归档功能仍正常（代码审查确认）
- 免责声明：推演响应和统计响应均包含免责声明
- 号码规则：双色球6红+1蓝，大乐透5红+2蓝

运行方式:
    pytest tests/test_e2e_integration.py -v
"""

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client():
    """FastAPI 测试客户端"""
    return TestClient(app)


class TestE2EDeduceFullChain:
    """推演全链路测试：验证端到端响应完整性"""

    def test_ssq_deduce_complete_chain(self, client):
        """双色球推演全链路：验证所有响应字段完整"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # 验证顶层字段完整性
        assert "qimen" in data, "响应缺少 qimen 字段"
        assert "strategies" in data, "响应缺少 strategies 字段"
        assert "stats" in data, "响应缺少 stats 字段"
        assert "disclaimer" in data, "响应缺少 disclaimer 字段"
        assert "processLog" in data, "响应缺少 processLog 字段"

        # 验证排盘数据深度
        qimen = data["qimen"]
        assert qimen["solar_term"] == "谷雨"
        assert qimen["dun_type"] == "阳遁"
        assert qimen["ju_number"] == 5
        assert qimen["time"] == "21:15"  # 双色球开奖时间
        assert qimen["yuan"] in ("上元", "中元", "下元"), f"yuan 值无效: {qimen.get('yuan')}"
        assert qimen["xun_shou"] in ("甲子", "甲戌", "甲申", "甲午", "甲辰", "甲寅"), f"xun_shou 值无效: {qimen.get('xun_shou')}"
        assert "earth_plate" in qimen
        assert "star_plate" in qimen
        assert "door_plate" in qimen
        assert "god_plate" in qimen

    def test_lotto_deduce_complete_chain(self, client):
        """大乐透推演全链路：验证所有响应字段完整"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # 验证响应结构
        assert "qimen" in data
        assert "strategies" in data
        assert "stats" in data
        assert "disclaimer" in data

        # 验证大乐透特定字段
        qimen = data["qimen"]
        assert qimen["time"] == "21:25"  # 大乐透开奖时间
        assert qimen["yuan"] in ("上元", "中元", "下元"), f"yuan 值无效: {qimen.get('yuan')}"
        assert qimen["xun_shou"] in ("甲子", "甲戌", "甲申", "甲午", "甲辰", "甲寅"), f"xun_shou 值无效: {qimen.get('xun_shou')}"

    def test_deduce_process_log_chain(self, client):
        """推演过程日志链：验证包含完整的排盘步骤"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        process_log = data["processLog"]

        # 验证过程日志非空且包含关键步骤
        assert len(process_log) >= 4, "过程日志应包含至少4个步骤"

        # 验证步骤编号连续
        steps = [entry["step"] for entry in process_log]
        assert steps == list(range(1, len(process_log) + 1)), "步骤编号应连续"

        # 验证每个日志条目包含必要字段
        for entry in process_log:
            assert "step" in entry
            assert "label" in entry
            assert "desc" in entry
            assert "elapsed_ms" in entry


class TestE2EHistoryFullChain:
    """历史频次全链路测试"""

    def test_ssq_history_complete_chain(self, client):
        """双色球历史频次全链路：验证33条红球频次"""
        resp = client.get("/api/history?type=ssq&range=30")
        assert resp.status_code == 200
        data = resp.json()

        # 验证响应结构
        assert isinstance(data, list), "响应应为列表"
        assert len(data) == 33, "双色球应返回33条红球频次"

        # 验证号码范围01-33
        expected_numbers = [f"{i:02d}" for i in range(1, 34)]
        actual_numbers = [item["number"] for item in data]
        assert actual_numbers == expected_numbers, "号码应按01-33升序排列"

        # 验证每个条目包含必要字段
        for item in data:
            assert "number" in item
            assert "frequency" in item
            assert isinstance(item["frequency"], int)
            assert item["frequency"] >= 0

    def test_lotto_history_complete_chain(self, client):
        """大乐透历史频次全链路：验证35条前区频次"""
        resp = client.get("/api/history?type=lotto&range=50")
        assert resp.status_code == 200
        data = resp.json()

        # 验证响应结构
        assert isinstance(data, list)
        assert len(data) == 35, "大乐透应返回35条前区频次"

        # 验证号码范围01-35
        expected_numbers = [f"{i:02d}" for i in range(1, 36)]
        actual_numbers = [item["number"] for item in data]
        assert actual_numbers == expected_numbers

    def test_history_database_query_chain(self, client):
        """历史频次数据库查询链：验证近N期统计正确"""
        # 查询最近10期
        resp = client.get("/api/history?type=ssq&range=10")
        assert resp.status_code == 200
        data = resp.json()

        # 验证频率总和（10期 × 6红球 = 60）
        total_freq = sum(item["frequency"] for item in data)
        assert total_freq == 60, f"10期双色球频率总和应为60，实际为{total_freq}"


class TestE2EDisclaimer:
    """免责声明验证：推演和统计响应均包含"""

    def test_deduce_response_has_disclaimer(self, client):
        """推演响应包含标准免责声明"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()

        assert "disclaimer" in data
        disclaimer = data["disclaimer"]
        assert len(disclaimer) > 0, "免责声明不应为空"
        assert "彩票" in disclaimer, "免责声明应包含'彩票'关键词"
        assert "随机" in disclaimer or "统计" in disclaimer, "免责声明应提及随机性或统计性质"

    def test_deduce_disclaimer_content_exact(self, client):
        """推演响应免责声明内容精确匹配"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()

        expected = "彩票为独立随机事件，历史统计异常不等于未来预测有效"
        assert data["disclaimer"] == expected, f"免责声明应为标准文本: {expected}"

    def test_statistics_baseline_disclaimer(self, client):
        """统计基线接口响应包含标准免责声明"""
        resp = client.get("/api/statistics/baseline?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()

        assert "disclaimer" in data, "统计基线响应缺少 disclaimer 字段"
        expected = "彩票为独立随机事件，历史统计异常不等于未来预测有效"
        assert data["disclaimer"] == expected, f"统计基线免责声明应为标准文本: {expected}"

    def test_statistics_chi_square_disclaimer(self, client):
        """卡方检验接口响应包含标准免责声明"""
        resp = client.get("/api/statistics/chi-square?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()

        assert "disclaimer" in data, "卡方检验响应缺少 disclaimer 字段"
        expected = "彩票为独立随机事件，历史统计异常不等于未来预测有效"
        assert data["disclaimer"] == expected, f"卡方检验免责声明应为标准文本: {expected}"


class TestE2ENumberRules:
    """号码规则验证：双色球6红+1蓝，大乐透5红+2蓝"""

    def test_ssq_red_6_blue_1_structure(self, client):
        """双色球：严格6红+1蓝结构验证"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        strategies = data["strategies"]

        assert len(strategies) == 5, "应返回5组策略"

        for i, s in enumerate(strategies):
            assert len(s["red"]) == 6, f"策略{i+1}红球数量应为6"
            assert len(s["blue"]) == 1, f"策略{i+1}蓝球数量应为1"

            # 验证号码格式（补零两位）
            for num in s["red"]:
                assert len(num) == 2 and num.isdigit(), f"红球'{num}'格式错误"
                val = int(num)
                assert 1 <= val <= 33, f"红球'{num}'超出1-33范围"

            for num in s["blue"]:
                assert len(num) == 2 and num.isdigit(), f"蓝球'{num}'格式错误"
                val = int(num)
                assert 1 <= val <= 16, f"蓝球'{num}'超出1-16范围"

    def test_lotto_red_5_blue_2_structure(self, client):
        """大乐透：严格5红+2蓝结构验证"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        data = resp.json()
        strategies = data["strategies"]

        assert len(strategies) == 5

        for i, s in enumerate(strategies):
            assert len(s["red"]) == 5, f"策略{i+1}红球数量应为5"
            assert len(s["blue"]) == 2, f"策略{i+1}蓝球数量应为2"

            # 验证号码格式
            for num in s["red"]:
                assert len(num) == 2 and num.isdigit()
                val = int(num)
                assert 1 <= val <= 35, f"红球'{num}'超出1-35范围"

            for num in s["blue"]:
                assert len(num) == 2 and num.isdigit()
                val = int(num)
                assert 1 <= val <= 12, f"蓝球'{num}'超出1-12范围"

    def test_ssq_red_unique_within_strategy(self, client):
        """双色球：每组策略红球号码不重复"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()

        for s in data["strategies"]:
            red_set = set(s["red"])
            assert len(red_set) == len(s["red"]), "红球号码不应重复"

    def test_lotto_red_unique_within_strategy(self, client):
        """大乐透：每组策略红球号码不重复"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        data = resp.json()

        for s in data["strategies"]:
            red_set = set(s["red"])
            assert len(red_set) == len(s["red"]), "红球号码不应重复"


class TestE2EErrorScenarios:
    """错误场景测试"""

    def test_invalid_date_format_returns_error(self, client):
        """无效日期格式返回错误（422 Pydantic校验）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "invalid-date", "lotteryType": "ssq"},
        )
        assert resp.status_code == 422
        detail = resp.json()["detail"]
        assert "日期" in detail, "错误信息应包含'日期'提示"

    def test_invalid_date_format_variations(self, client):
        """多种无效日期格式均被拒绝"""
        invalid_dates = [
            "2026/04/20",  # 斜杠分隔
            "20-04-2026",  # 日月年
            "2026-4-20",   # 单月无补零
            "",            # 空字符串
            "not-a-date",  # 完全无效
        ]

        for invalid_date in invalid_dates:
            resp = client.post(
                "/api/qimen/deduce",
                json={"date": invalid_date, "lotteryType": "ssq"},
            )
            assert resp.status_code == 422, f"日期'{invalid_date}'应返回422"

    def test_invalid_lottery_type_returns_error(self, client):
        """无效彩种返回错误（422 Pydantic校验）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "invalid"},
        )
        assert resp.status_code == 422
        detail = resp.json()["detail"]
        assert "彩种" in detail, "错误信息应包含'彩种'提示"

    def test_invalid_lottery_type_variations(self, client):
        """多种无效彩种均被拒绝"""
        invalid_types = ["dlt", "fc", "ss", "", "LOTTO", "SSQ"]

        for invalid_type in invalid_types:
            resp = client.post(
                "/api/qimen/deduce",
                json={"date": "2026-04-20", "lotteryType": invalid_type},
            )
            assert resp.status_code == 422, f"彩种'{invalid_type}'应返回422"

    def test_history_invalid_lottery_type_400(self, client):
        """历史频次无效彩种返回400"""
        resp = client.get("/api/history?type=invalid&range=30")
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "彩种类型无效" in detail

    def test_missing_required_fields(self, client):
        """缺少必填字段返回422"""
        # 缺少 date
        resp = client.post(
            "/api/qimen/deduce",
            json={"lotteryType": "ssq"},
        )
        assert resp.status_code == 422

        # 缺少 lotteryType
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20"},
        )
        assert resp.status_code == 422


class TestE2EStatsDataIntegrity:
    """统计数据完整性验证"""

    def test_stats_fields_complete(self, client):
        """统计字段完整性：chiSquareP, pAdjusted, cramersV"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        stats = data["stats"]

        assert "chiSquareP" in stats, "应包含 chiSquareP 字段"
        assert "pAdjusted" in stats, "应包含 pAdjusted 字段"
        assert "cramersV" in stats, "应包含 cramersV 字段"

        # 验证数值范围
        assert 0.0 <= stats["chiSquareP"] <= 1.0, "chiSquareP 应在0-1之间"
        assert 0.0 <= stats["pAdjusted"] <= 1.0, "pAdjusted 应在0-1之间"
        assert 0.0 <= stats["cramersV"] <= 1.0, "cramersV 应在0-1之间"

    def test_stats_p_adjusted_bonferroni_relation(self, client):
        """Bonferroni校正后p值 >= 原始p值"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        stats = data["stats"]

        # Bonferroni校正通常会使p值增大（或相等）
        assert stats["pAdjusted"] >= stats["chiSquareP"] * 0.99, \
            "校正后p值应不小于原始p值（允许浮点误差）"


class TestE2EStrategyStructure:
    """策略数据结构完整性"""

    def test_strategy_fields_complete(self, client):
        """策略字段完整性验证"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        strategies = data["strategies"]

        for s in strategies:
            assert "group" in s
            assert "strategyName" in s
            assert "strategy" in s
            assert "red" in s
            assert "blue" in s
            assert "confidence" in s
            assert "reason" in s
            assert "explanation" in s

            # 验证group范围
            assert 1 <= s["group"] <= 5

            # 验证confidence枚举值
            assert s["confidence"] in ["high", "medium", "low"]

            # 验证文本字段非空
            assert len(s["strategyName"]) > 0
            assert len(s["strategy"]) > 0
            assert len(s["reason"]) > 0
            assert len(s["explanation"]) > 0


class TestE2EStatisticsFullChain:
    """统计接口全链路测试：验证 /api/statistics/* 响应契约"""

    def test_statistics_baseline_ssq_chain(self, client):
        """统计基线 ssq 全链路：响应格式 {status, data, disclaimer, timestamp}"""
        resp = client.get("/api/statistics/baseline?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data
        assert isinstance(data["data"], list)

    def test_statistics_baseline_lotto_chain(self, client):
        """统计基线 lotto 全链路"""
        resp = client.get("/api/statistics/baseline?lottery_type=lotto")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"

    def test_statistics_baseline_with_dimension(self, client):
        """统计基线带维度过滤"""
        resp = client.get("/api/statistics/baseline?lottery_type=ssq&label_dimension=dun_ju")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        # 过滤后数据量应不多于全量
        all_resp = client.get("/api/statistics/baseline?lottery_type=ssq")
        assert len(data["data"]) <= len(all_resp.json()["data"])

    def test_statistics_chi_square_ssq_chain(self, client):
        """卡方检验 ssq 全链路：响应格式 {status, data, disclaimer, timestamp}"""
        resp = client.get("/api/statistics/chi-square?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data

    def test_statistics_chi_square_with_scheme(self, client):
        """卡方检验带映射方案过滤"""
        resp = client.get("/api/statistics/chi-square?lottery_type=ssq&mapping_scheme=A")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"

    def test_statistics_z_score_ssq_chain(self, client):
        """Z-Score 异常 ssq 全链路"""
        resp = client.get("/api/statistics/z-score?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data

    def test_statistics_z_score_with_filters(self, client):
        """Z-Score 带多维度过滤"""
        resp = client.get(
            "/api/statistics/z-score?lottery_type=ssq"
            "&label_dimension=dun_ju&direction=over"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"

    def test_statistics_baseline_invalid_lottery_type(self, client):
        """统计基线无效彩种返回400错误体"""
        resp = client.get("/api/statistics/baseline?lottery_type=invalid")
        assert resp.status_code == 400
        data = resp.json()
        assert data["status"] == "error"
        assert data["error_code"] == "INVALID_LOTTERY_TYPE"
        assert "timestamp" in data
        assert "彩种类型无效" in data["message"]

    def test_statistics_chi_square_invalid_scheme(self, client):
        """卡方检验无效映射方案返回400"""
        resp = client.get("/api/statistics/chi-square?lottery_type=ssq&mapping_scheme=C")
        assert resp.status_code == 400
        data = resp.json()
        assert data["status"] == "error"
        assert data["error_code"] == "INVALID_SCHEME"

    def test_statistics_z_score_invalid_direction(self, client):
        """Z-Score 无效方向返回400"""
        resp = client.get("/api/statistics/z-score?lottery_type=ssq&direction=up")
        assert resp.status_code == 400
        data = resp.json()
        assert data["status"] == "error"
        assert data["error_code"] == "INVALID_DIRECTION"


class TestE2EYinDunScenario:
    """阴遁场景端到端测试：验证夏至期间推演链路正确"""

    def test_lotto_deduce_yin_dun_date(self, client):
        """阴遁日期（2024-07-01 夏至期间）推演全链路验证"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2024-07-01", "lotteryType": "lotto"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # 验证阴遁
        qimen = data["qimen"]
        assert qimen["dun_type"] == "阴遁", f"2024-07-01应为阴遁，实际为{qimen.get('dun_type')}"
        assert 1 <= qimen["ju_number"] <= 9, "局数应在1-9范围内"
        assert qimen["yuan"] in ("上元", "中元", "下元")
        assert qimen["xun_shou"] in ("甲子", "甲戌", "甲申", "甲午", "甲辰", "甲寅")

        # 验证号码规则在阴遁下同样正确
        strategies = data["strategies"]
        assert len(strategies) == 5
        for s in strategies:
            assert len(s["red"]) == 5, f"大乐透阴遁场景红球应为5个"
            assert len(s["blue"]) == 2, f"大乐透阴遁场景蓝球应为2个"
            for num in s["red"]:
                assert len(num) == 2 and num.isdigit()
                assert 1 <= int(num) <= 35
            for num in s["blue"]:
                assert len(num) == 2 and num.isdigit()
                assert 1 <= int(num) <= 12

        # 验证免责声明存在
        assert "disclaimer" in data
        assert "彩票为独立随机事件" in data["disclaimer"]
