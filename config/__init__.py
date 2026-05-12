"""
配置解析模块

提供配置管理和数据序列化功能，包括：
- 配置文件解析
- 配置验证
- 配置打印
- 排盘结果序列化
"""

from .config_parser import parse_config, validate_config, load_config, merge_config
from .config_printer import print_config, save_config
from .qimen_serializer import (
    serialize_qimen_chart,
    deserialize_qimen_chart,
    save_qimen_chart,
    load_qimen_chart
)

__version__ = "1.0.0"
__all__ = [
    'parse_config',
    'validate_config',
    'load_config',
    'merge_config',
    'print_config',
    'save_config',
    'serialize_qimen_chart',
    'deserialize_qimen_chart',
    'save_qimen_chart',
    'load_qimen_chart'
]
