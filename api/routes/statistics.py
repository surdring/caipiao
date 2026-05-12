"""
统计查询路由

实现 tasks.md §12.4 统计查询接口：
- GET /api/statistics/baseline：从 statistics_baseline 表查询频次与 Z-Score 基线
- GET /api/statistics/chi-square：从 chi_square_results 表查询卡方检验结果
- GET /api/statistics/z-score：从 z_score_anomalies 表查询异常号码

响应格式严格遵循 design.md §11.5：
- 成功：{status, data, disclaimer, timestamp}
- 错误：{status, error_code, message, timestamp}

复用现有模块：
- analysis.chi_square.load_chi_square_results()
- analysis.z_score.load_z_score_anomalies()
- utils.db.db_connection（直接查询 statistics_baseline）
"""

from datetime import datetime, timezone

import sqlite3

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from analysis.chi_square import load_chi_square_results
from analysis.z_score import load_z_score_anomalies
from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/statistics", tags=["统计查询"])

# ============================================================================
# 响应包装
# ============================================================================

_DISCLAIMER = "彩票为独立随机事件，历史统计异常不等于未来预测有效"


def _wrap_response(data) -> dict:
    """统一成功响应包装：{status, data, disclaimer, timestamp}"""
    return {
        "status": "success",
        "data": data,
        "disclaimer": _DISCLAIMER,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }


def _wrap_error(error_code: str, message: str) -> dict:
    """统一错误响应包装：{status, error_code, message, timestamp}"""
    return {
        "status": "error",
        "error_code": error_code,
        "message": message,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }


# ============================================================================
# 辅助函数
# ============================================================================

_VALID_LOTTERY_TYPES = {"ssq", "lotto"}
_VALID_MAPPING_SCHEMES = {"A", "B"}
_VALID_DIMENSIONS = {"dun_ju", "star", "door", "god", "qi_yi"}
_VALID_DIRECTIONS = {"over", "under"}


def _validate_lottery_type(lottery_type: str) -> JSONResponse | None:
    """校验彩种类型，无效时返回 JSONResponse"""
    if lottery_type not in _VALID_LOTTERY_TYPES:
        return JSONResponse(
            status_code=400,
            content=_wrap_error(
                "INVALID_LOTTERY_TYPE",
                "彩种类型无效，仅支持 ssq（双色球）或 lotto（大乐透）",
            ),
        )
    return None


# ============================================================================
# 统计基线查询
# ============================================================================

@router.get("/baseline")
async def get_baseline(
    lottery_type: str = Query(..., description="彩种类型：ssq 或 lotto"),
    label_dimension: str | None = Query(
        None, description="标签维度（dun_ju / star / door / god / qi_yi）"
    ),
) -> dict:
    """统计基线查询接口

    从 statistics_baseline 表查询频次与 Z-Score 基线数据。
    支持按标签维度过滤。
    """
    err = _validate_lottery_type(lottery_type)
    if err is not None:
        return err

    if label_dimension is not None and label_dimension not in _VALID_DIMENSIONS:
        return JSONResponse(
            status_code=400,
            content=_wrap_error(
                "INVALID_DIMENSION",
                "标签维度无效，仅支持 dun_ju / star / door / god / qi_yi",
            ),
        )

    try:
        with db_connection() as conn:
            cursor = conn.cursor()
            if label_dimension:
                cursor.execute(
                    "SELECT lottery_type, label_dimension, label_value, "
                    "frequency_data, z_score_data, total_count, last_update "
                    "FROM statistics_baseline "
                    "WHERE lottery_type = ? AND label_dimension = ?",
                    (lottery_type, label_dimension),
                )
            else:
                cursor.execute(
                    "SELECT lottery_type, label_dimension, label_value, "
                    "frequency_data, z_score_data, total_count, last_update "
                    "FROM statistics_baseline "
                    "WHERE lottery_type = ?",
                    (lottery_type,),
                )
            rows = cursor.fetchall()

        result = []
        for row in rows:
            result.append({
                "lottery_type": row[0],
                "label_dimension": row[1],
                "label_value": row[2],
                "frequency_data": row[3] or {},
                "z_score_data": row[4] or {},
                "total_count": row[5],
                "last_update": row[6],
            })

        logger.info(
            "统计基线查询成功: lottery_type=%s, dimension=%s, 返回 %d 条",
            lottery_type, label_dimension, len(result),
        )
        return _wrap_response(result)

    except sqlite3.Error:
        logger.exception("统计基线数据库查询失败: lottery_type=%s, dimension=%s", lottery_type, label_dimension)
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )
    except Exception:
        logger.exception("统计基线查询发生未预期错误: lottery_type=%s, dimension=%s", lottery_type, label_dimension)
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )


# ============================================================================
# 卡方检验结果查询
# ============================================================================

@router.get("/chi-square")
async def get_chi_square(
    lottery_type: str = Query(..., description="彩种类型：ssq 或 lotto"),
    mapping_scheme: str | None = Query(
        None, description="映射方案（A 或 B）"
    ),
) -> dict:
    """卡方检验结果查询接口

    从 chi_square_results 表查询卡方检验结果。
    支持按映射方案过滤。
    """
    err = _validate_lottery_type(lottery_type)
    if err is not None:
        return err

    if mapping_scheme is not None and mapping_scheme not in _VALID_MAPPING_SCHEMES:
        return JSONResponse(
            status_code=400,
            content=_wrap_error(
                "INVALID_SCHEME",
                "映射方案无效，仅支持 A 或 B",
            ),
        )

    try:
        results = load_chi_square_results(
            lottery_type=lottery_type,
            mapping_scheme=mapping_scheme,
        )
        logger.info(
            "卡方检验查询成功: lottery_type=%s, scheme=%s, 返回 %d 条",
            lottery_type, mapping_scheme, len(results),
        )
        return _wrap_response(results)

    except sqlite3.Error:
        logger.exception("卡方检验数据库查询失败: lottery_type=%s, scheme=%s", lottery_type, mapping_scheme)
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )
    except Exception:
        logger.exception("卡方检验查询发生未预期错误: lottery_type=%s, scheme=%s", lottery_type, mapping_scheme)
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )


# ============================================================================
# Z-Score 异常查询
# ============================================================================

@router.get("/z-score")
async def get_z_score(
    lottery_type: str = Query(..., description="彩种类型：ssq 或 lotto"),
    label_dimension: str | None = Query(
        None, description="标签维度（dun_ju / star / door / god / qi_yi）"
    ),
    label_value: str | None = Query(
        None, description="标签值（如 阳遁5）"
    ),
    direction: str | None = Query(
        None, description="方向：over（偏高）或 under（偏低）"
    ),
) -> dict:
    """Z-Score 异常查询接口

    从 z_score_anomalies 表查询统计异常号码。
    支持按标签维度、标签值、方向过滤。
    """
    err = _validate_lottery_type(lottery_type)
    if err is not None:
        return err

    if label_dimension is not None and label_dimension not in _VALID_DIMENSIONS:
        return JSONResponse(
            status_code=400,
            content=_wrap_error(
                "INVALID_DIMENSION",
                "标签维度无效，仅支持 dun_ju / star / door / god / qi_yi",
            ),
        )

    if direction is not None and direction not in _VALID_DIRECTIONS:
        return JSONResponse(
            status_code=400,
            content=_wrap_error(
                "INVALID_DIRECTION",
                "方向无效，仅支持 over（偏高）或 under（偏低）",
            ),
        )

    try:
        results = load_z_score_anomalies(
            lottery_type=lottery_type,
            label_dimension=label_dimension,
            label_value=label_value,
            direction=direction,
        )
        logger.info(
            "Z-Score 异常查询成功: lottery_type=%s, dimension=%s, "
            "label_value=%s, direction=%s, 返回 %d 条",
            lottery_type, label_dimension, label_value, direction, len(results),
        )
        return _wrap_response(results)

    except sqlite3.Error:
        logger.exception(
            "Z-Score 异常数据库查询失败: lottery_type=%s, dimension=%s, label_value=%s, direction=%s",
            lottery_type, label_dimension, label_value, direction,
        )
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )
    except Exception:
        logger.exception(
            "Z-Score 异常查询发生未预期错误: lottery_type=%s, dimension=%s, label_value=%s, direction=%s",
            lottery_type, label_dimension, label_value, direction,
        )
        return JSONResponse(
            status_code=500,
            content=_wrap_error(
                "QUERY_FAILED",
                "数据查询失败，请稍后重试",
            ),
        )
