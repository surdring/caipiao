"""号码生成器模块单元测试

tasks依据: tasks.md §7.1 号码生成器 - 编写单元测试
demand依据: requirements.md §需求7 参考号码生成模块

测试覆盖:
- 5种策略函数的输出格式和逻辑
- 置信度判定逻辑
- 双色球号码规则（6红01-33 + 1蓝01-16）
- 大乐透号码规则（5前区01-35 + 2后区01-12）
- 免责声明存在性
"""

import os
import sys
import random
from datetime import datetime

# 确保项目根目录在路径中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest

from analysis.number_generator import (
    generate_reference_numbers,
    strategy_1_auspicious_palace,
    strategy_2_wuxing_prosperous,
    strategy_3_zscore_anomaly,
    strategy_4_sanqi_liuyi,
    strategy_5_comprehensive,
    _determine_confidence,
    _get_day_gan_wuxing_states,
    _select_random_unique,
    _get_select_count,
    _Z_SCORE_NORM_MAX,
    DISCLAIMER,
    SSQ_RANGES,
    LOTTO_RANGES,
    DAY_GAN_WUXING_MAP,
    WUXING_STATE_WEIGHTS,
)


# ============================================================================
# 测试数据
# ============================================================================

SAMPLE_QIMEN_CHART = {
    'date': '2026-04-21',
    'time': '21:15',
    'solar_term': '谷雨',
    'dun_type': '阳遁',
    'ju_number': 5,
    'dun_ju': '阳遁5',
    'yuan': '中元',
    'day_gan': '甲',
    'day_zhi': '子',
    'hour_gan': '乙',
    'hour_zhi': '亥',
    'xun_shou': '甲子',
    'earth_plate': {
        1: '戊', 2: '己', 3: '庚', 4: '辛',
        5: '壬', 6: '癸', 7: '丁', 8: '丙', 9: '乙',
    },
    'star_plate': {
        1: '天蓬', 2: '天芮', 3: '天冲', 4: '天辅',
        5: '天禽', 6: '天心', 7: '天柱', 8: '天任', 9: '天英',
    },
    'door_plate': {
        1: '休门', 2: '死门', 3: '伤门', 4: '杜门',
        6: '开门', 7: '惊门', 8: '生门', 9: '景门',
    },
    'god_plate': {
        1: '值符', 2: '腾蛇', 3: '太阴', 4: '六合',
        6: '勾陈', 7: '太常', 8: '朱雀', 9: '九地',
    },
}

SAMPLE_FREQUENCIES = {
    '阳遁5': {
        '01': 45, '02': 38, '03': 52, '04': 41, '05': 39,
        '06': 48, '07': 35, '08': 44, '09': 50, '10': 37,
    }
}

# 多维度样本频次数据（供策略1/2/4/5使用）
SAMPLE_STAR_FREQUENCIES = {
    '天心': {'01': 30, '02': 25, '03': 35, '04': 28, '05': 22,
             '06': 32, '07': 20, '08': 27, '09': 33, '10': 24},
    '天任': {'01': 28, '02': 22, '03': 30, '04': 26, '05': 20,
             '06': 29, '07': 18, '08': 25, '09': 31, '10': 23},
    '天辅': {'01': 26, '02': 20, '03': 28, '04': 24, '05': 18,
             '06': 27, '07': 16, '08': 23, '09': 29, '10': 21},
}

SAMPLE_DOOR_FREQUENCIES = {
    '开门': {'01': 32, '02': 27, '03': 36, '04': 30, '05': 24,
             '06': 34, '07': 22, '08': 29, '09': 35, '10': 26},
    '生门': {'01': 29, '02': 24, '03': 33, '04': 27, '05': 21,
             '06': 31, '07': 19, '08': 26, '09': 32, '10': 23},
    '休门': {'01': 27, '02': 22, '03': 31, '04': 25, '05': 19,
             '06': 29, '07': 17, '08': 24, '09': 30, '10': 21},
}

SAMPLE_WUXING_FREQUENCIES = {
    '木': {'01': 20, '02': 15, '03': 25, '04': 18, '05': 12,
           '06': 22, '07': 10, '08': 17, '09': 23, '10': 14},
    '火': {'01': 18, '02': 13, '03': 23, '04': 16, '05': 10,
           '06': 20, '07': 8, '08': 15, '09': 21, '10': 12},
    '土': {'01': 16, '02': 11, '03': 21, '04': 14, '05': 8,
           '06': 18, '07': 6, '08': 13, '09': 19, '10': 10},
    '金': {'01': 14, '02': 9, '03': 19, '04': 12, '05': 6,
           '06': 16, '07': 4, '08': 11, '09': 17, '10': 8},
    '水': {'01': 12, '02': 7, '03': 17, '04': 10, '05': 4,
           '06': 14, '07': 2, '08': 9, '09': 15, '10': 6},
}

SAMPLE_QI_YI_FREQUENCIES = {
    '乙': {'01': 22, '02': 17, '03': 27, '04': 20, '05': 14,
           '06': 24, '07': 12, '08': 19, '09': 25, '10': 16},
    '丙': {'01': 20, '02': 15, '03': 25, '04': 18, '05': 12,
           '06': 22, '07': 10, '08': 17, '09': 23, '10': 14},
    '丁': {'01': 18, '02': 13, '03': 23, '04': 16, '05': 10,
           '06': 20, '07': 8, '08': 15, '09': 21, '10': 12},
    '戊': {'01': 16, '02': 11, '03': 21, '04': 14, '05': 8,
           '06': 18, '07': 6, '08': 13, '09': 19, '10': 10},
}

# 策略5使用的全部维度频次字典
SAMPLE_ALL_FREQUENCIES = {
    'dun_ju': SAMPLE_FREQUENCIES,
    'wuxing': SAMPLE_WUXING_FREQUENCIES,
    'star': SAMPLE_STAR_FREQUENCIES,
    'door': SAMPLE_DOOR_FREQUENCIES,
    'god': {},
    'qi_yi': SAMPLE_QI_YI_FREQUENCIES,
}


# ============================================================================
# 置信度判定测试
# ============================================================================

class TestDetermineConfidence:
    """测试置信度判定逻辑"""

    def test_high_confidence(self):
        """4-5维度支持应为high"""
        assert _determine_confidence(4) == 'high'
        assert _determine_confidence(5) == 'high'

    def test_medium_confidence(self):
        """2-3维度支持应为medium"""
        assert _determine_confidence(2) == 'medium'
        assert _determine_confidence(3) == 'medium'

    def test_low_confidence(self):
        """0-1维度支持应为low"""
        assert _determine_confidence(0) == 'low'
        assert _determine_confidence(1) == 'low'


# ============================================================================
# 五行旺相测试
# ============================================================================

class TestDayGanWuxingStates:
    """测试日干五行旺相计算"""

    def test_jia_mu_day(self):
        """甲日木旺"""
        states = _get_day_gan_wuxing_states('甲')
        assert states['木'] == '旺'
        assert states['火'] == '相'
        assert states['水'] == '休'
        assert states['金'] == '囚'
        assert states['土'] == '死'

    def test_bing_fire_day(self):
        """丙日火旺"""
        states = _get_day_gan_wuxing_states('丙')
        assert states['火'] == '旺'
        assert states['土'] == '相'
        assert states['木'] == '休'
        assert states['水'] == '囚'
        assert states['金'] == '死'

    def test_geng_metal_day(self):
        """庚日金旺"""
        states = _get_day_gan_wuxing_states('庚')
        assert states['金'] == '旺'
        assert states['水'] == '相'
        assert states['土'] == '休'
        assert states['火'] == '囚'
        assert states['木'] == '死'


# ============================================================================
# 工具函数测试
# ============================================================================

class TestSelectRandomUnique:
    """测试随机选取工具函数"""

    def test_select_count(self):
        """选取数量正确"""
        candidates = [f"{i:02d}" for i in range(1, 34)]
        selected = _select_random_unique(candidates, 6)
        assert len(selected) == 6

    def test_select_uniqueness(self):
        """选取结果不重复"""
        candidates = [f"{i:02d}" for i in range(1, 34)]
        selected = _select_random_unique(candidates, 6)
        assert len(selected) == len(set(selected))

    def test_select_sorted(self):
        """选取结果已排序"""
        candidates = [f"{i:02d}" for i in range(1, 34)]
        selected = _select_random_unique(candidates, 6)
        assert selected == sorted(selected)

    def test_select_with_exclude(self):
        """排除指定号码"""
        candidates = [f"{i:02d}" for i in range(1, 11)]
        selected = _select_random_unique(candidates, 5, exclude={'01', '02', '03'})
        assert '01' not in selected
        assert '02' not in selected
        assert '03' not in selected


# ============================================================================
# 策略1: 吉门吉星测试
# ============================================================================

class TestStrategy1AuspiciousPalace:
    """测试策略1：吉门吉星宫位高频号"""

    def test_returns_tuple(self):
        """返回四元组"""
        result = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'ssq', 'red'
        )
        assert len(result) == 4
        numbers, reason, support, details = result
        assert isinstance(numbers, list)
        assert isinstance(reason, str)
        assert isinstance(support, int)
        assert isinstance(details, list)
        if details:
            d = details[0]
            assert 'number' in d and 'score' in d and 'dimensions' in d and 'source' in d
            assert isinstance(d['dimensions'], list)
            if d['dimensions']:
                dim = d['dimensions'][0]
                assert 'name' in dim and 'value' in dim and 'desc' in dim

    def test_ssq_red_count(self):
        """双色球红球返回6个"""
        numbers, _, _, _ = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'ssq', 'red'
        )
        assert len(numbers) == 6

    def test_ssq_blue_count(self):
        """双色球蓝球返回1个"""
        numbers, _, _, _ = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'ssq', 'blue'
        )
        assert len(numbers) == 1

    def test_lotto_red_count(self):
        """大乐透前区返回5个"""
        numbers, _, _, _ = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'lotto', 'red'
        )
        assert len(numbers) == 5

    def test_lotto_blue_count(self):
        """大乐透后区返回2个"""
        numbers, _, _, _ = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'lotto', 'blue'
        )
        assert len(numbers) == 2

    def test_reason_contains_chinese(self):
        """理由包含中文"""
        _, reason, _, _ = strategy_1_auspicious_palace(
            SAMPLE_QIMEN_CHART, SAMPLE_FREQUENCIES,
            SAMPLE_STAR_FREQUENCIES, SAMPLE_DOOR_FREQUENCIES,
            'ssq', 'red'
        )
        assert len(reason) > 0
        # 检查是否包含中文字符
        has_chinese = any('\u4e00' <= c <= '\u9fff' for c in reason)
        assert has_chinese, "理由应包含中文"


# ============================================================================
# 策略2: 五行旺相测试
# ============================================================================

class TestStrategy2WuxingProsperous:
    """测试策略2：五行旺相号码"""

    def test_returns_tuple(self):
        """返回四元组"""
        result = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'red')
        assert len(result) == 4
        _, _, _, details = result
        if details:
            d = details[0]
            assert 'number' in d and 'score' in d and 'dimensions' in d and 'source' in d
            assert isinstance(d['dimensions'], list)
            if d['dimensions']:
                dim = d['dimensions'][0]
                assert 'name' in dim and 'value' in dim and 'desc' in dim

    def test_ssq_red_count(self):
        """双色球红球返回6个"""
        numbers, _, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'red')
        assert len(numbers) == 6

    def test_ssq_blue_count(self):
        """双色球蓝球返回1个"""
        numbers, _, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'blue')
        assert len(numbers) == 1

    def test_ssq_blue_range(self):
        """双色球蓝球号码范围01-16"""
        numbers, _, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'blue')
        for num in numbers:
            n = int(num)
            assert 1 <= n <= 16

    def test_lotto_blue_count(self):
        """大乐透后区返回2个"""
        numbers, _, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'lotto', 'blue')
        assert len(numbers) == 2

    def test_lotto_blue_range(self):
        """大乐透后区号码范围01-12"""
        numbers, _, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'lotto', 'blue')
        for num in numbers:
            assert 1 <= int(num) <= 12

    def test_wang_priority(self):
        """甲日木旺，旺号码优先被选中"""
        numbers, reason, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'red')
        # 甲日木旺，木号码: 03,08,13,18,23,28,33
        from analysis.mapping import get_wuxing_map
        wang_nums = get_wuxing_map('ssq', 'red').get('木', [])
        # 至少部分旺号码应被选中
        wang_selected = [n for n in numbers if n in wang_nums]
        assert len(wang_selected) > 0, "旺号码应被优先选中"

    def test_reason_contains_day_gan(self):
        """理由包含日干信息"""
        _, reason, _, _ = strategy_2_wuxing_prosperous(SAMPLE_QIMEN_CHART, SAMPLE_WUXING_FREQUENCIES, 'ssq', 'red')
        assert '甲' in reason
        assert '日干' in reason


# ============================================================================
# 策略3: Z-Score异常测试
# ============================================================================

class TestStrategy3ZScoreAnomaly:
    """测试策略3：Z-Score异常偏高号码"""

    def test_returns_tuple(self):
        """返回四元组"""
        result = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'ssq', 'red')
        assert len(result) == 4
        _, _, _, details = result
        if details:
            d = details[0]
            assert 'number' in d and 'score' in d and 'dimensions' in d and 'source' in d
            assert isinstance(d['dimensions'], list)
            if d['dimensions']:
                dim = d['dimensions'][0]
                assert 'name' in dim and 'value' in dim and 'desc' in dim

    def test_ssq_red_count(self):
        """双色球红球返回6个"""
        numbers, _, _, _ = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'ssq', 'red')
        assert len(numbers) == 6

    def test_ssq_blue_count(self):
        """双色球蓝球返回1个"""
        numbers, _, _, _ = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'ssq', 'blue')
        assert len(numbers) == 1

    def test_ssq_blue_range(self):
        """双色球蓝球号码范围01-16"""
        numbers, _, _, _ = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'ssq', 'blue')
        for num in numbers:
            assert 1 <= int(num) <= 16

    def test_lotto_blue_count(self):
        """大乐透后区返回2个"""
        numbers, _, _, _ = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'lotto', 'blue')
        assert len(numbers) == 2

    def test_default_threshold_2(self):
        """默认阈值为2.0"""
        import inspect
        sig = inspect.signature(strategy_3_zscore_anomaly)
        assert sig.parameters['threshold'].default == 2.0

    def test_reason_contains_zscore(self):
        """理由包含Z-Score信息"""
        _, reason, _, _ = strategy_3_zscore_anomaly(SAMPLE_QIMEN_CHART, 'ssq', 'red')
        assert 'Z-Score' in reason or 'Z' in reason or '异常' in reason or '随机' in reason


# ============================================================================
# 策略4: 三奇六仪测试
# ============================================================================

class TestStrategy4SanqiLiuyi:
    """测试策略4：三奇六仪宫位号码"""

    def test_returns_tuple(self):
        """返回四元组"""
        result = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'ssq', 'red')
        assert len(result) == 4
        _, _, _, details = result
        if details:
            d = details[0]
            assert 'number' in d and 'score' in d and 'dimensions' in d and 'source' in d
            assert isinstance(d['dimensions'], list)
            if d['dimensions']:
                dim = d['dimensions'][0]
                assert 'name' in dim and 'value' in dim and 'desc' in dim

    def test_ssq_red_count(self):
        """双色球红球返回6个"""
        numbers, _, _, _ = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'ssq', 'red')
        assert len(numbers) == 6

    def test_ssq_blue_count(self):
        """双色球蓝球返回1个"""
        numbers, _, _, _ = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'ssq', 'blue')
        assert len(numbers) == 1

    def test_ssq_blue_range(self):
        """双色球蓝球号码范围01-16"""
        numbers, _, _, _ = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'ssq', 'blue')
        for num in numbers:
            assert 1 <= int(num) <= 16

    def test_lotto_blue_count(self):
        """大乐透后区返回2个"""
        numbers, _, _, _ = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'lotto', 'blue')
        assert len(numbers) == 2

    def test_reason_contains_sanqi(self):
        """理由包含三奇六仪信息"""
        _, reason, _, _ = strategy_4_sanqi_liuyi(SAMPLE_QIMEN_CHART, SAMPLE_QI_YI_FREQUENCIES, 'ssq', 'red')
        has_chinese = any('\u4e00' <= c <= '\u9fff' for c in reason)
        assert has_chinese, "理由应包含中文"


# ============================================================================
# 策略5: 综合加权测试
# ============================================================================

class TestStrategy5Comprehensive:
    """测试策略5：综合加权评分"""

    def test_returns_tuple(self):
        """返回四元组"""
        result = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'ssq', 'red'
        )
        assert len(result) == 4
        _, _, _, details = result
        if details:
            d = details[0]
            assert 'number' in d and 'score' in d and 'dimensions' in d and 'source' in d
            assert isinstance(d['dimensions'], list)
            if d['dimensions']:
                dim = d['dimensions'][0]
                assert 'name' in dim and 'value' in dim and 'desc' in dim

    def test_ssq_red_count(self):
        """双色球红球返回6个"""
        numbers, _, _, _ = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'ssq', 'red'
        )
        assert len(numbers) == 6

    def test_ssq_blue_count(self):
        """双色球蓝球返回1个"""
        numbers, _, _, _ = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'ssq', 'blue'
        )
        assert len(numbers) == 1

    def test_ssq_blue_range(self):
        """双色球蓝球号码范围01-16"""
        numbers, _, _, _ = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'ssq', 'blue'
        )
        for num in numbers:
            assert 1 <= int(num) <= 16

    def test_lotto_blue_count(self):
        """大乐透后区返回2个"""
        numbers, _, _, _ = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'lotto', 'blue'
        )
        assert len(numbers) == 2

    def test_reason_contains_weight(self):
        """理由包含加权信息"""
        _, reason, _, _ = strategy_5_comprehensive(
            SAMPLE_QIMEN_CHART, SAMPLE_ALL_FREQUENCIES, 'ssq', 'red'
        )
        assert '综合' in reason or '加权' in reason


# ============================================================================
# 综合号码生成测试
# ============================================================================

class TestGenerateReferenceNumbers:
    """测试综合号码生成函数"""

    def test_returns_5_groups(self):
        """返回5组号码"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        assert len(result) == 5

    def test_group_numbers_sequential(self):
        """组号1-5连续"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        groups = [r['group'] for r in result]
        assert groups == [1, 2, 3, 4, 5]

    def test_ssq_red_format(self):
        """双色球红球格式正确（6个，01-33）"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert len(r['red']) == 6
            for num in r['red']:
                assert len(num) == 2
                n = int(num)
                assert 1 <= n <= 33

    def test_ssq_blue_format(self):
        """双色球蓝球格式正确（1个，01-16）"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert len(r['blue']) == 1
            num = r['blue'][0]
            assert len(num) == 2
            n = int(num)
            assert 1 <= n <= 16

    def test_lotto_red_format(self):
        """大乐透前区格式正确（5个，01-35）"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'lotto')
        for r in result:
            assert len(r['red']) == 5
            for num in r['red']:
                assert len(num) == 2
                n = int(num)
                assert 1 <= n <= 35

    def test_lotto_blue_format(self):
        """大乐透后区格式正确（2个，01-12）"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'lotto')
        for r in result:
            assert len(r['blue']) == 2
            for num in r['blue']:
                assert len(num) == 2
                n = int(num)
                assert 1 <= n <= 12

    def test_has_strategy_name(self):
        """每组有策略名称"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'strategyName' in r
            assert len(r['strategyName']) > 0

    def test_has_strategy_id(self):
        """每组有策略标识"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'strategy' in r
            assert r['strategy'].startswith('strategy_')

    def test_has_confidence(self):
        """每组有置信度"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'confidence' in r
            assert r['confidence'] in ['high', 'medium', 'low']

    def test_has_reason(self):
        """每组有理由说明"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'reason' in r
            assert len(r['reason']) > 0

    def test_has_explanation(self):
        """每组有策略说明"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'explanation' in r
            assert len(r['explanation']) > 0

    def test_has_disclaimer(self):
        """每组有免责声明"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        for r in result:
            assert 'disclaimer' in r
            assert DISCLAIMER in r['disclaimer']
            assert '彩票' in r['disclaimer']
            assert '随机' in r['disclaimer']

    def test_disclaimer_content(self):
        """免责声明内容完整"""
        assert '彩票' in DISCLAIMER
        assert '随机' in DISCLAIMER
        assert '历史统计' in DISCLAIMER
        assert '预测' in DISCLAIMER

    def test_strategy_3_low_confidence(self):
        """策略3默认置信度low"""
        result, _log = generate_reference_numbers(SAMPLE_QIMEN_CHART, 'ssq')
        strategy_3 = next(r for r in result if r['strategy'] == 'strategy_3')
        assert strategy_3['confidence'] == 'low'


# ============================================================================
# 异常处理测试
# ============================================================================

class TestErrorHandling:
    """测试异常处理"""

    def test_invalid_lottery_type(self):
        """无效彩种类型应抛出异常"""
        with pytest.raises(ValueError) as exc_info:
            generate_reference_numbers(SAMPLE_QIMEN_CHART, 'invalid')
        assert '无效' in str(exc_info.value)

    def test_empty_qimen_chart(self):
        """空排盘数据应能处理（使用fallback）"""
        empty_chart = {'dun_ju': '阳遁5'}
        result, _log = generate_reference_numbers(empty_chart, 'ssq')
        assert len(result) == 5
        for r in result:
            assert len(r['red']) == 6
            assert len(r['blue']) == 1


# ============================================================================
# 常量定义测试
# ============================================================================

class TestConstants:
    """测试常量定义"""

    def test_ssq_ranges(self):
        """双色球范围定义正确"""
        assert SSQ_RANGES['red'] == (1, 33)
        assert SSQ_RANGES['blue'] == (1, 16)

    def test_lotto_ranges(self):
        """大乐透范围定义正确"""
        assert LOTTO_RANGES['red'] == (1, 35)
        assert LOTTO_RANGES['blue'] == (1, 12)

    def test_day_gan_map_complete(self):
        """日干五行映射完整（10天干）"""
        assert len(DAY_GAN_WUXING_MAP) == 10
        for gan in ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸']:
            assert gan in DAY_GAN_WUXING_MAP

    def test_wuxing_state_weights(self):
        """五行状态权重定义正确"""
        assert WUXING_STATE_WEIGHTS['旺'] == 0.6
        assert WUXING_STATE_WEIGHTS['相'] == 0.4
        assert WUXING_STATE_WEIGHTS['休'] == 0.2
        assert WUXING_STATE_WEIGHTS['囚'] == 0.1
        assert WUXING_STATE_WEIGHTS['死'] == 0.0


class TestHelperFunctions:
    """测试辅助函数"""

    def test_get_select_count_ssq_red(self):
        """双色球红球选6个"""
        assert _get_select_count('ssq', 'red') == 6

    def test_get_select_count_ssq_blue(self):
        """双色球蓝球选1个"""
        assert _get_select_count('ssq', 'blue') == 1

    def test_get_select_count_lotto_red(self):
        """大乐透前区选5个"""
        assert _get_select_count('lotto', 'red') == 5

    def test_get_select_count_lotto_blue(self):
        """大乐透后区选2个"""
        assert _get_select_count('lotto', 'blue') == 2

    def test_z_score_norm_max_constant(self):
        """Z-Score归一化上限常量"""
        assert _Z_SCORE_NORM_MAX == 3.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
