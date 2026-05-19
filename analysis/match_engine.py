"""推演-开奖匹配引擎

负责自动推演记录与实际开奖号码的匹配、命中计算、复盘记录生成。
提供 auto（自动联动）和 manual（手动触发）两种复盘模式。

核心函数:
- calculate_hits: 计算预测号码与开奖号码的命中情况
- generate_strategy_hits: 为全部策略生成命中统计
- generate_review_summary: 生成复盘结论文本
- match_and_review: 自动联动（auto_fetch 完成后调用）
- manual_review: 手动复盘（用户手动触发）
- get_prediction_with_result: 单条推演+开奖+复盘联合查询
- get_predictions_with_results: 批量推演+开奖+复盘联合查询
"""

import json
import os

from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db'
)

_LOTTERY_TYPE_NAMES = {
    'ssq': '双色球',
    'lotto': '大乐透',
}

_NUMBER_COUNTS = {
    'ssq': {'red': 6, 'blue': 1},
    'lotto': {'red': 5, 'blue': 2},
}


def calculate_hits(
    predicted_reds: list[str],
    predicted_blues: list[str],
    actual_reds: list[str],
    actual_blues: list[str],
) -> dict:
    """计算预测号码与开奖号码的命中情况

    对红球和蓝球分别做集合交集，得出命中号码列表和命中数量。

    :param predicted_reds: 预测红球列表，如 ['08','22','27']
    :param predicted_blues: 预测蓝球列表，如 ['05']
    :param actual_reds: 开奖红球列表，如 ['05','12','22']
    :param actual_blues: 开奖蓝球列表，如 ['05']
    :return: {
        redHitCount, blueHitCount, redHits, blueHits, totalHitCount
    }
    """
    predicted_reds_set = set(predicted_reds) if predicted_reds else set()
    predicted_blues_set = set(predicted_blues) if predicted_blues else set()
    actual_reds_set = set(actual_reds) if actual_reds else set()
    actual_blues_set = set(actual_blues) if actual_blues else set()

    red_hits = sorted(predicted_reds_set & actual_reds_set)
    blue_hits = sorted(predicted_blues_set & actual_blues_set)

    red_hit_count = len(red_hits)
    blue_hit_count = len(blue_hits)

    return {
        'redHitCount': red_hit_count,
        'blueHitCount': blue_hit_count,
        'redHits': red_hits,
        'blueHits': blue_hits,
        'totalHitCount': red_hit_count + blue_hit_count,
    }


def generate_strategy_hits(
    strategies_json: str,
    actual_reds: list[str],
    actual_blues: list[str],
) -> list[dict]:
    """为全部策略生成命中统计

    解析 auto_predictions.strategies 中的 JSON 数组，
    对每条策略调用 calculate_hits，附加策略元信息后返回。

    :param strategies_json: strategies 字段的 JSON 字符串，
        数组元素含 group / strategyName / red / blue 字段
    :param actual_reds: 开奖红球列表
    :param actual_blues: 开奖蓝球列表
    :return: 命中统计列表，每项包含:
        group, strategyName, predictedReds, predictedBlues,
        redHits, blueHits, redHitCount, blueHitCount, totalHitCount
    """
    if not strategies_json:
        return []

    try:
        strategies = json.loads(strategies_json)
    except (json.JSONDecodeError, TypeError) as e:
        logger.warning('strategies JSON 解析失败: %s', e)
        return []

    if not isinstance(strategies, list):
        logger.warning('strategies 不是数组类型')
        return []

    results = []
    for s in strategies:
        predicted_reds = s.get('red', []) or []
        predicted_blues = s.get('blue', []) or []

        hits = calculate_hits(predicted_reds, predicted_blues, actual_reds, actual_blues)

        results.append({
            'group': s.get('group'),
            'strategyName': s.get('strategyName', ''),
            'predictedReds': predicted_reds,
            'predictedBlues': predicted_blues,
            'redHits': hits['redHits'],
            'blueHits': hits['blueHits'],
            'redHitCount': hits['redHitCount'],
            'blueHitCount': hits['blueHitCount'],
            'totalHitCount': hits['totalHitCount'],
        })

    return results


def generate_review_summary(
    lottery_type: str,
    draw_date: str,
    strategy_hits: list[dict],
    best_group: int,
) -> str:
    """生成复盘结论文本

    格式示例:
    「双色球 2026-05-14 期复盘：综合加权策略命中 3/6+1/1，
      最佳策略为「吉门吉星宫位高频号」命中 4 个号码。」

    :param lottery_type: 彩种类型（ssq / lotto）
    :param draw_date: 开奖日期（YYYY-MM-DD）
    :param strategy_hits: generate_strategy_hits 的返回结果
    :param best_group: 最佳策略的 group 编号
    :return: 复盘结论文本
    """
    type_name = _LOTTERY_TYPE_NAMES.get(lottery_type, lottery_type)

    strategy_5 = None
    best_strategy = None
    for sh in strategy_hits:
        if sh.get('group') == 5:
            strategy_5 = sh
        if sh.get('group') == best_group:
            best_strategy = sh

    if strategy_5 is None:
        return f'{type_name} {draw_date} 期复盘：暂无综合加权策略命中数据'

    s5_name = strategy_5.get('strategyName', '综合加权策略')
    s5_red_hits = strategy_5.get('redHitCount', 0)
    s5_blue_hits = strategy_5.get('blueHitCount', 0)
    s5_red_total = len(strategy_5.get('predictedReds', []))
    s5_blue_total = len(strategy_5.get('predictedBlues', []))

    best_part = ''
    if best_strategy:
        best_name = best_strategy.get('strategyName', '')
        best_count = best_strategy.get('totalHitCount', 0)
        best_part = f'，最佳策略为「{best_name}」命中 {best_count} 个号码'

    return (
        f'{type_name} {draw_date} 期复盘：'
        f'{s5_name}命中 {s5_red_hits}/{s5_red_total}+{s5_blue_hits}/{s5_blue_total}'
        f'{best_part}。'
    )


def match_and_review(
    db_path: str,
    lottery_type: str,
    draw_date: str,
) -> dict | None:
    """自动联动：关联 auto_predictions 与开奖号码，生成复盘记录

    auto_fetch 完成后调用此函数：
    1. 查找 status='pending' 的 auto_predictions 记录
    2. 从 lottery_results VIEW 获取实际开奖号码
    3. 更新 auto_predictions.status='matched'，回填 draw_no
    4. 计算各组策略命中情况
    5. 确定最佳策略并生成复盘摘要
    6. 写入 reviews 表（INSERT OR REPLACE）

    :param db_path: 数据库文件路径
    :param lottery_type: 彩种类型（ssq / lotto）
    :param draw_date: 开奖日期（YYYY-MM-DD）
    :return: 复盘记录 dict，若无待匹配记录则返回 None
    """
    if lottery_type not in ('ssq', 'lotto'):
        logger.error('无效彩种类型: %s', lottery_type)
        return None

    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """SELECT id, draw_date, lottery_type, strategies
               FROM auto_predictions
               WHERE draw_date = ? AND lottery_type = ? AND status = 'pending'""",
            (draw_date, lottery_type),
        )
        prediction_row = cursor.fetchone()

        if not prediction_row:
            logger.info('无待匹配的 auto_predictions 记录: %s %s', lottery_type, draw_date)
            return None

        prediction_id = prediction_row[0]
        strategies_json = prediction_row[3]

        cursor.execute(
            'SELECT * FROM lottery_results WHERE draw_date = ? AND lottery_type = ?',
            (draw_date, lottery_type),
        )
        result_row = cursor.fetchone()

        if not result_row:
            logger.warning('lottery_results 中未找到开奖记录: %s %s', lottery_type, draw_date)
            return None

        draw_no = result_row[2]
        red_1 = result_row[3]
        red_2 = result_row[4]
        red_3 = result_row[5]
        red_4 = result_row[6]
        red_5 = result_row[7]
        red_6 = result_row[8]
        blue = result_row[9]
        blue_1 = result_row[10]
        blue_2 = result_row[11]

        if lottery_type == 'ssq':
            actual_reds = [red_1, red_2, red_3, red_4, red_5, red_6]
            actual_blues = [blue]
        else:
            actual_reds = [red_1, red_2, red_3, red_4, red_5]
            actual_blues = [blue_1, blue_2]

        actual_reds = [n for n in actual_reds if n is not None]
        actual_blues = [n for n in actual_blues if n is not None]

        cursor.execute(
            """UPDATE auto_predictions SET status = 'matched', draw_no = ?
               WHERE id = ?""",
            (draw_no, prediction_id),
        )
        logger.info('auto_predictions 已标记 matched: id=%s, draw_no=%s', prediction_id, draw_no)

        strategy_hits = generate_strategy_hits(strategies_json, actual_reds, actual_blues)

        best_group = None
        best_name = None
        best_hit_count = -1
        for sh in strategy_hits:
            tc = sh.get('totalHitCount', 0)
            if tc > best_hit_count:
                best_hit_count = tc
                best_group = sh.get('group')
                best_name = sh.get('strategyName')

        strategy_5_red_hits = 0
        strategy_5_blue_hits = 0
        for sh in strategy_hits:
            if sh.get('group') == 5:
                strategy_5_red_hits = sh.get('redHitCount', 0)
                strategy_5_blue_hits = sh.get('blueHitCount', 0)
                break

        review_summary = generate_review_summary(
            lottery_type, draw_date, strategy_hits, best_group,
        )

        strategy_hits_json = json.dumps(strategy_hits, ensure_ascii=False)

        cursor.execute(
            """INSERT OR REPLACE INTO reviews
               (prediction_id, draw_date, lottery_type, draw_no, review_type,
                strategy_hits, best_strategy_group, best_strategy_name,
                best_hit_count, total_red_hits, total_blue_hits, review_summary)
               VALUES (?, ?, ?, ?, 'auto', ?, ?, ?, ?, ?, ?, ?)""",
            (
                prediction_id, draw_date, lottery_type, draw_no,
                strategy_hits_json, best_group, best_name,
                best_hit_count, strategy_5_red_hits, strategy_5_blue_hits,
                review_summary,
            ),
        )

        conn.commit()
        logger.info('复盘记录已生成: prediction_id=%s, best=%s', prediction_id, best_name)

        return {
            'prediction_id': prediction_id,
            'draw_date': draw_date,
            'lottery_type': lottery_type,
            'draw_no': draw_no,
            'review_type': 'auto',
            'strategy_hits': strategy_hits,
            'best_strategy_group': best_group,
            'best_strategy_name': best_name,
            'best_hit_count': best_hit_count,
            'total_red_hits': strategy_5_red_hits,
            'total_blue_hits': strategy_5_blue_hits,
            'review_summary': review_summary,
        }


def manual_review(
    db_path: str,
    prediction_id: int,
) -> dict | None:
    """手动复盘：按 prediction_id 重新执行匹配逻辑

    与 match_and_review 逻辑一致，但 review_type='manual'。
    适用场景：用户对任意 auto_predictions 记录手动触发复盘。

    :param db_path: 数据库文件路径
    :param prediction_id: auto_predictions 记录的主键 ID
    :return: 复盘记录 dict，若 prediction 不存在则返回 None
    """
    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """SELECT id, draw_date, lottery_type, strategies
               FROM auto_predictions WHERE id = ?""",
            (prediction_id,),
        )
        prediction_row = cursor.fetchone()

        if not prediction_row:
            logger.warning('auto_predictions 记录不存在: id=%s', prediction_id)
            return None

        draw_date = prediction_row[1]
        lottery_type = prediction_row[2]
        strategies_json = prediction_row[3]

        cursor.execute(
            'SELECT * FROM lottery_results WHERE draw_date = ? AND lottery_type = ?',
            (draw_date, lottery_type),
        )
        result_row = cursor.fetchone()

        if not result_row:
            logger.warning(
                'lottery_results 中未找到开奖记录: %s %s', lottery_type, draw_date,
            )
            return None

        draw_no = result_row[2]
        red_1 = result_row[3]
        red_2 = result_row[4]
        red_3 = result_row[5]
        red_4 = result_row[6]
        red_5 = result_row[7]
        red_6 = result_row[8]
        blue = result_row[9]
        blue_1 = result_row[10]
        blue_2 = result_row[11]

        if lottery_type == 'ssq':
            actual_reds = [red_1, red_2, red_3, red_4, red_5, red_6]
            actual_blues = [blue]
        else:
            actual_reds = [red_1, red_2, red_3, red_4, red_5]
            actual_blues = [blue_1, blue_2]

        actual_reds = [n for n in actual_reds if n is not None]
        actual_blues = [n for n in actual_blues if n is not None]

        strategy_hits = generate_strategy_hits(strategies_json, actual_reds, actual_blues)

        best_group = None
        best_name = None
        best_hit_count = -1
        for sh in strategy_hits:
            tc = sh.get('totalHitCount', 0)
            if tc > best_hit_count:
                best_hit_count = tc
                best_group = sh.get('group')
                best_name = sh.get('strategyName')

        strategy_5_red_hits = 0
        strategy_5_blue_hits = 0
        for sh in strategy_hits:
            if sh.get('group') == 5:
                strategy_5_red_hits = sh.get('redHitCount', 0)
                strategy_5_blue_hits = sh.get('blueHitCount', 0)
                break

        review_summary = generate_review_summary(
            lottery_type, draw_date, strategy_hits, best_group,
        )

        strategy_hits_json = json.dumps(strategy_hits, ensure_ascii=False)

        cursor.execute(
            """INSERT OR REPLACE INTO reviews
               (prediction_id, draw_date, lottery_type, draw_no, review_type,
                strategy_hits, best_strategy_group, best_strategy_name,
                best_hit_count, total_red_hits, total_blue_hits, review_summary)
               VALUES (?, ?, ?, ?, 'manual', ?, ?, ?, ?, ?, ?, ?)""",
            (
                prediction_id, draw_date, lottery_type, draw_no,
                strategy_hits_json, best_group, best_name,
                best_hit_count, strategy_5_red_hits, strategy_5_blue_hits,
                review_summary,
            ),
        )

        conn.commit()
        logger.info('手动复盘记录已生成: prediction_id=%s', prediction_id)

        return {
            'prediction_id': prediction_id,
            'draw_date': draw_date,
            'lottery_type': lottery_type,
            'draw_no': draw_no,
            'review_type': 'manual',
            'strategy_hits': strategy_hits,
            'best_strategy_group': best_group,
            'best_strategy_name': best_name,
            'best_hit_count': best_hit_count,
            'total_red_hits': strategy_5_red_hits,
            'total_blue_hits': strategy_5_blue_hits,
            'review_summary': review_summary,
        }


def get_prediction_with_result(
    db_path: str,
    prediction_id: int,
) -> dict | None:
    """查询单条推演记录及其开奖结果和复盘信息

    联合 auto_predictions + lottery_results + reviews 三表查询。

    :param db_path: 数据库文件路径
    :param prediction_id: auto_predictions 记录的主键 ID
    :return: 包含推演、开奖、复盘全部字段的 dict，不存在则返回 None
    """
    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """SELECT
                 ap.id, ap.draw_date, ap.lottery_type, ap.draw_no,
                 ap.dun_type, ap.ju_number, ap.dun_ju, ap.yuan,
                 ap.solar_term, ap.day_gan, ap.day_zhi, ap.xun_shou,
                 ap.qimen_data, ap.strategies, ap.stats,
                 ap.process_log, ap.status, ap.created_at,
                 lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
                 lr.blue, lr.blue_1, lr.blue_2,
                 rv.id AS review_id, rv.review_type, rv.strategy_hits,
                 rv.best_strategy_group, rv.best_strategy_name,
                 rv.best_hit_count, rv.total_red_hits, rv.total_blue_hits,
                 rv.review_summary, rv.created_at AS review_created_at
               FROM auto_predictions ap
               LEFT JOIN lottery_results lr
                 ON ap.draw_date = lr.draw_date AND ap.lottery_type = lr.lottery_type
               LEFT JOIN reviews rv
                 ON rv.prediction_id = ap.id
               WHERE ap.id = ?""",
            (prediction_id,),
        )
        row = cursor.fetchone()

        if not row:
            return None

        return _build_prediction_result_dict(row)


def get_predictions_with_results(
    db_path: str,
    lottery_type_filter: str | None = None,
) -> list[dict]:
    """查询推演记录列表及其开奖结果和复盘信息

    联合 auto_predictions + lottery_results + reviews 三表查询。
    支持按彩种类型过滤。

    :param db_path: 数据库文件路径
    :param lottery_type_filter: 可选，彩种类型过滤（ssq / lotto）
    :return: 推演记录列表，每条包含推演、开奖、复盘全部字段
    """
    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        if lottery_type_filter:
            cursor.execute(
                """SELECT
                     ap.id, ap.draw_date, ap.lottery_type, ap.draw_no,
                     ap.dun_type, ap.ju_number, ap.dun_ju, ap.yuan,
                     ap.solar_term, ap.day_gan, ap.day_zhi, ap.xun_shou,
                     ap.qimen_data, ap.strategies, ap.stats,
                     ap.process_log, ap.status, ap.created_at,
                     lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
                     lr.blue, lr.blue_1, lr.blue_2,
                     rv.id AS review_id, rv.review_type, rv.strategy_hits,
                     rv.best_strategy_group, rv.best_strategy_name,
                     rv.best_hit_count, rv.total_red_hits, rv.total_blue_hits,
                     rv.review_summary, rv.created_at AS review_created_at
                   FROM auto_predictions ap
                   LEFT JOIN lottery_results lr
                     ON ap.draw_date = lr.draw_date AND ap.lottery_type = lr.lottery_type
                   LEFT JOIN reviews rv
                     ON rv.prediction_id = ap.id
                   WHERE ap.lottery_type = ?
                   ORDER BY ap.draw_date DESC, ap.id DESC""",
                (lottery_type_filter,),
            )
        else:
            cursor.execute(
                """SELECT
                     ap.id, ap.draw_date, ap.lottery_type, ap.draw_no,
                     ap.dun_type, ap.ju_number, ap.dun_ju, ap.yuan,
                     ap.solar_term, ap.day_gan, ap.day_zhi, ap.xun_shou,
                     ap.qimen_data, ap.strategies, ap.stats,
                     ap.process_log, ap.status, ap.created_at,
                     lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
                     lr.blue, lr.blue_1, lr.blue_2,
                     rv.id AS review_id, rv.review_type, rv.strategy_hits,
                     rv.best_strategy_group, rv.best_strategy_name,
                     rv.best_hit_count, rv.total_red_hits, rv.total_blue_hits,
                     rv.review_summary, rv.created_at AS review_created_at
                   FROM auto_predictions ap
                   LEFT JOIN lottery_results lr
                     ON ap.draw_date = lr.draw_date AND ap.lottery_type = lr.lottery_type
                   LEFT JOIN reviews rv
                     ON rv.prediction_id = ap.id
                   ORDER BY ap.draw_date DESC, ap.id DESC""",
            )

        rows = cursor.fetchall()
        return [_build_prediction_result_dict(row) for row in rows]


def _build_prediction_result_dict(row: tuple) -> dict:
    """将联合查询行转换为前端友好的 dict

    对 JSON 字段进行解析，对开奖号码进行结构化整理。

    :param row: 联合查询结果行
    :return: 结构化 dict
    """
    (
        ap_id, draw_date, lottery_type, draw_no,
        dun_type, ju_number, dun_ju, yuan,
        solar_term, day_gan, day_zhi, xun_shou,
        qimen_data, strategies, stats,
        process_log, status, created_at,
        red_1, red_2, red_3, red_4, red_5, red_6,
        blue, blue_1, blue_2,
        review_id, review_type, strategy_hits_json,
        best_strategy_group, best_strategy_name,
        best_hit_count, total_red_hits, total_blue_hits,
        review_summary, review_created_at,
    ) = row

    qimen = _safe_json_parse(qimen_data)
    strategies_parsed = _safe_json_parse(strategies, [])
    stats_parsed = _safe_json_parse(stats)
    process_log_parsed = _safe_json_parse(process_log, [])
    strategy_hits_parsed = _safe_json_parse(strategy_hits_json, [])

    result = {}
    if red_1 is not None:
        if lottery_type == 'ssq':
            result['reds'] = [red_1, red_2, red_3, red_4, red_5, red_6]
            result['blues'] = [blue] if blue is not None else []
        else:
            result['reds'] = [r for r in [red_1, red_2, red_3, red_4, red_5] if r is not None]
            result['blues'] = [b for b in [blue_1, blue_2] if b is not None]

    review = None
    if review_id is not None:
        review = {
            'id': review_id,
            'reviewType': review_type,
            'strategyHits': strategy_hits_parsed,
            'bestStrategyGroup': best_strategy_group,
            'bestStrategyName': best_strategy_name,
            'bestHitCount': best_hit_count,
            'totalRedHits': total_red_hits,
            'totalBlueHits': total_blue_hits,
            'reviewSummary': review_summary,
            'createdAt': review_created_at,
        }

    return {
        'id': ap_id,
        'drawDate': draw_date,
        'lotteryType': lottery_type,
        'drawNo': draw_no,
        'dunType': dun_type,
        'juNumber': ju_number,
        'dunJu': dun_ju,
        'yuan': yuan,
        'solarTerm': solar_term,
        'dayGan': day_gan,
        'dayZhi': day_zhi,
        'xunShou': xun_shou,
        'qimen': qimen,
        'strategies': strategies_parsed,
        'stats': stats_parsed,
        'processLog': process_log_parsed,
        'status': status,
        'createdAt': created_at,
        'result': result if result else None,
        'review': review,
    }


def _safe_json_parse(data: str | None, default=None):
    """安全解析 JSON 字符串，解析失败返回默认值"""
    if data is None:
        return default
    try:
        return json.loads(data)
    except (json.JSONDecodeError, TypeError):
        return default