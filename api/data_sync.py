"""推演前数据同步模块 - 确保原始数据→标签→基线三者一致且最新"""
import os
from datetime import datetime, timezone, timedelta
from typing import Optional
from utils.logger import get_logger
from utils.db import db_connection
from config.config_parser import DEFAULT_CONFIG

logger = get_logger(__name__)
_TZ_CN = timezone(timedelta(hours=8))
_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db')

# 数据同步阈值配置（优先使用 config.yaml，缺失时使用默认值）
_SSQ_FORCE_FULL_THRESHOLD_DAYS = DEFAULT_CONFIG['data_sync']['ssq_force_full_threshold_days']


def _db(p):
    return p or _DB


def _count_raw(lt, db):
    with db_connection(db) as c:
        cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM ssq" if lt == 'ssq' else "SELECT COUNT(*) FROM lotto")
        return cur.fetchone()[0]


def _count_labeled(lt, db):
    with db_connection(db) as c:
        cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM qimen_labels WHERE lottery_type=?", (lt,))
        return cur.fetchone()[0]


def _latest_raw(lt, db):
    """获取原始开奖表最新日期

    注意：ssq表的no字段实际存储开奖日期(YYYY-MM-DD)，date字段存储期号
    详见 data_loader.py 第19-22行注释。lotto表的lotteryDrawTime存储日期。

    全量下载(force_full)后，更早记录的no字段可能暂存期号格式（如'2003001'），
    需用 WHERE no LIKE '____-__-__' 过滤，确保只取日期格式记录。
    """
    with db_connection(db) as c:
        cur = c.cursor()
        if lt == 'ssq':
            # ssq: no字段=日期, date字段=期号（字段语义反直觉，见data_loader.py）
            # 过滤期号格式，只保留 YYYY-MM-DD 格式的日期记录
            cur.execute("SELECT MAX(no) FROM ssq WHERE no LIKE '____-__-__'")
        else:
            cur.execute("SELECT MAX(lotteryDrawTime) FROM lotto")
        r = cur.fetchone()
        return r[0] if r and r[0] else None


def _baseline_last(lt, db):
    with db_connection(db) as c:
        cur = c.cursor()
        cur.execute("SELECT MAX(last_update) FROM statistics_baseline WHERE lottery_type=?", (lt,))
        r = cur.fetchone()
        return r[0] if r and r[0] else None


def _baseline_max_total(lt, db):
    with db_connection(db) as c:
        cur = c.cursor()
        cur.execute("SELECT MAX(total_count) FROM statistics_baseline WHERE lottery_type=?", (lt,))
        r = cur.fetchone()
        return r[0] if r and r[0] else 0


def _step1_crawl(lottery_type: str, db: str) -> str:
    """步骤1: 检查并补充原始开奖数据"""
    logger.info("[数据同步/1] 检查原始开奖数据新鲜度: %s", lottery_type)
    raw_count = _count_raw(lottery_type, db)
    latest = _latest_raw(lottery_type, db)
    if latest:
        days = (datetime.now(_TZ_CN).replace(tzinfo=None) - datetime.strptime(latest[:10], '%Y-%m-%d')).days
        logger.info("[数据同步/1] %s: %d条, 最新%s, 距今%d天", lottery_type, raw_count, latest[:10], days)
    else:
        days = 999
        logger.warning("[数据同步/1] %s: %d条, 无最新日期", lottery_type, raw_count)
    if days < 1:
        logger.info("[数据同步/1] %s 原始数据已是最新", lottery_type)
        return "原始数据已是最新"
    try:
        from crawler_integration import auto_update_before_query
        # 双色球超过阈值天数 → 触发500.com全量下载（CWL补充模式上限50期，无法覆盖长时间空缺）
        force_full = (lottery_type == 'ssq' and days > _SSQ_FORCE_FULL_THRESHOLD_DAYS)
        if force_full:
            logger.warning(
                "[数据同步/1] %s 数据已过期 %d 天（超过%d天阈值），触发全量下载（500.com接口，3400+期）",
                lottery_type, days, _SSQ_FORCE_FULL_THRESHOLD_DAYS,
            )
        else:
            logger.info("[数据同步/1] %s 数据已过期 %d 天，正在爬取补充...", lottery_type, days)
        res = auto_update_before_query(
            lottery_type=lottery_type, max_days=1, force_full=force_full,
        )
        ins = res.get('results', {}).get(lottery_type, {}).get('inserted', 0)
        logger.info("[数据同步/1] %s 数据补充完成: 新增%d条", lottery_type, ins)
        return f"数据补充: 新增{ins}条"
    except ImportError:
        logger.warning("[数据同步/1] 爬虫模块不可用")
        return "爬虫模块不可用"
    except Exception as e:
        logger.error("[数据同步/1] 数据补充失败: %s", e)
        raise RuntimeError(f"数据补充失败: {e}") from e


def _step2_label(lottery_type, db):
    """步骤2: 检查并补充排盘标签"""
    logger.info("[数据同步/2] 检查排盘标签完整性: %s", lottery_type)
    raw_count = _count_raw(lottery_type, db)
    labeled = _count_labeled(lottery_type, db)
    gap = raw_count - labeled
    logger.info("[数据同步/2] %s 原始%d条, 已标记%d条, 未标记%d条", lottery_type, raw_count, labeled, gap)
    if gap <= 0:
        logger.info("[数据同步/2] %s 排盘标签已完整", lottery_type)
        return "标签已完整"
    try:
        from analysis.data_loader import load_lottery_data
        from analysis.label_generator import generate_labels_for_records, save_labels_to_db
        logger.info("[数据同步/2] %s 正在为%d条新记录生成排盘标签...", lottery_type, gap)
        records = load_lottery_data(lottery_type, db)
        with db_connection(db) as c:
            cur = c.cursor()
            cur.execute("SELECT draw_date FROM qimen_labels WHERE lottery_type=?", (lottery_type,))
            done = {r[0] for r in cur.fetchall()}
        new = [r for r in records if r.get('date') not in done]
        if new:
            lab = generate_labels_for_records(new, lottery_type)
            saved = save_labels_to_db(lab, lottery_type, db)
            logger.info("[数据同步/2] %s 标签补充完成: %d条", lottery_type, saved)
            return f"标签补充: {saved}条"
        return "标签已是最新"
    except ImportError:
        logger.warning("[数据同步/2] 标签模块不可用")
        return "标签模块不可用"
    except Exception as e:
        logger.error("[数据同步/2] 标签生成失败: %s", e)
        raise RuntimeError(f"标签生成失败: {e}") from e


def _step3_baseline(lottery_type, db):
    """步骤3: 检查并更新统计基线"""
    logger.info("[数据同步/3] 检查统计基线新鲜度: %s", lottery_type)
    bl_last = _baseline_last(lottery_type, db)
    labeled = _count_labeled(lottery_type, db)
    need = not bl_last
    if bl_last:
        logger.info("[数据同步/3] %s 基线最后更新: %s", lottery_type, bl_last)
    if not need:
        bt = _baseline_max_total(lottery_type, db)
        if labeled > bt:
            need = True
            logger.info("[数据同步/3] %s 标签%d > 基线覆盖%d, 需要更新", lottery_type, labeled, bt)
    if not need:
        logger.info("[数据同步/3] %s 统计基线已是最新", lottery_type)
        return "基线已是最新"
    try:
        from analysis.frequency import (
            calculate_frequency_by_ju, calculate_frequency_by_wuxing,
            calculate_frequency_by_star, calculate_frequency_by_door,
            calculate_frequency_by_god, calculate_frequency_by_qi_yi,
            save_frequency_to_baseline,
        )
        from analysis.chi_square import chi_square_test, save_chi_square_results
        logger.info("[数据同步/3] %s 正在全量重算统计基线...", lottery_type)
        for dim, fn in [("dun_ju", calculate_frequency_by_ju),
                        ("wuxing", calculate_frequency_by_wuxing),
                        ("star", calculate_frequency_by_star),
                        ("door", calculate_frequency_by_door),
                        ("god", calculate_frequency_by_god),
                        ("qi_yi", calculate_frequency_by_qi_yi)]:
            freq = fn(lottery_type, db_path=db)
            save_frequency_to_baseline(lottery_type, dim, freq, db)
            logger.info("[数据同步/3] %s/%s 频次已保存", lottery_type, dim)
        # 蓝球维度
        freq_ju_blue = calculate_frequency_by_ju(lottery_type, 'blue', db_path=db)
        save_frequency_to_baseline(lottery_type, "dun_ju_blue", freq_ju_blue, db)
        logger.info("[数据同步/3] %s/dun_ju_blue 频次已保存", lottery_type)
        wuxing_blue_freq = calculate_frequency_by_wuxing(lottery_type, 'blue', db_path=db)
        save_frequency_to_baseline(lottery_type, "wuxing_blue", wuxing_blue_freq, db)
        logger.info("[数据同步/3] %s/wuxing_blue 频次已保存", lottery_type)
        for scheme in ['A', 'B']:
            try:
                res = chi_square_test(lottery_type, scheme, db_path=db)
                if res:
                    save_chi_square_results(res, lottery_type, db_path=db)
                    logger.info("[数据同步/3] %s 方案%s 卡方: %d条", lottery_type, scheme, len(res))
            except Exception as e:
                logger.warning("[数据同步/3] %s 方案%s 卡方失败: %s", lottery_type, scheme, e)
        try:
            from analysis.incremental_update import invalidate_baseline_cache
            invalidate_baseline_cache(lottery_type)
        except ImportError:
            pass
        logger.info("[数据同步/3] %s 统计基线重算完成", lottery_type)
        return "基线全量重算完成"
    except ImportError:
        logger.warning("[数据同步/3] 统计模块不可用")
        return "统计模块不可用"
    except Exception as e:
        logger.error("[数据同步/3] 基线更新失败: %s", e)
        raise RuntimeError(f"基线更新失败: {e}") from e


def _step4_validate(lottery_type, db):
    """步骤4: 验证基线数据可用，不可用则抛异常"""
    logger.info("[数据同步/4] 验证基线数据可用性: %s", lottery_type)
    with db_connection(db) as c:
        cur = c.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM statistics_baseline "
            "WHERE lottery_type=? AND frequency_data IS NOT NULL",
            (lottery_type,),
        )
        available = cur.fetchone()[0]
    if available == 0:
        raise RuntimeError(
            f"{lottery_type} 统计基线数据不可用，请先执行数据初始化流程 (python main.py --init)"
        )
    logger.info("[数据同步/4] %s 基线验证通过: %d条频次记录可用", lottery_type, available)


def ensure_data_freshness(lottery_type: str, db_path: Optional[str] = None) -> dict:
    """推演前数据同步入口：确保原始数据/标签/基线三者一致且最新

    Raises:
        RuntimeError: 数据同步后基线仍不可用
    """
    db = _db(db_path)
    steps = []
    steps.append(_step1_crawl(lottery_type, db))
    steps.append(_step2_label(lottery_type, db))
    steps.append(_step3_baseline(lottery_type, db))
    _step4_validate(lottery_type, db)
    logger.info("[数据同步] %s 同步完成: %s", lottery_type, " | ".join(steps))
    return {"steps": steps}
