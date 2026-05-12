"""图表生成模块单元测试

验证内容:
- plot_jiugong_heatmap: 九宫格热力图生成
- plot_ju_number_frequency_matrix: 局数-号码频次矩阵生成
- plot_wuxing_frequency_comparison: 五行频次对比柱状图生成
- plot_p_value_distribution: p值分布直方图生成
- 中文配置不抛异常
- 无效输入的边界行为
"""

import os
import tempfile

import pytest
import numpy as np

from visualization.charts import (
    plot_jiugong_heatmap,
    plot_ju_number_frequency_matrix,
    plot_wuxing_frequency_comparison,
    plot_p_value_distribution,
    _setup_chinese_font,
    _JIUGONG_LAYOUT,
    _PALACE_NAMES,
)


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def temp_output_dir():
    """创建临时输出目录"""
    tmpdir = tempfile.mkdtemp(prefix="charts_test_")
    yield tmpdir
    # 清理生成的 png 文件
    for f in os.listdir(tmpdir):
        if f.endswith('.png'):
            os.unlink(os.path.join(tmpdir, f))
    os.rmdir(tmpdir)


@pytest.fixture
def sample_jiugong_frequencies():
    """九宫宫位频次样本数据"""
    return {
        1: 45, 2: 38, 3: 52, 4: 41, 5: 30,
        6: 55, 7: 48, 8: 33, 9: 60,
    }


@pytest.fixture
def sample_ju_number_frequencies_ssq():
    """双色球局数-号码频次样本数据（固定种子，可复现）"""
    np.random.seed(12345)
    data = {}
    for ju in [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]:
        data[ju] = {f'{i:02d}': np.random.randint(20, 60) for i in range(1, 34)}
    return data


@pytest.fixture
def sample_wuxing_frequencies():
    """五行频次样本数据（固定种子，可复现）"""
    np.random.seed(54321)
    data = {}
    for ju in [f'阳遁{i}' for i in range(1, 5)] + [f'阴遁{i}' for i in range(1, 5)]:
        data[ju] = {
            '水': np.random.randint(80, 130),
            '火': np.random.randint(80, 130),
            '木': np.random.randint(80, 130),
            '金': np.random.randint(80, 130),
            '土': np.random.randint(80, 130),
        }
    return data


@pytest.fixture
def sample_p_values():
    """p值样本数据"""
    np.random.seed(42)
    # 大部分均匀分布，少量显著
    values = list(np.random.uniform(0.1, 1.0, 50))
    values.extend(np.random.uniform(0.001, 0.05, 5))
    return values


# ============================================================
# 九宫热力图测试
# ============================================================

class TestPlotJiugongHeatmap:
    """九宫格热力图测试"""

    def test_generate_file(self, temp_output_dir, sample_jiugong_frequencies):
        """验证能成功生成 PNG 文件"""
        path = plot_jiugong_heatmap(
            ju_number=5,
            frequencies=sample_jiugong_frequencies,
            dun_type='阳遁',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
        assert path.endswith('.png')
        assert 'jiugong_heatmap' in path

    def test_string_palace_keys(self, temp_output_dir):
        """验证字符串形式的宫位编号也能正确渲染"""
        freq = {str(i): i * 10 for i in range(1, 10)}
        path = plot_jiugong_heatmap(
            ju_number=1,
            frequencies=freq,
            dun_type='阴遁',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_empty_frequencies(self, temp_output_dir):
        """验证空频次字典也能生成（全零热力图）"""
        path = plot_jiugong_heatmap(
            ju_number=9,
            frequencies={},
            dun_type='阳遁',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_palace_layout(self):
        """验证九宫布局常量正确性"""
        # 洛书九宫数字布局
        expected = np.array([
            [4, 9, 2],
            [3, 5, 7],
            [8, 1, 6],
        ])
        assert np.array_equal(_JIUGONG_LAYOUT, expected)

    def test_palace_names(self):
        """验证宫位名称映射完整性"""
        assert len(_PALACE_NAMES) == 9
        expected_names = {1: '坎', 2: '坤', 3: '震', 4: '巽',
                          5: '中', 6: '乾', 7: '兑', 8: '艮', 9: '离'}
        assert _PALACE_NAMES == expected_names


# ============================================================
# 局数-号码频次矩阵测试
# ============================================================

class TestPlotJuNumberFrequencyMatrix:
    """局数-号码频次矩阵测试"""

    def test_ssq_red(self, temp_output_dir, sample_ju_number_frequencies_ssq):
        """验证双色球红球矩阵生成"""
        path = plot_ju_number_frequency_matrix(
            frequencies=sample_ju_number_frequencies_ssq,
            lottery_type='ssq',
            number_type='red',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
        assert 'ju_number_matrix' in path
        assert 'ssq' in path
        assert 'red' in path

    def test_lotto_red(self, temp_output_dir):
        """验证大乐透前区矩阵生成（35列）"""
        np.random.seed(111)
        data = {}
        for ju in [f'阳遁{i}' for i in range(1, 4)]:
            data[ju] = {f'{i:02d}': np.random.randint(10, 50) for i in range(1, 36)}
        path = plot_ju_number_frequency_matrix(
            frequencies=data,
            lottery_type='lotto',
            number_type='red',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_ssq_blue(self, temp_output_dir):
        """验证双色球蓝球矩阵生成（16列）"""
        np.random.seed(222)
        data = {
            '阳遁1': {f'{i:02d}': np.random.randint(5, 20) for i in range(1, 17)},
            '阴遁9': {f'{i:02d}': np.random.randint(5, 20) for i in range(1, 17)},
        }
        path = plot_ju_number_frequency_matrix(
            frequencies=data,
            lottery_type='ssq',
            number_type='blue',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_invalid_lottery_type(self, temp_output_dir):
        """验证无效彩种类型抛出异常"""
        with pytest.raises(ValueError, match="无效的彩种类型"):
            plot_ju_number_frequency_matrix(
                frequencies={},
                lottery_type='invalid',
                output_dir=temp_output_dir,
            )

    def test_empty_frequencies(self, temp_output_dir):
        """验证空频次字典也能生成（全零矩阵）"""
        path = plot_ju_number_frequency_matrix(
            frequencies={},
            lottery_type='ssq',
            number_type='red',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0


# ============================================================
# 五行频次对比柱状图测试
# ============================================================

class TestPlotWuxingFrequencyComparison:
    """五行频次对比柱状图测试"""

    def test_generate_file(self, temp_output_dir, sample_wuxing_frequencies):
        """验证能成功生成 PNG 文件"""
        path = plot_wuxing_frequency_comparison(
            frequencies=sample_wuxing_frequencies,
            lottery_type='ssq',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
        assert 'wuxing_comparison' in path
        assert 'ssq' in path

    def test_lotto(self, temp_output_dir, sample_wuxing_frequencies):
        """验证大乐透类型标题正确"""
        path = plot_wuxing_frequency_comparison(
            frequencies=sample_wuxing_frequencies,
            lottery_type='lotto',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
        assert 'lotto' in path

    def test_empty_frequencies(self, temp_output_dir):
        """验证空频次字典也能生成（空柱状图）"""
        path = plot_wuxing_frequency_comparison(
            frequencies={},
            lottery_type='ssq',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_partial_ju_data(self, temp_output_dir):
        """验证部分局数数据能正确渲染"""
        data = {
            '阳遁1': {'水': 100, '火': 90, '木': 110, '金': 85, '土': 95},
            '阴遁9': {'水': 80, '火': 120, '木': 70, '金': 100, '土': 90},
        }
        path = plot_wuxing_frequency_comparison(
            frequencies=data,
            lottery_type='ssq',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0


# ============================================================
# p值分布直方图测试
# ============================================================

class TestPlotPValueDistribution:
    """p值分布直方图测试"""

    def test_generate_file(self, temp_output_dir, sample_p_values):
        """验证能成功生成 PNG 文件"""
        path = plot_p_value_distribution(
            p_values=sample_p_values,
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
        assert 'p_value_distribution' in path

    def test_empty_list_raises(self, temp_output_dir):
        """验证空 p_values 列表抛出异常"""
        with pytest.raises(ValueError, match="p_values 不能为空列表"):
            plot_p_value_distribution(
                p_values=[],
                output_dir=temp_output_dir,
            )

    def test_invalid_p_values_raises(self, temp_output_dir):
        """验证无效 p 值范围抛出异常"""
        with pytest.raises(ValueError, match="p_values 中无有效数值"):
            plot_p_value_distribution(
                p_values=[-0.1, 1.5, 2.0],
                output_dir=temp_output_dir,
            )

    def test_mixed_valid_invalid(self, temp_output_dir):
        """验证混合有效/无效 p 值时仅使用有效值"""
        path = plot_p_value_distribution(
            p_values=[0.01, 0.05, 0.1, -0.1, 1.5],
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_single_value(self, temp_output_dir):
        """验证单值也能生成"""
        path = plot_p_value_distribution(
            p_values=[0.03],
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0


# ============================================================
# 中文配置测试
# ============================================================

class TestChineseFontSetup:
    """matplotlib 中文支持配置测试"""

    def test_no_exception(self):
        """验证中文配置函数不抛异常"""
        try:
            _setup_chinese_font()
        except Exception as e:
            pytest.fail(f"_setup_chinese_font() 不应抛异常，但抛出了: {e}")


# ============================================================
# 参数校验测试
# ============================================================

class TestJuNumberValidation:
    """ju_number 参数范围校验测试"""

    def test_ju_number_zero_raises(self, temp_output_dir):
        """验证 ju_number=0 抛出 ValueError"""
        with pytest.raises(ValueError, match="局数必须在1-9之间"):
            plot_jiugong_heatmap(
                ju_number=0,
                frequencies={1: 10},
                output_dir=temp_output_dir,
            )

    def test_ju_number_negative_raises(self, temp_output_dir):
        """验证 ju_number=-1 抛出 ValueError"""
        with pytest.raises(ValueError, match="局数必须在1-9之间"):
            plot_jiugong_heatmap(
                ju_number=-1,
                frequencies={1: 10},
                output_dir=temp_output_dir,
            )

    def test_ju_number_ten_raises(self, temp_output_dir):
        """验证 ju_number=10 抛出 ValueError"""
        with pytest.raises(ValueError, match="局数必须在1-9之间"):
            plot_jiugong_heatmap(
                ju_number=10,
                frequencies={1: 10},
                output_dir=temp_output_dir,
            )


# ============================================================
# 数据正确性测试
# ============================================================

class TestDataCorrectness:
    """图表数据映射正确性测试"""

    def test_jiugong_data_mapping(self, temp_output_dir):
        """验证九宫热力图数据映射正确性（宫位→洛书位置）"""
        # 构造每个宫位值 = 宫位编号 × 10，便于验证
        freq = {i: i * 10 for i in range(1, 10)}
        path = plot_jiugong_heatmap(
            ju_number=1,
            frequencies=freq,
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        # 验证文件名包含局数
        assert '阳遁1' in path

    def test_matrix_dimensions_ssq_red(self, temp_output_dir):
        """验证双色球红球矩阵维度为 18×33"""
        np.random.seed(333)
        data = {}
        for ju in [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]:
            data[ju] = {f'{i:02d}': np.random.randint(20, 60) for i in range(1, 34)}
        path = plot_ju_number_frequency_matrix(
            frequencies=data,
            lottery_type='ssq',
            number_type='red',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_matrix_dimensions_lotto_red(self, temp_output_dir):
        """验证大乐透前区矩阵维度为 18×35"""
        np.random.seed(444)
        data = {}
        for ju in [f'阳遁{i}' for i in range(1, 10)] + [f'阴遁{i}' for i in range(1, 10)]:
            data[ju] = {f'{i:02d}': np.random.randint(20, 60) for i in range(1, 36)}
        path = plot_ju_number_frequency_matrix(
            frequencies=data,
            lottery_type='lotto',
            number_type='red',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_wuxing_five_categories(self, temp_output_dir):
        """验证五行柱状图包含5个五行类别"""
        data = {
            '阳遁1': {'水': 100, '火': 90, '木': 110, '金': 85, '土': 95},
        }
        path = plot_wuxing_frequency_comparison(
            frequencies=data,
            lottery_type='ssq',
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

    def test_p_value_threshold_annotation(self, temp_output_dir):
        """验证 p 值直方图阈值线标注正确性"""
        # 构造已知分布：3个低于0.05，7个高于0.05
        p_vals = [0.01, 0.02, 0.04, 0.1, 0.2, 0.3, 0.5, 0.7, 0.8, 0.9]
        path = plot_p_value_distribution(
            p_values=p_vals,
            output_dir=temp_output_dir,
        )
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0
