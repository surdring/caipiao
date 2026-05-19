#!/usr/bin/env python3
"""
手动触发所有定时任务

依次执行：
1. 自动推演 (auto_predict) - 对未推演的历史开奖日期批量生成
2. 下载开奖号码 (auto_fetch)
3. 推演-开奖数据关联 (match_engine)

使用方法：python manual_trigger.py
"""

import sys
import os
import time
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.logger import get_logger
from utils.db import db_connection

logger = get_logger(__name__)

_TZ_CN = timezone(timedelta(hours=8))
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'caipiao.db')


def log(message: str, level: str = "INFO"):
    icons = {"INFO": "ℹ️", "SUCCESS": "✅", "WARN": "⚠️", "ERROR": "❌"}
    print(f"  {icons.get(level, 'ℹ️')} {message}")


def get_unpredicted_dates(limit: int = 30):
    """获取尚未推演的开奖日期"""
    with db_connection(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT lr.draw_date, lr.lottery_type
            FROM lottery_results lr
            LEFT JOIN auto_predictions ap 
                ON lr.draw_date = ap.draw_date AND lr.lottery_type = ap.lottery_type
            WHERE ap.id IS NULL
            ORDER BY lr.draw_date DESC
            LIMIT ?
        """, (limit,))
        return cur.fetchall()


def step_auto_predict():
    """步骤1：自动推演"""
    print(f"\n{'─' * 80}")
    print(f"  📋 [1/3] 自动推演")
    print(f"{'─' * 80}")
    
    try:
        from analysis.auto_predict import auto_predict_single
        
        # 获取需要推演的日期
        dates = get_unpredicted_dates(30)
        
        if not dates:
            log("所有开奖日期都已完成推演")
            return []
        
        log(f"发现 {len(dates)} 个待推演日期，开始处理...")
        
        results = []
        success_count = 0
        skip_count = 0
        error_count = 0
        
        for draw_date, lottery_type in dates:
            start = time.time()
            result = auto_predict_single(DB_PATH, lottery_type, draw_date)
            elapsed = time.time() - start
            
            if result:
                results.append(result)
                success_count += 1
                lt_name = "双色球" if lottery_type == "ssq" else "大乐透"
                log(
                    f"[{success_count}/{len(dates)}] {lt_name} {draw_date}: "
                    f"id={result['prediction_id']}, 局数={result.get('dun_ju', 'N/A')} ({elapsed:.2f}s)",
                    "SUCCESS"
                )
            else:
                skip_count += 1
        
        logger.info(
            "自动推演完成: 成功 %d, 跳过 %d, 总计 %d",
            success_count, skip_count, len(dates)
        )
        
        log(f"推演完成: 成功 {success_count} 条, 跳过 {skip_count} 条")
        return results
        
    except Exception as e:
        log(f"自动推演失败: {e}", "ERROR")
        logger.exception("自动推演异常")
        return []


def step_auto_fetch():
    """步骤2：下载开奖号码"""
    print(f"\n{'─' * 80}")
    print(f"  📋 [2/3] 下载开奖号码")
    print(f"{'─' * 80}")
    
    try:
        from analysis.auto_fetch import fetch_latest_ssq, fetch_latest_lotto, fetch_with_retry
        
        # 双色球
        start = time.time()
        new_ssq, total_ssq = fetch_with_retry(fetch_latest_ssq, "双色球", max_retries=3, interval_seconds=1)
        elapsed_ssq = time.time() - start
        log(f"双色球: 新增 {new_ssq} 条, 总计 {total_ssq} 条 ({elapsed_ssq:.2f}s)")
        
        # 大乐透
        start = time.time()
        new_lotto, total_lotto = fetch_with_retry(fetch_latest_lotto, "大乐透", max_retries=3, interval_seconds=1)
        elapsed_lotto = time.time() - start
        log(f"大乐透: 新增 {new_lotto} 条, 总计 {total_lotto} 条 ({elapsed_lotto:.2f}s)")
        
        logger.info("下载开奖号码完成，双色球新增 %d，大乐透新增 %d", new_ssq, new_lotto)
        
    except Exception as e:
        log(f"下载开奖号码失败: {e}", "ERROR")
        logger.exception("下载异常")


def step_match_and_review():
    """步骤3：数据关联与复盘"""
    print(f"\n{'─' * 80}")
    print(f"  📋 [3/3] 数据关联与复盘")
    print(f"{'─' * 80}")
    
    try:
        from analysis.match_engine import match_and_review
        
        # 获取所有 pending 状态的推演记录
        with db_connection(DB_PATH) as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT draw_date, lottery_type 
                FROM auto_predictions 
                WHERE status = 'pending'
                ORDER BY draw_date DESC
            """)
            pending_records = cur.fetchall()
        
        if not pending_records:
            log("无待匹配的推演记录")
            return []
        
        log(f"发现 {len(pending_records)} 条待匹配记录，开始关联...")
        
        results = []
        success_count = 0
        
        for draw_date, lottery_type in pending_records:
            start = time.time()
            result = match_and_review(DB_PATH, lottery_type, draw_date)
            elapsed = time.time() - start
            
            if result:
                results.append(result)
                success_count += 1
                lt_name = "双色球" if lottery_type == "ssq" else "大乐透"
                best = result.get('best_strategy_name', 'N/A')
                hits = result.get('best_hit_count', 0)
                log(
                    f"[{success_count}/{len(pending_records)}] {lt_name} {draw_date}: "
                    f"最佳策略「{best}」命中 {hits} 个 ({elapsed:.2f}s)",
                    "SUCCESS"
                )
                
                if result.get('review_summary'):
                    log(f"  摘要: {result['review_summary']}")
        
        logger.info("数据关联完成: 成功 %d/%d", success_count, len(pending_records))
        log(f"关联完成: 成功 {success_count}/{len(pending_records)} 条")
        
        return results
        
    except Exception as e:
        log(f"数据关联失败: {e}", "ERROR")
        logger.exception("关联异常")


def show_status():
    """显示数据库状态"""
    with db_connection(DB_PATH) as conn:
        cur = conn.cursor()
        
        # 推演统计
        cur.execute("SELECT COUNT(*) FROM auto_predictions")
        total_pred = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM auto_predictions WHERE status='pending'")
        pending = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM auto_predictions WHERE status='matched'")
        matched = cur.fetchone()[0]
        
        # 复盘统计
        cur.execute("SELECT COUNT(*) FROM reviews")
        total_rev = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM reviews WHERE review_type='auto'")
        auto_rev = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM reviews WHERE review_type='manual'")
        manual_rev = cur.fetchone()[0]
        
        # 开奖统计
        cur.execute("SELECT COUNT(*) FROM lottery_results WHERE lottery_type='ssq'")
        ssq_total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM lottery_results WHERE lottery_type='lotto'")
        lotto_total = cur.fetchone()[0]
        
        # 待推演数量
        unpredicted = len(get_unpredicted_dates(9999))
    
    print(f"\n  📊 数据库状态:")
    print(f"     开奖数据: 双色球 {ssq_total} 期 + 大乐透 {lotto_total} 期")
    print(f"     推演记录: {total_pred} 条 (pending: {pending}, matched: {matched})")
    print(f"     待推演: {unpredicted} 个日期")
    print(f"     复盘记录: {total_rev} 条 (auto: {auto_rev}, manual: {manual_rev})")


def main():
    start_time = time.time()
    now = datetime.now(_TZ_CN).strftime('%Y-%m-%d %H:%M:%S')
    
    print(f"\n{'═' * 80}")
    print(f"  🚀 手动触发定时任务".center(78))
    print(f"{'═' * 80}")
    print(f"  ⏰ 时间: {now}")
    print(f"  📂 DB:  {DB_PATH}")
    
    show_status()
    
    predictions = step_auto_predict()
    step_auto_fetch()
    reviews = step_match_and_review() or []
    
    elapsed = time.time() - start_time
    
    print(f"\n{'═' * 80}")
    print(f"  ✅ 全部完成".center(82))
    print(f"     新增推演: {len(predictions)} 条")
    print(f"     新增复盘: {len(reviews)} 条")
    print(f"     总耗时:   {elapsed:.2f}s".center(82))
    print(f"{'═' * 80}\n")


if __name__ == '__main__':
    main()
