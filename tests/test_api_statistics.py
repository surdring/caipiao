"""
统计查询接口功能测试

验证 /api/statistics/baseline、/chi-square、/z-score 三个端点的
正常响应、参数校验、错误格式与响应契约。

依赖：真实数据库（caipiao.db），标记为 integration。
"""

import pytest
from fastapi.testclient import TestClient

from api.app import app

client = TestClient(app)


@pytest.mark.integration
class TestStatisticsBaseline:
    """GET /api/statistics/baseline 功能验证"""

    def test_baseline_ssq_ok(self):
        """正常查询 ssq，返回 200 且包含契约字段"""
        resp = client.get("/api/statistics/baseline?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data
        # data 为列表，元素包含关键字段
        for item in data["data"]:
            assert "lottery_type" in item
            assert "label_dimension" in item
            assert "label_value" in item
            assert "frequency_data" in item
            assert "z_score_data" in item
            assert "total_count" in item
            assert "last_update" in item

    def test_baseline_lotto_ok(self):
        """正常查询 lotto，返回 200"""
        resp = client.get("/api/statistics/baseline?lottery_type=lotto")
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"

    def test_baseline_with_dimension(self):
        """带 label_dimension 过滤，返回 200"""
        resp = client.get(
            "/api/statistics/baseline?lottery_type=ssq&label_dimension=dun_ju"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        # 过滤后数据应更少或相等
        all_resp = client.get("/api/statistics/baseline?lottery_type=ssq")
        assert len(data["data"]) <= len(all_resp.json()["data"])

    def test_baseline_invalid_lottery_type(self):
        """无效彩种返回 400，错误体扁平"""
        resp = client.get("/api/statistics/baseline?lottery_type=invalid")
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_LOTTERY_TYPE"
        assert "timestamp" in body
        assert "彩种类型无效" in body["message"]

    def test_baseline_invalid_dimension(self):
        """无效维度返回 400"""
        resp = client.get(
            "/api/statistics/baseline?lottery_type=ssq&label_dimension=bad_dim"
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_DIMENSION"


@pytest.mark.integration
class TestStatisticsChiSquare:
    """GET /api/statistics/chi-square 功能验证"""

    def test_chi_square_ssq_ok(self):
        """正常查询 ssq，返回 200 且包含契约字段"""
        resp = client.get("/api/statistics/chi-square?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data

    def test_chi_square_lotto_ok(self):
        """正常查询 lotto"""
        resp = client.get("/api/statistics/chi-square?lottery_type=lotto")
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"

    def test_chi_square_with_scheme(self):
        """带 mapping_scheme 过滤"""
        resp = client.get(
            "/api/statistics/chi-square?lottery_type=ssq&mapping_scheme=A"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"

    def test_chi_square_invalid_lottery_type(self):
        """无效彩种返回 400"""
        resp = client.get("/api/statistics/chi-square?lottery_type=bad")
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_LOTTERY_TYPE"

    def test_chi_square_invalid_scheme(self):
        """无效映射方案返回 400"""
        resp = client.get(
            "/api/statistics/chi-square?lottery_type=ssq&mapping_scheme=C"
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_SCHEME"


@pytest.mark.integration
class TestStatisticsZScore:
    """GET /api/statistics/z-score 功能验证"""

    def test_z_score_ssq_ok(self):
        """正常查询 ssq"""
        resp = client.get("/api/statistics/z-score?lottery_type=ssq")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "disclaimer" in data
        assert "timestamp" in data

    def test_z_score_lotto_ok(self):
        """正常查询 lotto"""
        resp = client.get("/api/statistics/z-score?lottery_type=lotto")
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"

    def test_z_score_with_filters(self):
        """带多维度过滤"""
        resp = client.get(
            "/api/statistics/z-score?lottery_type=ssq"
            "&label_dimension=dun_ju&direction=over"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"

    def test_z_score_invalid_lottery_type(self):
        """无效彩种返回 400"""
        resp = client.get("/api/statistics/z-score?lottery_type=foo")
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_LOTTERY_TYPE"

    def test_z_score_invalid_dimension(self):
        """无效维度返回 400"""
        resp = client.get(
            "/api/statistics/z-score?lottery_type=ssq&label_dimension=xyz"
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_DIMENSION"

    def test_z_score_invalid_direction(self):
        """无效方向返回 400"""
        resp = client.get(
            "/api/statistics/z-score?lottery_type=ssq&direction=up"
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error_code"] == "INVALID_DIRECTION"
