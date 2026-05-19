"""每日自动推演模块

在开奖日自动执行奇门排盘推演，生成5组策略号码并归档到 auto_predictions 表。
"""

import json
import os
from datetime import datetime, timezone, timedelta

from utils.db import db_connection
from utils.logger import get_logger

logger = get_logger(__name__)

_TZ_CN = timezone(timedelta(hours=8))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(_PROJECT_ROOT, 'caipiao.db')

SSQ_DRAW_DAYS = {1, 3, 6}
LOTTO_DRAW_DAYS = {0, 2, 5}


def get_today_lottery_types() -> list[str]:
    today = datetime.now(_TZ_CN)
    weekday = today.weekday()
    types = []
    if weekday in SSQ_DRAW_DAYS:
        types.append('ssq')
    if weekday in LOTTO_DRAW_DAYS:
        types.append('lotto')
    return types


def auto_predict_single(db_path: str, lottery_type: str, draw_date: str) -> dict | None:
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM auto_predictions WHERE draw_date = ? AND lottery_type = ?",
            (draw_date, lottery_type)
        )
        if cursor.fetchone():
            logger.info('%s %s 已存在自动推演记录，跳过（幂等）', lottery_type, draw_date)
            return None

    try:
        from datetime import datetime
        dt = datetime.strptime(draw_date, '%Y-%m-%d')
        from qimen.qimen_engine import generate_qimen_chart
        chart = generate_qimen_chart(dt)
    except Exception as e:
        logger.error('%s %s 排盘失败: %s', lottery_type, draw_date, e)
        return None

    try:
        from analysis.number_generator import generate_reference_numbers
        strategies, _ = generate_reference_numbers(chart, lottery_type)
    except Exception as e:
        logger.error('%s %s 策略生成失败: %s', lottery_type, draw_date, e)
        return None

    qimen_data = {
        'solar_term': chart.get('solar_term', ''),
        'dun_type': chart.get('dun_type', ''),
        'ju_number': chart.get('ju_number', 0),
        'yuan': chart.get('yuan', ''),
        'date': draw_date,
        'time': '20:00',
        'xun_shou': chart.get('xun_shou', ''),
        'earth_plate': chart.get('earth_plate', {}),
        'star_plate': chart.get('star_plate', {}),
        'door_plate': chart.get('door_plate', {}),
        'god_plate': chart.get('god_plate', {}),
    }

    qimen_json = json.dumps(qimen_data, ensure_ascii=False)
    strategies_json = json.dumps(strategies, ensure_ascii=False)
    stats = {'chiSquareP': 0, 'pAdjusted': 0, 'cramersV': 0}
    stats_json = json.dumps(stats, ensure_ascii=False)
    process_log_json = json.dumps([], ensure_ascii=False)

    dun_type = chart.get('dun_type', '')
    ju_number = chart.get('ju_number', 0)
    dun_ju = f'{dun_type}{ju_number}' if dun_type and ju_number else ''
    yuan = chart.get('yuan', '')
    solar_term = chart.get('solar_term', '')
    day_gan = chart.get('day_gan', '')
    day_zhi = chart.get('day_zhi', '')
    xun_shou = chart.get('xun_shou', '')

    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """INSERT OR IGNORE INTO auto_predictions
               (draw_date, lottery_type, dun_type, ju_number, dun_ju, yuan,
                solar_term, day_gan, day_zhi, xun_shou,
                qimen_data, strategies, stats, process_log, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
            (draw_date, lottery_type, dun_type, ju_number, dun_ju, yuan,
             solar_term, day_gan, day_zhi, xun_shou,
             qimen_json, strategies_json, stats_json, process_log_json)
        )
        conn.commit()
        prediction_id = cursor.lastrowid
        logger.info('自动推演完成: %s %s, id=%s', lottery_type, draw_date, prediction_id)

        return {
            'prediction_id': prediction_id,
            'draw_date': draw_date,
            'lottery_type': lottery_type,
            'dun_ju': dun_ju,
        }


def auto_predict_today(db_path: str = DB_PATH) -> list[dict]:
    types = get_today_lottery_types()
    if not types:
        logger.info('今日无开奖彩种，跳过自动推演')
        return []

    today_str = datetime.now(_TZ_CN).strftime('%Y-%m-%d')
    results = []
    for lt in types:
        result = auto_predict_single(db_path, lt, today_str)
        if result:
            results.append(result)
    return results
