"""归档记录 API 路由测试"""

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_prediction_data():
    return {
        "date": "2026-04-30",
        "lotteryType": "ssq",
        "data": {
            "qimen": {
                "solar_term": "谷雨",
                "dun_type": "阳遁",
                "ju_number": 5,
                "yuan": "中元",
                "date": "2026-04-30",
                "time": "21:15",
                "xun_shou": "甲戌",
                "earth_plate": {"1": "壬"},
                "star_plate": {"1": "天蓬"},
                "door_plate": {"1": "休门"},
                "god_plate": {"1": "值符"},
            },
            "strategies": [
                {
                    "group": 1,
                    "strategyName": "吉门吉星宫位高频",
                    "strategy": "strategy_1",
                    "red": ["03", "12", "18", "22", "27", "31"],
                    "blue": ["07"],
                    "confidence": "high",
                    "reason": "测试原因",
                    "explanation": "测试说明",
                }
            ],
            "stats": {
                "chiSquareP": 0.5,
                "pAdjusted": 0.8,
                "cramersV": 0.05,
            },
        },
    }


class TestSavePrediction:
    """保存推演记录测试"""

    def test_save_success(self, client, sample_prediction_data):
        resp = client.post("/api/predictions/save", json=sample_prediction_data)
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "id" in body

    def test_save_overwrite_same_date_lottery(self, client, sample_prediction_data):
        """同日期同彩种保存应覆盖旧记录且 id 保持不变"""
        resp1 = client.post("/api/predictions/save", json=sample_prediction_data)
        id1 = resp1.json()["id"]
        resp2 = client.post("/api/predictions/save", json=sample_prediction_data)
        id2 = resp2.json()["id"]
        assert resp2.status_code == 200
        # id 应保持不变
        assert id2 == id1
        # 查询应只有1条
        list_resp = client.get("/api/predictions/")
        records = [r for r in list_resp.json() if r["date"] == "2026-04-30" and r["lotteryType"] == "ssq"]
        assert len(records) == 1

    def test_save_invalid_lottery_type(self, client, sample_prediction_data):
        sample_prediction_data["lotteryType"] = "invalid"
        resp = client.post("/api/predictions/save", json=sample_prediction_data)
        assert resp.status_code == 400

    def test_save_missing_qimen(self, client, sample_prediction_data):
        sample_prediction_data["data"]["qimen"] = {}
        resp = client.post("/api/predictions/save", json=sample_prediction_data)
        assert resp.status_code == 400

    def test_save_lotto(self, client, sample_prediction_data):
        sample_prediction_data["lotteryType"] = "lotto"
        sample_prediction_data["date"] = "2026-05-01"
        resp = client.post("/api/predictions/save", json=sample_prediction_data)
        assert resp.status_code == 200


class TestListPredictions:
    """查询归档记录测试"""

    def test_list_all(self, client, sample_prediction_data):
        client.post("/api/predictions/save", json=sample_prediction_data)
        resp = client.get("/api/predictions/")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        assert len(resp.json()) >= 1

    def test_list_filter_by_lottery_type(self, client, sample_prediction_data):
        client.post("/api/predictions/save", json=sample_prediction_data)
        resp = client.get("/api/predictions/", params={"lottery_type": "ssq"})
        assert resp.status_code == 200
        for r in resp.json():
            assert r["lotteryType"] == "ssq"

    def test_list_response_fields(self, client, sample_prediction_data):
        client.post("/api/predictions/save", json=sample_prediction_data)
        resp = client.get("/api/predictions/")
        records = resp.json()
        assert len(records) >= 1
        r = records[0]
        assert "id" in r
        assert "date" in r
        assert "lotteryType" in r
        assert "qimen" in r
        assert "strategies" in r
        assert "stats" in r
        assert "savedAt" in r
        # qimen 字段名对齐（snake_case）
        assert "dun_type" in r["qimen"]
        assert "ju_number" in r["qimen"]

    def test_list_empty_after_delete(self, client, sample_prediction_data):
        """验证删除记录后查询不再返回该记录"""
        # 先保存
        save_resp = client.post("/api/predictions/save", json=sample_prediction_data)
        record_id = save_resp.json()["id"]
        # 确认记录存在
        list_resp = client.get("/api/predictions/")
        before_ids = [r["id"] for r in list_resp.json()]
        assert record_id in before_ids
        # 删除
        client.delete(f"/api/predictions/{record_id}")
        # 删除后该记录不再出现
        list_resp2 = client.get("/api/predictions/")
        after_ids = [r["id"] for r in list_resp2.json()]
        assert record_id not in after_ids


class TestDeletePrediction:
    """删除归档记录测试"""

    def test_delete_existing(self, client, sample_prediction_data):
        save_resp = client.post("/api/predictions/save", json=sample_prediction_data)
        record_id = save_resp.json()["id"]
        del_resp = client.delete(f"/api/predictions/{record_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["success"] is True

    def test_delete_nonexistent(self, client):
        del_resp = client.delete("/api/predictions/999999")
        assert del_resp.status_code == 404

    def test_limit_validation(self, client):
        """验证 limit 参数上限校验"""
        resp = client.get("/api/predictions/", params={"limit": 9999})
        assert resp.status_code == 422
