"""
节气定局模块

根据公历日期时间确定节气、阴阳遁类型、局数、元。
核心算法依据 requirements.md 需求1a 节气定局规范。
"""

# 标准库
import sys
import os
from datetime import datetime

# 第三方库（tyme4py）
_TYME4PY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tyme4py-master')
if _TYME4PY_PATH not in sys.path:
    sys.path.insert(0, _TYME4PY_PATH)

from tyme4py.solar import SolarDay, SolarTerm

# 本地模块
from utils import get_logger

logger = get_logger(__name__)

# ============================================================
# 定局表：24节气 → (上元局数, 中元局数, 下元局数)
# 数据来源：requirements.md 第96-101行
# ============================================================
DING_JU_BIAO = {
    # 阳遁（冬至→芒种）
    '冬至': (1, 7, 4),
    '小寒': (2, 8, 5),
    '大寒': (3, 9, 6),
    '立春': (8, 5, 2),
    '雨水': (9, 6, 3),
    '惊蛰': (1, 7, 4),
    '春分': (3, 9, 6),
    '清明': (4, 1, 7),
    '谷雨': (5, 2, 8),
    '立夏': (4, 1, 7),
    '小满': (5, 2, 8),
    '芒种': (6, 3, 9),
    # 阴遁（夏至→大雪）
    '夏至': (9, 3, 6),
    '小暑': (8, 2, 5),
    '大暑': (7, 1, 4),
    '立秋': (2, 5, 8),
    '处暑': (1, 4, 7),
    '白露': (9, 3, 6),
    '秋分': (7, 1, 4),
    '寒露': (6, 9, 3),
    '霜降': (5, 8, 2),
    '立冬': (6, 9, 3),
    '小雪': (5, 8, 2),
    '大雪': (4, 7, 1),
}

# 阳遁节气索引范围：冬至(0) → 芒种(11)
YANG_DUN_INDICES = set(range(0, 12))
# 阴遁节气索引范围：夏至(12) → 大雪(23)
YIN_DUN_INDICES = set(range(12, 24))

# 符头地支分组
SHANG_YUAN_ZHI = {'子', '午', '卯', '酉'}  # 上元
ZHONG_YUAN_ZHI = {'寅', '申', '巳', '亥'}  # 中元
XIA_YUAN_ZHI = {'辰', '戌', '丑', '未'}    # 下元

# 符头天干：甲或己
FU_TOU_STEMS = {'甲', '己'}

# 置闰阈值：超神累积超过此天数时需置闰
# 古籍依据：《秘笈大全》"凡逾九日或十日，叠作三元此秘传"
RUN_JU_THRESHOLD = 9

# 置闰节气：阳遁在芒种前置闰，阴遁在大雪前置闰
# 古籍依据：《秘笈大全》"闰正二三四月者，必闰大雪一气之候；闰五六七八九月者，必闰芒种一气之候"
RUN_JU_TERM = {'阳遁': '芒种', '阴遁': '大雪'}


# ============================================================
# 公历近似节气表（备用方法）
# 数据来源：24节气公历日期平均值（每年浮动±2天）
# 格式：(月, 日) → 节气名。用于 tyme4py 调用失败时的降级备用。
# ============================================================
_SOLAR_TERM_FALLBACK = [
    ((1, 5), (1, 19), "小寒"),
    ((1, 20), (2, 3), "大寒"),
    ((2, 4), (2, 18), "立春"),
    ((2, 19), (3, 4), "雨水"),
    ((3, 5), (3, 19), "惊蛰"),
    ((3, 20), (4, 4), "春分"),
    ((4, 5), (4, 19), "清明"),
    ((4, 20), (5, 4), "谷雨"),
    ((5, 5), (5, 20), "立夏"),
    ((5, 21), (6, 4), "小满"),
    ((6, 5), (6, 20), "芒种"),
    ((6, 21), (7, 6), "夏至"),
    ((7, 7), (7, 21), "小暑"),
    ((7, 22), (8, 6), "大暑"),
    ((8, 7), (8, 22), "立秋"),
    ((8, 23), (9, 6), "处暑"),
    ((9, 7), (9, 22), "白露"),
    ((9, 23), (10, 7), "秋分"),
    ((10, 8), (10, 22), "寒露"),
    ((10, 23), (11, 6), "霜降"),
    ((11, 7), (11, 21), "立冬"),
    ((11, 22), (12, 6), "小雪"),
    ((12, 7), (12, 20), "大雪"),
]


def _get_solar_term_fallback(date: datetime) -> str:
    """基于公历日期的近似节气查询（备用方法）

    当 tyme4py 历法库调用失败时，使用公历日期平均值作为降级方案。
    精度：±2天（奇门排盘对节气边界不敏感，近似值足够用于日常推演）。

    :param date: 公历日期时间
    :return: 节气名称
    :raises RuntimeError: 日期超出有效范围
    """
    month, day = date.month, date.day
    # 将 (月, 日) 编码为便于比较的整数：月*100 + 日
    coded = month * 100 + day

    for start, end, term_name in _SOLAR_TERM_FALLBACK:
        if start[0] * 100 + start[1] <= coded <= end[0] * 100 + end[1]:
            return term_name

    # 冬至(12/21) ~ 小寒(1/4) 跨年区间特殊处理
    if coded >= 1221 or coded <= 104:
        return "冬至"

    logger.error("备用节气查询无法匹配日期: %s", date.strftime('%Y-%m-%d'))
    raise RuntimeError(f"日期 {date.strftime('%Y-%m-%d')} 无法确定节气（备用方法失效）")


def get_solar_term(date: datetime) -> str:
    """
    获取指定日期的节气名称。

    优先调用 tyme4py 获取精确节气；若历法库调用失败，
    降级使用基于公历日期的近似节气表作为备用。

    :param date: 公历日期时间
    :return: 节气名称，如"谷雨"、"冬至"
    """
    try:
        solar_day = SolarDay(date.year, date.month, date.day)
        term = solar_day.get_term()
        term_name = term.get_name()
    except Exception as e:
        date_str = date.strftime('%Y-%m-%d')
        logger.warning(
            "排盘引擎异常: 日期 %s 节气查询失败（历法库调用异常），"
            "已启用备用方法（公历近似节气表，精度±2天）",
            date_str,
        )
        term_name = _get_solar_term_fallback(date)
    logger.debug(f"日期 {date.strftime('%Y-%m-%d')} 所在节气: {term_name}")
    return term_name


def determine_dun_type(solar_term: str) -> str:
    """
    根据节气确定阴阳遁类型。
    冬至→芒种为阳遁，夏至→大雪为阴遁。

    :param solar_term: 节气名称
    :return: "阳遁" 或 "阴遁"
    """
    term_index = SolarTerm.NAMES.index(solar_term)
    if term_index in YANG_DUN_INDICES:
        return '阳遁'
    elif term_index in YIN_DUN_INDICES:
        return '阴遁'
    else:
        raise ValueError(f"无法识别的节气: {solar_term}")


def find_fu_tou(date: datetime) -> tuple[str, str]:
    """
    查找符头：从当前日期向前回溯，找到日干天干为甲或己的日期。
    符头即奇门遁甲排盘的元局起点日。

    :param date: 公历日期时间
    :return: (符头天干, 符头地支) 的元组，如 ("甲", "子")
    """
    solar_day = SolarDay(date.year, date.month, date.day)
    for offset in range(6):
        check_day = solar_day.next(-offset)
        sixty_cycle = check_day.get_sixty_cycle_day().get_sixty_cycle()
        gan = sixty_cycle.get_heaven_stem().get_name()
        if gan in FU_TOU_STEMS:
            zhi = sixty_cycle.get_earth_branch().get_name()
            logger.debug(f"日期 {date.strftime('%Y-%m-%d')} 符头: 偏移-{offset}天, {gan}{zhi}")
            return (gan, zhi)
    raise ValueError(f"日期 {date.strftime('%Y-%m-%d')} 在6天内未找到符头（甲/己日），数据异常")


def find_fu_tou_date(date: datetime) -> datetime:
    """
    查找符头日期对象：返回符头对应的公历日期。

    :param date: 公历日期时间
    :return: 符头日期的datetime对象
    """
    solar_day = SolarDay(date.year, date.month, date.day)
    for offset in range(6):
        check_day = solar_day.next(-offset)
        sixty_cycle = check_day.get_sixty_cycle_day().get_sixty_cycle()
        gan = sixty_cycle.get_heaven_stem().get_name()
        if gan in FU_TOU_STEMS:
            # SolarDay转datetime
            return datetime(check_day.get_year(), check_day.get_month(), check_day.get_day())
    raise ValueError(f"日期 {date.strftime('%Y-%m-%d')} 在6天内未找到符头（甲/己日），数据异常")


def determine_yuan(fu_tou_zhi: str) -> str:
    """
    根据符头地支确定上中下元。
    子午卯酉→上元，寅申巳亥→中元，辰戌丑未→下元。

    :param fu_tou_zhi: 符头地支，如 "子"、"午"
    :return: "上元"、"中元" 或 "下元"
    """
    if fu_tou_zhi in SHANG_YUAN_ZHI:
        return '上元'
    elif fu_tou_zhi in ZHONG_YUAN_ZHI:
        return '中元'
    elif fu_tou_zhi in XIA_YUAN_ZHI:
        return '下元'
    else:
        raise ValueError(f"无法识别的地支: {fu_tou_zhi}")


def get_ju_number(solar_term: str, yuan: str, dun_type: str) -> int:
    """
    查定局表得局数(1-9)。

    :param solar_term: 节气名称
    :param yuan: 元（"上元"/"中元"/"下元"）
    :param dun_type: 遁法类型（"阳遁"/"阴遁"）
    :return: 局数 1-9
    :raises ValueError: 节气无效、元无效、遁法类型与节气不匹配
    """
    if solar_term not in DING_JU_BIAO:
        raise ValueError(f"定局表中无此节气: {solar_term}")

    # 一致性校验：根据节气推导的遁法类型必须与入参一致
    expected_dun_type = determine_dun_type(solar_term)
    if dun_type != expected_dun_type:
        raise ValueError(
            f"遁法类型与节气不匹配: 节气'{solar_term}'应为'{expected_dun_type}'，"
            f"但传入的是'{dun_type}'"
        )

    ju_values = DING_JU_BIAO[solar_term]
    yuan_index = {'上元': 0, '中元': 1, '下元': 2}
    if yuan not in yuan_index:
        raise ValueError(f"无法识别的元: {yuan}")

    ju_number = ju_values[yuan_index[yuan]]
    logger.debug(f"定局: {dun_type}{solar_term}{yuan} → {ju_number}局")
    return ju_number


def get_solar_term_transition_dt(year: int, term_name: str) -> datetime:
    """
    获取指定年份节气的精确交节时刻（精确到秒）。

    :param year: 年份
    :param term_name: 节气名称，如"谷雨"、"冬至"
    :return: 交节时刻的datetime对象
    """
    from tyme4py.solar import SolarTerm as SolarTermClass
    term = SolarTermClass(year, term_name)
    jd = term.get_julian_day()
    solar_time = jd.get_solar_time()
    return datetime(
        solar_time.get_year(), solar_time.get_month(), solar_time.get_day(),
        solar_time.get_hour(), solar_time.get_minute(), solar_time.get_second()
    )


def detect_chao_shen_jie_qi(date: datetime, fu_tou_date: datetime,
                              current_term: str) -> dict:
    """
    检测超神接气状态。

    超神：符头日在节气交节日前 → 提前使用新节气定局
    接气：节气交节日已过但符头未到 → 延用旧节气定局
    正常：符头日与节气交节日对齐

    古籍依据：《宝鉴御定》"超神者，谓符头先到，节气未交；
                接气者，谓节气先交，符头未至"

    :param date: 当前查询日期
    :param fu_tou_date: 符头日期
    :param current_term: 当前日期所在的节气名称
    :return: dict 包含 status, term_for_dingju, gap_days
    """
    from tyme4py.solar import SolarTerm as SolarTermClass

    term_index = SolarTermClass.NAMES.index(current_term)
    term_year = date.year

    # 获取当前节气的交节时刻
    try:
        transition_dt = get_solar_term_transition_dt(term_year, current_term)
    except Exception:
        # 如果跨年（如冬至在上一年），尝试上一年
        if term_index == 0:  # 冬至
            transition_dt = get_solar_term_transition_dt(term_year - 1, current_term)
        else:
            transition_dt = get_solar_term_transition_dt(term_year, current_term)

    # 符头日与交节日的差距（天）
    fu_tou_day = datetime(fu_tou_date.year, fu_tou_date.month, fu_tou_date.day)
    trans_day = datetime(transition_dt.year, transition_dt.month, transition_dt.day)
    gap_days = (trans_day - fu_tou_day).days

    result = {
        'status': '正常',
        'term_for_dingju': current_term,
        'gap_days': gap_days,
        'transition_dt': transition_dt,
    }

    if gap_days > 0:
        # 符头在交节日前 → 超神
        result['status'] = '超神'
        logger.info(f"超神检测: 符头{fu_tou_date.strftime('%Y-%m-%d')}在{current_term}"
                     f"交节{transition_dt.strftime('%Y-%m-%d')}前{gap_days}天")
    elif gap_days < 0:
        # 符头在交节日后 → 接气
        result['status'] = '接气'
        logger.info(f"接气检测: 符头{fu_tou_date.strftime('%Y-%m-%d')}在{current_term}"
                     f"交节{transition_dt.strftime('%Y-%m-%d')}后{abs(gap_days)}天")
    else:
        logger.debug(f"正常: 符头与{current_term}交节日对齐")

    return result


def _get_previous_term_name(current_term: str) -> str:
    """
    获取当前节气的前一个节气名称。

    :param current_term: 当前节气名称
    :return: 前一个节气名称
    """
    idx = SolarTerm.NAMES.index(current_term)
    prev_idx = (idx - 1) % 24
    return SolarTerm.NAMES[prev_idx]


def detect_run_ju(date: datetime, fu_tou_date: datetime,
                  current_term: str, dun_type: str) -> dict:
    """
    检测是否需要置闰补局。

    置闰条件（两个条件必须同时满足）：
    1. 符头在节气交节前超过9天（超神累积>9天）
       - gap_days = 交节日 - 符头日，正值=超神，负值=接气
       - gap_days > RUN_JU_THRESHOLD(9) 时满足条件1
    2. 当前节气处于置闰节气附近
       - 阳遁置闰节气为芒种(index=11)，当前须为芒种(11)或小满(10)
       - 阴遁置闰节气为大雪(index=23)，当前须为大雪(23)或小雪(22)
       - 古籍依据：《宝鉴御定》"置闰须于二至前"

    置闰规则：重复上一节气的局数。
    古籍依据：《秘笈大全》"超得余时便作闰"；"闰五六七八九月者，必闰芒种一气之候；
    闰正二三四月者，必闰大雪一气之候"

    :param date: 当前查询日期
    :param fu_tou_date: 符头日期
    :param current_term: 当前日期所在的节气名称
    :param dun_type: 遁法类型（"阳遁"/"阴遁"）
    :return: dict 包含 is_run_ju, run_ju_term, previous_term
    """
    from tyme4py.solar import SolarTerm as SolarTermClass

    # 获取当前节气的交节时刻
    term_index = SolarTermClass.NAMES.index(current_term)
    try:
        transition_dt = get_solar_term_transition_dt(date.year, current_term)
    except Exception:
        if term_index == 0:
            transition_dt = get_solar_term_transition_dt(date.year - 1, current_term)
        else:
            transition_dt = get_solar_term_transition_dt(date.year, current_term)

    # 计算符头与交节日的差距
    # 正值=超神（符头在交节前），负值=接气（符头在交节后），0=对齐
    fu_tou_day = datetime(fu_tou_date.year, fu_tou_date.month, fu_tou_date.day)
    trans_day = datetime(transition_dt.year, transition_dt.month, transition_dt.day)
    gap_days = (trans_day - fu_tou_day).days

    # 置闰节气
    run_ju_term = RUN_JU_TERM[dun_type]
    run_ju_term_index = SolarTermClass.NAMES.index(run_ju_term)

    result = {
        'is_run_ju': False,
        'run_ju_term': run_ju_term,
        'previous_term': None,
        'gap_days': gap_days,
    }

    # ---- 条件1：超神累积>9天 ----
    # gap_days > 9 → 符头在交节前超过9天，满足超神累积条件
    # gap_days ≤ 9 → 超神在允许范围内，正常定局
    # gap_days < 0 → 接气，与置闰无关
    if gap_days <= RUN_JU_THRESHOLD:
        logger.debug(f"置闰检测: 超神天数={gap_days}≤{RUN_JU_THRESHOLD}，无需置闰 "
                     f"[当前节气={current_term}({term_index}), 符头={fu_tou_date.strftime('%Y-%m-%d')}]")
        return result

    # ---- 条件2：当前节气在置闰节气附近 ----
    # 置闰只在二至前执行：阳遁在芒种前，阴遁在大雪前
    # "附近"定义：当前节气 == 置闰节气 或 当前节气 == 置闰节气的前一个节气
    # 例：阳遁芒种(index=11)附近 → 芒种(11)或小满(10)
    # 例：阴遁大雪(index=23)附近 → 大雪(23)或小雪(22)
    # 超神>9天只会在节气交替附近积累，远离置闰节气时即使超神也不置闰
    is_near_run_term = (term_index == run_ju_term_index or
                        term_index == (run_ju_term_index - 1) % 24)

    if not is_near_run_term:
        logger.info(f"置闰检测: 超神{gap_days}天>{RUN_JU_THRESHOLD}天，"
                    f"但当前节气{current_term}({term_index})不在置闰节气"
                    f"{run_ju_term}({run_ju_term_index})附近，暂不置闰")
        return result

    # ---- 两个条件均满足，执行置闰 ----
    # 置闰方式：重复上一节气的局数
    # 例：芒种置闰 → 重复小满局数；小满置闰 → 重复立夏局数
    prev_term = _get_previous_term_name(current_term)
    result['is_run_ju'] = True
    result['previous_term'] = prev_term
    logger.info(f"置闰触发: 超神{gap_days}天>{RUN_JU_THRESHOLD}天，"
                f"当前节气={current_term}({term_index})，"
                f"置闰节气={run_ju_term}({run_ju_term_index})，"
                f"重复上一节气{prev_term}的局数")
    return result


def compute_solar_term_dun(date: datetime) -> dict:
    """
    节气定局综合计算：一次调用返回节气、遁法、元、局数等全部信息。

    超神接气机制（置闰法）：
    - 超神/接气均仍用当前日期节气定局
    - 符头在节气交节前→超神；符头在节气交节后→接气
    - 置闰：超神累积>9天时在芒种/大雪前插入闰局，重复上一节气局数
    - 古籍依据：《秘笈大全》"接气超神为准则"；《宝鉴御定》"置闰须于二至前"

    :param date: 公历日期时间
    :return: dict 包含 solar_term, dun_type, yuan, ju_number, fu_tou_gan, fu_tou_zhi,
                   chao_shen_jie_qi_status, gap_days, is_run_ju, dingju_term
    """
    # 当前日期所在的节气（用于显示和遁法判断）
    current_term = get_solar_term(date)
    dun_type = determine_dun_type(current_term)

    # 符头信息
    fu_tou_gan, fu_tou_zhi = find_fu_tou(date)
    fu_tou_date = find_fu_tou_date(date)
    yuan = determine_yuan(fu_tou_zhi)

    # 超神接气检测
    csjq = detect_chao_shen_jie_qi(date, fu_tou_date, current_term)

    # 置闰检测
    run_ju_info = detect_run_ju(date, fu_tou_date, current_term, dun_type)

    # 定局：超神接气均仍用当前日期节气定局
    # 置闰时使用上一节气的局数
    if run_ju_info['is_run_ju']:
        dingju_term = run_ju_info['previous_term']
        ju_number = get_ju_number(dingju_term, yuan, dun_type)
        logger.info(f"置闰补局: 使用上一节气{dingju_term}定局 → {dun_type}{ju_number}局")
    else:
        dingju_term = current_term
        ju_number = get_ju_number(current_term, yuan, dun_type)

    result = {
        'solar_term': current_term,
        'dun_type': dun_type,
        'yuan': yuan,
        'ju_number': ju_number,
        'fu_tou_gan': fu_tou_gan,
        'fu_tou_zhi': fu_tou_zhi,
        'fu_tou_date': fu_tou_date.strftime('%Y-%m-%d'),
        'chao_shen_jie_qi': csjq['status'],
        'gap_days': csjq['gap_days'],
        'is_run_ju': run_ju_info['is_run_ju'],
        'dingju_term': dingju_term,
    }
    run_ju_tag = " [置闰]" if run_ju_info['is_run_ju'] else ""
    logger.info(f"节气定局结果: {date.strftime('%Y-%m-%d')} → {dun_type}{ju_number}局, "
                 f"{current_term}{yuan}, 符头{fu_tou_gan}{fu_tou_zhi}, "
                 f"超神接气={csjq['status']}{run_ju_tag}")
    return result
