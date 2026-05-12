"""
可视化模块

提供统计结果的可视化图表生成，包括：
- 九宫格热力图
- 局数-号码频次矩阵
- 五行频次对比图
- p值分布直方图
"""

__version__ = "1.0.0"

from visualization.charts import (
    plot_jiugong_heatmap,
    plot_ju_number_frequency_matrix,
    plot_wuxing_frequency_comparison,
    plot_p_value_distribution,
)

__all__ = [
    'plot_jiugong_heatmap',
    'plot_ju_number_frequency_matrix',
    'plot_wuxing_frequency_comparison',
    'plot_p_value_distribution',
]
