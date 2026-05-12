"""
奇门推演路由

tasks.md §12.2 推演聚合接口
编排流程: QimenEngine.generate_chart() → NumberGenerator.generate_reference_numbers() → ChiSquare.load_chi_square_results()
响应格式与前端 QimenData 完全对齐（扁平对象，不嵌套 {status, data} 包装）
"""

import time
from datetime import datetime
from fastapi import APIRouter, HTTPException

from analysis.chi_square import load_chi_square_results
from api.data_sync import ensure_data_freshness
from api.schemas import QimenRequest, QimenResponse, QimenPlateData, StrategyData, StatsData, NumberDetails
from api.dependencies import get_qimen_engine, get_number_generator
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/qimen", tags=["奇门推演"])


def _convert_plate_keys(plate: dict[int, str], pad_palace5: bool = False) -> dict[str, str]:
    """将排盘字典的 key 从 int 转为 str，与前端 QimenData 对齐

    qimen_engine 输出 {1: "壬", 2: "己", ...}，
    前端 types.ts Record<number, string> 经 JSON 序列化后 key 为字符串，
    Pydantic QimenPlateData 声明 dict[str, str]，需显式转换。

    :param plate: 排盘字典（key 为 int 1-9）
    :param pad_palace5: 是否补全5宫空值（飞盘奇门5宫不落门/神，
        door_plate/god_plate 返回字典不含 key=5，前端访问 undefined 会异常）
    """
    result = {str(k): v for k, v in plate.items()}
    if pad_palace5 and "5" not in result:
        result["5"] = ""
    return result


@router.post("/deduce", response_model=QimenResponse)
async def deduce(req: QimenRequest) -> QimenResponse:
    """奇门推演聚合接口

    一次调用返回排盘 + 策略 + 统计的完整数据。
    开奖时间统一使用亥时（21:00-23:00）排盘。
    推演过程以 process_log 形式返回，供前端展示详细步骤。
    """

    t0 = time.perf_counter()
    process_log: list[dict] = []

    logger.info("推演请求: date=%s, lottery_type=%s", req.date, req.lottery_type)

    # ---- 0. 数据同步：确保原始数据/标签/基线三者一致且最新 ----
    t1 = time.perf_counter()
    try:
        sync_result = ensure_data_freshness(req.lottery_type)
    except RuntimeError as e:
        logger.error("数据同步失败: date=%s, lottery_type=%s, 原因: %s", req.date, req.lottery_type, e)
        raise HTTPException(status_code=503, detail=str(e))
    t2 = time.perf_counter()
    sync_desc = " | ".join(sync_result.get("steps", []))
    process_log.append({"step": len(process_log) + 1, "label": "数据同步", "desc": sync_desc, "elapsed_ms": round((t2 - t1) * 1000, 2)})
    logger.info("数据同步完成: %s", sync_desc)

    # ---- 1. 解析日期 ----
    t1 = time.perf_counter()
    try:
        draw_date = datetime.strptime(req.date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式无效，请使用 YYYY-MM-DD 格式")

    # 亥时排盘（双色球21:15 / 大乐透21:25，统一亥时）
    draw_minute = 15 if req.lottery_type == "ssq" else 25
    chart_datetime = draw_date.replace(hour=21, minute=draw_minute)
    t2 = time.perf_counter()
    process_log.append({"step": len(process_log) + 1, "label": "解析日期", "desc": f"日期 {req.date}，亥时 {chart_datetime.strftime('%H:%M')} 排盘", "elapsed_ms": round((t2 - t1) * 1000, 2)})

    # ---- 2. 排盘（含12个算法子步骤） ----
    t1 = time.perf_counter()
    generate_chart = get_qimen_engine()
    try:
        chart = generate_chart(chart_datetime)
    except Exception as e:
        logger.error("排盘失败: date=%s, 原因: %s", req.date, e)
        raise HTTPException(status_code=500, detail="排盘计算失败，请检查日期是否有效")
    t2 = time.perf_counter()
    # 合并排盘引擎的详细 process_log（12个子步骤）
    engine_log = chart.pop("process_log", [])
    for entry in engine_log:
        entry["step"] = len(process_log) + 1
        process_log.append(entry)
    process_log.append({
        "step": len(process_log) + 1,
        "label": "排盘总耗时",
        "desc": f"{chart['solar_term']} {chart['dun_type']}{chart['ju_number']}局 {chart['yuan']} 旬首{chart['xun_shou']}，四盘排布完成",
        "elapsed_ms": round((t2 - t1) * 1000, 2),
    })
    logger.info("排盘完成: %s%d局, %s%s, 旬首=%s", chart['dun_type'], chart['ju_number'], chart['solar_term'], chart['yuan'], chart['xun_shou'])

    # 注入 dun_ju 字段（number_generator 依赖此字段）
    chart["dun_ju"] = f"{chart['dun_type']}{chart['ju_number']}"

    # ---- 3. 号码生成（含6个策略子步骤） ----
    t1 = time.perf_counter()
    generate_numbers = get_number_generator()
    try:
        strategies, gen_log = generate_numbers(chart, req.lottery_type)
    except RuntimeError as e:
        # 数据缺失类错误（统计基线未建立、数据库未初始化）
        logger.error("推演前置条件不满足: date=%s, lottery_type=%s, 原因: %s", req.date, req.lottery_type, e)
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error("号码生成失败: date=%s, lottery_type=%s, 原因: %s", req.date, req.lottery_type, e)
        raise HTTPException(status_code=500, detail="参考号码生成失败")
    t2 = time.perf_counter()
    # 合并号码生成器的详细 process_log
    for entry in gen_log:
        entry["step"] = len(process_log) + 1
        process_log.append(entry)
    process_log.append({
        "step": len(process_log) + 1,
        "label": "号码生成总耗时",
        "desc": f"基于{chart['dun_type']}{chart['ju_number']}局盘面，生成 {len(strategies)} 组参考号码",
        "elapsed_ms": round((t2 - t1) * 1000, 2),
    })
    logger.info("号码生成完成: %d组策略", len(strategies))

    # ---- 4. 统计基线查询 ----
    t1 = time.perf_counter()
    chi_square_p = 1.0
    p_adjusted = 1.0
    cramers_v = 0.0
    try:
        results = load_chi_square_results(lottery_type=req.lottery_type, mapping_scheme="A")
        for r in results:
            if r.get("label_dimension") == "dun_ju":
                chi_square_p = r.get("p_value", 1.0)
                p_adjusted = r.get("p_adjusted", 1.0)
                cramers_v = r.get("cramers_v", 0.0)
                break
    except Exception as e:
        logger.warning("统计基线查询失败，降级为默认值: %s", e)
    t2 = time.perf_counter()
    process_log.append({
        "step": len(process_log) + 1,
        "label": "统计基线查询",
        "desc": f"卡方 P={chi_square_p:.4f} 校正后 P={p_adjusted:.4f} Cramér's V={cramers_v:.4f}",
        "elapsed_ms": round((t2 - t1) * 1000, 2),
    })
    logger.info("统计基线查询完成: chiSquareP=%.4f, pAdjusted=%.4f, cramersV=%.4f", chi_square_p, p_adjusted, cramers_v)

    # ---- 5. 组装响应 ----
    qimen_data = QimenPlateData(
        solar_term=chart["solar_term"],
        dun_type=chart["dun_type"],
        ju_number=chart["ju_number"],
        yuan=chart["yuan"],
        date=chart["date"],
        time=chart["time"],
        xun_shou=chart["xun_shou"],
        earth_plate=_convert_plate_keys(chart["earth_plate"]),
        star_plate=_convert_plate_keys(chart["star_plate"]),
        door_plate=_convert_plate_keys(chart["door_plate"], pad_palace5=True),
        god_plate=_convert_plate_keys(chart["god_plate"], pad_palace5=True),
    )

    strategy_list = [
        StrategyData(
            group=s["group"],
            strategy_name=s["strategyName"],
            strategy=s["strategy"],
            red=s["red"],
            blue=s["blue"],
            confidence=s["confidence"],
            reason=s["reason"],
            explanation=s["explanation"],
            number_details=NumberDetails(**s.get("numberDetails", {"red": [], "blue": []})),
        )
        for s in strategies
    ]

    stats_data = StatsData(
        chi_square_p=chi_square_p,
        p_adjusted=p_adjusted,
        cramers_v=cramers_v,
    )

    total_ms = round((time.perf_counter() - t0) * 1000, 2)
    process_log.append({"step": len(process_log) + 1, "label": "推演完成", "desc": f"全流程结束，总耗时 {total_ms} ms", "elapsed_ms": total_ms})
    logger.info("推演响应完成: 总耗时 %.2f ms", total_ms)

    return QimenResponse(qimen=qimen_data, strategies=strategy_list, stats=stats_data, process_log=process_log)
