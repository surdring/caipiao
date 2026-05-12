"""方案A+B互补分析模块

综合方案A（直接统计法）和方案B（河图五行映射）的卡方检验结果，
给出跨层面的一致性结论与置信度评估。

设计依据: design.md §4.6 方案A+B互补分析
任务依据: tasks.md §4.6 方案A+B互补分析
需求依据: requirements.md §需求4 统计检验模块
"""

import logging

logger = logging.getLogger(__name__)


def complementary_analysis(result_a: dict, result_b: dict) -> dict:
    """综合方案A和方案B统计检验结果，给出互补分析结论。

    方案A关注微观号码层面（每个号码独立统计），
    方案B关注宏观五行层面（号码按五行分组统计）。
    两种方案同时显著时，表明偏差在多个粒度层面均存在，
    随机噪声的可能性降低；同时不显著则强化了随机分布一致性结论。

    分析逻辑（design.md §4.6）:
    - A显著 AND B显著 → "微观号码层面和宏观五行层面均存在显著偏差，
      非随机聚类的可能性增加"，置信度较高
    - A显著 AND B不显著 → "仅微观号码层面异常，可能是随机噪声"，
      置信度较低
    - A不显著 AND B显著 → "仅宏观五行层面异常，需验证分类偏差"，
      置信度较低
    - A不显著 AND B不显著 → "微观和宏观层面均无显著偏差，
      验证了随机分布一致性"，置信度高

    Args:
        result_a: 方案A统计检验结果字典，必须包含 'significant' 字段（bool）
        result_b: 方案B统计检验结果字典，必须包含 'significant' 字段（bool）

    Returns:
        互补分析结果字典:
        {
            "scheme_a_result": {  # 方案A原始结果快照（仅保留关键字段）
                "significant": bool,
                "p_adjusted": float,
                "cramers_v": float,
                "label_dimension": str,
            },
            "scheme_b_result": {  # 方案B原始结果快照
                "significant": bool,
                "p_adjusted": float,
                "cramers_v": float,
                "label_dimension": str,
            },
            "complementary_conclusion": str,  # 中文结论文本
            "confidence_level": str,           # "高" / "较高" / "较低"
        }

    Raises:
        ValueError: result_a 或 result_b 为 None
        ValueError: result_a 或 result_b 中缺少 'significant' 字段
    """
    # 入口日志：记录输入参数状态
    logger.debug(
        "互补分析开始: A显著=%s, B显著=待校验",
        result_a.get('significant') if result_a else None,
    )

    # 输入校验：确保参数不为 None
    if result_a is None:
        raise ValueError("方案A结果不能为 None")
    if result_b is None:
        raise ValueError("方案B结果不能为 None")

    # 输入校验：确保存在 significant 字段
    if 'significant' not in result_a:
        raise ValueError("方案A结果缺少 'significant' 字段")
    if 'significant' not in result_b:
        raise ValueError("方案B结果缺少 'significant' 字段")

    a_sig = bool(result_a['significant'])
    b_sig = bool(result_b['significant'])

    # 抽取原始结果关键字段作为快照
    def _snapshot(result: dict) -> dict:
        return {
            'significant': bool(result.get('significant', False)),
            'p_adjusted': float(result.get('p_adjusted', 1.0)),
            'cramers_v': float(result.get('cramers_v', 0.0)),
            'label_dimension': str(result.get('label_dimension', '')),
        }

    snapshot_a = _snapshot(result_a)
    snapshot_b = _snapshot(result_b)

    # 四分支互补判定表
    if a_sig and b_sig:
        conclusion = (
            "微观号码层面和宏观五行层面均存在显著偏差，"
            "非随机聚类的可能性增加"
        )
        confidence = "较高"
    elif a_sig and not b_sig:
        conclusion = "仅微观号码层面异常，可能是随机噪声"
        confidence = "较低"
    elif not a_sig and b_sig:
        conclusion = "仅宏观五行层面异常，需验证分类偏差"
        confidence = "较低"
    else:
        conclusion = "微观和宏观层面均无显著偏差，验证了随机分布一致性"
        confidence = "高"

    logger.info(
        "互补分析完成: A显著=%s, B显著=%s → 结论=%s, 置信度=%s",
        a_sig, b_sig, conclusion, confidence
    )

    return {
        'scheme_a_result': snapshot_a,
        'scheme_b_result': snapshot_b,
        'complementary_conclusion': conclusion,
        'confidence_level': confidence,
    }
