"""
配置打印器模块

提供配置对象到 YAML 格式的转换功能。
"""

import yaml
from typing import Dict, Any


def print_config(config: Dict[str, Any]) -> str:
    """
    将配置对象格式化为 YAML 字符串
    
    Args:
        config: 配置字典
        
    Returns:
        YAML 格式字符串
    """
    # 使用默认格式，保留顺序
    return yaml.dump(
        config,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        indent=2
    )


def save_config(config: Dict[str, Any], config_path: str) -> None:
    """
    将配置对象保存到文件
    
    Args:
        config: 配置字典
        config_path: 配置文件路径
    """
    yaml_content = print_config(config)
    with open(config_path, 'w', encoding='utf-8') as f:
        f.write(yaml_content)
