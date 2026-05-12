"""报告生成模块单元测试

验证:
- determine_conclusion() 三段式边界值
- format_test_results_table() Markdown 表格格式完整性
- generate_report() 7 部分报告组装与文件落盘
- 空数据降级输出
- 免责声明强制包含

tasks 依据: tasks.md §6.1 报告生成器
需求依据: requirements.md AC-6.1~AC-6.10
"""

import os
import tempfile

import pytest

from analysis.report import (
    determine_conclusion,
    format_test_results_table,
    generate_report,
    _format_anomalies_table,
    _format_frequency_ranking,
)


# ============================================================================
# determine_conclusion 边界测试
# ============================================================================

class TestDetermineConclusion:
    """三段式结论判定边界值测试"""

    def test_p_adjusted_ge_0_05(self):
        """p_adjusted ≥ 0.05 → 随机分布一致性"""
        assert determine_conclusion(0.05, 0.0) == "验证了彩票结果在奇门历法上的随机分布一致性"
        assert determine_conclusion(0.10, 0.15) == "验证了彩票结果在奇门历法上的随机分布一致性"
        assert determine_conclusion(1.0, 0.5) == "验证了彩票结果在奇门历法上的随机分布一致性"

    def test_p_adjusted_lt_0_05_and_v_lt_0_1(self):
        """p_adjusted < 0.05 且 V < 0.1 → 效应量极小"""
        assert determine_conclusion(0.04, 0.09) == "存在统计显著差异，但效应量极小，实际意义有限"
        assert determine_conclusion(0.01, 0.0) == "存在统计显著差异，但效应量极小，实际意义有限"
        assert determine_conclusion(0.001, 0.099) == "存在统计显著差异，但效应量极小，实际意义有限"

    def test_p_adjusted_lt_0_05_and_v_ge_0_1(self):
        """p_adjusted < 0.05 且 V ≥ 0.1 → 需进一步验证"""
        assert determine_conclusion(0.04, 0.10) == "定位异常分布的时间窗口，需进一步验证是否为随机聚类"
        assert determine_conclusion(0.01, 0.3) == "定位异常分布的时间窗口，需进一步验证是否为随机聚类"
        assert determine_conclusion(0.001, 0.5) == "定位异常分布的时间窗口，需进一步验证是否为随机聚类"

    def test_boundary_0_05(self):
        """边界 p_adjusted = 0.05 应归入随机一致性"""
        assert determine_conclusion(0.05, 0.09) == "验证了彩票结果在奇门历法上的随机分布一致性"

    def test_boundary_v_0_1(self):
        """边界 V = 0.1 且 p < 0.05 应归入需进一步验证"""
        assert determine_conclusion(0.049, 0.1) == "定位异常分布的时间窗口，需进一步验证是否为随机聚类"


# ============================================================================
# format_test_results_table 格式测试
# ============================================================================

class TestFormatTestResultsTable:
    """卡方检验结果表 Markdown 格式化测试"""

    def test_empty_results(self):
        """空结果应返回降级提示"""
        result = format_test_results_table([])
        assert "暂无" in result

    def test_table_header(self):
        """表格必须包含指定列头"""
        results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 123.45,
                'df': 17,
                'p_value': 0.023,
                'p_adjusted': 0.46,
                'significant': False,
                'cramers_v': 0.03,
                'test_count': 594,
                'n': 3180,
            }
        ]
        table = format_test_results_table(results)
        assert "| 标签维度 |" in table
        assert "χ²" in table
        assert "df" in table
        assert "p_adjusted" in table
        assert "Cramér's V" in table

    def test_single_row_content(self):
        """单行数据格式化完整性"""
        results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 123.45,
                'df': 17,
                'p_value': 0.023,
                'p_adjusted': 0.46,
                'significant': False,
                'cramers_v': 0.03,
                'test_count': 594,
                'n': 3180,
            }
        ]
        table = format_test_results_table(results)
        lines = table.strip().split("\n")
        # 表头 + 分隔线 + 数据行 = 3 行
        assert len(lines) == 3
        data_line = lines[2]
        assert "dun_ju" in data_line
        assert "A" in data_line
        assert "123.4500" in data_line or "123.45" in data_line
        assert "17" in data_line
        assert "0.023000" in data_line or "0.023" in data_line
        assert "0.460000" in data_line or "0.46" in data_line
        assert "0.0300" in data_line or "0.03" in data_line
        assert "不显著" in data_line

    def test_significant_row(self):
        """显著结果应标记为「显著」"""
        results = [
            {
                'label_dimension': 'star',
                'mapping_scheme': 'B',
                'chi2': 50.0,
                'df': 8,
                'p_value': 0.001,
                'p_adjusted': 0.009,
                'significant': True,
                'cramers_v': 0.12,
                'test_count': 90,
                'n': 3180,
            }
        ]
        table = format_test_results_table(results)
        assert "显著" in table

    def test_multiple_rows(self):
        """多行数据应全部包含"""
        results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 100.0,
                'df': 16,
                'p_value': 0.05,
                'p_adjusted': 0.5,
                'significant': False,
                'cramers_v': 0.02,
            },
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'B',
                'chi2': 20.0,
                'df': 4,
                'p_value': 0.01,
                'p_adjusted': 0.09,
                'significant': True,
                'cramers_v': 0.08,
            },
        ]
        table = format_test_results_table(results)
        assert table.count("|") >= 10  # 至少包含多列分隔符
        assert "A" in table
        assert "B" in table


# ============================================================================
# _format_anomalies_table 格式测试
# ============================================================================

class TestFormatAnomaliesTable:
    """Z-Score 异常表格式化测试"""

    def test_empty(self):
        result = _format_anomalies_table([])
        assert "暂无" in result

    def test_single_anomaly(self):
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阳遁5',
                'number': '07',
                'number_type': 'red',
                'observed': 45,
                'expected': 32.1,
                'z_score': 2.2766,
                'p_value': 0.011,
                'direction': 'over',
            }
        ]
        table = _format_anomalies_table(anomalies)
        assert "阳遁5" in table
        assert "07" in table
        assert "偏高" in table

    def test_under_direction(self):
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': '阴遁3',
                'number': '01',
                'number_type': 'red',
                'observed': 5,
                'expected': 15.0,
                'z_score': -2.582,
                'p_value': 0.0098,
                'direction': 'under',
            }
        ]
        table = _format_anomalies_table(anomalies)
        assert "偏低" in table

    def test_max_rows_truncation(self):
        """超过 max_rows 应提示省略"""
        anomalies = [
            {
                'label_dimension': 'dun_ju',
                'label_value': f'局{i}',
                'number': f'{i:02d}',
                'number_type': 'red',
                'observed': 50,
                'expected': 30.0,
                'z_score': 3.0,
                'p_value': 0.001,
                'direction': 'over',
            }
            for i in range(1, 40)
        ]
        table = _format_anomalies_table(anomalies, max_rows=10)
        assert "共 39 条异常记录" in table
        assert "仅展示前 10 条" in table


# ============================================================================
# _format_frequency_ranking 格式测试
# ============================================================================

class TestFormatFrequencyRanking:
    """频次排名格式化测试"""

    def test_empty(self):
        result = _format_frequency_ranking({})
        assert "暂无" in result

    def test_flat_frequencies(self):
        freq = {"01": 10, "02": 5, "03": 20, "04": 1, "05": 15}
        result = _format_frequency_ranking(freq, top_n=2)
        assert "高频" in result
        assert "低频" in result
        assert "03" in result
        assert "04" in result

    def test_nested_frequencies(self):
        freq = {
            "阳遁5": {"01": 10, "02": 5, "03": 20},
            "阴遁3": {"01": 8, "02": 12, "03": 6},
        }
        result = _format_frequency_ranking(freq, label_value="阳遁5", top_n=2)
        assert "阳遁5" in result
        assert "03" in result
        assert "02" in result


# ============================================================================
# generate_report 集成测试
# ============================================================================

class TestGenerateReport:
    """完整报告生成测试"""

    def test_report_structure(self):
        """报告必须包含 7 个主要部分"""
        chi_results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 100.0,
                'df': 16,
                'p_value': 0.05,
                'p_adjusted': 0.5,
                'significant': False,
                'cramers_v': 0.02,
                'test_count': 594,
                'n': 3180,
            }
        ]
        anomalies = []
        frequencies = {"01": 10, "02": 5}

        report = generate_report(
            lottery_type='ssq',
            chi_square_results=chi_results,
            anomalies=anomalies,
            frequencies=frequencies,
            total_records=3180,
            date_range=('2003-01-01', '2026-04-20'),
            save_to_file=False,
        )

        assert "# 奇门遁甲彩票号码分布统计验证报告" in report
        assert "## 一、实验概述" in report
        assert "## 二、数据概况" in report
        assert "## 三、排盘标签分布" in report
        assert "## 四、卡方检验结果" in report
        assert "## 五、Z-Score 异常号码" in report
        assert "## 六、频次统计排名" in report
        assert "## 七、科学结论" in report

    def test_report_with_qimen_chart(self):
        """含排盘信息时应有九宫表格"""
        chi_results = []
        anomalies = []
        frequencies = {}

        qimen_chart = {
            'date': '2026-04-20',
            'time': '21:15',
            'solar_term': '谷雨',
            'dun_type': '阳遁',
            'ju_number': 5,
            'yuan': '中元',
            'day_gan': '庚',
            'day_zhi': '午',
            'hour_gan': '丁',
            'hour_zhi': '亥',
            'xun_shou': '甲戌',
            'earth_plate': {1: '壬', 2: '己', 3: '庚', 4: '辛', 5: '壬', 6: '癸', 7: '乙', 8: '丙', 9: '丁'},
            'star_plate': {1: '天蓬', 2: '天芮', 3: '天冲', 4: '天辅', 5: '天禽', 6: '天心', 7: '天柱', 8: '天任', 9: '天英'},
            'door_plate': {1: '休门', 2: '死门', 3: '伤门', 4: '杜门', 5: '', 6: '开门', 7: '惊门', 8: '生门', 9: '景门'},
            'god_plate': {1: '值符', 2: '腾蛇', 3: '太阴', 4: '六合', 5: '', 6: '勾陈', 7: '太常', 8: '朱雀', 9: '九地'},
        }

        report = generate_report(
            lottery_type='ssq',
            chi_square_results=chi_results,
            anomalies=anomalies,
            frequencies=frequencies,
            qimen_chart=qimen_chart,
            save_to_file=False,
        )

        assert "九宫格局" in report
        assert "阳遁" in report
        assert "5" in report
        assert "谷雨" in report
        assert "甲戌" in report

    def test_disclaimer_mandatory(self):
        """免责声明必须出现在报告中"""
        report = generate_report(
            lottery_type='lotto',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )
        assert "免责声明" in report
        assert "彩票为独立随机事件" in report
        assert "非前瞻性预测工具" in report

    def test_conclusion_with_representative_result(self):
        """有代表性结果时应给出明确结论"""
        chi_results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 200.0,
                'df': 16,
                'p_value': 0.001,
                'p_adjusted': 0.001,
                'significant': True,
                'cramers_v': 0.15,
                'test_count': 594,
                'n': 3180,
            }
        ]

        report = generate_report(
            lottery_type='ssq',
            chi_square_results=chi_results,
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )

        # p_adj=0.001 < 0.05, V=0.15 >= 0.1 → 需进一步验证
        assert "定位异常分布的时间窗口，需进一步验证是否为随机聚类" in report
        assert "0.001000" in report or "0.001" in report
        assert "0.1500" in report or "0.15" in report

    def test_empty_data_fallback(self):
        """空数据时应降级输出提示"""
        report = generate_report(
            lottery_type='ssq',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )
        assert "暂无卡方检验结果数据" in report
        assert "请确认统计基线已建立" in report

    def test_file_output(self):
        """报告应能写入文件并正确落盘"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.md")
            report = generate_report(
                lottery_type='ssq',
                chi_square_results=[],
                anomalies=[],
                frequencies={},
                output_path=output_path,
                save_to_file=True,
            )
            assert os.path.exists(output_path)
            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()
            assert content == report
            assert "双色球" in content

    def test_lotto_name(self):
        """大乐透报告应显示正确彩种名"""
        report = generate_report(
            lottery_type='lotto',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )
        assert "大乐透" in report

    def test_data_overview_fields(self):
        """数据概况应展示样本量和时间跨度"""
        report = generate_report(
            lottery_type='ssq',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            total_records=3180,
            date_range=('2003-01-01', '2026-04-20'),
            save_to_file=False,
        )
        assert "3180" in report
        assert "2003-01-01" in report
        assert "2026-04-20" in report

    def test_label_distribution_table(self):
        """各局数样本数统计表应正确展示"""
        label_dist = {
            "阳遁1": 180,
            "阳遁2": 175,
            "阳遁3": 170,
            "阳遁4": 165,
            "阳遁5": 200,
            "阳遁6": 168,
            "阳遁7": 172,
            "阳遁8": 169,
            "阳遁9": 171,
            "阴遁1": 160,
            "阴遁2": 155,
            "阴遁3": 158,
            "阴遁4": 162,
            "阴遁5": 165,
            "阴遁6": 159,
            "阴遁7": 161,
            "阴遁8": 163,
            "阴遁9": 167,
        }
        report = generate_report(
            lottery_type='ssq',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            label_distribution=label_dist,
            save_to_file=False,
        )
        assert "各局数样本数统计" in report
        assert "阳遁1" in report
        assert "阴遁9" in report
        assert "180" in report  # 阳遁1的样本数
        assert "合计" in report

    def test_multiple_results_representative_selection(self):
        """多条结果时应取最小 p_adjusted 作为代表性结论"""
        chi_results = [
            {
                'label_dimension': 'dun_ju',
                'mapping_scheme': 'A',
                'chi2': 100.0,
                'df': 16,
                'p_value': 0.05,
                'p_adjusted': 0.5,
                'significant': False,
                'cramers_v': 0.02,
            },
            {
                'label_dimension': 'star',
                'mapping_scheme': 'B',
                'chi2': 200.0,
                'df': 8,
                'p_value': 0.001,
                'p_adjusted': 0.001,
                'significant': True,
                'cramers_v': 0.15,
            },
            {
                'label_dimension': 'door',
                'mapping_scheme': 'A',
                'chi2': 50.0,
                'df': 7,
                'p_value': 0.1,
                'p_adjusted': 0.9,
                'significant': False,
                'cramers_v': 0.05,
            },
        ]

        report = generate_report(
            lottery_type='ssq',
            chi_square_results=chi_results,
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )

        # 应取最小 p_adjusted=0.001 的 star/B 作为代表性结论
        assert "标签维度：star" in report
        assert "映射方案：B" in report
        # 结论应为「需进一步验证」（p_adj<0.05 且 V>=0.1）
        assert "定位异常分布的时间窗口，需进一步验证是否为随机聚类" in report
        # 多数维度结论概览
        assert "多数维度结论概览" in report
        assert "其中 **2** 个验证了随机分布一致性" in report
        assert "**1** 个校正后显著" in report

    def test_lottery_type_validation(self):
        """无效彩种类型应在报告中标注异常"""
        report = generate_report(
            lottery_type='invalid_type',
            chi_square_results=[],
            anomalies=[],
            frequencies={},
            save_to_file=False,
        )
        # 无效类型应直接使用原始字符串作为彩种名
        assert "invalid_type" in report
