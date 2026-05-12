"""
日志系统模块

提供统一的日志配置和管理功能。
支持按日期滚动和自动清理。
"""

import logging
import logging.handlers
import os
from datetime import datetime, timedelta
from typing import Optional


def setup_logging(
    level: str = 'INFO',
    log_file: str = 'logs/qimen_statistics.log',
    retention_days: int = 30,
    format_string: Optional[str] = None
) -> logging.Logger:
    """
    配置日志系统
    
    Args:
        level: 日志级别 (DEBUG/INFO/WARNING/ERROR)
        log_file: 日志文件路径
        retention_days: 保留天数
        format_string: 自定义格式字符串
        
    Returns:
        配置好的根日志记录器
    """
    # 确保日志目录存在
    log_dir = os.path.dirname(log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)
    
    # 默认格式
    if format_string is None:
        format_string = '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
    
    formatter = logging.Formatter(format_string)
    
    # 获取根记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    # 清除现有处理器
    root_logger.handlers.clear()
    
    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # 文件处理器（按日期滚动）
    file_handler = logging.handlers.TimedRotatingFileHandler(
        filename=log_file,
        when='midnight',
        interval=1,
        backupCount=retention_days,
        encoding='utf-8'
    )
    file_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    file_handler.setFormatter(formatter)
    
    # 设置日志文件后缀格式
    file_handler.suffix = '%Y-%m-%d'
    
    root_logger.addHandler(file_handler)
    
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器
    
    Args:
        name: 日志记录器名称（建议使用模块名）
        
    Returns:
        日志记录器
    """
    return logging.getLogger(name)


def cleanup_old_logs(log_dir: str, retention_days: int) -> None:
    """
    清理超过保留期限的日志文件

    Args:
        log_dir: 日志目录
        retention_days: 保留天数
    """
    logger = get_logger(__name__)

    if not os.path.exists(log_dir):
        return

    cutoff_date = datetime.now() - timedelta(days=retention_days)

    for filename in os.listdir(log_dir):
        if not filename.endswith('.log'):
            continue

        file_path = os.path.join(log_dir, filename)
        try:
            # 获取文件修改时间
            mtime = datetime.fromtimestamp(os.path.getmtime(file_path))
            if mtime < cutoff_date:
                os.remove(file_path)
                logger.debug(f"已清理过期日志文件: {file_path}")
        except (OSError, PermissionError) as e:
            # 清理失败不中断主流程，但记录警告
            logger.warning(f"清理日志文件失败: {file_path}, 错误: {str(e)}")


# 默认初始化（从配置文件加载时重新初始化）
def init_logging_from_config(config: dict) -> None:
    """
    从配置字典初始化日志系统
    
    Args:
        config: 配置字典，包含 logging 配置节
    """
    log_config = config.get('logging', {})
    
    level = log_config.get('level', 'INFO')
    log_file = log_config.get('file', 'logs/qimen_statistics.log')
    retention_days = log_config.get('retention_days', 30)
    
    setup_logging(level, log_file, retention_days)
    
    # 清理旧日志
    log_dir = os.path.dirname(log_file)
    cleanup_old_logs(log_dir, retention_days)
