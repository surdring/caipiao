"""
历史频次路由

实现 tasks.md §12.3：GET /api/history?type=ssq&range=30
"""

import sqlite3
import time
from collections import Counter

from fastapi import APIRouter, Query
from fastapi.exceptions import HTTPException

from api.schemas import HistoryItem
from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/history", tags=["历史频次"])

# 彩种常量
_SSQ = "ssq"
_LOTTO = "lotto"

# 红球/前区号码范围
_SSQ_RED_COUNT = 33
_LOTTO_RED_COUNT = 35


def _format_number(n: int) -> str:  
    """号码补零为两位字符串"""
    return f"{n:02d}"


def _build_result(raw_counts: Counter, total_numbers: int) -> list[HistoryItem]:
    """补全缺失号码并按号码升序排列"""
    result = []
    for i in range(1, total_numbers + 1):
        num_str = _format_number(i)
        result.append(
            HistoryItem(number=num_str, frequency=raw_counts.get(num_str, 0))
        )
    return result


@router.get("", response_model=list[HistoryItem])
async def get_history(
    type: str = Query(..., description="彩种类型：ssq（双色球）或 lotto（大乐透）"),  # noqa: A001
    range: int = Query(30, ge=1, le=1000, description="查询近N期开奖记录"),  # noqa: A001
) -> list[HistoryItem]:
    """历史频次查询接口

    查询近N期开奖记录，统计各红球/前区号码出现频次。
    双色球返回 01-33 红球频次，大乐透返回 01-35 前区频次。
    缺失号码频次为 0，按号码升序排列。

    响应格式：[{number: "01", frequency: 5}, ...]，与前端 Recharts 直接兼容。
    """
    # 参数校验：彩种类型
    if type not in (_SSQ, _LOTTO):
        logger.warning("历史频次查询参数无效: type=%s", type)
        raise HTTPException(
            status_code=400,
            detail="彩种类型无效，仅支持 ssq（双色球）或 lotto（大乐透）",
        )

    start = time.time()
    try:
        with db_connection() as conn:
            cursor = conn.cursor()

            if type == _SSQ:
                # 查询双色球近N期红球（6个）
                cursor.execute(
                    """
                    SELECT red_1, red_2, red_3, red_4, red_5, red_6
                    FROM ssq
                    ORDER BY date DESC
                    LIMIT ?
                    """,
                    (range,),
                )
                rows = cursor.fetchall()

                counts: Counter = Counter()
                for row in rows:
                    for val in row:
                        if val is not None:
                            try:
                                num_str = _format_number(int(val))
                                counts[num_str] += 1
                            except ValueError:
                                logger.warning(
                                    "双色球数据中存在无效号码值: %r，已跳过",
                                    val,
                                )

                result = _build_result(counts, _SSQ_RED_COUNT)
            else:
                # 查询大乐透近N期前区（5个）
                cursor.execute(
                    """
                    SELECT red_1, red_2, red_3, red_4, red_5
                    FROM lotto
                    ORDER BY lotteryDrawTime DESC
                    LIMIT ?
                    """,
                    (range,),
                )
                rows = cursor.fetchall()

                counts: Counter = Counter()
                for row in rows:
                    for val in row:
                        if val is not None:
                            try:
                                num_str = _format_number(int(val))
                                counts[num_str] += 1
                            except ValueError:
                                logger.warning(
                                    "大乐透数据中存在无效号码值: %r，已跳过",
                                    val,
                                )

                result = _build_result(counts, _LOTTO_RED_COUNT)

        elapsed = (time.time() - start) * 1000
        logger.info(
            "历史频次查询成功: type=%s, range=%d, 返回%d条, 耗时%.1fms",
            type,
            range,
            len(result),
            elapsed,
        )
        return result

    except sqlite3.Error:
        logger.exception("历史频次数据库查询失败: type=%s, range=%d", type, range)
        raise HTTPException(
            status_code=500,
            detail="数据查询失败，请稍后重试",
        )
