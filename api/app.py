"""
FastAPI 应用入口

职责：
- CORS 中间件配置（允许前端开发服务器访问）
- 路由注册（qimen / history / statistics）
- 健康检查端点
- 启动/关闭生命周期事件

任务依据: tasks.md §12.1 FastAPI 应用搭建
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.routes.history import router as history_router
from api.routes.predictions import router as predictions_router
from api.routes.qimen import router as qimen_router
from api.routes.review import router as review_router
from api.routes.statistics import router as statistics_router
from api.routes.ai import router as ai_router
from config import load_config
from utils.db import close_all_connections
from utils.logger import setup_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 初始化日志系统（从 config.yaml 读取日志级别）
    try:
        config = load_config()
        from utils.logger import init_logging_from_config
        init_logging_from_config(config)
    except Exception as e:
        # 配置文件不可用时降级为 INFO 级别
        setup_logging('INFO')
        logger.warning("日志配置加载失败，降级为 INFO: %s", e)
    logger.info("FastAPI 应用启动")
    yield
    logger.info("FastAPI 应用关闭，清理数据库连接")
    try:
        close_all_connections()
    except Exception as e:
        logger.warning("关闭数据库连接时异常: %s", e)


app = FastAPI(
    title="奇门遁甲彩票号码分布统计验证系统",
    description="基于奇门遁甲排盘体系对双色球和大乐透历史开奖数据进行统计学验证实验",
    version="1.0.0",
    lifespan=lifespan,
)

# ============================================================================
# CORS 中间件
# ============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",   # Vite 开发服务器
        "http://localhost:3004",   # 备用开发端口
        "http://127.0.0.1:5174",
        "http://127.0.0.1:3004",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# 路由注册
# ============================================================================

app.include_router(qimen_router)
app.include_router(history_router)
app.include_router(statistics_router)
app.include_router(predictions_router)
app.include_router(review_router)
app.include_router(ai_router)


# ============================================================================
# 请求校验异常处理器（中文错误信息，不泄露技术栈细节）
# ============================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """将 Pydantic 校验错误转为中文 422 响应"""
    errors = exc.errors()
    # 按字段生成中文提示
    field_messages = {
        "date": "日期格式无效，请使用 YYYY-MM-DD 格式",
        "lotteryType": "彩种类型无效，仅支持 ssq（双色球）或 lotto（大乐透）",
    }
    messages = []
    for err in errors:
        loc = err.get("loc", [])
        # loc 形如 ["body", "date"] 或 ["body", "lotteryType"]
        field = loc[-1] if loc else ""
        msg = field_messages.get(field, "请求参数格式无效")
        messages.append(msg)

    detail = "；".join(messages) if messages else "请求参数格式无效"
    return JSONResponse(status_code=422, content={"detail": detail})


# ============================================================================
# 健康检查端点
# ============================================================================

@app.get("/health", tags=["系统"])
async def health_check() -> dict[str, str]:
    """健康检查端点"""
    return {"status": "ok"}
