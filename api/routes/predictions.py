"""归档记录路由

提供推演结果的保存和查询接口。
端点:
- POST /api/predictions/save   保存推演记录
- GET  /api/predictions        查询归档记录列表
"""

import json
import sqlite3
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/predictions", tags=["归档记录"])


class SavePredictionRequest(BaseModel):
    """保存推演记录请求体"""
    date: str
    lotteryType: str
    data: dict


class SavedPredictionResponse(BaseModel):
    """归档记录响应"""
    id: int
    date: str
    lotteryType: str
    qimen: dict
    strategies: list[dict]
    stats: dict
    savedAt: str


@router.post("/save")
async def save_prediction(req: SavePredictionRequest) -> dict:
    """保存推演记录

    同日期同彩种覆盖保存时保持 id 不变（先查后更新）。

    Args:
        req: 包含 date, lotteryType, data 的请求体

    Returns:
        {"success": True, "id": 记录ID}
    """
    # 校验彩种类型
    if req.lotteryType not in ('ssq', 'lotto'):
        raise HTTPException(status_code=400, detail="彩种类型无效，仅支持 ssq 或 lotto")

    # 提取数据字段
    qimen_data = req.data.get('qimen', {})
    strategies = req.data.get('strategies', [])
    stats = req.data.get('stats', {})

    # 校验必要字段
    if not qimen_data:
        raise HTTPException(status_code=400, detail="缺少奇门排盘数据")

    saved_at = datetime.now().isoformat()
    qimen_json = json.dumps(qimen_data, ensure_ascii=False)
    strategies_json = json.dumps(strategies, ensure_ascii=False)
    stats_json = json.dumps(stats, ensure_ascii=False)

    try:
        with db_connection() as conn:
            cursor = conn.cursor()

            # 先查询是否已存在同日期同彩种记录
            cursor.execute(
                "SELECT id FROM saved_predictions WHERE date = ? AND lottery_type = ?",
                (req.date, req.lotteryType),
            )
            existing = cursor.fetchone()

            if existing:
                # 覆盖更新，保持 id 不变
                row_id = existing[0]
                cursor.execute(
                    """
                    UPDATE saved_predictions
                    SET qimen_data = ?, strategies = ?, stats = ?, saved_at = ?
                    WHERE id = ?
                    """,
                    (qimen_json, strategies_json, stats_json, saved_at, row_id),
                )
            else:
                # 新增记录
                cursor.execute(
                    """
                    INSERT INTO saved_predictions
                    (date, lottery_type, qimen_data, strategies, stats, saved_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (req.date, req.lotteryType, qimen_json, strategies_json, stats_json, saved_at),
                )
                row_id = cursor.lastrowid

            conn.commit()
            logger.info("推演记录已保存: date=%s, lottery_type=%s, id=%s", req.date, req.lotteryType, row_id)
            return {"success": True, "id": row_id}

    except sqlite3.OperationalError as e:
        logger.error("保存推演记录失败（数据库操作）: %s", e)
        raise HTTPException(status_code=503, detail="数据库操作失败，请稍后重试")
    except Exception as e:
        logger.error("保存推演记录失败: %s", e)
        raise HTTPException(status_code=500, detail="保存失败")


@router.get("")
@router.get("/")
async def list_predictions(
    lottery_type: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[SavedPredictionResponse]:
    """查询归档记录列表

    Args:
        lottery_type: 可选，筛选指定彩种（ssq / lotto）
        limit: 返回数量上限，默认100

    Returns:
        归档记录列表，按日期倒序
    """
    try:
        with db_connection() as conn:
            cursor = conn.cursor()

            if lottery_type:
                cursor.execute(
                    """
                    SELECT id, date, lottery_type, qimen_data, strategies, stats, saved_at
                    FROM saved_predictions
                    WHERE lottery_type = ?
                    ORDER BY date DESC, id DESC
                    LIMIT ?
                    """,
                    (lottery_type, limit),
                )
            else:
                cursor.execute(
                    """
                    SELECT id, date, lottery_type, qimen_data, strategies, stats, saved_at
                    FROM saved_predictions
                    ORDER BY date DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                )

            rows = cursor.fetchall()
            results = []
            for row in rows:
                row_id, date, lot_type, qimen_json, strategies_json, stats_json, saved_at = row
                try:
                    qimen = json.loads(qimen_json) if qimen_json else {}
                    strategies = json.loads(strategies_json) if strategies_json else []
                    stats = json.loads(stats_json) if stats_json else {}
                except json.JSONDecodeError:
                    logger.warning("归档记录JSON解析失败: id=%s", row_id)
                    continue

                results.append(SavedPredictionResponse(
                    id=row_id,
                    date=date,
                    lotteryType=lot_type,
                    qimen=qimen,
                    strategies=strategies,
                    stats=stats,
                    savedAt=saved_at,
                ))

            logger.info("查询归档记录: 返回 %d 条", len(results))
            return results

    except sqlite3.OperationalError as e:
        logger.error("查询归档记录失败（数据库操作）: %s", e)
        raise HTTPException(status_code=503, detail="数据库操作失败，请稍后重试")
    except Exception as e:
        logger.error("查询归档记录失败: %s", e)
        raise HTTPException(status_code=500, detail="查询失败")


@router.delete("/{record_id}")
async def delete_prediction(record_id: int) -> dict:
    """删除指定归档记录

    Args:
        record_id: 记录ID

    Returns:
        {"success": True}
    """
    try:
        with db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM saved_predictions WHERE id = ?", (record_id,))
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="记录不存在")
            logger.info("归档记录已删除: id=%s", record_id)
            return {"success": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("删除归档记录失败: %s", e)
        raise HTTPException(status_code=500, detail="删除失败")
