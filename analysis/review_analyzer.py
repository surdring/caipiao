"""AI 复盘分析引擎

基于 reviews 表中持久化的复盘数据进行聚合统计和AI分析报告生成。
采用规则引擎 + 模板填充方式，保证相同数据产生相同报告（可复现）。

核心函数:
- get_review_summary: 复盘概览数据
- get_strategy_stats: 各策略统计表现
- get_trend_data: 命中率趋势数据（滑动窗口）
- get_dimension_stats: 按维度分组统计
- get_review_details: 逐期复盘明细（分页）
- generate_ai_report: AI分析报告生成
"""

import json

from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

_LOTTERY_TYPE_NAMES = {'ssq': '双色球', 'lotto': '大乐透'}


def get_review_summary(db_path: str, lottery_type: str | None = None) -> dict:
    """获取复盘概览数据：总期数、已开奖期数、平均命中率"""
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        if lottery_type:
            cursor.execute(
                "SELECT COUNT(*), AVG(total_red_hits), AVG(total_blue_hits) FROM reviews WHERE lottery_type = ?",
                (lottery_type,)
            )
        else:
            cursor.execute(
                "SELECT COUNT(*), AVG(total_red_hits), AVG(total_blue_hits) FROM reviews"
            )
        row = cursor.fetchone()
        matched_count = row[0] or 0

        if lottery_type:
            cursor.execute(
                "SELECT COUNT(*) FROM auto_predictions WHERE lottery_type = ?",
                (lottery_type,)
            )
        else:
            cursor.execute("SELECT COUNT(*) FROM auto_predictions")
        total_count = cursor.fetchone()[0] or 0

        return {
            'totalPredictions': total_count,
            'matchedCount': matched_count,
            'avgRedHits': round(row[1] or 0, 2),
            'avgBlueHits': round(row[2] or 0, 2),
        }


def get_strategy_stats(db_path: str, lottery_type: str | None = None,
                       limit: int | None = None) -> list[dict]:
    """获取各策略统计表现，按平均命中数降序"""
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        if lottery_type:
            cursor.execute(
                """SELECT strategy_hits FROM reviews r
                   JOIN auto_predictions ap ON r.prediction_id = ap.id
                   WHERE ap.lottery_type = ?""",
                (lottery_type,)
            )
        else:
            cursor.execute("SELECT strategy_hits FROM reviews")
        rows = cursor.fetchall()

    strategy_accum: dict[int, dict] = {}
    for (sh_json,) in rows:
        if not sh_json:
            continue
        try:
            hits_list = json.loads(sh_json)
        except (json.JSONDecodeError, TypeError):
            continue
        for sh in hits_list:
            g = sh.get('group')
            if g is None:
                continue
            if g not in strategy_accum:
                strategy_accum[g] = {
                    'group': g,
                    'strategyName': sh.get('strategyName', ''),
                    'totalRedHits': 0,
                    'totalBlueHits': 0,
                    'totalTotalHits': 0,
                    'count': 0,
                }
            strategy_accum[g]['totalRedHits'] += sh.get('redHitCount', 0)
            strategy_accum[g]['totalBlueHits'] += sh.get('blueHitCount', 0)
            strategy_accum[g]['totalTotalHits'] += sh.get('totalHitCount', 0)
            strategy_accum[g]['count'] += 1

    results = []
    for g, acc in strategy_accum.items():
        cnt = acc['count']
        results.append({
            'group': g,
            'strategyName': acc['strategyName'],
            'totalPeriods': cnt,
            'avgRedHits': round(acc['totalRedHits'] / cnt, 2) if cnt else 0,
            'avgBlueHits': round(acc['totalBlueHits'] / cnt, 2) if cnt else 0,
            'avgTotalHits': round(acc['totalTotalHits'] / cnt, 2) if cnt else 0,
        })

    results.sort(key=lambda x: x['avgTotalHits'], reverse=True)

    if limit is not None:
        results = results[:limit]

    return results


def get_trend_data(db_path: str, lottery_type: str | None = None,
                   window: int = 30) -> list[dict]:
    """获取命中率趋势数据（按draw_date排序后每期策略5的命中数）"""
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        if lottery_type:
            cursor.execute(
                """SELECT r.draw_date, r.draw_no, r.strategy_hits
                   FROM reviews r
                   WHERE r.lottery_type = ?
                   ORDER BY r.draw_date DESC LIMIT ?""",
                (lottery_type, window)
            )
        else:
            cursor.execute(
                """SELECT r.draw_date, r.draw_no, r.strategy_hits
                   FROM reviews r
                   ORDER BY r.draw_date DESC LIMIT ?""",
                (window,)
            )
        rows = cursor.fetchall()

    results = []
    for draw_date, draw_no, sh_json in reversed(rows):
        point = {'drawDate': draw_date, 'drawNo': draw_no or '', 'values': {}}
        if sh_json:
            try:
                hits_list = json.loads(sh_json)
                for sh in hits_list:
                    g = sh.get('group')
                    if g is not None:
                        point['values'][g] = sh.get('totalHitCount', 0)
            except (json.JSONDecodeError, TypeError):
                pass
        results.append(point)

    return results


def get_dimension_stats(db_path: str, lottery_type: str | None = None,
                        dimension: str = 'dun_ju') -> list[dict]:
    """按维度分组统计各维度下策略5的表现"""
    dim_col = 'dun_ju' if dimension == 'dun_ju' else 'solar_term'

    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        if lottery_type:
            cursor.execute(
                f"""SELECT ap.{dim_col}, COUNT(*), AVG(r.total_red_hits), AVG(r.total_blue_hits),
                           AVG(r.best_hit_count)
                    FROM reviews r
                    JOIN auto_predictions ap ON r.prediction_id = ap.id
                    WHERE ap.lottery_type = ?
                    GROUP BY ap.{dim_col}
                    ORDER BY COUNT(*) DESC""",
                (lottery_type,)
            )
        else:
            cursor.execute(
                f"""SELECT ap.{dim_col}, COUNT(*), AVG(r.total_red_hits), AVG(r.total_blue_hits),
                           AVG(r.best_hit_count)
                    FROM reviews r
                    JOIN auto_predictions ap ON r.prediction_id = ap.id
                    GROUP BY ap.{dim_col}
                    ORDER BY COUNT(*) DESC"""
            )
        rows = cursor.fetchall()

    return [
        {
            'dimensionValue': row[0] or '',
            'periodCount': row[1] or 0,
            'avgRedHits': round(row[2] or 0, 2),
            'avgBlueHits': round(row[3] or 0, 2),
            'avgTotalHits': round(row[4] or 0, 2),
        }
        for row in rows
    ]


def get_review_details(db_path: str, lottery_type: str | None = None,
                       page: int = 1, page_size: int = 20) -> dict:
    """获取逐期复盘明细（分页）"""
    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        if lottery_type:
            count_sql = "SELECT COUNT(*) FROM reviews WHERE lottery_type = ?"
            count_params = (lottery_type,)
        else:
            count_sql = "SELECT COUNT(*) FROM reviews"
            count_params = ()

        cursor.execute(count_sql, count_params)
        total = cursor.fetchone()[0] or 0

        offset = (page - 1) * page_size

        if lottery_type:
            cursor.execute(
                """SELECT r.id, r.prediction_id, r.draw_date, r.lottery_type, r.draw_no,
                          r.review_type, r.strategy_hits, r.best_strategy_group,
                          r.best_strategy_name, r.best_hit_count,
                          r.total_red_hits, r.total_blue_hits,
                          r.review_summary, r.created_at,
                          ap.dun_type, ap.ju_number, ap.dun_ju, ap.strategies
                   FROM reviews r
                   JOIN auto_predictions ap ON r.prediction_id = ap.id
                   WHERE r.lottery_type = ?
                   ORDER BY r.draw_date DESC
                   LIMIT ? OFFSET ?""",
                (lottery_type, page_size, offset)
            )
        else:
            cursor.execute(
                """SELECT r.id, r.prediction_id, r.draw_date, r.lottery_type, r.draw_no,
                          r.review_type, r.strategy_hits, r.best_strategy_group,
                          r.best_strategy_name, r.best_hit_count,
                          r.total_red_hits, r.total_blue_hits,
                          r.review_summary, r.created_at,
                          ap.dun_type, ap.ju_number, ap.dun_ju, ap.strategies
                   FROM reviews r
                   JOIN auto_predictions ap ON r.prediction_id = ap.id
                   ORDER BY r.draw_date DESC
                   LIMIT ? OFFSET ?""",
                (page_size, offset)
            )
        rows = cursor.fetchall()

    items = []
    for row in rows:
        (rv_id, pred_id, draw_date, lt, draw_no, review_type, sh_json,
         best_grp, best_name, best_hc, total_red, total_blue,
         review_summary, created_at, dun_type, ju_number, dun_ju, strategies_json) = row

        sh_parsed = json.loads(sh_json) if sh_json else []
        strategies_parsed = json.loads(strategies_json) if strategies_json else []

        items.append({
            'id': rv_id,
            'predictionId': pred_id,
            'drawDate': draw_date,
            'lotteryType': lt,
            'drawNo': draw_no,
            'reviewType': review_type,
            'dunType': dun_type,
            'juNumber': ju_number,
            'dunJu': dun_ju,
            'strategies': strategies_parsed,
            'strategyHits': sh_parsed,
            'bestStrategyGroup': best_grp,
            'bestStrategyName': best_name,
            'bestHitCount': best_hc,
            'totalRedHits': total_red,
            'totalBlueHits': total_blue,
            'reviewSummary': review_summary,
            'createdAt': created_at,
        })

    return {
        'items': items,
        'total': total,
        'page': page,
        'pageSize': page_size,
        'totalPages': max(1, (total + page_size - 1) // page_size) if total > 0 else 0,
    }


def generate_ai_report(db_path: str, lottery_type: str | None = None,
                       range_label: str = '全部') -> str:
    """基于规则引擎生成 AI 分析报告文本（可复现）"""
    summary = get_review_summary(db_path, lottery_type)
    stats = get_strategy_stats(db_path, lottery_type)
    trend = get_trend_data(db_path, lottery_type, 30)
    dim_stats = get_dimension_stats(db_path, lottery_type, 'dun_ju')

    type_name = _LOTTERY_TYPE_NAMES.get(lottery_type, '全部') if lottery_type else '全部'
    lines = [f'【{range_label}·{type_name}·复盘总结】', '']

    lines.append(f'1. 总体表现：共推演 {summary["totalPredictions"]} 期，'
                 f'已复盘 {summary["matchedCount"]} 期。'
                 f'红球平均命中 {summary["avgRedHits"]}/6，'
                 f'蓝球平均命中 {summary["avgBlueHits"]}/1。')
    lines.append('')

    if stats:
        lines.append('2. 策略排名：')
        for i, s in enumerate(stats, 1):
            lines.append(f'   - {i}. {s["strategyName"]}：'
                         f'红球均命中 {s["avgRedHits"]}，'
                         f'蓝球均命中 {s["avgBlueHits"]}')
    else:
        lines.append('2. 策略排名：暂无复盘数据')
    lines.append('')

    lines.append('3. 趋势发现：')
    if len(trend) >= 5:
        recent = trend[-10:] if len(trend) >= 10 else trend[-5:]
        recent_avg = sum(
            sum(p['values'].values()) / max(1, len(p['values']))
            for p in recent
        ) / len(recent)
        all_avg = summary['avgRedHits'] + summary['avgBlueHits']
        if abs(recent_avg - all_avg) > 0.5:
            direction = '上升' if recent_avg > all_avg else '下降'
            lines.append(f'   - 近期命中率有{direction}趋势（近期均{recent_avg:.2f} vs 全局{all_avg:.2f}）')
        else:
            lines.append('   - 近期各策略命中率无明显趋势性变化，表现稳定。')
    else:
        lines.append('   - 复盘数据不足（<5期），暂无法判断趋势。')
    lines.append('')

    lines.append('4. 维度交叉分析：')
    if dim_stats:
        for ds in dim_stats[:3]:
            lines.append(f'   - {ds["dimensionValue"]}：{ds["periodCount"]}期，'
                         f'最佳策略均命中 {ds["avgTotalHits"]}')
    else:
        lines.append('   - 暂无维度统计数据')
    lines.append('')

    if stats:
        best = stats[0]
        lines.append(f'5. 改进建议：')
        lines.append(f'   - 当前表现最优为「{best["strategyName"]}」，'
                     f'红球均命中 {best["avgRedHits"]}/6')
        lines.append(f'   - 建议重点关注该策略推荐的号码组合')
    lines.append('')

    lines.append('6. 免责声明：彩票为独立随机事件，历史统计异常不等于未来预测有效。'
                 '本复盘报告仅供研究参考，不构成任何投注建议。')

    return '\n'.join(lines)