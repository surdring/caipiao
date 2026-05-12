"""
配置解析器模块

提供配置文件的解析和验证功能。
"""

import yaml
import os
from typing import Dict, Any, Tuple, List


# 默认配置
DEFAULT_CONFIG = {
    'database': {
        'path': 'caipiao.db'
    },
    'tyme4py': {
        'path': 'tyme4py-master/'
    },
    'output': {
        'dir': 'output/',
        'charts_dir': 'output/charts/',
        'reports_dir': 'output/reports/'
    },
    'statistics': {
        'alpha': 0.05,
        'z_score_threshold': 2.0,
        'bonferroni_correction': True
    },
    'visualization': {
        'dpi': 150,
        'figure_size': [12, 8],
        'font_family': 'SimHei'
    },
    'logging': {
        'level': 'INFO',
        'file': 'logs/qimen_statistics.log',
        'retention_days': 30
    },
    'data_sync': {
        'ssq_force_full_threshold_days': 60
    }
}

# 必填项配置
REQUIRED_FIELDS = {
    'database': ['path'],
    'tyme4py': ['path'],
    'output': ['dir', 'charts_dir', 'reports_dir'],
    'statistics': ['alpha', 'z_score_threshold', 'bonferroni_correction'],
    'visualization': ['dpi', 'figure_size', 'font_family'],
    'logging': ['level', 'file', 'retention_days'],
    'data_sync': ['ssq_force_full_threshold_days']
}


def parse_config(config_path: str) -> Dict[str, Any]:
    """
    解析配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典

    Raises:
        FileNotFoundError: 配置文件不存在
            示例: config_path='/nonexistent/config.yaml'
        ValueError: 配置格式无效（YAML语法错误）
            示例: 文件内容为 'invalid: yaml: [}' 时抛出
        ValueError: 读取配置文件失败（IO错误等）

    示例:
        >>> config = parse_config('config.yaml')
        >>> config['database']['path']
        'caipiao.db'
    """
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"配置文件不存在: {config_path}")
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"配置文件格式无效: {str(e)}")
    except Exception as e:
        raise ValueError(f"读取配置文件失败: {str(e)}")
    
    if config is None:
        config = {}
    
    # 合并默认配置
    merged_config = merge_config(DEFAULT_CONFIG, config)
    
    return merged_config


def merge_config(default: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """
    合并配置，override 覆盖 default

    合并规则：
    - 非字典值：override 直接覆盖 default
    - 字典值：递归合并，override 的键值覆盖 default 的对应键值

    Args:
        default: 默认配置字典
        override: 用户提供的覆盖配置字典

    Returns:
        合并后的配置字典（新对象，不修改输入）

    示例:
        >>> default = {'a': 1, 'b': {'c': 2, 'd': 3}}
        >>> override = {'b': {'c': 20}}
        >>> merge_config(default, override)
        {'a': 1, 'b': {'c': 20, 'd': 3}}
    """
    result = default.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_config(result[key], value)
        else:
            result[key] = value
    return result


def validate_config(config: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    验证配置有效性

    验证项目：
    1. 必填配置节是否存在（database, tyme4py, output, statistics, visualization, logging）
    2. 必填字段是否存在
    3. 数值范围是否合法（alpha在(0,1)，z_score_threshold>0，retention_days>0）

    Args:
        config: 配置字典

    Returns:
        (是否有效, 错误信息列表)
        - 有效时返回 (True, [])
        - 无效时返回 (False, [错误信息1, 错误信息2, ...])

    示例:
        >>> is_valid, errors = validate_config(config)
        >>> if not is_valid:
        ...     for e in errors:
        ...         print(f"配置错误: {e}")

    常见错误信息：
        - "缺少配置节: database"
        - "database.path 为必填项"
        - "statistics.alpha 必须在 (0, 1) 范围内"
    """
    errors = []
    
    # 检查必填项
    for section, fields in REQUIRED_FIELDS.items():
        if section not in config:
            errors.append(f"缺少配置节: {section}")
            continue
        
        for field in fields:
            if field not in config[section]:
                errors.append(f"{section}.{field} 为必填项")
    
    # 检查数值范围
    if 'statistics' in config:
        stats = config['statistics']
        if 'alpha' in stats and not (0 < stats['alpha'] < 1):
            errors.append("statistics.alpha 必须在 (0, 1) 范围内")
        if 'z_score_threshold' in stats and stats['z_score_threshold'] <= 0:
            errors.append("statistics.z_score_threshold 必须大于 0")
    
    if 'logging' in config:
        log = config['logging']
        if 'retention_days' in log and log['retention_days'] <= 0:
            errors.append("logging.retention_days 必须大于 0")
    
    return len(errors) == 0, errors


def load_config(config_path: str = 'config.yaml') -> Dict[str, Any]:
    """
    加载并验证配置文件
    
    Args:
        config_path: 配置文件路径，默认为 config.yaml
        
    Returns:
        验证通过的配置字典
        
    Raises:
        FileNotFoundError: 配置文件不存在
        ValueError: 配置验证失败
    """
    config = parse_config(config_path)
    is_valid, errors = validate_config(config)
    
    if not is_valid:
        error_msg = "配置验证失败:\n" + "\n".join(f"  - {e}" for e in errors)
        raise ValueError(error_msg)
    
    return config
