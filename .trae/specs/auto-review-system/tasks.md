# Tasks

## P0: 数据基础

- [*] Task 1: 数据库统一迁移与新增表/视图初始化
  - [*] SubTask 1.1: 在 `analysis/db_schema.py` 中新增 `auto_predictions` 表、`reviews` 表、`lottery_results` VIEW 的 DDL 定义，集成到 `create_all_tables()` 函数
  - [*] SubTask 1.2: 将 `web/db.ts` 中 `predictions`/`feedback` 表的初始化改为指向 `caipiao.db`（统一数据库），若 `predictions.db` 有历史数据则执行一次性迁移
  - [*] SubTask 1.3: 验证：TypeScript 和 Python 语法检查均通过

- [*] Task 2: 每日自动下载开奖号码模块（需求 11）
  - [*] SubTask 2.1: 创建 `analysis/auto_fetch.py`，实现双色球和大乐透的单次下载函数（复用现有 `Crawlers/` 爬虫代码），含去重检查和写入逻辑
  - [*] SubTask 2.2: 实现带重试机制的下载函数（最多 3 次、间隔 5 分钟）
  - [*] SubTask 2.3: 在 `main.py` 中添加 `--fetch` CLI 参数和对应处理逻辑
  - [*] SubTask 2.4: 模块语法检查通过

- [*] Task 3: 推演-开奖关联与复盘记录生成模块（需求 12 后端核心）
  - [*] SubTask 3.1: 创建 `analysis/match_engine.py`，实现命中计算函数 `calculate_hits()`、关联匹配函数（查询 pending 记录并关联开奖号码）
  - [*] SubTask 3.2: 实现复盘记录生成函数（计算全部 5 组策略命中、确定最佳策略、生成 `review_summary` 文本、写入 `reviews` 表）
  - [*] SubTask 3.3: 实现手动复盘函数（通过 prediction_id 重新计算并更新 `reviews` 表，`review_type='manual'`）
  - [*] SubTask 3.4: 模块语法检查通过

- [*] Task 4: 归档记录增强 API 和前端展示（需求 12 前端 + API）
  - [*] SubTask 4.1: 在 `web/server.ts` 中新增 API 路由：`GET /api/predictions/with-results`、`GET /api/predictions/:id/result`、`POST /api/predictions/:id/review`
  - [*] SubTask 4.2: 将 server.ts 中的数据库连接改为 `caipiao.db`，支持 JOIN `lottery_results` VIEW 和 `reviews` 表查询
  - [*] SubTask 4.3: 在 `web/src/types.ts` 中新增 `SavedPredictionWithResult`、`ReviewSummary` 等类型
  - [*] SubTask 4.4: 修改 `web/src/components/SavedPredictions.tsx` 卡片增强：展示开奖号码、命中数量/号码、复盘摘要、「重新复盘」按钮
  - [*] SubTask 4.5: 展开详情时展示全部 5 组策略各自的命中情况
  - [*] SubTask 4.6: 新增卡片状态「等待开奖」（开奖号码未获取时显示）

## P1: 自动化与复盘分析

- [*] Task 5: 每日自动推演模块（需求 10）
  - [*] SubTask 5.1: 创建 `analysis/auto_predict.py`，实现单日单彩种自动推演函数（调用 qimen_engine 排盘 → number_generator 生成策略 → 写入 `auto_predictions` 表，status='pending'，幂等检查）
  - [*] SubTask 5.2: 在 `main.py` 中注册 APScheduler 定时任务（双色球二/四/日 20:00，大乐透一/三/六 20:00）和下载任务（双色球 21:35，大乐透 21:45），新增 `--auto` 模式启动调度器
  - [*] SubTask 5.3: 实现下载完成后自动触发关联复盘的回调链（`auto_fetch` → `match_engine`）
  - [*] SubTask 5.4: 模块语法检查通过

- [*] Task 6: AI 复盘分析后端（需求 13 后端）
  - [*] SubTask 6.1: 创建 `analysis/review_analyzer.py`，实现基于 `reviews` 表数据的聚合统计函数：概览指标（总期数、平均命中率）、各策略统计、维度分组统计（按局数/节气/时间范围）
  - [*] SubTask 6.2: 实现 AI 分析报告生成函数（规则引擎 + 模板填充），根据聚合统计数据生成结构化报告文本
  - [*] SubTask 6.3: 在 `api/routes/` 新增复盘路由（`/api/review/*`），提供 6 个复盘 API 端点
  - [*] SubTask 6.4: 模块语法检查通过

- [*] Task 7: AI 复盘前端 TAB 页（需求 13 前端）
  - [*] SubTask 7.1: 在 `web/src/App.tsx` 中扩展 `TabType` 为 `'predict' | 'charts' | 'archive' | 'review'`，新增「AI 复盘」TAB 按钮（`Sparkles` 图标）
  - [*] SubTask 7.2: 创建 `web/src/components/ReviewDashboard.tsx`：复盘概览仪表盘（总推演期数、已开奖期数、平均红球/蓝球命中率卡片）
  - [*] SubTask 7.3: 策略表现对比表已集成在 AIReview.tsx 中（内联表格实现）
  - [*] SubTask 7.4: AI 分析报告展示已集成在 AIReview.tsx 中（`report` state 渲染）
  - [*] SubTask 7.5: 创建 `web/src/components/ReviewDetailList.tsx`：逐期复盘明细列表（分页/无限滚动）

- [*] Task 8: 前端复盘过滤器与策略趋势图（需求 13 前端补充）
  - [*] SubTask 8.1: 创建 `web/src/components/AIReview.tsx` 主组件，组合 ReviewDashboard / StrategyTrendChart / 对比表 / AI 报告 / ReviewDetailList
  - [*] SubTask 8.2: 创建 `web/src/components/StrategyTrendChart.tsx`：策略命中率趋势折线图（Recharts LineChart，5 条策略线，东方禅意配色）
  - [*] SubTask 8.3: 在 AIReview 组件中实现彩种筛选（全部/双色球/大乐透）、时间范围筛选（近30/50/100期/全部）

# Task Dependencies
- Task 1 (数据库迁移) 是所有后续任务的依赖
- Task 2 (自动下载) 和 Task 3 (关联匹配) 依赖 Task 1，可并行
- Task 4 (归档卡片增强) 依赖 Task 1 和 Task 3
- Task 5 (自动推演) 依赖 Task 1 和 Task 3（下载后需触发关联）
- Task 6 (复盘分析后端) 依赖 Task 3（基于 reviews 表数据）
- Task 7 (复盘前端) 依赖 Task 6（后端 API 就绪）
- Task 8 (前端补充) 依赖 Task 7