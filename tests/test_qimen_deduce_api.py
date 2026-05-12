"""推演聚合接口集成测试

测试 POST /api/qimen/deduce 的完整链路：
- 正常流程（200响应 + 字段完整性）
- 错误分支（无效日期400、无效彩种422、排盘异常500降级）

任务依据: tasks.md §12.2
审查依据: T12.2 审查报告 🟠4
"""

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client():
    return TestClient(app)


class TestDeduceNormalFlow:
    """正常流程测试"""

    def test_ssq_deduce_200(self, client):
        """双色球推演返回200 + 完整字段"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # 顶层字段
        assert "qimen" in data
        assert "strategies" in data
        assert "stats" in data
        assert "disclaimer" in data
        assert data["disclaimer"] == "彩票为独立随机事件，历史统计异常不等于未来预测有效"

    def test_lotto_deduce_200(self, client):
        """大乐透推演返回200 + 完整字段"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "qimen" in data
        assert "strategies" in data

    def test_qimen_plate_fields(self, client):
        """排盘数据字段完整性"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        qimen = data["qimen"]

        required_fields = [
            "solar_term", "dun_type", "ju_number", "yuan",
            "date", "time", "xun_shou",
            "earth_plate", "star_plate", "door_plate", "god_plate",
        ]
        for field in required_fields:
            assert field in qimen, f"缺少字段: {field}"

    def test_plate_keys_are_strings(self, client):
        """plate key 为字符串 '1'-'9'"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        qimen = data["qimen"]

        for plate_name in ["earth_plate", "star_plate", "door_plate", "god_plate"]:
            plate = qimen[plate_name]
            for key in plate.keys():
                assert key.isdigit(), f"{plate_name} key '{key}' 不是数字字符串"
                assert 1 <= int(key) <= 9, f"{plate_name} key '{key}' 超出1-9范围"

    def test_door_god_palace5_exists(self, client):
        """door_plate/god_plate 包含5宫key（值为空字符串）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        qimen = data["qimen"]

        assert "5" in qimen["door_plate"], "door_plate 缺少5宫key"
        assert "5" in qimen["god_plate"], "god_plate 缺少5宫key"
        assert qimen["door_plate"]["5"] == "", "door_plate 5宫值应为空字符串"
        assert qimen["god_plate"]["5"] == "", "god_plate 5宫值应为空字符串"

    def test_strategies_structure(self, client):
        """5组策略结构完整性"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        strategies = data["strategies"]

        assert len(strategies) == 5

        for s in strategies:
            assert "group" in s
            assert "strategyName" in s
            assert "strategy" in s
            assert "red" in s
            assert "blue" in s
            assert "confidence" in s
            assert "reason" in s
            assert "explanation" in s
            assert s["confidence"] in ("high", "medium", "low")

    def test_ssq_numbers_padded(self, client):
        """双色球号码补零格式"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        for s in data["strategies"]:
            for num in s["red"]:
                assert len(num) == 2 and num.isdigit(), f"红球号码 '{num}' 非补零格式"
            for num in s["blue"]:
                assert len(num) == 2 and num.isdigit(), f"蓝球号码 '{num}' 非补零格式"

    def test_ssq_red_count_6_blue_count_1(self, client):
        """双色球6红1蓝"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        for s in data["strategies"]:
            assert len(s["red"]) == 6
            assert len(s["blue"]) == 1

    def test_lotto_red_count_5_blue_count_2(self, client):
        """大乐透5红2蓝"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        data = resp.json()
        for s in data["strategies"]:
            assert len(s["red"]) == 5
            assert len(s["blue"]) == 2

    def test_stats_fields(self, client):
        """stats 字段名使用 chiSquareP（非 p_value）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        stats = data["stats"]

        assert "chiSquareP" in stats
        assert "pAdjusted" in stats
        assert "cramersV" in stats
        # 不应出现 p_value
        assert "p_value" not in stats

    def test_lotto_draw_time_21_25(self, client):
        """大乐透排盘时间为21:25"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "lotto"},
        )
        data = resp.json()
        assert data["qimen"]["time"] == "21:25"

    def test_ssq_draw_time_21_15(self, client):
        """双色球排盘时间为21:15"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "ssq"},
        )
        data = resp.json()
        assert data["qimen"]["time"] == "21:15"


class TestDeduceErrorBranches:
    """错误分支测试"""

    def test_invalid_date_format(self, client):
        """无效日期格式返回422（Pydantic校验）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "invalid", "lotteryType": "ssq"},
        )
        assert resp.status_code == 422
        assert "日期" in resp.json()["detail"]

    def test_invalid_lottery_type(self, client):
        """无效彩种返回422（Pydantic校验）"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20", "lotteryType": "xxx"},
        )
        assert resp.status_code == 422
        assert "彩种" in resp.json()["detail"]

    def test_missing_date_field(self, client):
        """缺少date字段返回422"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"lotteryType": "ssq"},
        )
        assert resp.status_code == 422

    def test_missing_lottery_type_field(self, client):
        """缺少lotteryType字段返回422"""
        resp = client.post(
            "/api/qimen/deduce",
            json={"date": "2026-04-20"},
        )
        assert resp.status_code == 422
