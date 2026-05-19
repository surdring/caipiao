"""
主入口模块

提供命令行接口，协调各模块执行三种运行模式：
- 初始化模式: python main.py --init
- 每日触发模式: python main.py --daily --lottery ssq|lotto|ssq,lotto
- 单次查询模式: python main.py --query --date YYYY-MM-DD --lottery ssq|lotto

设计依据: design.md §模块8 主入口模块
需求依据: requirements.md §需求8 系统运行模式
"""

import argparse
import sys
import os
import re
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

# 东八区时区（开奖时间 21:15/21:25 均在 UTC+8）
_TZ_CN = timezone(timedelta(hours=8))

# ============================================================
# 本地模块导入（Phase 1-2 已完成，可直接导入）
# ============================================================
from config import load_config
from utils.logger import setup_logging, get_logger
from utils.db import close_all_connections, vacuum_database
from analysis.db_schema import create_all_tables
from qimen.qimen_engine import generate_qimen_chart

# ============================================================
# Phase 3-7 模块（尚未实现，try-import 降级）
# 降级策略：模块不可用时记录日志并跳过该步骤，而非崩溃
# ============================================================
try:
    from analysis.data_loader import load_lottery_data
    _HAS_DATA_LOADER = True
except ImportError:
    _HAS_DATA_LOADER = False

try:
    from analysis.label_generator import generate_labels_for_records, save_labels_to_db
    _HAS_LABEL_GENERATOR = True
except ImportError:
    _HAS_LABEL_GENERATOR = False

try:
    from analysis.mapping import map_numbers_scheme_a, map_numbers_scheme_b
    _HAS_MAPPING = True
except ImportError:
    _HAS_MAPPING = False

try:
    from analysis.chi_square import (
        chi_square_test, calculate_test_count, save_chi_square_results
    )
    _HAS_CHI_SQUARE = True
except ImportError:
    _HAS_CHI_SQUARE = False

try:
    from analysis.z_score import detect_anomalies, save_z_score_anomalies
    _HAS_Z_SCORE = True
except ImportError:
    _HAS_Z_SCORE = False

try:
    from analysis.frequency import (
        calculate_frequency_by_ju,
        calculate_frequency_by_wuxing,
        calculate_frequency_by_star,
        calculate_frequency_by_door,
        calculate_frequency_by_god,
        calculate_frequency_by_qi_yi,
        save_frequency_to_baseline,
    )
    _HAS_FREQUENCY = True
except ImportError:
    _HAS_FREQUENCY = False

try:
    from analysis.incremental_update import (
        incremental_update_frequency,
        incremental_update_zscore,
        incremental_update_chi_square,
        incremental_update_anomalies,
        load_statistics_baseline,
        save_updated_baseline,
    )
    _HAS_INCREMENTAL_UPDATE = True
except ImportError:
    _HAS_INCREMENTAL_UPDATE = False

try:
    from analysis.complementary import complementary_analysis
    _HAS_COMPLEMENTARY = True
except ImportError:
    _HAS_COMPLEMENTARY = False

try:
    from analysis.number_generator import generate_reference_numbers
    _HAS_NUMBER_GENERATOR = True
except ImportError:
    _HAS_NUMBER_GENERATOR = False

try:
    from analysis.report import generate_report
    _HAS_REPORT = True
except ImportError:
    _HAS_REPORT = False

try:
    from visualization.charts import (
        plot_jiugong_heatmap,
        plot_ju_number_frequency_matrix,
        plot_wuxing_frequency_comparison,
        plot_p_value_distribution,
    )
    _HAS_VISUALIZATION = True
except ImportError:
    _HAS_VISUALIZATION = False

try:
    from crawler_integration import auto_update_before_query, determine_today_lottery_types
    _HAS_CRAWLER = True
except ImportError:
    _HAS_CRAWLER = False

# ============================================================
# 常量
# ============================================================
VALID_LOTTERY_TYPES = {"ssq", "lotto"}
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

DISCLAIMER = "⚠ 免责声明：彩票为独立随机事件，历史统计异常不等于未来预测有效。本系统为事后统计实验，非前瞻性预测工具。"

logger = get_logger(__name__)


# ============================================================
# 工具函数
# ============================================================
def _run_if_available(
    has_flag: bool, label: str, fn: Callable[[], None], *, critical: bool = False
) -> None:
    """模块可用时执行 fn，不可用时记录降级日志。

    统一封装降级检查模式，消除 DRY 违反（P2-2 修复）。
    关键步骤（critical=True）执行失败时抛出 RuntimeError，防止下游步骤
    基于空/损坏数据继续运行并产出误导性报告。

    :param has_flag: 模块是否可用
    :param label: 步骤标签（用于日志）
    :param fn: 步骤执行函数
    :param critical: 是否为关键步骤，失败时是否中断流程
    """
    if not has_flag:
        logger.warning("%s模块尚未实现，跳过", label)
        if critical:
            raise RuntimeError(f"{label}模块不可用，初始化无法继续")
        return
    try:
        fn()
    except Exception as e:
        logger.error("%s失败: %s", label, str(e))
        if critical:
            raise RuntimeError(f"{label}执行失败，初始化中断: {e}") from e


def _check_venv() -> bool:
    """检查是否在项目虚拟环境中运行。

    依据 AGENTS.md 第8条：执行任何 Python 命令前，必须先激活虚拟环境。

    :return: 是否在虚拟环境中运行
    """
    project_root = os.path.dirname(os.path.abspath(__file__))
    expected_venv = os.path.join(project_root, ".venv")
    return (
        sys.prefix.startswith(expected_venv)
        or os.getenv("VIRTUAL_ENV", "").startswith(expected_venv)
    )


def _log_mode_complete(mode_name: str, start_time: datetime, threshold: float) -> None:
    """输出模式完成日志（含免责声明和性能警告）。

    确保免责声明始终输出（R2-2 修复）。

    :param mode_name: 模式名称
    :param start_time: 开始时间
    :param threshold: 性能阈值（秒）
    """
    elapsed = (datetime.now(_TZ_CN) - start_time).total_seconds()
    logger.info("=" * 60)
    logger.info("%s完成，耗时 %.1f 秒", mode_name, elapsed)
    logger.info(DISCLAIMER)
    logger.info("=" * 60)
    if elapsed > threshold:
        logger.warning("性能警告: %s耗时 %.1f 秒，超过 %.0f 秒阈值", mode_name, elapsed, threshold)


# ============================================================
# 参数校验工具函数
# ============================================================
def validate_date(date_str: str) -> str:
    """
    校验日期字符串格式为 YYYY-MM-DD 且为合法日期。

    :param date_str: 日期字符串
    :return: 校验通过的日期字符串
    :raises ValueError: 格式无效或日期不存在
    """
    if not DATE_PATTERN.match(date_str):
        raise ValueError(f"日期格式无效: '{date_str}'，要求格式为 YYYY-MM-DD")
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"日期不存在: '{date_str}'")
    return date_str


def validate_lottery_type(lottery_str: str) -> list[str]:
    """
    校验彩种字符串，支持逗号分隔的多彩种。

    :param lottery_str: 彩种字符串，如 'ssq' 或 'ssq,lotto'
    :return: 彩种列表
    :raises ValueError: 包含无效彩种
    """
    types = [t.strip() for t in lottery_str.split(",")]
    invalid = [t for t in types if t not in VALID_LOTTERY_TYPES]
    if invalid:
        raise ValueError(f"无效的彩种类型: {', '.join(invalid)}，有效值为: ssq, lotto")
    return types


# ============================================================
# 模式一：初始化
# ============================================================
def mode_init(config: dict) -> None:
    """
    初始化模式：加载全部历史数据，生成排盘标签，执行统计检验，输出报告。

    流程（design.md §模块8 模式一）：
    1. 创建数据库表
    2. 加载全部历史开奖数据（ssq + lotto）
    3. 为每条历史记录生成奇门排盘标签并保存到qimen_labels表
    4. 分别对双色球和大乐透执行方案A统计检验
    5. 分别对双色球和大乐透执行方案B统计检验
    6. Z-Score异常检测
    7. 频次统计
    8. 生成历史统计基线
    9. 生成可视化图表
    10. 生成统计检验报告
    11. 输出科学结论（含互补分析：方案A与方案B的卡方检验结果对比）

    :param config: 配置字典
    """
    db_path = config["database"]["path"]
    start_time = datetime.now(_TZ_CN)
    logger.info("=" * 60)
    logger.info("初始化模式启动")
    logger.info("=" * 60)

    # 跨步骤数据缓存（供下游步骤复用，避免重复加载）
    data_cache: dict[str, list] = {}
    labeled_cache: dict[str, list] = {}
    chi_results_all: dict[str, dict] = {}
    all_anomalies: dict[str, list] = {}
    date_ranges: dict[str, tuple[str, str] | None] = {}
    freq_cache: dict[str, dict] = {}
    comp_conclusions_all: dict[str, list] = {}

    # 🟡4 修复：标记步骤2-3是否成功完成（标签数据已写入DB），用于控制VACUUM执行
    init_data_loaded = False

    # 卡方/Z-Score/频次统计需要覆盖的五个标签维度
    # 键 = qimen 字典中的单值标签字段名，值 = 人类可读维度名（用于报告/日志）
    _LABEL_DIMENSIONS = [
        ("dun_ju", "局数"),
        ("star", "值符星"),
        ("door", "值使门"),
        ("god", "值符神"),
        ("qi_yi", "值符宫三奇六仪"),
    ]

    try:
        # ---- 1. 创建数据库表 ----
        logger.info("[1/11] 创建数据库表...")
        try:
            create_all_tables(db_path)
            logger.info("数据库表创建完成")
        except Exception as e:
            logger.error("数据库表创建失败: %s", str(e))
            return

        # ---- 2-3. 加载数据 + 生成排盘标签（双彩种并行） ----
        def _step23():
            """双彩种并行：数据加载 + 排盘标签生成

            性能优化（tasks.md §11.1-4）：
            - ssq/lotto 数据加载和排盘计算互相独立，可并行执行
            - DB 写入（save_labels_to_db）需串行，在并行计算后统一执行
            """
            logger.info("[2-3/11] 加载历史数据并生成排盘标签（双彩种并行）...")

            def _load_and_label(lt: str) -> tuple[str, list, list, Optional[tuple]]:
                """单彩种：加载 + 排盘（纯计算，无 DB 写入）

                任务完成后关闭工作线程的数据库连接，
                确保 VACUUM 可获取独占锁（🟠1 修复）。
                """
                try:
                    records = load_lottery_data(lt, db_path)
                    dates = [r.get("date", "") for r in records if r.get("date")]
                    date_range = (min(dates), max(dates)) if dates else None
                    labeled = generate_labels_for_records(records, lt) if records else []
                    return lt, records, labeled, date_range
                finally:
                    # 关闭工作线程的数据库连接，避免 VACUUM 独占锁冲突
                    close_all_connections()

            # 并行执行双彩种的加载+排盘
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = {
                    executor.submit(_load_and_label, lt): lt
                    for lt in ["ssq", "lotto"]
                }
                for future in as_completed(futures):
                    lt, records, labeled, date_range = future.result()
                    data_cache[lt] = records
                    labeled_cache[lt] = labeled
                    if date_range:
                        date_ranges[lt] = date_range
                    logger.info("  %s: 加载 %d 条，排盘 %d 条", lt, len(records), len(labeled))

            # DB 写入串行执行（SQLite 单写者模型）
            for lt in ["ssq", "lotto"]:
                labeled = labeled_cache.get(lt, [])
                if labeled:
                    save_labels_to_db(labeled, lt, db_path)
                    logger.info("  %s: 标签已保存到数据库", lt)

                # 🟡修复: 校验标签数量与源记录数量一致性
                records = data_cache.get(lt, [])
                source_count = len(records)
                label_count = len(labeled)
                if source_count > 0:
                    ratio = label_count / source_count
                    if ratio < 0.95:
                        logger.warning(
                            "  %s: 标签覆盖率 %.1f%% (%d/%d)，低于 95%% 阈值，请检查日期格式或排盘失败记录",
                            lt, ratio * 100, label_count, source_count,
                        )
                    else:
                        logger.info(
                            "  %s: 标签覆盖率 %.1f%% (%d/%d)",
                            lt, ratio * 100, label_count, source_count,
                        )

        _run_if_available(
            _HAS_DATA_LOADER and _HAS_LABEL_GENERATOR, "数据加载+排盘", _step23, critical=True
        )
        # 🟡4 修复：标记步骤2-3成功完成，允许执行VACUUM
        init_data_loaded = True

        # ---- 4-5. 执行方案A/B统计检验（方案A/B并行计算） ----
        def _step45():
            """方案A/B并行计算卡方检验

            性能优化（tasks.md §11.1-4）：
            - 同一彩种同一维度的方案A/B卡方检验互相独立，可并行
            - DB 写入串行执行
            """
            logger.info("[4-5/11] 执行方案A/B统计检验（方案并行）...")

            def _chi_test_task(lt, dim_label, scheme):
                """单次卡方检验（纯计算）"""
                labeled = labeled_cache.get(lt, [])
                if not labeled:
                    return None
                test_count = calculate_test_count(lt, scheme, "red", dim_label)
                result = chi_square_test(labeled, dim_label, scheme, lt, "red", test_count)
                return (lt, dim_label, scheme, result)

            # 收集所有计算任务
            tasks = []
            for lt in ["ssq", "lotto"]:
                labeled = labeled_cache.get(lt, [])
                if not labeled:
                    logger.warning("  %s: 无标签数据，跳过卡方检验", lt)
                    continue
                for dim_label, dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        tasks.append((lt, dim_label, scheme))

            # 并行计算
            computed_results = []
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = {
                    executor.submit(_chi_test_task, *t): t for t in tasks
                }
                for future in as_completed(futures):
                    res = future.result()
                    if res is not None:
                        computed_results.append(res)

            # 串行写入 DB + 记录结果
            for lt, dim_label, scheme, result in computed_results:
                save_chi_square_results([result], lt, db_path)
                chi_results_all[f"{lt}_{scheme}_{dim_label}"] = result
                dim_name = dict(_LABEL_DIMENSIONS).get(dim_label, dim_label)
                logger.info(
                    "  %s %s 方案%s: χ²=%.2f, p=%.4f, p_adj=%.4f, V=%.4f",
                    lt, dim_name, scheme,
                    result.get("chi2", 0),
                    result.get("p_value", 1),
                    result.get("p_adjusted", 1),
                    result.get("cramers_v", 0),
                )

        _run_if_available(_HAS_CHI_SQUARE, "卡方检验", _step45)

        # ---- 6. Z-Score异常检测 ----
        def _step6():
            logger.info("[6/11] 执行Z-Score异常检测...")
            for lt in ["ssq", "lotto"]:
                labeled = labeled_cache.get(lt, [])
                if not labeled:
                    logger.warning("  %s: 无标签数据，跳过异常检测", lt)
                    continue
                anomalies = []
                for dim_label, _dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        scheme_anomalies = detect_anomalies(
                            labeled, dim_label, scheme, lt, "red"
                        )
                        anomalies.extend(scheme_anomalies)
                save_z_score_anomalies(anomalies, lt, db_path)
                all_anomalies[lt] = anomalies
                logger.info("  %s: 检测到 %d 个异常号码", lt, len(anomalies))

        _run_if_available(_HAS_Z_SCORE, "Z-Score异常检测", _step6)

        # ---- 7. 频次统计 ----
        def _step7():
            logger.info("[7/11] 执行频次统计...")
            for lt in ["ssq", "lotto"]:
                freq_cache[lt] = {}

                # dun_ju 维度
                freq_ju = calculate_frequency_by_ju(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "dun_ju", freq_ju, db_path)
                freq_cache[lt]["dun_ju"] = freq_ju

                # wuxing 维度
                wuxing_freq = calculate_frequency_by_wuxing(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "wuxing", wuxing_freq, db_path)
                freq_cache[lt]["wuxing"] = wuxing_freq

                # star / door / god / qi_yi 额外维度
                star_freq = calculate_frequency_by_star(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "star", star_freq, db_path)
                freq_cache[lt]["star"] = star_freq

                door_freq = calculate_frequency_by_door(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "door", door_freq, db_path)
                freq_cache[lt]["door"] = door_freq

                god_freq = calculate_frequency_by_god(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "god", god_freq, db_path)
                freq_cache[lt]["god"] = god_freq

                qi_yi_freq = calculate_frequency_by_qi_yi(lt, db_path=db_path)
                save_frequency_to_baseline(lt, "qi_yi", qi_yi_freq, db_path)
                freq_cache[lt]["qi_yi"] = qi_yi_freq

                # dun_ju_blue / wuxing_blue 蓝球维度
                freq_ju_blue = calculate_frequency_by_ju(lt, 'blue', db_path=db_path)
                save_frequency_to_baseline(lt, "dun_ju_blue", freq_ju_blue, db_path)
                freq_cache[lt]["dun_ju_blue"] = freq_ju_blue

                wuxing_blue_freq = calculate_frequency_by_wuxing(lt, 'blue', db_path=db_path)
                save_frequency_to_baseline(lt, "wuxing_blue", wuxing_blue_freq, db_path)
                freq_cache[lt]["wuxing_blue"] = wuxing_blue_freq

                logger.info("  %s: 频次统计完成 (dun_ju/wuxing/star/door/god/qi_yi/dun_ju_blue/wuxing_blue)", lt)

        _run_if_available(_HAS_FREQUENCY, "频次统计", _step7)

        # ---- 8. 生成历史统计基线 ----
        def _step8():
            logger.info("[8/11] 生成历史统计基线...")
            for lt in ["ssq", "lotto"]:
                baseline = load_statistics_baseline(lt, db_path)
                logger.info(
                    "  %s: 统计基线已加载，记录数=%d, 维度数=%d",
                    lt, baseline.total_records, len(baseline.frequencies)
                )

        _run_if_available(_HAS_INCREMENTAL_UPDATE, "统计基线加载", _step8)

        # ---- 9. 生成可视化图表 ----
        def _step9():
            logger.info("[9/11] 生成可视化图表...")
            charts_dir = config["output"]["charts_dir"]
            for lt in ["ssq", "lotto"]:
                freq = freq_cache.get(lt, {}).get("dun_ju")
                if freq is not None:
                    plot_ju_number_frequency_matrix(
                        freq, lottery_type=lt, output_dir=charts_dir
                    )

                wuxing_freq = freq_cache.get(lt, {}).get("wuxing")
                if wuxing_freq is not None:
                    plot_wuxing_frequency_comparison(
                        wuxing_freq, lottery_type=lt, output_dir=charts_dir
                    )

                logger.info("  %s: 可视化图表已生成", lt)

            # 汇总所有彩种所有维度的 p 值生成统一分布图
            p_values_all = []
            for lt in ["ssq", "lotto"]:
                for dim_label, _dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        r = chi_results_all.get(f"{lt}_{scheme}_{dim_label}")
                        if r and "p_value" in r:
                            p_values_all.append(r["p_value"])
            if p_values_all:
                if len(p_values_all) < 10:
                    logger.warning(
                        "p 值样本数 %d < 10，暂不绘制分布直方图",
                        len(p_values_all),
                    )
                else:
                    plot_p_value_distribution(p_values_all, output_dir=charts_dir)

        _run_if_available(_HAS_VISUALIZATION, "可视化", _step9)

        # ---- 10. 生成统计检验报告 ----
        def _step10():
            logger.info("[10/11] 生成统计检验报告...")
            reports_dir = config["output"]["reports_dir"]

            # 先计算互补分析结论（供报告使用）
            comp_conclusions_all.clear()
            if _HAS_COMPLEMENTARY and _HAS_CHI_SQUARE:
                try:
                    for lt in ["ssq", "lotto"]:
                        comp_list = []
                        for dim_label, dim_name in _LABEL_DIMENSIONS:
                            result_a = chi_results_all.get(f"{lt}_A_{dim_label}")
                            result_b = chi_results_all.get(f"{lt}_B_{dim_label}")
                            if result_a and result_b:
                                conclusion = complementary_analysis(result_a, result_b)
                                comp_list.append({
                                    "label_dimension": dim_name,
                                    "complementary_conclusion": conclusion.get("complementary_conclusion", ""),
                                    "confidence_level": conclusion.get("confidence_level", ""),
                                })
                                logger.info(
                                    "  %s %s 互补分析: %s (置信度: %s)",
                                    lt, dim_name,
                                    conclusion.get("complementary_conclusion", ""),
                                    conclusion.get("confidence_level", ""),
                                )
                            else:
                                logger.warning(
                                    "  %s %s: 卡方检验结果不完整，跳过互补分析",
                                    lt, dim_name,
                                )
                        comp_conclusions_all[lt] = comp_list
                except Exception as e:
                    logger.error("互补分析计算失败: %s", str(e))

            for lt in ["ssq", "lotto"]:
                records = data_cache.get(lt, [])
                total = len(records)
                date_range = date_ranges.get(lt)

                # 各局数样本数统计
                label_distribution = {}
                labeled = labeled_cache.get(lt, [])
                for rec in labeled:
                    dun_ju = rec.get("qimen", {}).get("dun_ju", "")
                    if dun_ju:
                        label_distribution[dun_ju] = label_distribution.get(dun_ju, 0) + 1

                freq = freq_cache.get(lt, {}).get("dun_ju")
                anomalies = all_anomalies.get(lt, [])

                # 收集该彩种所有维度的卡方检验结果
                chi_square_list = []
                for dim_label, _dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        r = chi_results_all.get(f"{lt}_{scheme}_{dim_label}")
                        if r and r.get("chi2") is not None:
                            chi_square_list.append(r)

                # 🟢修复: 统一报告文件命名（与 generate_report 默认规则一致）
                report_path = os.path.join(
                    reports_dir,
                    f"{lt}_report_{datetime.now(_TZ_CN).strftime('%Y%m%d_%H%M%S')}.md"
                )
                generate_report(
                    lt, chi_square_list, anomalies, freq,
                    label_distribution, None, total, date_range,
                    report_path, complementary_conclusions=comp_conclusions_all.get(lt)
                )
                logger.info("  %s: 报告已生成 → %s", lt, report_path)

        _run_if_available(_HAS_REPORT, "报告生成", _step10)

        # ---- 11. 输出科学结论 ----
        logger.info("[11/11] 输出科学结论")
        if _HAS_COMPLEMENTARY and _HAS_CHI_SQUARE:
            logger.info("  互补分析结论已整合至统计检验报告")
        else:
            logger.info("  互补分析模块尚未实现，暂无法输出科学结论")

    finally:
        # 🟡4 修复：仅在步骤2-3成功完成后执行VACUUM，避免失败路径的无意义I/O
        if init_data_loaded:
            try:
                vacuum_database(db_path)
            except Exception as e:
                logger.warning("VACUUM 失败（不影响结果）: %s", e)
        else:
            logger.debug("初始化未完成到步骤2-3，跳过VACUUM")
        # 关闭所有数据库连接
        close_all_connections()
        # R2-2: 确保免责声明始终输出（含提前 return 场景）
        _log_mode_complete("初始化模式", start_time, 120)


# ============================================================
# 模式二：每日触发
# ============================================================
def mode_daily(lottery_types: list[str], config: dict) -> None:
    """
    每日触发模式：爬取当日数据，增量更新统计基线，生成参考号码。

    流程（design.md §模块8 模式二）：
    1. 爬取当日指定彩种最新开奖数据
    2. 为当日记录生成奇门排盘标签
    3. 追加标签到数据库
    4. 增量更新统计基线（频次、Z-Score）
    5. 增量执行方案A/B统计检验
    6. Z-Score异常检测
    7. 频次统计更新
    8. 基于当日排盘+历史统计基线，生成5组参考号码（统一使用亥时排盘）
    9. 生成当日推演报告
    10. 更新可视化图表
    11. 输出科学结论

    :param lottery_types: 彩种列表，如 ['ssq'] 或 ['ssq', 'lotto']
    :param config: 配置字典
    """
    db_path = config["database"]["path"]
    start_time = datetime.now(_TZ_CN)
    logger.info("=" * 60)
    logger.info("每日触发模式启动，彩种: %s", ", ".join(lottery_types))
    logger.info("=" * 60)

    # 跨步骤数据缓存（供下游步骤复用，避免重复加载/计算）
    today_labeled_cache: dict[str, list] = {}      # lottery_type -> 当日标签记录
    baseline_cache: dict = {}                       # lottery_type -> StatisticsBaseline
    affected_cache: dict[str, set] = {}             # lottery_type -> 受影响维度集合
    chi_results_all: dict[str, dict] = {}           # f"{lt}_{scheme}_{dim}" -> result
    all_anomalies: dict[str, list] = {}             # lottery_type -> 异常列表
    freq_cache: dict[str, dict] = {}                # lottery_type -> {dim: freq_data}
    qimen_chart_cache: dict[str, dict] = {}         # lottery_type -> 排盘结果
    comp_conclusions_all: dict[str, list] = {}      # lottery_type -> 互补分析结论

    # 卡方/Z-Score/频次统计需要覆盖的五个标签维度
    _LABEL_DIMENSIONS = [
        ("dun_ju", "局数"),
        ("star", "值符星"),
        ("door", "值使门"),
        ("god", "值符神"),
        ("qi_yi", "值符宫三奇六仪"),
    ]

    try:
        # ---- 1. 补充数据（始终检查所有彩种，不受 --lottery 参数限制）----
        if not _HAS_CRAWLER:
            logger.warning("[1/11] 爬虫集成模块不可用，跳过数据补充")
        else:
            logger.info("[1/11] 补充开奖数据（检查所有彩种）...")
            try:
                supplement_result = auto_update_before_query(max_days=1)
                if not supplement_result.get("success", False):
                    logger.warning("数据补充未成功: %s", supplement_result.get("message", ""))
                else:
                    for lt, info in supplement_result.get("results", {}).items():
                        inserted = info.get("inserted", 0)
                        logger.info("  %s 数据更新完成，新增 %d 条", lt, inserted)
            except Exception as e:
                logger.error("数据补充失败: %s", str(e))

        # ---- 2~11. 后续推演步骤：仅处理 --lottery 指定的彩种 ----
        for lottery_type in lottery_types:
            logger.info("-" * 40)
            logger.info("处理彩种: %s", lottery_type)

            # ---- 2. 生成排盘标签 ----
            def _step2():
                logger.info("[2/11] 生成排盘标签...")
                records = load_lottery_data(lottery_type, db_path)
                today_str = datetime.now(_TZ_CN).strftime("%Y-%m-%d")
                today_records = [r for r in records if r.get("date") == today_str]
                if today_records:
                    labeled = generate_labels_for_records(today_records, lottery_type)
                    save_labels_to_db(labeled, lottery_type, db_path)
                    today_labeled_cache[lottery_type] = labeled
                    logger.info("  当日排盘标签已保存，共 %d 条", len(labeled))
                else:
                    logger.warning("  未找到当日开奖记录")
                    today_labeled_cache[lottery_type] = []

            _run_if_available(
                _HAS_LABEL_GENERATOR and _HAS_DATA_LOADER, "排盘标签生成", _step2
            )

            # ---- 3. 追加标签到数据库 ----
            # 注：步骤2中 save_labels_to_db 已完成追加，此处为步骤编号对齐 design.md
            logger.info("[3/11] 标签追加完成（步骤2已含保存操作）")

            # ---- 4. 增量更新统计基线（频次 + Z-Score）----
            def _step4():
                logger.info("[4/11] 增量更新统计基线...")
                labeled = today_labeled_cache.get(lottery_type, [])
                if not labeled:
                    logger.info("  无当日标签数据，加载现有基线供后续步骤使用")
                    baseline_cache[lottery_type] = load_statistics_baseline(lottery_type, db_path)
                    affected_cache[lottery_type] = set()
                    return

                baseline = load_statistics_baseline(lottery_type, db_path)
                all_affected: set[str] = set()

                for record in labeled:
                    for number_type in ['red', 'blue']:
                        affected = incremental_update_frequency(
                            baseline, record, lottery_type, number_type
                        )
                        all_affected.update(affected)

                if all_affected:
                    for number_type in ['red', 'blue']:
                        incremental_update_zscore(
                            baseline, all_affected, lottery_type, number_type
                        )

                baseline_cache[lottery_type] = baseline
                affected_cache[lottery_type] = all_affected
                logger.info(
                    "  统计基线增量更新完成，受影响维度: %s",
                    all_affected if all_affected else "无"
                )

            _run_if_available(_HAS_INCREMENTAL_UPDATE, "增量更新", _step4)

            # ---- 5. 增量执行方案A/B统计检验 ----
            def _step5():
                logger.info("[5/11] 增量执行方案A/B统计检验...")
                baseline = baseline_cache.get(lottery_type)
                affected = affected_cache.get(lottery_type, set())
                if not baseline or not affected:
                    logger.info("  无受影响维度，跳过增量卡方检验")
                    return

                for number_type in ['red', 'blue']:
                    updated_results = incremental_update_chi_square(
                        baseline, affected, lottery_type, number_type, db_path
                    )
                    for r in updated_results:
                        dim = r.get('label_dimension', '')
                        scheme = r.get('mapping_scheme', '')
                        chi_results_all[f"{lottery_type}_{scheme}_{dim}"] = r
                        logger.info(
                            "  %s/%s 方案%s %s: χ²=%.2f, p=%.4f, V=%.4f",
                            lottery_type, number_type, scheme, dim,
                            r.get("chi2", 0), r.get("p_value", 1),
                            r.get("cramers_v", 0),
                        )

            _run_if_available(_HAS_INCREMENTAL_UPDATE, "增量卡方检验", _step5)

            # ---- 6. Z-Score异常检测 + 保存基线 ----
            def _step6():
                logger.info("[6/11] Z-Score异常检测...")
                baseline = baseline_cache.get(lottery_type)
                affected = affected_cache.get(lottery_type, set())
                if not baseline:
                    logger.info("  无基线数据，跳过异常检测")
                    return

                if affected:
                    all_anom = []
                    for number_type in ['red', 'blue']:
                        anomalies = incremental_update_anomalies(
                            baseline, affected, lottery_type, number_type
                        )
                        all_anom.extend(anomalies)
                    all_anomalies[lottery_type] = all_anom
                    logger.info("  检测到 %d 个异常号码", len(all_anom))

                    # 保存更新后的基线到数据库
                    save_updated_baseline(baseline, affected, lottery_type, db_path)
                    logger.info("  更新后基线已保存到数据库")
                else:
                    all_anomalies[lottery_type] = []
                    logger.info("  无受影响维度，跳过异常检测和基线保存")

            _run_if_available(_HAS_INCREMENTAL_UPDATE, "Z-Score异常检测", _step6)

            # ---- 7. 频次统计更新（高频/低频排名）----
            def _step7():
                logger.info("[7/11] 频次统计更新...")
                freq_cache[lottery_type] = {}

                # dun_ju 维度
                freq_ju = calculate_frequency_by_ju(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "dun_ju", freq_ju, db_path)
                freq_cache[lottery_type]["dun_ju"] = freq_ju

                # wuxing 维度
                wuxing_freq = calculate_frequency_by_wuxing(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "wuxing", wuxing_freq, db_path)
                freq_cache[lottery_type]["wuxing"] = wuxing_freq

                # star / door / god / qi_yi 额外维度
                star_freq = calculate_frequency_by_star(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "star", star_freq, db_path)
                freq_cache[lottery_type]["star"] = star_freq

                door_freq = calculate_frequency_by_door(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "door", door_freq, db_path)
                freq_cache[lottery_type]["door"] = door_freq

                god_freq = calculate_frequency_by_god(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "god", god_freq, db_path)
                freq_cache[lottery_type]["god"] = god_freq

                qi_yi_freq = calculate_frequency_by_qi_yi(lottery_type, db_path=db_path)
                save_frequency_to_baseline(lottery_type, "qi_yi", qi_yi_freq, db_path)
                freq_cache[lottery_type]["qi_yi"] = qi_yi_freq

                # dun_ju_blue / wuxing_blue 蓝球维度
                freq_ju_blue = calculate_frequency_by_ju(lottery_type, 'blue', db_path=db_path)
                save_frequency_to_baseline(lottery_type, "dun_ju_blue", freq_ju_blue, db_path)
                freq_cache[lottery_type]["dun_ju_blue"] = freq_ju_blue

                wuxing_blue_freq = calculate_frequency_by_wuxing(lottery_type, 'blue', db_path=db_path)
                save_frequency_to_baseline(lottery_type, "wuxing_blue", wuxing_blue_freq, db_path)
                freq_cache[lottery_type]["wuxing_blue"] = wuxing_blue_freq

                logger.info("  频次统计更新完成 (dun_ju/wuxing/star/door/god/qi_yi/dun_ju_blue/wuxing_blue)")

            _run_if_available(_HAS_FREQUENCY, "频次统计", _step7)

            # ---- 8. 生成5组参考号码（统一使用亥时排盘）----
            def _step8():
                logger.info("[8/11] 生成参考号码...")
                # P0-2: 统一使用亥时排盘（design.md §4.2 开奖时间约定）
                today_haishi = datetime.now(_TZ_CN).replace(hour=21, minute=15)
                chart = generate_qimen_chart(today_haishi)
                qimen_chart_cache[lottery_type] = chart
                numbers, _gen_log = generate_reference_numbers(chart, lottery_type, db_path)
                logger.info("  已生成 %d 组参考号码", len(numbers))
                for n in numbers:
                    red_str = ",".join(n.get("red", []))
                    blue_str = ",".join(n.get("blue", []))
                    logger.info(
                        "    策略%d [%s]: 红球[%s] 蓝球[%s] — %s (置信度: %s)",
                        n.get("group", 0), n.get("strategy", ""),
                        red_str, blue_str, n.get("reason", ""), n.get("confidence", ""),
                    )

            _run_if_available(_HAS_NUMBER_GENERATOR, "号码生成", _step8)

            # ---- 9. 生成当日推演报告 ----
            def _step9():
                logger.info("[9/11] 生成当日推演报告...")
                reports_dir = config["output"]["reports_dir"]

                # 收集该彩种所有维度的卡方检验结果
                chi_square_list = []
                for dim_label, _dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        r = chi_results_all.get(f"{lottery_type}_{scheme}_{dim_label}")
                        if r and r.get("chi2") is not None:
                            chi_square_list.append(r)

                anomalies = all_anomalies.get(lottery_type, [])
                freq = freq_cache.get(lottery_type, {}).get("dun_ju")
                chart = qimen_chart_cache.get(lottery_type)

                # 统计标签分布
                label_distribution = {}
                labeled = today_labeled_cache.get(lottery_type, [])
                for rec in labeled:
                    dun_ju = rec.get("qimen", {}).get("dun_ju", "")
                    if dun_ju:
                        label_distribution[dun_ju] = label_distribution.get(dun_ju, 0) + 1

                baseline = baseline_cache.get(lottery_type)
                total_records = baseline.total_records if baseline else 0

                report_path = os.path.join(
                    reports_dir,
                    f"report_{lottery_type}_{datetime.now(_TZ_CN).strftime('%Y%m%d_%H%M%S')}.md"
                )
                generate_report(
                    lottery_type, chi_square_list, anomalies, freq,
                    label_distribution, chart, total_records,
                    output_path=report_path,
                    complementary_conclusions=comp_conclusions_all.get(lottery_type),
                )
                logger.info("  推演报告已生成 → %s", report_path)

            _run_if_available(_HAS_REPORT, "报告生成", _step9)

            # ---- 10. 更新可视化图表 ----
            def _step10():
                logger.info("[10/11] 更新可视化图表...")
                charts_dir = config["output"]["charts_dir"]

                freq = freq_cache.get(lottery_type, {}).get("dun_ju")
                if freq is not None:
                    plot_ju_number_frequency_matrix(
                        freq, lottery_type=lottery_type, output_dir=charts_dir
                    )

                wuxing_freq = freq_cache.get(lottery_type, {}).get("wuxing")
                if wuxing_freq is not None:
                    plot_wuxing_frequency_comparison(
                        wuxing_freq, lottery_type=lottery_type, output_dir=charts_dir
                    )

                # 汇总 p 值分布图
                p_values = []
                for dim_label, _dim_name in _LABEL_DIMENSIONS:
                    for scheme in ["A", "B"]:
                        r = chi_results_all.get(f"{lottery_type}_{scheme}_{dim_label}")
                        if r and "p_value" in r:
                            p_values.append(r["p_value"])
                if len(p_values) >= 10:
                    plot_p_value_distribution(p_values, output_dir=charts_dir)

                logger.info("  可视化图表已更新")

            _run_if_available(_HAS_VISUALIZATION, "可视化", _step10)

            # ---- 11. 输出科学结论 ----
            logger.info("[11/11] 科学结论")
            if _HAS_COMPLEMENTARY and _HAS_INCREMENTAL_UPDATE:
                try:
                    comp_list = []
                    for dim_label, dim_name in _LABEL_DIMENSIONS:
                        result_a = chi_results_all.get(f"{lottery_type}_A_{dim_label}")
                        result_b = chi_results_all.get(f"{lottery_type}_B_{dim_label}")
                        if result_a and result_b:
                            conclusion = complementary_analysis(result_a, result_b)
                            comp_list.append({
                                "label_dimension": dim_name,
                                "complementary_conclusion": conclusion.get("complementary_conclusion", ""),
                                "confidence_level": conclusion.get("confidence_level", ""),
                            })
                            logger.info(
                                "  %s 互补分析: %s (置信度: %s)",
                                dim_name,
                                conclusion.get("complementary_conclusion", ""),
                                conclusion.get("confidence_level", ""),
                            )
                    comp_conclusions_all[lottery_type] = comp_list
                except Exception as e:
                    logger.error("科学结论输出失败: %s", str(e))
            else:
                logger.info("  互补分析模块尚未实现，暂无法输出科学结论")

    finally:
        # 关闭所有数据库连接
        close_all_connections()
        # R2-2: 确保免责声明始终输出
        _log_mode_complete("每日触发模式", start_time, 10)


# ============================================================
# 模式三：单次查询
# ============================================================
def mode_query(date_str: str, lottery_type: str, config: dict) -> None:
    """
    单次查询模式：对指定日期排盘，查询统计基线，生成参考号码。

    流程（design.md §模块8 模式三）：
    1. 解析用户输入日期
    2. 对指定日期进行奇门排盘（统一使用亥时）
    3. 查询历史统计基线（从 statistics_baseline 表读取，非计算）
    4. 查询方案A/B统计检验结果（从 baseline.chi_square_results 提取）
    5. 查询Z-Score异常号码列表（从 baseline.anomalies 提取）
    6. 查询频次统计排名（从 baseline.frequencies 提取）
    7. 按5种策略生成5组参考号码并按彩种规则格式化输出
    8. 输出科学结论（按维度循环互补分析）
    9. 生成查询报告 / 展示相关可视化图表

    :param date_str: 日期字符串，格式 YYYY-MM-DD
    :param lottery_type: 彩种类型，'ssq' 或 'lotto'
    :param config: 配置字典
    """
    db_path = config["database"]["path"]
    start_time = datetime.now(_TZ_CN)
    logger.info("=" * 60)
    logger.info("单次查询模式启动，日期: %s，彩种: %s", date_str, lottery_type)
    logger.info("=" * 60)

    # 跨步骤数据缓存
    baseline = None                              # StatisticsBaseline 对象
    chart = None                                  # 排盘结果
    chi_results_map: dict[str, dict] = {}         # f"{scheme}_{dim}" -> result
    all_anomalies: list[dict] = []                # 异常号码列表
    freq_data: dict = {}                          # dun_ju 维度频次
    comp_conclusions: list[dict] = []             # 互补分析结论

    # 标签维度（与 mode_daily / incremental_update._LABEL_DIMENSIONS 对齐）
    _LABEL_DIMENSIONS = [
        ("dun_ju", "局数"),
        ("star", "值符星"),
        ("door", "值使门"),
        ("god", "值符神"),
        ("qi_yi", "值符宫三奇六仪"),
    ]

    try:
        # ---- 1. 解析日期 ----
        try:
            query_date = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            logger.error("日期格式无效: '%s'，要求格式为 YYYY-MM-DD", date_str)
            return
        logger.info("[1/9] 日期解析完成: %s", date_str)

        # ---- 2. 奇门排盘（统一使用亥时 21:15） ----
        logger.info("[2/9] 执行奇门排盘...")
        try:
            chart_datetime = query_date.replace(hour=21, minute=15)
            chart = generate_qimen_chart(chart_datetime)
            logger.info(
                "排盘完成: %s%s局 %s%s %s",
                chart["dun_type"], chart["ju_number"],
                chart["solar_term"], chart["yuan"],
                chart["xun_shou"],
            )
            logger.info(
                "  日干支: %s%s  时干支: %s%s",
                chart["day_gan"], chart["day_zhi"],
                chart["hour_gan"], chart["hour_zhi"],
            )
            logger.info("  地盘: %s", chart["earth_plate"])
            logger.info("  天盘: %s", chart["star_plate"])
            logger.info("  人盘: %s", chart["door_plate"])
            logger.info("  神盘: %s", chart["god_plate"])
        except Exception as e:
            logger.error("奇门排盘失败: %s", str(e))
            return

        # ---- 3. 查询历史统计基线 ----
        def _step3():
            nonlocal baseline
            logger.info("[3/9] 查询历史统计基线...")
            baseline = load_statistics_baseline(lottery_type, db_path)
            dun_ju = f"{chart['dun_type']}{chart['ju_number']}"
            dun_ju_freqs = baseline.frequencies.get("dun_ju", {})
            if dun_ju in dun_ju_freqs:
                logger.info("  局数 %s 的统计基线已找到", dun_ju)
            else:
                logger.info("  局数 %s 的统计基线未找到", dun_ju)
            logger.info(
                "  基线包含: %d 维度频次, %d 条卡方结果, %d 个异常号码, 共 %d 期记录",
                len(baseline.frequencies), len(baseline.chi_square_results),
                len(baseline.anomalies), baseline.total_records,
            )

        _run_if_available(_HAS_INCREMENTAL_UPDATE, "统计基线查询", _step3, critical=True)

        # ---- 4. 查询方案A/B统计检验结果 ----
        def _step4():
            nonlocal chi_results_map
            logger.info("[4/9] 查询统计检验结果...")
            chi_results_map = {}
            for r in baseline.chi_square_results:
                dim = r.get("label_dimension", "")
                scheme = r.get("mapping_scheme", "")
                chi_results_map[f"{scheme}_{dim}"] = r
                logger.info(
                    "  方案%s %s: χ²=%.2f, p=%.4f, Cramér's V=%.4f",
                    scheme, dim,
                    r.get("chi2", 0), r.get("p_value", 1), r.get("cramers_v", 0),
                )
            if not chi_results_map:
                logger.info("  未找到已有卡方检验结果")

        _run_if_available(_HAS_INCREMENTAL_UPDATE, "卡方检验查询", _step4)

        # ---- 5. 查询Z-Score异常号码 ----
        def _step5():
            nonlocal all_anomalies
            logger.info("[5/9] 查询Z-Score异常号码...")
            all_anomalies = baseline.anomalies
            dun_ju = f"{chart['dun_type']}{chart['ju_number']}"
            ju_anomalies = [a for a in all_anomalies if a.get("label_value") == dun_ju]
            logger.info("  全局异常号码: %d 个，局数 %s 下: %d 个",
                        len(all_anomalies), dun_ju, len(ju_anomalies))
            for a in ju_anomalies[:5]:
                logger.info(
                    "    号码%s: Z=%.2f (%s)",
                    a.get("number"), a.get("z_score", 0), a.get("direction"),
                )

        _run_if_available(_HAS_INCREMENTAL_UPDATE, "Z-Score异常查询", _step5)

        # ---- 6. 查询频次统计排名 ----
        def _step6():
            nonlocal freq_data
            logger.info("[6/9] 查询频次统计排名...")
            freq_data = baseline.frequencies.get("dun_ju", {})
            dun_ju = f"{chart['dun_type']}{chart['ju_number']}"
            ju_freq = freq_data.get(dun_ju, {})
            if ju_freq:
                sorted_freq = sorted(ju_freq.items(), key=lambda x: x[1], reverse=True)
                top5 = sorted_freq[:5]
                bottom5 = sorted_freq[-5:] if len(sorted_freq) >= 10 else sorted_freq[:5]
                logger.info("  局数 %s 高频号: %s", dun_ju,
                            ", ".join(f"{n}({c})" for n, c in top5))
                logger.info("  局数 %s 低频号: %s", dun_ju,
                            ", ".join(f"{n}({c})" for n, c in bottom5))
            else:
                logger.info("  局数 %s 无频次数据", dun_ju)

        _run_if_available(_HAS_INCREMENTAL_UPDATE, "频次统计查询", _step6)

        # ---- 7. 生成5组参考号码并按彩种规则格式化输出 ----
        def _step7():
            logger.info("[7/9] 生成参考号码...")
            numbers, _gen_log = generate_reference_numbers(chart, lottery_type, db_path)
            logger.info("  已生成 %d 组参考号码:", len(numbers))
            for n in numbers:
                red_str = ",".join(n.get("red", []))
                blue_str = ",".join(n.get("blue", []))
                logger.info(
                    "    策略%d [%s]: 红球[%s] 蓝球[%s] — %s (置信度: %s)",
                    n.get("group", 0), n.get("strategy", ""),
                    red_str, blue_str, n.get("reason", ""), n.get("confidence", ""),
                )

        _run_if_available(_HAS_NUMBER_GENERATOR, "号码生成", _step7)

        # ---- 8. 输出科学结论（按维度循环互补分析） ----
        def _step8():
            nonlocal comp_conclusions
            logger.info("[8/9] 科学结论")
            comp_list = []
            for dim_label, dim_name in _LABEL_DIMENSIONS:
                result_a = chi_results_map.get(f"A_{dim_label}")
                result_b = chi_results_map.get(f"B_{dim_label}")
                if result_a and result_b:
                    conclusion = complementary_analysis(result_a, result_b)
                    comp_list.append({
                        "label_dimension": dim_name,
                        "complementary_conclusion": conclusion.get("complementary_conclusion", ""),
                        "confidence_level": conclusion.get("confidence_level", ""),
                    })
                    logger.info(
                        "  %s 互补分析: %s (置信度: %s)",
                        dim_name,
                        conclusion.get("complementary_conclusion", ""),
                        conclusion.get("confidence_level", ""),
                    )
            comp_conclusions = comp_list
            if not comp_list:
                logger.info("  无可用卡方检验结果，无法输出科学结论")

        if _HAS_COMPLEMENTARY and _HAS_INCREMENTAL_UPDATE:
            _run_if_available(True, "科学结论", _step8)
        else:
            logger.info("[8/9] 互补分析模块尚未实现，暂无法输出科学结论")

        # ---- 9. 生成查询报告 / 可视化图表 ----
        def _step9_report():
            reports_dir = config["output"]["reports_dir"]
            report_path = os.path.join(
                reports_dir,
                f"report_{lottery_type}_{datetime.now(_TZ_CN).strftime('%Y%m%d_%H%M%S')}.md"
            )
            actual_path = generate_report(
                lottery_type, baseline.chi_square_results, all_anomalies, freq_data,
                label_distribution=None, qimen_chart=chart,
                total_records=baseline.total_records,
                output_path=report_path,
                complementary_conclusions=comp_conclusions if comp_conclusions else None,
            )
            logger.info("  查询报告已生成 → %s", actual_path)

        def _step9_chart():
            charts_dir = config["output"]["charts_dir"]
            # 局数-号码频次矩阵图
            if freq_data:
                plot_ju_number_frequency_matrix(
                    freq_data, lottery_type=lottery_type, output_dir=charts_dir
                )
            # 五行频次对比图
            wuxing_freq = baseline.frequencies.get("wuxing", {})
            if wuxing_freq:
                plot_wuxing_frequency_comparison(
                    wuxing_freq, lottery_type=lottery_type, output_dir=charts_dir
                )
            logger.info("  可视化图表已生成")

        if _HAS_REPORT or _HAS_VISUALIZATION:
            logger.info("[9/9] 生成查询报告和可视化...")
            if _HAS_REPORT and baseline:
                _run_if_available(True, "报告生成", _step9_report)
            if _HAS_VISUALIZATION and baseline:
                _run_if_available(True, "可视化", _step9_chart)
        else:
            logger.warning("[9/9] 可视化/报告模块尚未实现，跳过")

    finally:
        # 关闭所有数据库连接
        close_all_connections()
        # R2-2: 确保免责声明始终输出
        _log_mode_complete("单次查询模式", start_time, float("inf"))


# ============================================================
# 命令行参数解析
# ============================================================
def build_arg_parser() -> argparse.ArgumentParser:
    """
    构建命令行参数解析器。

    支持三种互斥模式：
    - --init: 初始化模式
    - --daily --lottery ssq|lotto|ssq,lotto: 每日触发模式
    - --query --date YYYY-MM-DD --lottery ssq|lotto: 单次查询模式
    """
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="奇门遁甲彩票号码分布统计验证系统",
        epilog=DISCLAIMER,
    )

    # 互斥模式组
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--init",
        action="store_true",
        help="初始化模式：加载全部历史数据，生成排盘标签，执行统计检验，输出报告",
    )
    mode_group.add_argument(
        "--daily",
        action="store_true",
        help="每日触发模式：爬取当日数据，增量更新统计基线，生成参考号码",
    )
    mode_group.add_argument(
        "--query",
        action="store_true",
        help="单次查询模式：对指定日期排盘，查询统计基线，生成参考号码",
    )
    mode_group.add_argument(
        "--fetch",
        action="store_true",
        help="下载开奖号码模式：自动下载最新开奖号码到数据库，支持 --lottery 指定彩种",
    )
    mode_group.add_argument(
        "--auto",
        action="store_true",
        help="自动调度模式：启动定时调度器，自动推演+自动下载+自动复盘",
    )

    # --lottery 参数（daily 和 query 模式使用）
    parser.add_argument(
        "--lottery",
        type=str,
        default=None,
        help="彩种类型: ssq(双色球) | lotto(大乐透) | ssq,lotto(双彩种)。"
             "每日触发模式不指定时自动判断当日开奖彩种",
    )

    # --date 参数（query 模式必须）
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="查询日期，格式: YYYY-MM-DD（单次查询模式必须指定）",
    )

    return parser


def parse_and_validate_args(argv: list[str] | None = None) -> dict:
    """
    解析并校验命令行参数，返回模式分发所需的参数字典。

    :param argv: 命令行参数列表（None 时使用 sys.argv）
    :return: {"mode": "init"|"daily"|"query", ...}
    :raises SystemExit: 参数校验失败时退出
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    result = {"mode": None}

    if args.init:
        result["mode"] = "init"

    elif args.daily:
        result["mode"] = "daily"
        if args.lottery:
            try:
                result["lottery_types"] = validate_lottery_type(args.lottery)
            except ValueError as e:
                parser.error(str(e))
        else:
            # 不指定 --lottery 时自动判断当日开奖彩种（用于推演步骤）
            # 数据补充步骤始终检查所有彩种，不受此参数限制
            if _HAS_CRAWLER:
                result["lottery_types"] = determine_today_lottery_types()
                if not result["lottery_types"]:
                    logger.info("今日无开奖彩种，仅执行数据补充，跳过推演步骤")
            else:
                parser.error("未指定 --lottery 且爬虫模块不可用，无法自动判断彩种")

    elif args.query:
        result["mode"] = "query"
        if not args.date:
            parser.error("单次查询模式必须指定 --date YYYY-MM-DD")
        try:
            validate_date(args.date)
            result["date"] = args.date
        except ValueError as e:
            parser.error(str(e))

        if not args.lottery:
            parser.error("单次查询模式必须指定 --lottery ssq|lotto")
        try:
            lottery_types = validate_lottery_type(args.lottery)
            if len(lottery_types) != 1:
                parser.error("单次查询模式仅支持指定一种彩种")
            result["lottery_type"] = lottery_types[0]
        except ValueError as e:
            parser.error(str(e))

    elif args.fetch:
        result["mode"] = "fetch"
        if args.lottery:
            try:
                result["lottery_types"] = validate_lottery_type(args.lottery)
            except ValueError as e:
                parser.error(str(e))
        else:
            result["lottery_types"] = ["ssq", "lotto"]

    elif args.auto:
        result["mode"] = "auto"

    return result


def mode_fetch(lottery_types: list[str]) -> None:
    """下载开奖号码模式：自动下载最新开奖号码并触发关联复盘"""
    from analysis.auto_fetch import fetch_latest_ssq, fetch_latest_lotto, fetch_with_retry
    from analysis.match_engine import match_and_review

    logger.info('=' * 60)
    logger.info('开奖号码下载模式启动')
    logger.info('=' * 60)

    today_str = datetime.now(_TZ_CN).strftime('%Y-%m-%d')
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'caipiao.db')

    for lt in lottery_types:
        if lt == 'ssq':
            fetch_with_retry(fetch_latest_ssq, '双色球')
        elif lt == 'lotto':
            fetch_with_retry(fetch_latest_lotto, '大乐透')

    for lt in lottery_types:
        review = match_and_review(db_path, lt, today_str)
        if review:
            logger.info('关联复盘完成: %s %s', lt, today_str)

    logger.info('=' * 60)
    logger.info('开奖号码下载完成')
    logger.info(DISCLAIMER)
    logger.info('=' * 60)


def mode_auto() -> None:
    """自动调度模式：启动 APScheduler 定时任务"""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        logger.error('APScheduler 未安装，请执行: pip install apscheduler')
        sys.exit(1)

    from analysis.auto_predict import auto_predict_today
    from analysis.auto_fetch import fetch_latest_ssq, fetch_latest_lotto, fetch_with_retry
    from analysis.match_engine import match_and_review

    logger.info('=' * 60)
    logger.info('自动调度模式启动')
    logger.info('=' * 60)

    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'caipiao.db')

    scheduler = BackgroundScheduler(timezone='Asia/Shanghai')

    scheduler.add_job(
        auto_predict_today,
        'cron',
        day_of_week='tue,thu,sun',
        hour=20,
        minute=0,
        id='ssq_predict_job',
        kwargs={'db_path': db_path}
    )

    scheduler.add_job(
        auto_predict_today,
        'cron',
        day_of_week='mon,wed,sat',
        hour=20,
        minute=0,
        id='lotto_predict_job',
        kwargs={'db_path': db_path}
    )

    def fetch_and_review_ssq():
        fetch_with_retry(fetch_latest_ssq, '双色球')
        today_str = datetime.now(_TZ_CN).strftime('%Y-%m-%d')
        match_and_review(db_path, 'ssq', today_str)

    scheduler.add_job(
        fetch_and_review_ssq,
        'cron',
        day_of_week='tue,thu,sun',
        hour=21,
        minute=35,
        id='ssq_fetch_job'
    )

    def fetch_and_review_lotto():
        fetch_with_retry(fetch_latest_lotto, '大乐透')
        today_str = datetime.now(_TZ_CN).strftime('%Y-%m-%d')
        match_and_review(db_path, 'lotto', today_str)

    scheduler.add_job(
        fetch_and_review_lotto,
        'cron',
        day_of_week='mon,wed,sat',
        hour=21,
        minute=45,
        id='lotto_fetch_job'
    )

    scheduler.start()
    logger.info('定时调度器已启动')
    logger.info('  - 双色球推演: 周二/四/日 20:00')
    logger.info('  - 大乐透推演: 周一/三/六 20:00')
    logger.info('  - 双色球下载+复盘: 周二/四/日 21:35')
    logger.info('  - 大乐透下载+复盘: 周一/三/六 21:45')

    try:
        import signal
        signal.pause()
    except (KeyboardInterrupt, SystemExit):
        logger.info('自动调度模式已停止')
        scheduler.shutdown()


# ============================================================
# 主入口
# ============================================================
def main() -> None:
    """主入口函数：解析命令行参数，分发到对应运行模式。"""
    # R2-1: 虚拟环境检测（AGENTS.md 第8条红线）
    if not _check_venv():
        print("错误: 未在项目虚拟环境中运行，请先激活 .venv", file=sys.stderr)
        print("  激活命令: source .venv/bin/activate", file=sys.stderr)
        sys.exit(1)

    # P3-5: 保留 argparse 的退出码（参数错误应为退出码2）
    try:
        params = parse_and_validate_args()
    except SystemExit as e:
        sys.exit(e.code)

    # 加载配置
    try:
        config = load_config()
    except Exception as e:
        print(f"配置加载失败: {str(e)}", file=sys.stderr)
        sys.exit(1)

    # 初始化日志
    setup_logging(
        level=config["logging"]["level"],
        log_file=config["logging"]["file"],
        retention_days=config["logging"]["retention_days"],
    )

    # 确保输出目录存在
    for dir_key in ["dir", "charts_dir", "reports_dir"]:
        os.makedirs(config["output"][dir_key], exist_ok=True)

    # 分发到对应模式
    mode = params["mode"]
    if mode == "init":
        mode_init(config)
    elif mode == "daily":
        mode_daily(params["lottery_types"], config)
    elif mode == "query":
        mode_query(params["date"], params["lottery_type"], config)
    elif mode == "fetch":
        mode_fetch(params["lottery_types"])
    elif mode == "auto":
        mode_auto()
    else:
        logger.error("未知的运行模式: %s", mode)
        sys.exit(1)


if __name__ == "__main__":
    main()
