"""
历史频次路由集成测试

覆盖场景：
- 双色球正常查询（ssq, range=30）
- 大乐透正常查询（lotto, range=50）
- 响应条数与号码范围
- 号码补零格式
- 缺失号码 frequency=0
- 无效彩种 400
- 边界 range 值
"""

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client():
    return TestClient(app)


class TestHistoryEndpoint:
    """GET /api/history?type=&range= 集成测试"""

    def test_ssq_history_30(self, client):
        """双色球：返回33条红球频次，按01-33升序"""
        resp = client.get("/api/history?type=ssq&range=30")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 33
        assert data[0]["number"] == "01"
        assert data[-1]["number"] == "33"
        for item in data:
            assert "number" in item
            assert "frequency" in item
            assert isinstance(item["frequency"], int)
            assert item["frequency"] >= 0

    def test_lotto_history_50(self, client):
        """大乐透：返回35条前区频次，按01-35升序"""
        resp = client.get("/api/history?type=lotto&range=50")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 35
        assert data[0]["number"] == "01"
        assert data[-1]["number"] == "35"
        for item in data:
            assert isinstance(item["frequency"], int)
            assert item["frequency"] >= 0

    def test_number_format_zero_padded(self, client):
        """号码为两位补零字符串"""
        resp = client.get("/api/history?type=ssq&range=30")
        data = resp.json()
        for item in data:
            assert len(item["number"]) == 2
            assert item["number"].isdigit()

    def test_invalid_lottery_type(self, client):
        """无效彩种返回400中文错误信息"""
        resp = client.get("/api/history?type=invalid&range=30")
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "彩种类型无效" in detail

    def test_range_default(self, client):
        """缺省range=30，返回正常数据"""
        resp = client.get("/api/history?type=ssq")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 33

    def test_range_boundary_1(self, client):
        """range=1 边界：只查最近1期"""
        resp = client.get("/api/history?type=ssq&range=1")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 33
        # 频率总和应等于6（1期×6红球）
        total_freq = sum(item["frequency"] for item in data)
        assert total_freq == 6

    def test_range_boundary_1000(self, client):
        """range=1000 边界：允许的最大值"""
        resp = client.get("/api/history?type=lotto&range=1000")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 35

    def test_range_too_large_422(self, client):
        """range>1000 超出范围应返回422（Pydantic校验）"""
        resp = client.get("/api/history?type=ssq&range=1001")
        assert resp.status_code == 422

    def test_range_zero_422(self, client):
        """range=0 超出最小范围应返回422"""
        resp = client.get("/api/history?type=ssq&range=0")
        assert resp.status_code == 422

    def test_ssq_vs_lotto_range_consistent(self, client):
        """同一 range 值，两彩种均应正常返回"""
        for lottery_type in ("ssq", "lotto"):
            resp = client.get(f"/api/history?type={lottery_type}&range=10")
            assert resp.status_code == 200, f"{lottery_type} 应返回200"
            data = resp.json()
            expected_count = 33 if lottery_type == "ssq" else 35
            assert len(data) == expected_count
