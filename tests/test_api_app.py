"""
FastAPI 应用启动验证测试

验证项：
- app 创建成功
- /health 返回 200
- CORS 中间件已加载
- 路由注册完整
"""

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client():
    return TestClient(app)


class TestAppStartup:
    """应用启动与基础端点验证"""

    def test_app_created(self):
        """app 实例创建成功"""
        assert app is not None
        assert app.title == "奇门遁甲彩票号码分布统计验证系统"

    def test_health_check(self, client):
        """/health 返回 200 且 status=ok"""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"

    def test_cors_middleware_loaded(self):
        """CORS 中间件已加载"""
        from starlette.middleware.cors import CORSMiddleware
        has_cors = any(
            isinstance(getattr(m, "cls", None), type) and issubclass(getattr(m, "cls", None), CORSMiddleware)
            for m in app.user_middleware
        )
        assert has_cors, "CORSMiddleware 未在中间件列表中找到"

    def test_routes_registered(self):
        """核心路由已注册"""
        routes = [r.path for r in app.routes]
        assert "/api/qimen/deduce" in routes
        assert "/api/history" in routes
        assert "/api/statistics/baseline" in routes
        assert "/statistics/chi-square" in routes or "/api/statistics/chi-square" in routes
        assert "/statistics/z-score" in routes or "/api/statistics/z-score" in routes
