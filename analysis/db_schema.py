"""数据库表结构创建模块

负责创建奇门遁甲统计分析所需的5张表及其索引：
- qimen_labels: 排盘标签表
- statistics_baseline: 统计基线表
- chi_square_results: 卡方检验结果表
- z_score_anomalies: Z-Score异常检测结果表
- saved_predictions: 归档推演记录表

所有建表语句使用 IF NOT EXISTS 保证幂等性。
"""

import sqlite3
import logging
from pathlib import Path

from utils.db import db_connection

logger = logging.getLogger(__name__)

# 表名常量（用于日志和查询，替代脆弱的字符串解析）
TABLE_QIMEN_LABELS = "qimen_labels"
TABLE_STATISTICS_BASELINE = "statistics_baseline"
TABLE_CHI_SQUARE_RESULTS = "chi_square_results"
TABLE_Z_SCORE_ANOMALIES = "z_score_anomalies"
TABLE_SAVED_PREDICTIONS = "saved_predictions"
TABLE_AUTO_PREDICTIONS = "auto_predictions"
TABLE_REVIEWS = "reviews"
TABLE_AI_REPORTS = "ai_reports"

# 视图名常量
VIEW_LOTTERY_RESULTS = "lottery_results"

# 索引名常量
INDEX_QL_JU_NUMBER = "idx_ql_ju_number"
INDEX_QL_DUN_JU = "idx_ql_dun_ju"
INDEX_QL_SOLAR_TERM = "idx_ql_solar_term"
INDEX_CSR_LOTTERY_MAPPING = "idx_csr_lottery_mapping"
INDEX_ZSA_LOTTERY_VALUE_DIR = "idx_zsa_lottery_value_dir"
INDEX_ZSA_LOTTERY_DIM = "idx_zsa_lottery_dim"
INDEX_SP_DATE_LOTTERY = "idx_sp_date_lottery"
INDEX_AP_DATE_LOTTERY = "idx_ap_date_lottery"
INDEX_RV_PREDICTION_ID = "idx_rv_prediction_id"
INDEX_RV_DRAW_DATE = "idx_rv_draw_date"
INDEX_AR_LOTTERY_TYPE = "idx_ar_lottery_type"


# qimen_labels 表建表语句
SQL_CREATE_QIMEN_LABELS = """
CREATE TABLE IF NOT EXISTS qimen_labels (
  draw_date TEXT NOT NULL,          -- 开奖日期
  lottery_type TEXT NOT NULL,       -- 彩种类型（ssq / lotto）
  draw_no TEXT,                     -- 期号
  dun_type TEXT,                    -- 遁法类型（阳遁/阴遁）
  ju_number INTEGER,               -- 局数（1-9）
  dun_ju TEXT,                      -- 组合标签（如"阳遁5"）
  yuan TEXT,                        -- 元（上元/中元/下元）
  solar_term TEXT,                  -- 节气
  day_gan TEXT,                     -- 日干
  day_zhi TEXT,                     -- 日支
  star_1 TEXT, star_2 TEXT, star_3 TEXT, star_4 TEXT, star_5 TEXT,
  star_6 TEXT, star_7 TEXT, star_8 TEXT, star_9 TEXT,   -- 九宫九星
  door_1 TEXT, door_2 TEXT, door_3 TEXT, door_4 TEXT, door_5 TEXT,
  door_6 TEXT, door_7 TEXT, door_8 TEXT, door_9 TEXT,   -- 九宫八门
  god_1 TEXT, god_2 TEXT, god_3 TEXT, god_4 TEXT, god_5 TEXT,
  god_6 TEXT, god_7 TEXT, god_8 TEXT, god_9 TEXT,       -- 九宫八神
  qi_yi_1 TEXT, qi_yi_2 TEXT, qi_yi_3 TEXT, qi_yi_4 TEXT, qi_yi_5 TEXT,
  qi_yi_6 TEXT, qi_yi_7 TEXT, qi_yi_8 TEXT, qi_yi_9 TEXT,  -- 九宫三奇六仪
  PRIMARY KEY (draw_date, lottery_type)
)
"""

# qimen_labels 表索引
# 用于按局数统计频次查询
SQL_INDEX_QL_JU_NUMBER = """
CREATE INDEX IF NOT EXISTS idx_ql_ju_number
ON qimen_labels (ju_number)
"""

# 用于按组合标签（如"阳遁5"）查询
SQL_INDEX_QL_DUN_JU = """
CREATE INDEX IF NOT EXISTS idx_ql_dun_ju
ON qimen_labels (dun_ju)
"""

# 用于按节气查询
SQL_INDEX_QL_SOLAR_TERM = """
CREATE INDEX IF NOT EXISTS idx_ql_solar_term
ON qimen_labels (solar_term)
"""

# statistics_baseline 表建表语句
SQL_CREATE_STATISTICS_BASELINE = """
CREATE TABLE IF NOT EXISTS statistics_baseline (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键
  lottery_type TEXT NOT NULL,             -- 彩种类型（ssq / lotto）
  label_dimension TEXT NOT NULL,          -- 标签维度（dun_ju / star / door / god / qi_yi）
  label_value TEXT NOT NULL,             -- 标签值（如"阳遁5"）
  frequency_data TEXT,                   -- 频次数据（JSON格式，如 {"01": 45, "02": 38}）
  z_score_data TEXT,                     -- Z-Score数据（JSON格式，如 {"01": 1.2, "07": 2.3}）
  total_count INTEGER,                   -- 该标签下总记录数
  last_update TEXT,                      -- 最后更新日期
  UNIQUE (lottery_type, label_dimension, label_value)
)
"""

# chi_square_results 表建表语句
SQL_CREATE_CHI_SQUARE_RESULTS = """
CREATE TABLE IF NOT EXISTS chi_square_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键
  lottery_type TEXT NOT NULL,             -- 彩种类型
  label_dimension TEXT NOT NULL,          -- 标签维度
  mapping_scheme TEXT NOT NULL,           -- 映射方案（A / B）
  chi2 REAL,                             -- 卡方值
  df INTEGER,                            -- 自由度
  p_value REAL,                          -- 原始p值
  p_adjusted REAL,                       -- 校正后p值（Bonferroni）
  significant INTEGER,                   -- 是否显著（0=否 / 1=是）
  cramers_v REAL,                        -- Cramér's V效应量
  test_count INTEGER,                    -- 检验次数
  last_update TEXT,                      -- 最后更新日期
  UNIQUE (lottery_type, label_dimension, mapping_scheme)
)
"""

# chi_square_results 表索引
# 用于按彩种+映射方案查询检验结果
SQL_INDEX_CSR_LOTTERY_MAPPING = """
CREATE INDEX IF NOT EXISTS idx_csr_lottery_mapping
ON chi_square_results (lottery_type, mapping_scheme)
"""

# saved_predictions 表建表语句（归档推演记录）
SQL_CREATE_SAVED_PREDICTIONS = """
CREATE TABLE IF NOT EXISTS saved_predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键
  date TEXT NOT NULL,                     -- 推演日期
  lottery_type TEXT NOT NULL,             -- 彩种类型（ssq / lotto）
  qimen_data TEXT NOT NULL,               -- 奇门排盘数据（JSON格式）
  strategies TEXT NOT NULL,               -- 策略结果（JSON格式）
  stats TEXT NOT NULL,                    -- 统计信息（JSON格式）
  saved_at TEXT NOT NULL,                 -- 保存时间
  UNIQUE (date, lottery_type)
)
"""

# saved_predictions 表索引
SQL_INDEX_SP_DATE_LOTTERY = """
CREATE INDEX IF NOT EXISTS idx_sp_date_lottery
ON saved_predictions (date DESC, lottery_type)
"""

# z_score_anomalies 表建表语句
SQL_CREATE_Z_SCORE_ANOMALIES = """
CREATE TABLE IF NOT EXISTS z_score_anomalies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键
  lottery_type TEXT NOT NULL,             -- 彩种类型
  label_dimension TEXT NOT NULL,          -- 标签维度
  label_value TEXT NOT NULL,             -- 标签值
  number TEXT NOT NULL,                  -- 号码
  number_type TEXT NOT NULL,             -- 号码类型（red / blue）
  observed INTEGER,                      -- 观测频次
  expected REAL,                         -- 期望频次
  z_score REAL,                          -- Z分数
  p_value REAL,                          -- p值
  direction TEXT,                        -- 方向（over / under）
  last_update TEXT,                      -- 最后更新日期
  UNIQUE (lottery_type, label_dimension, label_value, number, number_type)
)
"""

# z_score_anomalies 表索引
# 用于按彩种+标签值+方向查询异常号码（如查询某标签下所有偏高号码）
SQL_INDEX_ZSA_LOTTERY_VALUE_DIR = """
CREATE INDEX IF NOT EXISTS idx_zsa_lottery_value_dir
ON z_score_anomalies (lottery_type, label_value, direction)
"""

# 用于按彩种+标签维度查询异常号码（如查询所有星门维度的异常）
SQL_INDEX_ZSA_LOTTERY_DIM = """
CREATE INDEX IF NOT EXISTS idx_zsa_lottery_dim
ON z_score_anomalies (lottery_type, label_dimension)
"""

# ============================================================
# 需求10: auto_predictions 表 — 自动推演归档记录
# ============================================================
SQL_CREATE_AUTO_PREDICTIONS = """
CREATE TABLE IF NOT EXISTS auto_predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  draw_date TEXT NOT NULL,
  lottery_type TEXT NOT NULL,
  draw_no TEXT,
  dun_type TEXT,
  ju_number INTEGER,
  dun_ju TEXT,
  yuan TEXT,
  solar_term TEXT,
  day_gan TEXT,
  day_zhi TEXT,
  xun_shou TEXT,
  qimen_data TEXT,
  strategies TEXT,
  stats TEXT,
  process_log TEXT,
  status TEXT DEFAULT 'pending',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(draw_date, lottery_type)
)
"""

SQL_INDEX_AP_DATE_LOTTERY = """
CREATE INDEX IF NOT EXISTS idx_ap_date_lottery
ON auto_predictions (draw_date DESC, lottery_type)
"""

# ============================================================
# 需求12: reviews 表 — 每期复盘记录持久化
# ============================================================
SQL_CREATE_REVIEWS = """
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  prediction_id INTEGER NOT NULL,
  draw_date TEXT NOT NULL,
  lottery_type TEXT NOT NULL,
  draw_no TEXT,
  review_type TEXT DEFAULT 'auto',
  strategy_hits TEXT NOT NULL,
  best_strategy_group INTEGER,
  best_strategy_name TEXT,
  best_hit_count INTEGER,
  total_red_hits INTEGER,
  total_blue_hits INTEGER,
  review_summary TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(prediction_id)
)
"""

SQL_INDEX_RV_PREDICTION_ID = """
CREATE INDEX IF NOT EXISTS idx_rv_prediction_id
ON reviews (prediction_id)
"""

SQL_INDEX_RV_DRAW_DATE = """
CREATE INDEX IF NOT EXISTS idx_rv_draw_date
ON reviews (draw_date DESC, lottery_type)
"""

# ============================================================
# AI 分析报告表 — 保存 LLM 生成的复盘分析报告
# ============================================================
SQL_CREATE_AI_REPORTS = """
CREATE TABLE IF NOT EXISTS ai_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lottery_type TEXT NOT NULL,             -- 彩种类型（ssq / lotto / all）
  report TEXT NOT NULL,                   -- 报告内容（Markdown格式）
  model TEXT,                             -- 使用的模型名称
  provider TEXT,                          -- AI 提供商
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(lottery_type)
)
"""

SQL_INDEX_AR_LOTTERY_TYPE = """
CREATE INDEX IF NOT EXISTS idx_ar_lottery_type
ON ai_reports (lottery_type)
"""

# ============================================================
# 需求12: lottery_results VIEW — 统一 ssq/lotto 表结构差异
# ============================================================
SQL_CREATE_LOTTERY_RESULTS_VIEW = """
CREATE VIEW IF NOT EXISTS lottery_results AS
SELECT
  no AS draw_date,
  'ssq' AS lottery_type,
  date AS draw_no,
  red_1, red_2, red_3, red_4, red_5, red_6,
  blue AS blue,
  NULL AS blue_1,
  NULL AS blue_2
FROM ssq
UNION ALL
SELECT
  lotteryDrawTime AS draw_date,
  'lotto' AS lottery_type,
  lotteryDrawNum AS draw_no,
  red_1, red_2, red_3, red_4, red_5,
  NULL AS red_6,
  NULL AS blue,
  blue_1, blue_2
FROM lotto
"""

# 建表语句与名称的映射（替代脆弱的字符串解析）
_TABLE_DEFS = [
    (SQL_CREATE_QIMEN_LABELS, TABLE_QIMEN_LABELS),
    (SQL_CREATE_STATISTICS_BASELINE, TABLE_STATISTICS_BASELINE),
    (SQL_CREATE_CHI_SQUARE_RESULTS, TABLE_CHI_SQUARE_RESULTS),
    (SQL_CREATE_Z_SCORE_ANOMALIES, TABLE_Z_SCORE_ANOMALIES),
    (SQL_CREATE_SAVED_PREDICTIONS, TABLE_SAVED_PREDICTIONS),
    (SQL_CREATE_AUTO_PREDICTIONS, TABLE_AUTO_PREDICTIONS),
    (SQL_CREATE_REVIEWS, TABLE_REVIEWS),
    (SQL_CREATE_AI_REPORTS, TABLE_AI_REPORTS),
]

# 索引语句与名称的映射
_INDEX_DEFS = [
    (SQL_INDEX_QL_JU_NUMBER, INDEX_QL_JU_NUMBER),
    (SQL_INDEX_QL_DUN_JU, INDEX_QL_DUN_JU),
    (SQL_INDEX_QL_SOLAR_TERM, INDEX_QL_SOLAR_TERM),
    (SQL_INDEX_CSR_LOTTERY_MAPPING, INDEX_CSR_LOTTERY_MAPPING),
    (SQL_INDEX_ZSA_LOTTERY_VALUE_DIR, INDEX_ZSA_LOTTERY_VALUE_DIR),
    (SQL_INDEX_ZSA_LOTTERY_DIM, INDEX_ZSA_LOTTERY_DIM),
    (SQL_INDEX_SP_DATE_LOTTERY, INDEX_SP_DATE_LOTTERY),
    (SQL_INDEX_AP_DATE_LOTTERY, INDEX_AP_DATE_LOTTERY),
    (SQL_INDEX_RV_PREDICTION_ID, INDEX_RV_PREDICTION_ID),
    (SQL_INDEX_RV_DRAW_DATE, INDEX_RV_DRAW_DATE),
    (SQL_INDEX_AR_LOTTERY_TYPE, INDEX_AR_LOTTERY_TYPE),
]


def create_all_tables(db_path: str = "caipiao.db") -> None:
    """创建所有统计相关表及索引（幂等操作）

    Args:
        db_path: 数据库文件路径，默认为 caipiao.db
    """
    db_path_obj = Path(db_path)
    if not db_path_obj.exists():
        logger.warning("数据库文件不存在: %s，将自动创建", db_path)

    with db_connection(db_path) as conn:
        cursor = conn.cursor()

        # 创建表
        for sql, name in _TABLE_DEFS:
            try:
                cursor.execute(sql)
                logger.info("表已就绪: %s", name)
            except sqlite3.OperationalError as e:
                logger.error("创建表 %s 失败: %s", name, e)
                raise

        # 创建索引
        for sql, name in _INDEX_DEFS:
            try:
                cursor.execute(sql)
                logger.info("索引已就绪: %s", name)
            except sqlite3.OperationalError as e:
                logger.error("创建索引 %s 失败: %s", name, e)
                raise

        # 创建 lottery_results 视图
        try:
            cursor.execute(SQL_CREATE_LOTTERY_RESULTS_VIEW)
            logger.info("视图已就绪: %s", VIEW_LOTTERY_RESULTS)
        except sqlite3.OperationalError as e:
            logger.error("创建视图 %s 失败: %s", VIEW_LOTTERY_RESULTS, e)
            raise

        conn.commit()
        logger.info("所有表、索引和视图创建完成")


def get_table_names(db_path: str = "caipiao.db") -> list[str]:
    """获取数据库中统计相关表名列表

    Args:
        db_path: 数据库文件路径

    Returns:
        统计相关表名列表
    """
    target_tables = {TABLE_QIMEN_LABELS, TABLE_STATISTICS_BASELINE,
                     TABLE_CHI_SQUARE_RESULTS, TABLE_Z_SCORE_ANOMALIES,
                     TABLE_SAVED_PREDICTIONS, TABLE_AUTO_PREDICTIONS,
                     TABLE_REVIEWS}
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?, ?, ?, ?, ?)",
            list(target_tables),
        )
        return [row[0] for row in cursor.fetchall()]


def get_index_names(db_path: str = "caipiao.db") -> list[str]:
    """获取数据库中统计相关索引名列表

    Args:
        db_path: 数据库文件路径

    Returns:
        统计相关索引名列表
    """
    target_indexes = {INDEX_QL_JU_NUMBER, INDEX_QL_DUN_JU, INDEX_QL_SOLAR_TERM,
                      INDEX_CSR_LOTTERY_MAPPING, INDEX_ZSA_LOTTERY_VALUE_DIR,
                      INDEX_ZSA_LOTTERY_DIM, INDEX_SP_DATE_LOTTERY}
    with db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name IN (?, ?, ?, ?, ?, ?, ?)",
            list(target_indexes),
        )
        return [row[0] for row in cursor.fetchall()]


# ============================================================
# 原始开奖数据表（由爬虫模块创建和维护，非本模块创建）
# 以下说明供开发者参考，避免因字段名与数据含义不一致导致查询错误。
# ============================================================

# ssq 表（双色球开奖记录）
# 字段顺序: red_1, red_2, red_3, red_4, red_5, red_6, blue, no, date
# ⚠️ 历史数据互换问题:
#   - no 字段实际存储开奖日期（如 '2026-04-19'，YYYY-MM-DD 格式）
#   - date 字段实际存储期号（如 '2026043'）
#   - UNIQUE(no) 约束确保同一日期不重复插入
#   - 查询最新日期应使用 SELECT MAX(no) FROM ssq，而非 MAX(date)
# ⚠️ 全量下载（force_full）时 no 字段格式说明:
#   - 500.com 全量下载无日期字段，no 暂存期号（如 '2003001'）
#   - CWL API 补充最新约 2000 期的真实日期（YYYY-MM-DD）
#   - 更早的记录 no 字段为期号格式，不可直接做日期解析
#   - 下游代码对 no 字段做 datetime.strptime 时需先判断格式
SSQ_TABLE_NOTE = """
ssq 表字段说明:
  red_1~red_6 TEXT  - 红球号码（两位数字符串，范围 01-33）
  blue       TEXT   - 蓝球号码（两位数字符串，范围 01-16）
  no         TEXT   - 开奖日期（YYYY-MM-DD 格式）⚠️ 字段名与含义互换
                       全量下载时更早记录暂存期号（如 '2003001'），需判断格式
  date       TEXT   - 期号（如 '2026043'）⚠️ 字段名与含义互换
  UNIQUE(no)        - 确保同一日期不重复
"""

# lotto 表（大乐透开奖记录）
# 字段顺序: red_1, red_2, red_3, red_4, red_5, blue_1, blue_2, lotteryDrawNum, lotteryDrawTime
#   - lotteryDrawNum: 期号（如 '26041'）
#   - lotteryDrawTime: 开奖日期（YYYY-MM-DD 格式）
#   - UNIQUE(lotteryDrawNum) 约束确保同期号不重复
LOTTO_TABLE_NOTE = """
lotto 表字段说明:
  red_1~red_5       TEXT  - 红球号码（两位数字符串，范围 01-35）
  blue_1, blue_2    TEXT  - 蓝球号码（两位数字符串，范围 01-12）
  lotteryDrawNum    TEXT  - 期号（如 '26041'）
  lotteryDrawTime   TEXT  - 开奖日期（YYYY-MM-DD 格式）
  UNIQUE(lotteryDrawNum)  - 确保同期号不重复
"""
