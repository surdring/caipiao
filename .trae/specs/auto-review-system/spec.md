# 推演→归档→开奖→复盘 全闭环系统 Spec

## Why
当前系统的推演与开奖脱节——推演记录保存后无法自动关联后续开奖结果，缺少自动化机制和系统性复盘能力。需要建立从预测到验证的全自动化闭环流程，实现每日自动推演、自动下载开奖号码、自动关联命中情况、以及 AI 复盘分析。

## What Changes
- 新增自动推演定时任务：开奖日 20:00 自动执行奇门排盘并归档到 `auto_predictions` 表
- 新增自动下载开奖号码定时任务：开奖后 20 分钟自动爬取并去重写入
- 新增推演-开奖关联引擎：下载完成后自动匹配同日期 pending 记录，计算命中并生成复盘记录
- 新增 `reviews` 表持久化每期复盘数据（auto/manual 两种触发方式）
- 新增 `auto_predictions` 表存储自动推演记录
- 新增 `lottery_results` VIEW 统一 ssq/lotto 表结构差异
- 归档记录卡片增强：展示开奖号码、命中情况、复盘摘要
- 新增「AI 复盘」TAB 页：复盘仪表盘、策略趋势图、对比表、AI 分析报告、逐期明细
- 新增手动复盘触发 API：`POST /api/predictions/:id/review`
- **BREAKING**: `predictions`/`feedback` 表从 `predictions.db` 迁移至 `caipiao.db`，统一数据库

## Impact
- Affected specs: 奇门推演、归档记录、走势统计
- Affected code: `main.py`, `analysis/` (新增模块), `web/src/App.tsx`, `web/src/components/SavedPredictions.tsx`, `web/server.ts`, `web/db.ts`, `web/src/types.ts`, `api/` 路由

## ADDED Requirements

### Requirement: 每日自动推演与归档
系统 SHALL 在每个开奖日 20:00 自动对当日开奖彩种执行奇门排盘推演，并将结果归档到 `auto_predictions` 表。

#### Scenario: 开奖日自动推演成功
- **WHEN** 系统运行中且到达双色球/大乐透推演触发时间（20:00）
- **THEN** 自动执行奇门排盘推演，生成 5 组策略号码，写入 `auto_predictions` 表，状态为 `pending`

#### Scenario: 同一天同一彩种重复推演
- **WHEN** 同一天同一彩种已存在推演记录
- **THEN** 跳过重复推演（幂等）

#### Scenario: 非开奖日
- **WHEN** 当日无彩种开奖（如周五）
- **THEN** 不执行任何推演

### Requirement: 每日自动下载开奖号码
系统 SHALL 在每个开奖日后自动下载最新开奖号码，去重写入 `caipiao.db`。

#### Scenario: 下载成功
- **WHEN** 到达下载触发时间（双色球 21:35 / 大乐透 21:45）
- **THEN** 自动爬取开奖号码并写入对应数据表

#### Scenario: 号期已存在
- **WHEN** 该期号已存在于数据库
- **THEN** 跳过写入（去重）

#### Scenario: 下载失败重试
- **WHEN** 下载失败（网络异常等）
- **THEN** 间隔 5 分钟重试，最多 3 次，均失败后记录日志并放弃

### Requirement: 推演-开奖数据关联
系统 SHALL 在下载开奖号码后自动关联同日期同彩种的 pending 推演记录，计算命中情况并生成复盘记录持久化到 `reviews` 表。

#### Scenario: 自动关联成功
- **WHEN** 开奖号码下载完成，存在同日期同彩种的 pending 推演记录
- **THEN** 自动关联：更新 `auto_predictions.status` 为 `matched`，回填 `draw_no`，计算全部 5 组策略命中情况，生成复盘记录写入 `reviews` 表（`review_type='auto'`）

#### Scenario: 无匹配推演记录
- **WHEN** 开奖号码下载完成，但无同日期同彩种的 pending 记录
- **THEN** 仅写入开奖数据，不进行关联

#### Scenario: 手动复盘触发
- **WHEN** 用户调用 `POST /api/predictions/:id/review`
- **THEN** 重新计算命中情况并更新 `reviews` 表，`review_type='manual'`

### Requirement: AI 复盘 TAB 页
系统 SHALL 提供第 4 个 TAB「AI 复盘」，展示复盘仪表盘、策略趋势图、策略对比表、AI 分析报告和逐期复盘明细。

#### Scenario: 复盘页加载
- **WHEN** 点击「AI 复盘」TAB
- **THEN** 展示复盘概览仪表盘（总期数、命中率等）、策略命中率趋势折线图、策略表现对比表、AI 生成的分析报告

#### Scenario: 筛选切换
- **WHEN** 用户切换彩种筛选或时间范围
- **THEN** 所有图表、对比表和分析报告基于新条件重新加载

#### Scenario: 无数据空状态
- **WHEN** 尚无任何推演记录
- **THEN** 显示空状态提示

### Requirement: 归档记录卡片增强
系统 SHALL 在归档记录卡片中展示开奖号码、命中情况和复盘摘要。

#### Scenario: 已关联开奖结果的卡片
- **WHEN** 推演记录已关联开奖号码
- **THEN** 卡片展示开奖号码、命中数量和命中号码、复盘摘要

#### Scenario: 尚未开奖的卡片
- **WHEN** 推演记录尚未关联开奖号码
- **THEN** 卡片显示「等待开奖」状态

## MODIFIED Requirements
None.

## REMOVED Requirements
None.