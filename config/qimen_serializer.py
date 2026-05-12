"""
排盘结果序列化器模块

提供排盘结果的序列化和反序列化功能。
"""

import json
from typing import Dict, Any


def serialize_qimen_chart(chart: Dict[str, Any]) -> str:
    """
    将排盘结果序列化为 JSON 字符串
    
    Args:
        chart: 排盘结果字典
        
    Returns:
        JSON 格式字符串
    """
    return json.dumps(
        chart,
        ensure_ascii=False,
        indent=2,
        sort_keys=False
    )


def deserialize_qimen_chart(json_str: str) -> Dict[str, Any]:
    """
    将 JSON 字符串反序列化为排盘结果
    
    Args:
        json_str: JSON 格式字符串
        
    Returns:
        排盘结果字典
        
    Raises:
        ValueError: JSON 格式无效
    """
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 格式无效: {str(e)}")


def save_qimen_chart(chart: Dict[str, Any], file_path: str) -> None:
    """
    将排盘结果保存到 JSON 文件
    
    Args:
        chart: 排盘结果字典
        file_path: 文件路径
    """
    json_content = serialize_qimen_chart(chart)
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(json_content)


def load_qimen_chart(file_path: str) -> Dict[str, Any]:
    """
    从 JSON 文件加载排盘结果
    
    Args:
        file_path: 文件路径
        
    Returns:
        排盘结果字典
        
    Raises:
        FileNotFoundError: 文件不存在
        ValueError: JSON 格式无效
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        return deserialize_qimen_chart(f.read())
