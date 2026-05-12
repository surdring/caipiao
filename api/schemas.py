"""
Pydantic 请求/响应模型

与前端 web/src/types.ts 类型严格对齐。

序列化策略（与前端命名约定对齐）：
  - QimenPlateData: snake_case（前端 types.ts QimenData.qimen 使用 snake_case）
  - StrategyData: camelCase via alias（前端 types.ts Strategy 使用 camelCase）
  - StatsData: camelCase via alias（前端 types.ts QimenData.stats 使用 camelCase）

类型对齐映射:
  types.ts QimenData.qimen  → QimenPlateData
  types.ts Strategy         → StrategyData
  types.ts QimenData.stats  → StatsData
  types.ts QimenData        → QimenResponse
  历史频次响应              → HistoryItem
"""

from pydantic import BaseModel, Field
from typing import Literal


# ============================================================================
# 请求模型
# ============================================================================

class QimenRequest(BaseModel):
    """奇门推演请求

    对应前端 POST /api/qimen/deduce 的请求体。
    """
    date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="开奖日期，格式 YYYY-MM-DD",
        examples=["2026-04-20"],
    )
    lottery_type: Literal["ssq", "lotto"] = Field(
        ..., description="彩种类型：ssq=双色球，lotto=大乐透",
        alias="lotteryType",
    )

    model_config = {"populate_by_name": True}


# ============================================================================
# 排盘数据模型
# ============================================================================

class QimenPlateData(BaseModel):
    """奇门排盘数据

    对齐 types.ts QimenData.qimen。
    前端使用 snake_case 字段名，故不设 alias，Python 字段名即 JSON 输出名。
    earth_plate/star_plate/door_plate/god_plate 的 key 为宫位编号字符串 "1"-"9"。
    """
    solar_term: str = Field(..., description="节气名称")
    dun_type: str = Field(..., description="遁法类型：阳遁/阴遁")
    ju_number: int = Field(..., description="局数 1-9")
    yuan: str = Field(..., description="元：上元/中元/下元")
    date: str = Field(..., description="日期 YYYY-MM-DD")
    time: str = Field(..., description="时间 HH:MM")
    xun_shou: str = Field(..., description="旬首，如 甲戌")
    earth_plate: dict[str, str] = Field(..., description="地盘 {宫位号(1-9): 三奇六仪}")
    star_plate: dict[str, str] = Field(..., description="天盘 {宫位号(1-9): 九星}")
    door_plate: dict[str, str] = Field(..., description="人盘 {宫位号(1-9): 八门}")
    god_plate: dict[str, str] = Field(..., description="神盘 {宫位号(1-9): 八神，5宫不落神}")


# ============================================================================
# 策略数据模型
# ============================================================================

class NumberDetailDimension(BaseModel):
    """号码评分维度明细"""
    name: str = Field(..., description="维度名称")
    value: float | int = Field(..., description="维度数值")
    desc: str = Field(..., description="维度说明")

    model_config = {"populate_by_name": True}


class NumberDetail(BaseModel):
    """单个号码的评分明细"""
    number: str = Field(..., description="号码（补零格式）")
    score: float = Field(..., description="综合得分")
    dimensions: list[NumberDetailDimension] = Field(..., description="各维度得分明细")
    source: str = Field(..., description="来源说明")

    model_config = {"populate_by_name": True}


class NumberDetails(BaseModel):
    """红球/蓝球号码评分明细"""
    red: list[NumberDetail] = Field(default=[], description="红球号码评分明细")
    blue: list[NumberDetail] = Field(default=[], description="蓝球号码评分明细")


class StrategyData(BaseModel):
    """参考号码策略

    对齐 types.ts Strategy。
    red/blue 号码补零格式（"03"而非3）。
    confidence 枚举值 "high"/"medium"/"low"。
    """
    group: int = Field(..., description="策略组号 1-5")
    strategy_name: str = Field(..., alias="strategyName", description="策略名称")
    strategy: str = Field(..., description="策略标识")
    red: list[str] = Field(..., description="红球号码列表（补零格式，双色球6个/大乐透5个）")
    blue: list[str] = Field(..., description="蓝球号码列表（补零格式，双色球1个/大乐透2个）")
    confidence: Literal["high", "medium", "low"] = Field(..., description="置信度")
    reason: str = Field(..., description="选择依据")
    explanation: str = Field(..., description="策略说明")
    number_details: NumberDetails = Field(..., alias="numberDetails", description="号码评分明细")

    model_config = {"populate_by_name": True}


# ============================================================================
# 统计数据模型
# ============================================================================

class StatsData(BaseModel):
    """统计检验数据

    对齐 types.ts QimenData.stats。
    字段名使用 chiSquareP（非 p_value），与前端对齐。
    """
    chi_square_p: float = Field(..., alias="chiSquareP", description="卡方检验原始p值")
    p_adjusted: float = Field(..., alias="pAdjusted", description="Bonferroni校正后p值")
    cramers_v: float = Field(..., alias="cramersV", description="Cramér's V效应量")

    model_config = {"populate_by_name": True}


# ============================================================================
# 推演响应模型
# ============================================================================

class QimenResponse(BaseModel):
    """奇门推演响应

    对齐 types.ts QimenData。
    扁平对象，不嵌套 {status, data} 包装（tasks.md §12.2 约定）。
    """
    qimen: QimenPlateData
    strategies: list[StrategyData]
    stats: StatsData
    disclaimer: str = Field(
        default="彩票为独立随机事件，历史统计异常不等于未来预测有效",
        description="科学声明：本系统为事后统计实验，非前瞻性预测工具",
    )
    process_log: list[dict] = Field(
        default=[],
        alias="processLog",
        description="推演过程日志（步骤、耗时、描述）",
    )

    model_config = {"populate_by_name": True}


# ============================================================================
# 历史频次模型
# ============================================================================

class HistoryItem(BaseModel):
    """历史频次条目

    对齐前端 HistoryChart.tsx Recharts 渲染格式。
    """
    number: str = Field(..., description="号码（补零格式，如 '01'）")
    frequency: int = Field(..., description="出现频次")
