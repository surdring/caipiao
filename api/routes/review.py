"""复盘分析 API 路由"""

from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional

from analysis.review_analyzer import (
    generate_ai_report,
    get_dimension_stats,
    get_review_details,
    get_review_summary,
    get_strategy_stats,
    get_trend_data,
)
from api.dependencies import get_db_path

router = APIRouter(prefix="/api/review", tags=["复盘分析"])


class SaveReportRequest(BaseModel):
    """保存报告请求体"""
    lottery_type: str
    report: str
    model: Optional[str] = None
    provider: Optional[str] = None


@router.get("/summary")
def review_summary(lottery_type: str = Query(default=None)):
    """复盘概览数据"""
    db_path = get_db_path()
    return get_review_summary(db_path, lottery_type)


@router.get("/strategy-stats")
def strategy_stats(lottery_type: str = Query(default=None)):
    """各策略统计表现"""
    db_path = get_db_path()
    return get_strategy_stats(db_path, lottery_type)


@router.get("/trend")
def review_trend(lottery_type: str = Query(default=None),
                 window: int = Query(default=30)):
    """命中率趋势数据"""
    db_path = get_db_path()
    return get_trend_data(db_path, lottery_type, window)


@router.get("/dimension")
def review_dimension(lottery_type: str = Query(default=None),
                     dim: str = Query(default='dun_ju')):
    """按维度分组统计"""
    db_path = get_db_path()
    return get_dimension_stats(db_path, lottery_type, dim)


@router.get("/detail")
def review_detail(lottery_type: str = Query(default=None),
                  page: int = Query(default=1, ge=1),
                  size: int = Query(default=20, ge=1, le=100)):
    """逐期复盘明细（分页）"""
    db_path = get_db_path()
    return get_review_details(db_path, lottery_type, page, size)


@router.get("/report")
def review_report(lottery_type: str = Query(default=None)):
    """AI 分析报告文本（优先从数据库读取）"""
    import sqlite3
    from pathlib import Path
    
    db_path = get_db_path()
    type_key = lottery_type or 'all'
    
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT report FROM ai_reports WHERE lottery_type = ?",
                (type_key,)
            )
            row = cursor.fetchone()
            
            if row and row[0]:
                return {'report': row[0], 'source': 'database'}
    except Exception as e:
        print(f"[Warning] 读取 AI 报告失败: {e}")
    
    type_name = '双色球' if lottery_type == 'ssq' else '大乐透' if lottery_type == 'lotto' else '全部'
    report = generate_ai_report(db_path, lottery_type, type_name)
    return {'report': report, 'source': 'generated'}


@router.post("/report")
def save_report(req: SaveReportRequest):
    """保存 AI 分析报告到数据库"""
    import sqlite3
    from datetime import datetime
    
    db_path = get_db_path()
    type_key = req.lottery_type or 'all'
    
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            cursor.execute("""
                INSERT INTO ai_reports (lottery_type, report, model, provider, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(lottery_type) DO UPDATE SET
                    report = excluded.report,
                    model = excluded.model,
                    provider = excluded.provider,
                    updated_at = excluded.updated_at
            """, (type_key, req.report, req.model, req.provider, now, now))
            
            conn.commit()
            
            return {
                'success': True,
                'message': f'报告已保存（彩种: {type_key}）',
                'lottery_type': type_key,
                'report_length': len(req.report)
            }
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }