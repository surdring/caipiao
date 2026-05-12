# 奇门遁甲彩票号码分布统计验证系统 - 项目现状文档

**版本**: 1.0  
**更新日期**: 2026-04-20  
**状态**: 前端开发完成 / 后端引擎待实现

---

## 1. 项目概述

本项目是一个基于奇门遁甲排盘体系，对双色球和大乐透历史开奖数据进行统计学验证实验的系统。项目采用**前后端分离架构**，前端负责可视化展示，后端负责奇门排盘计算与统计分析。

---

## 2. 当前开发状态总览

| 模块 | 状态 | 完成度 | 说明 |
|------|------|--------|------|
| 需求分析 | ✅ 完成 | 100% | 已产出完整需求文档 |
| 架构设计 | ✅ 完成 | 100% | 技术架构文档已定稿 |
| Web前端 | ✅ 完成 | ~90% | UI/UX开发完成，使用Mock数据 |
| Python排盘引擎 | ⏳ 未开始 | 0% | 核心算法待实现 |
| 数据统计分析 | ⏳ 未开始 | 0% | 依赖排盘引擎 |
| 爬虫数据层 | ✅ 已有基础 | 70% | 双色球/大乐透爬虫已存在 |
| 前后端联调 | ⏳ 未开始 | 0% | 需等Python后端完成 |

---

## 3. 前端项目 (web/)

### 3.1 技术栈
- **框架**: React 19 + TypeScript
- **构建**: Vite 6 + tsx
- **样式**: TailwindCSS v4
- **动画**: Framer Motion
- **图标**: Lucide React
- **图表**: Recharts
- **后端服务**: Express + SQLite3

### 3.2 目录结构
```
web/
├── src/
│   ├── App.tsx              # 主应用组件
│   ├── main.tsx             # 入口文件
│   ├── types.ts             # TypeScript类型定义
│   ├── index.css            # 全局样式 (中式风格)
│   └── components/
│       ├── QimenGrid.tsx    # 九宫排盘展示
│       ├── Strategies.tsx   # 5组策略号码展示
│       ├── HistoryChart.tsx # 历史频次柱状图
│       └── SavedPredictions.tsx # 归档记录列表
├── server.ts                # Express后端服务
├── db.ts                    # SQLite数据库操作
├── package.json             # 依赖配置
└── README.md                # 前端项目说明
```

### 3.3 已实现功能

#### UI界面
- **时空推演 Tab**: 日期选择器、彩种切换(双色球/大乐透)、起局推演按钮
- **九宫排盘展示**: 可点击交互的九宫格，展示神盘/天盘/人盘/地盘
- **统计检验结果**: 显示Bonferroni P值、Cramér's V效应量、科学结论
- **多维策略建议**: 5组策略号码展示，支持展开/收起详解、点赞/点踩反馈
- **走势统计 Tab**: 历史出号频次柱状图，支持30/50/100期范围切换
- **归档记录 Tab**: 已保存推演记录的列表展示，支持彩种筛选

#### API接口 (当前使用Mock数据)
| 接口 | 方法 | 状态 |
|------|------|------|
| `/api/qimen/推演` | POST | Mock实现，基于日期seed的伪随机排盘 |
| `/api/predictions/save` | POST | SQLite持久化已就绪 |
| `/api/predictions` | GET | SQLite查询已就绪 |
| `/api/predictions/feedback` | POST | SQLite反馈记录已就绪 |
| `/api/history` | GET | Mock实现，模拟频次数据 |

### 3.4 视觉设计规范
- **主题风格**: 中式古典风格，宣纸质感
- **配色方案**:
  - Base: `#FDFBF7` (宣纸白)
  - Paper: `#FCFAF2` (淡黄纸)
  - Accent: `#C48D3C` (古铜金)
  - Heading: `#5C4724` (墨褐)
  - Body: `#7A623A` (棕褐)
- **字体**: Noto Serif SC (宋体风格)

### 3.5 当前限制
> ⚠️ **重要**: 当前后端排盘和统计模块使用 **Mock 数据**（基于日期seed的伪随机），待 Python 后端（`main.py`）完成后将替换为真实计算接口。

---

## 4. Python后端 (待开发)

### 4.1 已存在资产
| 资产 | 路径 | 说明 |
|------|------|------|
| 双色球爬虫 | `Crawlers/Two_color_ball.py` | 可爬取中彩网双色球数据 |
| 大乐透爬虫 | `Crawlers/Lotto.py` | 可爬取大乐透数据 |
| 历法库 | `tyme4py-master/` | tyme4py库，用于公历→干支→节气转换 |
| 数据库 | `caipiao.db` | SQLite数据库，含ssq/lotto表 |

### 4.2 数据库现状
**双色球表 `ssq`** (3180+条记录):
- 字段: `red_1`~`red_6`, `blue`, `no`, `date`

**大乐透表 `lotto`** (2859+条记录):
- 字段: `red_1`~`red_5`, `blue_1`, `blue_2`, `lotteryDrawNum`, `lotteryDrawTime`

### 4.3 待实现模块 (根据需求文档)

根据 `qimen_statistics_requirements.md`，需创建以下目录结构：

```
caipiao/
├── qimen/                       # 奇门排盘引擎 [待创建]
│   ├── __init__.py
│   ├── solar_term_dunner.py     # 节气定局模块
│   ├── earth_plate.py           # 地盘三奇六仪
│   ├── xun_shou.py              # 旬首计算
│   ├── star_plate.py            # 天盘九星
│   ├── door_plate.py            # 人盘八门
│   ├── god_plate.py             # 神盘八神
│   └── qimen_engine.py          # 综合排盘接口
├── analysis/                    # 统计分析 [待创建]
│   ├── __init__.py
│   ├── data_loader.py           # 开奖记录读取
│   ├── label_generator.py       # 排盘标签生成
│   ├── mapping.py               # 号码映射
│   ├── chi_square.py            # 卡方检验
│   ├── z_score.py               # Z-Score异常检测
│   ├── frequency.py             # 频次统计
│   ├── number_generator.py      # 参考号码生成
│   └── report.py                # 报告生成
├── visualization/               # 可视化 [待创建]
│   └── charts.py
├── tests/                       # 测试 [待创建]
│   ├── test_qimen_engine.py
│   └── test_cases.py
└── main.py                      # 主入口 [待创建]
```

### 4.4 核心算法需求
1. **节气定局**: 根据日期确定阴阳遁类型和局数(1-9)
2. **地盘排布**: 三奇六仪在九宫排列(阳遁顺布/阴遁逆布)
3. **天盘九星**: 值符星定位，阳遁顺飞/阴遁逆飞
4. **人盘八门**: 值使门定位，阳遁顺行/阴遁逆行
5. **神盘八神**: 阳遁/阴遁不同顺序排列
6. **旬首计算**: 根据时干支推算六甲旬首

### 4.5 运行模式设计 (待实现)
- **初始化模式**: `python main.py --init` - 全量历史数据处理
- **每日触发**: `python main.py --daily --lottery ssq` - 增量更新
- **单次查询**: `python main.py --query --date 2026-04-21` - 指定日期推演

---

## 5. 文档资产

| 文档 | 路径 | 状态 | 说明 |
|------|------|------|------|
| 架构文档 | `docs/qimen_statistics_architecture.md` | ✅ 完成 | 系统架构、核心算法、统计设计 |
| 需求文档 | `docs/qimen_statistics_requirements.md` | ✅ 完成 | 功能需求、交付物、验收标准 |
| 项目现状 | `docs/project_status.md` | ✅ 本文档 | 当前进度汇总 |
| UI设计规范 | `docs/UI视觉设计规范.md` | ⏳ 未创建 | 可后续补充 |

---

## 6. 阻塞点与下一步行动

### 6.1 当前阻塞点
1. **Python排盘引擎尚未实现** - 前端无法获取真实排盘数据
2. **统计分析模块依赖排盘引擎** - 卡方检验、Z-Score等无法计算
3. **前后端API对接未完成** - 需定义真实API响应格式

### 6.2 推荐的下一步行动

#### 优先级1: 排盘引擎核心 (Phase 1)
- [ ] 实现 `qimen/solar_term_dunner.py` - 节气定局模块
- [ ] 实现 `qimen/earth_plate.py` - 地盘三奇六仪
- [ ] 实现 `qimen/xun_shou.py` - 旬首计算
- [ ] 实现 `qimen/star_plate.py` - 天盘九星
- [ ] 实现 `qimen/door_plate.py` - 人盘八门
- [ ] 实现 `qimen/god_plate.py` - 神盘八神
- [ ] 实现 `qimen/qimen_engine.py` - 综合排盘接口
- [ ] 编写测试用例验证排盘准确性

#### 优先级2: 数据关联 (Phase 2)
- [ ] 实现 `analysis/data_loader.py` - 读取开奖记录
- [ ] 实现 `analysis/label_generator.py` - 为历史数据生成排盘标签
- [ ] 创建 `qimen_labels` 数据表
- [ ] 实现全量历史数据排盘(3180+2859条)

#### 优先级3: 统计分析 (Phase 3)
- [ ] 实现 `analysis/chi_square.py` - 卡方检验
- [ ] 实现 `analysis/z_score.py` - 异常检测
- [ ] 实现 `analysis/frequency.py` - 频次统计
- [ ] 实现 Bonferroni 多重比较校正

#### 优先级4: 号码生成与报告 (Phase 4-5)
- [ ] 实现 `analysis/number_generator.py` - 5组策略号码生成
- [ ] 实现 `analysis/report.py` - Markdown报告生成
- [ ] 实现 `main.py` - 主入口与运行模式

#### 优先级5: 前后端联调
- [ ] 替换 `web/server.ts` 中的Mock实现
- [ ] 统一API响应格式
- [ ] 端到端测试验证

---

## 7. 技术依赖检查

| 依赖 | 前端状态 | Python状态 | 说明 |
|------|----------|------------|------|
| React 19 | ✅ 已安装 | - | 前端框架 |
| TailwindCSS v4 | ✅ 已安装 | - | 样式系统 |
| Framer Motion | ✅ 已安装 | - | 动画库 |
| Recharts | ✅ 已安装 | - | 图表库 |
| SQLite3 | ✅ 已安装 | ✅ Python内置 | 数据库 |
| tyme4py | - | ✅ 本地可用 | 历法计算 |
| scipy | - | ⏳ 需安装 | 统计检验 |
| matplotlib | - | ⏳ 需安装 | 可视化 |
| numpy | - | ⏳ 需安装 | 数值计算 |

---

## 8. 项目里程碑回顾

| 里程碑 | 计划日期 | 实际状态 |
|--------|----------|----------|
| 需求分析完成 | 2026-04-20 | ✅ 已完成 |
| 架构设计完成 | 2026-04-20 | ✅ 已完成 |
| 前端原型完成 | 2026-04-20 | ✅ 已完成 |
| 排盘引擎完成 | 待定 | ⏳ 未开始 |
| 统计分析完成 | 待定 | ⏳ 未开始 |
| 系统联调完成 | 待定 | ⏳ 未开始 |

---

## 9. 附录

### 9.1 相关文档索引
- `docs/qimen_statistics_architecture.md` - 技术架构
- `docs/qimen_statistics_requirements.md` - 详细需求
- `web/README.md` - 前端项目说明
- `Crawlers/` - 爬虫代码

### 9.2 验收标准参考 (来自需求文档)
| 编号 | 验收项 | 当前状态 |
|------|--------|----------|
| AC-1 | 排盘准确性 | ⏳ 待实现 |
| AC-2 | 数据完整性 | ⏳ 待实现 |
| AC-3 | 卡方检验正确性 | ⏳ 待实现 |
| AC-4 | Bonferroni校正 | ⏳ 待实现 |
| AC-5 | 可视化输出 | ✅ 前端已完成 |
| AC-6 | 报告输出 | ⏳ 待实现 |
| AC-7 | 主入口运行 | ⏳ 待实现 |
| AC-8 | 性能要求 | ⏳ 待验证 |
| AC-9 | 增量更新 | ⏳ 待实现 |
| AC-10 | 参考号码输出 | ⏳ 待实现 |
| AC-11 | 免责声明 | ✅ 前端已展示 |
| AC-12 | 双彩种独立统计 | ⏳ 待实现 |

---

**总结**: 本项目前端开发工作已基本完成，具备完整的用户界面和交互体验。核心工作集中在Python后端的奇门排盘引擎和统计分析模块实现。建议按Phase 1→5的顺序逐步开发，优先保证排盘算法的准确性（通过权威软件验证），再推进统计分析和号码生成模块。
