# 奇门遁甲彩票号码分布统计验证系统 - 改进需求文档

## 版本信息

| 项目 | 内容 |
|------|------|
| 文档版本 | 1.2 |
| 创建日期 | 2026-05-15 |
| 最后更新 | 2026-05-15 - 新增每期复盘记录持久化（`reviews` 表），支持 auto/manual 两种复盘触发方式 |
| 关联需求 | `.kiro/specs/qimen-statistics-backend/requirements.md` |
| 关联设计 | `.kiro/specs/qimen-statistics-backend/design.md` |
| 关联架构 | `docs/qimen_statistics_architecture.md` |

---

## 1. 改进背景与动机

### 1.1 现状分析

当前系统已实现以下能力：

- **时空推演 Tab**：选择日期和彩种，展示奇门排盘结果与 5 组策略参考号码，支持手动保存归档
- **走势统计 Tab**：历史出号频次柱状图
- **归档记录 Tab**：已保存推演记录的列表展示，按彩种筛选

**现有数据表**（全部位于 `caipiao.db`）：

| 表名 | 用途 |
|------|------|
| `ssq` | 双色球历史开奖记录（3180+ 条） |
| `lotto` | 大乐透历史开奖记录（2859+ 条） |
| `predictions` | 用户手动保存的推演记录 |
| `feedback` | 策略反馈（有用/无用） |

### 1.2 核心痛点

1. **推演与开奖脱节**：当前推演记录保存后，无法自动关联后续开奖结果，用户无法直观看到推演号码与实际开奖号码的对比
2. **无自动化机制**：推演需要用户手动触发，无法在开奖前自动生成当期推演并归档
3. **无复盘能力**：缺少对历史推演准确性的系统性复盘，无法评估各策略的实际表现
4. **开奖数据依赖手动导入**：每日开奖号码需要手动运行爬虫或导入，无法自动获取

### 1.3 改进目标

建立「**推演 → 归档 → 开奖 → 复盘**」的完整闭环，实现从预测到验证的全自动化流程。

---

## 2. 新增需求

### 需求 10: 每日自动推演与归档模块

**用户故事**：作为系统用户，我希望系统能在每个开奖日自动对当期彩票进行奇门排盘推演，并将推演结果自动归档保存到数据库，无需手动操作。

#### 10.1 自动推演触发机制

**触发时机**：

| 彩种 | 开奖日 | 推演触发时间 | 说明 |
|------|--------|-------------|------|
| 双色球 | 周二/四/日 | 当日 12:00 | 开奖前 1 小时 15 分钟，确保推演在开奖前完成 |
| 大乐透 | 周一/三/六 | 当日 12:00 | 开奖前 1 小时 25 分钟，确保推演在开奖前完成 |

> **设计考量**：推演时间设在开奖前，确保推演数据的时间戳早于开奖时间，保证推演的「事前性」可审计。

**触发方式**：

- **方案一（推荐）**：系统内置定时调度器（APScheduler 或类似），在 Python 后端启动时注册定时任务
- **方案二**：外部 cron 定时调用 `python main.py --daily --lottery <type>`
- **方案三**：前端轮询 + 后端幂等接口，前端在开奖日当天自动触发推演

> **推荐方案一**，同时保留方案二的 CLI 入口作为手动补偿手段。

**幂等性保证**：

- 同一天同一彩种只生成一次推演记录
- 推演前检查 `auto_predictions` 表中是否已存在当日该彩种的记录
- 若已存在则跳过，避免重复推演

#### 10.2 自动归档数据模型

**新增表 `auto_predictions`**（存放于 `caipiao.db`）：

```sql
CREATE TABLE IF NOT EXISTS auto_predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  draw_date TEXT NOT NULL,           -- 开奖日期（YYYY-MM-DD）
  lottery_type TEXT NOT NULL,        -- 'ssq' | 'lotto'
  draw_no TEXT,                      -- 期号（如 "2026050"）
  dun_type TEXT,                     -- 阳遁/阴遁
  ju_number INTEGER,                 -- 局数 1-9
  dun_ju TEXT,                       -- 组合标签 如"阳遁5"
  yuan TEXT,                         -- 上元/中元/下元
  solar_term TEXT,                   -- 节气名称
  day_gan TEXT,                      -- 日干
  day_zhi TEXT,                      -- 日支
  xun_shou TEXT,                     -- 旬首
  qimen_data TEXT,                   -- 完整排盘 JSON（earth_plate/star_plate/door_plate/god_plate）
  strategies TEXT,                   -- 5 组策略号码 JSON（Strategy[]）
  stats TEXT,                        -- 统计检验结果 JSON（chiSquareP/pAdjusted/cramersV）
  process_log TEXT,                  -- 推演过程日志 JSON
  status TEXT DEFAULT 'pending',     -- 'pending' | 'matched' | 'unmatched'
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(draw_date, lottery_type)
);
```

**字段说明**：

| 字段 | 说明 |
|------|------|
| `status` | `pending`=等待开奖结果；`matched`=已关联开奖号码；`unmatched`=开奖号码未找到 |
| `draw_no` | 期号，推演时可能未知（由开奖数据回填） |
| `qimen_data` | 完整排盘 JSON，与现有 `predictions` 表格式兼容 |
| `strategies` | 5 组策略号码，与现有 `Strategy[]` 类型一致 |

#### 10.3 验收标准

1. WHEN 系统运行中且到达推演触发时间，THE System SHALL 自动对当日开奖彩种执行奇门排盘推演
2. WHEN 自动推演完成，THE System SHALL 将推演结果写入 `auto_predictions` 表，状态为 `pending`
3. WHEN 同一天同一彩种已存在推演记录，THE System SHALL 跳过重复推演（幂等）
4. WHEN 当日无彩种开奖（如周五），THE System SHALL 不执行任何推演
5. THE 自动推演 SHALL 在 10 秒内完成单次推演
6. WHEN 自动推演失败（如历法库异常），THE System SHALL 记录错误日志，不影响后续推演
7. THE `auto_predictions` 表 SHALL 与现有 `predictions` 表结构兼容，便于统一查询

---

### 需求 11: 每日自动下载开奖号码模块

**用户故事**：作为系统用户，我希望系统能在每个开奖日自动下载最新开奖号码，并更新到 `caipiao.db` 数据库中，无需手动运行爬虫。

#### 11.1 自动下载触发机制

**触发时机**：

| 彩种 | 开奖时间 | 下载触发时间 | 说明 |
|------|----------|-------------|------|
| 双色球 | 21:15 | 当日 21:35 | 开奖后 20 分钟，确保官网数据已更新 |
| 大乐透 | 21:25 | 当日 21:45 | 开奖后 20 分钟，确保官网数据已更新 |

**触发方式**：

- 与需求 10 共用定时调度器，在推演任务之后注册开奖下载任务
- 同时保留 CLI 入口：`python main.py --fetch --lottery <type>`

**重试机制**：

- 若下载失败（网络异常、官网未更新），间隔 5 分钟后重试
- 最多重试 3 次
- 3 次均失败后记录错误日志，次日不再补采（避免数据混乱）

**去重机制**：

- 下载前检查 `ssq`/`lotto` 表中是否已存在该期号
- 若已存在则跳过，避免重复插入

#### 11.2 数据写入

复用现有爬虫模块（`Crawlers/Two_color_ball.py`、`Crawlers/Lotto.py`），将爬取结果写入 `caipiao.db` 的 `ssq`/`lotto` 表。

**写入字段**：

- 双色球：`red_1`~`red_6`, `blue`, `no`, `date`
- 大乐透：`red_1`~`red_5`, `blue_1`, `blue_2`, `lotteryDrawNum`, `lotteryDrawTime`

#### 11.3 验收标准

1. WHEN 到达下载触发时间，THE System SHALL 自动爬取当日开奖号码
2. WHEN 下载成功，THE System SHALL 将开奖数据写入 `caipiao.db` 对应表
3. WHEN 该期号已存在于数据库，THE System SHALL 跳过写入（去重）
4. WHEN 下载失败，THE System SHALL 间隔 5 分钟重试，最多 3 次
5. WHEN 3 次重试均失败，THE System SHALL 记录错误日志并放弃本次下载
6. THE 下载模块 SHALL 复用现有 `Crawlers/` 爬虫代码，不重复开发

---

### 需求 12: 推演-开奖数据关联模块

**用户故事**：作为系统用户，我希望在归档记录页面看到每期推演对应的实际开奖号码，直观对比推演号码与开奖号码的匹配情况。

#### 12.1 关联机制

**关联键**：`(draw_date, lottery_type)` 组合唯一键

**关联流程**：

```
自动下载开奖号码
       ↓
查询 auto_predictions 表中同日期同彩种的 pending 记录
       ↓
找到 → 更新 status='matched'，回填 draw_no
       ↓
      自动生成该期的复盘记录（写入 reviews 表）
       ↓
      计算命中情况并持久化
未找到 → 仅写入开奖数据，不关联（该日无自动推演）
```

**关联执行时机**：在需求 11（自动下载开奖号码）完成后立即执行。

#### 12.2 复盘记录数据模型

**新增表 `reviews`**（存放于 `caipiao.db`）：

```sql
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  prediction_id INTEGER NOT NULL,       -- 关联 auto_predictions.id
  draw_date TEXT NOT NULL,              -- 开奖日期
  lottery_type TEXT NOT NULL,           -- 'ssq' | 'lotto'
  draw_no TEXT,                         -- 期号
  review_type TEXT DEFAULT 'auto',      -- 'auto' | 'manual'
  
  -- 各组策略命中情况（JSON 持久化，避免每次重新计算）
  strategy_hits TEXT NOT NULL,
  
  -- 汇总指标
  best_strategy_group INTEGER,          -- 最佳策略编号（命中数最多）
  best_strategy_name TEXT,              -- 最佳策略名称
  best_hit_count INTEGER,               -- 最佳策略命中总数（红+蓝）
  total_red_hits INTEGER,               -- 策略5红球命中数
  total_blue_hits INTEGER,              -- 策略5蓝球命中数
  
  -- 复盘分析结论（规则引擎生成）
  review_summary TEXT,                  -- 简短复盘结论文本
  
  -- 元信息
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(prediction_id)                 -- 每期推演最多一条复盘记录
);
```

**`strategy_hits` JSON 结构**：

```json
[
  {
    "group": 1,
    "strategyName": "吉门吉星宫位高频号",
    "predictedReds": ["03","08","15","22","27","31"],
    "predictedBlues": ["07"],
    "redHits": ["08","22","27"],
    "blueHits": ["07"],
    "redHitCount": 3,
    "blueHitCount": 1,
    "totalHitCount": 4
  },
  {
    "group": 2,
    "strategyName": "五行旺相号码",
    ...
  },
  ...
]
```

**`review_summary` 文本模板**：

```
{lottery_type_name} {draw_date}期复盘：
综合加权策略命中 {total_red_hits}/6+{total_blue_hits}/1，
最佳策略为「{best_strategy_name}」命中 {best_hit_count} 个号码。
{optional_highlight}
```

> **设计考量**：复盘记录在开奖关联时自动生成并持久化，避免每次查询时重复计算命中情况。同时支持手动触发重新复盘（如开奖数据修正后）。

#### 12.3 开奖号码展示增强

由于所有表统一存放在 `caipiao.db` 中，开奖号码可直接通过 JOIN 查询获取，无需冗余同步。为简化查询，新增一个**视图（VIEW）**统一 `ssq` 和 `lotto` 两张表的结构差异：

```sql
CREATE VIEW IF NOT EXISTS lottery_results AS
SELECT 
  date AS draw_date,
  'ssq' AS lottery_type,
  no AS draw_no,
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
  NULL AS blue,
  blue_1, blue_2
FROM lotto;
```

> **设计考量**：使用 VIEW 而非物理表，避免了数据冗余和同步一致性问题。查询时直接 JOIN `auto_predictions` 与 `lottery_results` VIEW 即可获取完整数据。

**归档记录卡片增强**：

在现有归档记录卡片中新增以下展示内容：

```
┌─────────────────────────────────────────────────────────┐
│  2026-05-14                    双色球                    │
│  阳遁5局 | 中元 | 谷雨 | 旬首 甲戌                        │
│                                                         │
│  推演号码（策略5摘录）：                                   │
│  03 08 15 22 27 31 | 07                                 │
│                                                         │
│  ───────────────────────────────────────────────        │
│  开奖号码：                                              │
│  05 08 12 22 27 30 | 07    ← 新增！                      │
│                                                         │
│  命中情况：红球 2/6  蓝球 1/1    ← 新增！                  │
│  命中号码：08, 22, 27 | 07      ← 新增！                  │
│                                                         │
│  复盘摘要：双色球 2026-05-14 期复盘：综合加权策略命中      │
│  2/6+1/1，最佳策略为「吉门吉星宫位高频号」命中 4 个号码。  │
│                                          [重新复盘]  ← 新增！│
└─────────────────────────────────────────────────────────┘
```

**手动复盘触发**：

- 卡片底部新增「重新复盘」按钮
- 点击后调用 `POST /api/predictions/:id/review` 接口
- 重新计算命中情况并更新 `reviews` 表
- 适用于开奖数据修正后需要重新复盘，或用户希望手动触发某期复盘

**命中计算规则**：

- 红球命中 = 推演红球 ∩ 开奖红球
- 蓝球命中 = 推演蓝球 ∩ 开奖蓝球
- 仅对策略 5（综合加权）计算命中展示在卡片摘要中
- 展开详情后展示全部 5 组策略各自的命中情况

#### 12.4 前端 API 变更

**新增接口**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/predictions/with-results` | 获取归档记录列表（含开奖号码、命中情况、复盘摘要） |
| GET | `/api/predictions/:id/result` | 获取单条推演记录的开奖结果对比 |
| POST | `/api/predictions/:id/review` | 手动触发单期复盘（重新生成复盘记录） |

**响应格式增强**（`/api/predictions/with-results`）：

```typescript
interface SavedPredictionWithResult {
  // ... 原有 SavedPrediction 字段
  result?: {
    drawNo: string;
    reds: string[];          // 开奖红球
    blues: string[];         // 开奖蓝球
    strategyHits: {          // 各组策略命中情况
      group: number;
      strategyName: string;
      redHits: string[];     // 命中的红球号码
      blueHits: string[];    // 命中的蓝球号码
      redHitCount: number;
      blueHitCount: number;
    }[];
  };
  review?: {                 // 复盘记录（若已生成）
    id: number;
    reviewType: 'auto' | 'manual';
    bestStrategyGroup: number;
    bestStrategyName: string;
    bestHitCount: number;
    totalRedHits: number;
    totalBlueHits: number;
    reviewSummary: string;
    createdAt: string;
  };
}
```

#### 12.5 验收标准

1. WHEN 开奖号码下载完成，THE System SHALL 自动关联同日期同彩种的 `auto_predictions` 记录
2. WHEN 关联成功，THE System SHALL 更新 `auto_predictions.status` 为 `matched`，回填 `draw_no`
3. WHEN 关联成功，THE System SHALL 自动生成该期的复盘记录并写入 `reviews` 表
4. WHEN 自动生成复盘记录，THE System SHALL 计算全部 5 组策略的命中情况并持久化
5. WHEN 自动生成复盘记录，THE System SHALL 标记 `review_type` 为 `'auto'`
6. WHEN 用户手动触发复盘（POST `/api/predictions/:id/review`），THE System SHALL 重新计算命中情况并更新 `reviews` 表，标记 `review_type` 为 `'manual'`
7. WHEN 归档记录页面加载，THE System SHALL 展示推演号码与开奖号码的对比
8. WHEN 推演卡片展示，THE System SHALL 显示命中号码数量和具体命中号码
9. WHEN 展开推演详情，THE System SHALL 展示全部 5 组策略各自的命中情况
10. WHEN 某期开奖号码尚未获取，THE System SHALL 在卡片上显示「等待开奖」状态
11. THE 命中计算 SHALL 在服务端完成，前端仅负责展示

---

### 需求 13: AI 自动复盘 TAB 页

**用户故事**：作为系统用户，我希望有一个专门的复盘页面，能够系统性地回顾历史推演号码与对应开奖号码的对比情况，并通过 AI 分析各策略的长期表现。

#### 13.1 页面定位

在现有 3 个 TAB 页（时空推演 / 走势统计 / 归档记录）基础上，新增第 4 个 TAB：

```
时空推演 | 走势统计 | 归档记录 | AI 复盘    ← 新增
```

**TAB 图标**：`Sparkles`（与现有风格一致）

**TAB 名称**：「AI 复盘」

#### 13.2 页面布局

```
┌──────────────────────────────────────────────────────────────┐
│  AI 复盘                                                      │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  复盘概览仪表盘                                       │    │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐ │    │
│  │  │ 总推演期数 │ │ 已开奖期数│ │ 平均红球  │ │ 平均蓝球 │ │    │
│  │  │   128     │ │   125    │ │  命中率   │ │  命中率  │ │    │
│  │  │           │ │          │ │  1.8/6   │ │  0.4/1   │ │    │
│  │  └──────────┘ └──────────┘ └──────────┘ └─────────┘ │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  彩种筛选：[全部 ▼]  时间范围：[近30期 ▼]  策略：[全部 ▼] │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  各策略命中率趋势图（折线图）                           │    │
│  │  ┌──────────────────────────────────────────────┐   │    │
│  │  │  📈 近30期各策略红球命中数趋势                  │   │    │
│  │  │  策略1: ────  策略2: ────  策略3: ····        │   │    │
│  │  │  策略4: ────  策略5: ────                     │   │    │
│  │  └──────────────────────────────────────────────┘   │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  策略表现对比表                                       │    │
│  │  ┌────────────────────────────────────────────────┐ │    │
│  │  │ 策略        │ 总期数 │ 红球均命中 │ 蓝球均命中 │ ... │ │    │
│  │  │ 吉门吉星    │  125   │   1.82    │   0.38    │     │ │    │
│  │  │ 五行旺相    │  125   │   1.65    │   0.42    │     │ │    │
│  │  │ Z-Score异常 │  125   │   1.53    │   0.35    │     │ │    │
│  │  │ 三奇六仪    │  125   │   1.71    │   0.40    │     │ │    │
│  │  │ 综合加权    │  125   │   1.95    │   0.45    │     │ │    │
│  │  └────────────────────────────────────────────────┘ │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  AI 复盘分析报告                                      │    │
│  │  ┌────────────────────────────────────────────────┐ │    │
│  │  │                                                 │ │    │
│  │  │  【近30期复盘总结】                               │ │    │
│  │  │                                                  │ │    │
│  │  │  1. 综合加权策略（策略5）表现最优，红球平均命中    │ │    │
│  │  │     1.95/6，蓝球平均命中 0.45/1。                 │ │    │
│  │  │  2. 阳遁局数下各策略命中率略高于阴遁局数...        │ │    │
│  │  │  3. 近期（近10期）策略3（Z-Score异常）命中率      │ │    │
│  │  │     有明显下降趋势，需关注...                      │ │    │
│  │  │  4. 建议：当前阶段可重点关注策略5+策略1的          │ │    │
│  │  │     交集号码，历史命中率显著高于单一策略...        │ │    │
│  │  │                                                  │ │    │
│  │  └────────────────────────────────────────────────┘ │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  逐期复盘明细列表                                     │    │
│  │  ┌────────────────────────────────────────────────┐ │    │
│  │  │ 2026-05-14 双色球 阳遁5局                        │ │    │
│  │  │ 推演: 03 08 15 22 27 31 | 07                    │ │    │
│  │  │ 开奖: 05 08 12 22 27 30 | 07                    │ │    │
│  │  │ 命中: 红 3/6 (08,22,27) 蓝 1/1 (07)             │ │    │
│  │  │ 最佳策略: 策略5(综合加权) 命中 3+1               │ │    │
│  │  │ ─────────────────────────────────────            │ │    │
│  │  │ 2026-05-12 双色球 阴遁3局                        │ │    │
│  │  │ ...                                             │ │    │
│  │  └────────────────────────────────────────────────┘ │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### 13.3 AI 复盘分析能力

**数据来源**：AI 复盘 TAB 页的所有数据均基于 `reviews` 表中持久化的复盘记录进行聚合分析，而非每次实时计算。这保证了：

- 复盘数据与归档卡片展示的数据一致
- 支持手动修正复盘结果（重新触发复盘后更新 `reviews` 表）
- 历史复盘记录可追溯、可审计

**分析维度**：

| 维度 | 说明 | 计算方式 |
|------|------|----------|
| 策略命中率排名 | 各策略红球/蓝球平均命中数排名 | 按策略分组统计 `redHitCount`/`blueHitCount` 均值 |
| 局数维度分析 | 不同局数（阳遁1-9/阴遁1-9）下各策略表现 | 按 `dun_ju` 分组统计 |
| 节气维度分析 | 不同节气下各策略表现 | 按 `solar_term` 分组统计 |
| 时间趋势分析 | 近 N 期命中率变化趋势 | 滑动窗口计算 |
| 策略交集分析 | 多策略共同推荐的号码命中率 | 计算策略间号码交集 |
| 冷热号对比 | 推演推荐的热号 vs 冷号实际命中率 | 按号码频次分组 |

**AI 分析报告生成**：

- 基于上述维度的统计数据，自动生成文字分析报告
- 报告模板采用规则引擎 + 模板填充方式（非大模型，保证可复现性）
- 报告结构：
  1. **总体概览**：总推演期数、已开奖期数、整体命中率
  2. **策略排名**：各策略表现排序及简要点评
  3. **趋势发现**：近期命中率变化趋势及异常波动
  4. **维度交叉**：特定局数/节气下的策略表现差异
  5. **改进建议**：基于历史数据的策略优化方向
  6. **免责声明**：彩票为独立随机事件，历史统计异常不等于未来预测有效

#### 13.4 前端组件设计

**新增组件**：

| 组件 | 文件 | 说明 |
|------|------|------|
| `AIReview` | `web/src/components/AIReview.tsx` | AI 复盘主组件 |
| `ReviewDashboard` | `web/src/components/ReviewDashboard.tsx` | 复盘概览仪表盘 |
| `StrategyTrendChart` | `web/src/components/StrategyTrendChart.tsx` | 策略命中率趋势图 |
| `StrategyCompareTable` | `web/src/components/StrategyCompareTable.tsx` | 策略表现对比表 |
| `AIReviewReport` | `web/src/components/AIReviewReport.tsx` | AI 分析报告展示 |
| `ReviewDetailList` | `web/src/components/ReviewDetailList.tsx` | 逐期复盘明细列表 |

**新增 API 接口**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/review/summary` | 复盘概览数据（总期数、命中率等） |
| GET | `/api/review/strategy-stats` | 各策略统计表现 |
| GET | `/api/review/trend?range=30` | 命中率趋势数据 |
| GET | `/api/review/dimension?dim=solar_term` | 按维度（局数/节气）分组统计 |
| GET | `/api/review/detail?page=1&size=20` | 逐期复盘明细（分页） |
| GET | `/api/review/report` | AI 分析报告文本 |

#### 13.5 验收标准

1. WHEN 点击「AI 复盘」TAB，THE System SHALL 展示复盘概览仪表盘（总期数、命中率等核心指标）
2. WHEN 复盘页面加载，THE System SHALL 展示各策略命中率趋势折线图
3. WHEN 复盘页面加载，THE System SHALL 展示策略表现对比表（含排名）
4. WHEN 复盘页面加载，THE System SHALL 展示 AI 自动生成的分析报告
5. WHEN 用户切换彩种筛选，THE System SHALL 更新所有图表和数据
6. WHEN 用户切换时间范围（近30期/近50期/近100期/全部），THE System SHALL 更新趋势图和分析报告
7. WHEN 复盘明细列表滚动到底部，THE System SHALL 自动加载下一页（无限滚动或分页）
8. THE AI 分析报告 SHALL 包含总体概览、策略排名、趋势发现、维度交叉分析、改进建议、免责声明
9. THE AI 分析报告 SHALL 基于规则引擎生成，保证相同数据产生相同报告（可复现性）
10. WHEN 尚无任何推演记录，THE System SHALL 显示空状态提示「暂无推演数据，请先在时空推演页进行推演并保存」
11. THE AI 复盘 TAB 页 SHALL 的数据来源为 `reviews` 表，而非实时计算
12. WHEN 用户在归档记录卡片点击「重新复盘」，THE System SHALL 调用 `POST /api/predictions/:id/review` 接口
13. WHEN 手动复盘完成，THE System SHALL 更新 `reviews` 表对应记录，标记 `review_type` 为 `'manual'`
14. WHEN 手动复盘完成，THE AI 复盘 TAB 页 SHALL 在下次加载时反映更新后的数据

---

## 3. 数据流与系统交互

### 3.1 完整闭环流程

```
                    开奖日当天
                        │
        ┌───────────────┼───────────────┐
        ▼                               ▼
   20:00 自动推演                  21:15/21:25 开奖
        │                               │
        ▼                               ▼
   Qimen_Engine 排盘             21:35/21:45 自动下载
        │                               │
        ▼                               ▼
   5 组策略号码生成              写入 caipiao.db
        │                          (ssq / lotto 表)
        ▼                               │
   写入 auto_predictions                │
   (status='pending')                   │
        │                               │
        └───────────┬───────────────────┘
                    ▼
           关联 auto_predictions
           (status='matched')
                    │
                    ▼
           计算命中情况并生成
           复盘记录 (reviews 表)
            ├─ auto: 自动生成
            └─ manual: 用户手动触发
                    │
                    ▼
           ┌──────────────────┐
           │  前端展示更新      │
           │  - 归档记录卡片    │
           │  - AI 复盘 TAB    │
           └──────────────────┘
```

### 3.2 数据库关系图（单库统一存储）

所有表统一存放在 `caipiao.db` 中，消除了跨库查询和同步问题：

```
┌─────────────────────────────────────────────────────────┐
│                     caipiao.db                          │
│                                                         │
│  ┌──────────────┐    ┌─────────────────────┐           │
│  │     ssq      │    │  auto_predictions   │           │
│  │  - date      │    │  - draw_date        │           │
│  │  - red_1..6  │    │  - lottery_type     │           │
│  │  - blue      │    │  - strategies       │           │
│  │  - no        │    │  - status           │           │
│  └──────────────┘    └──────────┬──────────┘           │
│                                 │                      │
│  ┌──────────────┐    ┌──────────▼──────────┐           │
│  │    lotto     │    │  lottery_results    │           │
│  │  - date      │    │  (VIEW, 自动联合    │           │
│  │  - red_1..5  │    │   ssq + lotto)     │           │
│  │  - blue_1..2 │    └─────────────────────┘           │
│  │  - no        │                                       │
│  └──────────────┘                                       │
│                                                         │
│  ┌─────────────────────┐  ┌─────────────────────┐      │
│  │    predictions      │  │     feedback        │      │
│  │  (手动保存的推演)    │  │  (策略反馈)         │      │
│  └─────────────────────┘  └─────────────────────┘      │
│                                                         │
│  ┌──────────────────────────────────────────────────┐  │
│  │                   reviews                         │  │
│  │  (每期复盘记录，auto/manual，持久化命中数据)       │  │
│  │  ┌────────────────────────────────────────────┐  │  │
│  │  │ prediction_id → auto_predictions.id        │  │  │
│  │  │ strategy_hits (JSON)                       │  │  │
│  │  │ best_strategy / review_summary             │  │  │
│  │  │ review_type: 'auto' | 'manual'             │  │  │
│  │  └────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

### 3.3 关联查询逻辑（单库 JOIN，无需跨库）

```sql
-- 获取归档记录（含开奖结果和命中情况）
-- 所有表在同一数据库，直接 JOIN 即可
SELECT 
  ap.*,
  lr.draw_no AS result_draw_no,
  lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
  lr.blue, lr.blue_1, lr.blue_2
FROM auto_predictions ap
LEFT JOIN lottery_results lr 
  ON ap.draw_date = lr.draw_date 
  AND ap.lottery_type = lr.lottery_type
ORDER BY ap.draw_date DESC;
```

---

## 4. 技术实现要点

### 4.1 定时调度器设计

**技术选型**：Python `APScheduler`（Advanced Python Scheduler）

**调度配置**：

```python
from apscheduler.schedulers.background import BackgroundScheduler

scheduler = BackgroundScheduler()

# 双色球推演：每周二、四、日 20:00
scheduler.add_job(
    auto_predict_ssq,
    'cron',
    day_of_week='tue,thu,sun',
    hour=20,
    minute=0,
    id='ssq_predict'
)

# 大乐透推演：每周一、三、六 20:00
scheduler.add_job(
    auto_predict_lotto,
    'cron',
    day_of_week='mon,wed,sat',
    hour=20,
    minute=0,
    id='lotto_predict'
)

# 双色球开奖下载：每周二、四、日 21:35
scheduler.add_job(
    auto_fetch_ssq,
    'cron',
    day_of_week='tue,thu,sun',
    hour=21,
    minute=35,
    id='ssq_fetch'
)

# 大乐透开奖下载：每周一、三、六 21:45
scheduler.add_job(
    auto_fetch_lotto,
    'cron',
    day_of_week='mon,wed,sat',
    hour=21,
    minute=45,
    id='lotto_fetch'
)
```

### 4.2 命中计算算法

```python
def calculate_hits(predicted_reds: list[str], predicted_blues: list[str],
                   actual_reds: list[str], actual_blues: list[str]) -> dict:
    """计算推演号码与开奖号码的命中情况"""
    red_hits = [r for r in predicted_reds if r in actual_reds]
    blue_hits = [b for b in predicted_blues if b in actual_blues]
    return {
        "redHitCount": len(red_hits),
        "blueHitCount": len(blue_hits),
        "redHits": red_hits,
        "blueHits": blue_hits,
        "totalHitCount": len(red_hits) + len(blue_hits)
    }
```

### 4.3 AI 分析报告生成规则

采用**规则引擎 + 模板填充**方式，核心规则：

1. **策略排名规则**：按平均命中数降序排列，命中数相同则按命中率（命中数/总号码数）排序
2. **趋势判断规则**：近 10 期滑动平均 vs 全局平均，偏差超过 1 个标准差视为「显著变化」
3. **维度交叉规则**：按局数/节气分组统计，组间命中率差异超过 20% 视为「显著差异」
4. **建议生成规则**：基于排名和趋势，推荐当前表现最优的 1-2 个策略

**报告模板示例**：

```
【{时间范围}复盘总结】

1. 总体表现：共推演 {total_count} 期，已开奖 {matched_count} 期。
   红球平均命中 {avg_red_hits}/6，蓝球平均命中 {avg_blue_hits}/1。

2. 策略排名：
   {for each strategy in ranked_strategies}
   - {rank}. {strategy_name}：红球均命中 {avg_red}/6，蓝球均命中 {avg_blue}/1
   {end for}

3. 趋势发现：
   {for each trend in significant_trends}
   - {trend.description}
   {end for}
   {if no significant trends}
   - 近期各策略命中率无明显趋势性变化，表现稳定。
   {end if}

4. 维度交叉分析：
   {for each dimension in significant_dimensions}
   - {dimension.description}
   {end for}

5. 改进建议：
   {for each suggestion in suggestions}
   - {suggestion}
   {end for}

6. 免责声明：彩票为独立随机事件，历史统计异常不等于未来预测有效。
   本复盘报告仅供研究参考，不构成任何投注建议。
```

### 4.4 前端路由与 TAB 扩展

在 `App.tsx` 中新增 TAB：

```typescript
// 新增 TAB 类型
type TabType = 'predict' | 'charts' | 'archive' | 'review';

// 新增 TAB 按钮
<button onClick={() => setActiveTab('review')} 
  className={activeTab === 'review' ? 'active' : ''}>
  <Sparkles className="w-4 h-4" /> AI 复盘
</button>

// 新增条件渲染
{activeTab === 'review' && <AIReview />}
```

---

## 5. 文件变更清单

### 5.1 新增文件

| 文件 | 说明 |
|------|------|
| `analysis/auto_predict.py` | 自动推演模块（定时触发、排盘、策略生成、归档） |
| `analysis/auto_fetch.py` | 自动下载开奖号码模块（定时触发、爬虫调用、去重） |
| `analysis/match_engine.py` | 推演-开奖关联、命中计算、复盘记录生成（auto + manual） |
| `analysis/review_analyzer.py` | AI 复盘分析引擎（基于 `reviews` 表聚合统计、报告生成） |
| `web/src/components/AIReview.tsx` | AI 复盘主组件 |
| `web/src/components/ReviewDashboard.tsx` | 复盘概览仪表盘 |
| `web/src/components/StrategyTrendChart.tsx` | 策略命中率趋势图 |
| `web/src/components/StrategyCompareTable.tsx` | 策略表现对比表 |
| `web/src/components/AIReviewReport.tsx` | AI 分析报告展示 |
| `web/src/components/ReviewDetailList.tsx` | 逐期复盘明细列表 |

### 5.2 修改文件

| 文件 | 变更内容 |
|------|----------|
| `main.py` | 新增 `--auto` 模式启动定时调度器；新增 `--fetch` CLI 参数 |
| `web/src/App.tsx` | 新增「AI 复盘」TAB；扩展 `TabType` 类型 |
| `web/src/types.ts` | 新增 `SavedPredictionWithResult`、`ReviewSummary`、`StrategyStats` 等类型 |
| `web/src/components/SavedPredictions.tsx` | 卡片增强：展示开奖号码、命中情况 |
| `web/server.ts` | 新增复盘相关 API 路由；增强 `/api/predictions` 返回开奖关联数据；数据库连接改为指向 `caipiao.db`（统一数据库） |
| `web/db.ts` | 新增 `auto_predictions` 表、`reviews` 表、`lottery_results` 视图初始化；数据库连接改为指向 `caipiao.db`（统一数据库） |

### 5.3 数据库变更

| 数据库 | 变更 |
|--------|------|
| `caipiao.db` | 新增 `auto_predictions` 表 |
| `caipiao.db` | 新增 `reviews` 表（每期复盘记录持久化） |
| `caipiao.db` | 新增 `lottery_results` 视图（VIEW） |
| `caipiao.db` | 将现有 `predictions`、`feedback` 表从 `predictions.db` 迁移至 `caipiao.db`（若原 `predictions.db` 存在数据，需执行迁移脚本） |

---

## 6. 验收测试场景

### 6.1 自动推演场景

| 场景 | 预期结果 |
|------|----------|
| 周二 20:00 系统运行中 | 自动对双色球执行推演，写入 `auto_predictions`，status='pending' |
| 周三 20:00 系统运行中 | 自动对大乐透执行推演，写入 `auto_predictions`，status='pending' |
| 周五 20:00 系统运行中 | 无彩种开奖，不执行推演 |
| 同一天重复触发推演 | 幂等跳过，不产生重复记录 |
| 推演时历法库异常 | 记录错误日志，不影响系统运行 |

### 6.2 自动下载场景

| 场景 | 预期结果 |
|------|----------|
| 周二 21:35 系统运行中 | 自动下载双色球开奖号码，写入 `caipiao.db` 和 `lottery_results` |
| 下载成功且存在 pending 推演 | 自动关联，status 更新为 'matched'，计算命中情况 |
| 下载成功但无 pending 推演 | 仅写入开奖数据，不关联 |
| 下载失败（网络异常） | 5 分钟后重试，最多 3 次 |
| 3 次重试均失败 | 记录错误日志，放弃本次下载 |
| 期号已存在 | 跳过写入（去重） |

### 6.3 归档记录增强场景

| 场景 | 预期结果 |
|------|----------|
| 查看已关联开奖结果的推演卡片 | 显示开奖号码、命中数量和命中号码 |
| 查看尚未开奖的推演卡片 | 显示「等待开奖」状态 |
| 双击展开推演详情 | 展示全部 5 组策略各自的命中情况 |
| 筛选彩种 | 仅显示对应彩种的归档记录 |

### 6.4 AI 复盘场景

| 场景 | 预期结果 |
|------|----------|
| 首次进入 AI 复盘页 | 展示概览仪表盘、趋势图、对比表、AI 报告 |
| 切换彩种筛选为「双色球」 | 所有图表和数据仅展示双色球 |
| 切换时间范围为「近 50 期」 | 趋势图和报告基于近 50 期数据重新生成 |
| 滚动复盘明细列表 | 自动加载下一页数据 |
| 尚无任何推演记录 | 显示空状态提示 |
| 两次请求相同参数的报告 | 返回完全相同的报告文本（可复现性） |

---

## 7. 非功能性需求

### 7.1 性能要求

| 指标 | 要求 |
|------|------|
| 单次自动推演耗时 | < 10 秒 |
| 单次开奖下载耗时 | < 15 秒（含网络请求） |
| 命中计算耗时 | < 1 秒（单期） |
| AI 报告生成耗时 | < 3 秒（基于 100 期数据） |
| 复盘页面首屏加载 | < 2 秒 |
| 复盘明细列表分页加载 | < 500ms / 页 |

### 7.2 可靠性要求

- 定时调度器异常不影响已归档数据
- 下载失败不影响后续日期的下载任务
- 关联失败不阻塞开奖数据写入
- 所有自动任务异常均记录日志，支持人工排查

### 7.3 兼容性要求

- `auto_predictions` 表结构与现有 `predictions` 表兼容
- 新增 API 不影响现有 API 的响应格式
- 前端新增 TAB 不影响现有 3 个 TAB 的功能
- 现有手动保存的推演记录不受影响
- `predictions.db` 中的历史数据需迁移至 `caipiao.db`，迁移后 `predictions.db` 可废弃

---

## 8. 实现优先级

| 优先级 | 需求 | 说明 |
|--------|------|------|
| P0 | 需求 11：自动下载开奖号码 | 数据基础，其他需求依赖开奖数据 |
| P0 | 需求 12：推演-开奖关联 | 核心闭环，归档卡片增强 |
| P1 | 需求 10：自动推演归档 | 自动化推演，减少手动操作 |
| P1 | 需求 13：AI 复盘 TAB | 复盘分析，提升系统价值 |

> **建议**：P0 需求优先实现，打通「下载→关联→展示」链路；P1 需求在此基础上实现自动化和复盘分析。

---

## 9. 风险与注意事项

1. **爬虫稳定性**：现有爬虫（`Crawlers/`）依赖第三方网站，网站改版可能导致爬虫失效，需定期验证
2. **定时调度器可靠性**：APScheduler 在进程重启后需重新注册任务，建议在 `main.py` 启动时统一注册
3. **时区一致性**：所有定时任务使用北京时间（UTC+8），避免时区混乱
4. **数据一致性**：单库存储消除了跨库同步问题，所有表通过外键/VIEW 直接关联，保证数据一致性
5. **科学声明**：AI 复盘报告中必须包含免责声明，强调彩票的随机性和本系统的实验性质
6. **命中率解读**：双色球红球 6/33 的随机期望命中约 1.09 个（6×6/33），任何策略的平均命中数需与此基线对比才有意义

---

> **关联文档**：
> - 原始需求：`.kiro/specs/qimen-statistics-backend/requirements.md`
> - 技术设计：`.kiro/specs/qimen-statistics-backend/design.md`
> - 系统架构：`docs/qimen_statistics_architecture.md`
> - 项目现状：`docs/project_status.md`