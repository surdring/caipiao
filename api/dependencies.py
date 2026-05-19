"""
依赖注入模块

提供 FastAPI 路由的共享依赖项：
- 数据库连接
- 数据库路径
- 排盘引擎实例
- 号码生成器实例

复用现有模块：
- utils/db.py: get_connection() 线程局部单例连接
- qimen/qimen_engine.py: generate_qimen_chart()
- analysis/number_generator.py: generate_reference_numbers()
"""

import os
import sqlite3
from typing import Generator

from fastapi import Depends

from utils.db import get_connection


def get_db_path() -> str:
    """获取数据库路径"""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'caipiao.db')


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """获取数据库连接

    复用 utils/db.py 的线程局部单例连接。
    请求结束后不关闭连接（供后续复用）。

    :return: SQLite 连接对象
    """
    # 连接由 utils/db.py 线程局部单例管理，请求结束后不关闭
    yield get_connection()


def get_qimen_engine():
    """获取排盘引擎实例

    返回 qimen.qimen_engine 模块的 generate_qimen_chart 函数引用。
    路由层通过调用该函数生成排盘结果。

    :return: generate_qimen_chart 函数
    """
    from qimen.qimen_engine import generate_qimen_chart
    return generate_qimen_chart


def get_number_generator():
    """获取号码生成器实例

    返回 analysis.number_generator 模块的 generate_reference_numbers 函数引用。
    路由层通过调用该函数生成参考号码。

    :return: generate_reference_numbers 函数
    """
    from analysis.number_generator import generate_reference_numbers
    return generate_reference_numbers
