# 奇门遁甲彩票号码分布统计验证系统

以科学统计方法验证奇门遁甲时空标签与彩票号码分布之间的相关性，将传统术数量化为可检验、可复现、可证伪的数据分析实验。

## 项目结构

```
caipiao/
├── api/                         # Python FastAPI 后端（排盘/统计引擎）
│   ├── app.py                   # FastAPI 应用入口
│   ├── data_sync.py             # 推演前数据同步模块
│   └── routes/                  # API 路由（qimen/history/statistics）
├── analysis/                    # 统计分析模块
├── config/                      # 配置管理
├── Crawlers/                    # 数据爬虫
├── qimen/                       # 奇门排盘引擎
├── tyme4py-master/              # 历法计算库
├── utils/                       # 工具模块（数据库/日志）
├── visualization/               # 可视化图表
├── web/                         # React 前端（Express 代理层）
├── main.py                      # Python CLI 主入口
├── caipiao.db                   # SQLite 数据库
└── docs/                        # 项目文档
```

## 环境要求

- Python 3.12+
- Node.js >= 18
- 数据库：SQLite（Python 内置，无需额外安装）

## 虚拟环境激活

### Windows (PowerShell)

```powershell
cd C:\workspace\caipiao
.\.venv\Scripts\Activate.ps1
```

### Linux / macOS

```bash
cd /home/surdring/workspace/caipiao
source .venv/bin/activate
```

### 安装依赖

**Python 后端**（虚拟环境激活后）：

```bash
pip install -r requirements.txt
```

**前端**（无需虚拟环境）：

```bash
cd web
npm install
```

## 数据初始化

首次使用需执行初始化，加载全部历史开奖数据、生成奇门排盘标签、建立统计基线：

```bash
# 激活虚拟环境后执行
python main.py --init
```

## 启动服务

前后端需分别启动，**先启动后端再启动前端**。

### 启动 Python 后端（FastAPI）

```bash
# 激活虚拟环境后执行
uvicorn api.app:app --host 0.0.0.0 --port 5000 --reload
```

后端启动后监听 `http://localhost:5000`，提供排盘、统计、历史数据等 API。

### 启动前端（Express + React）

```bash
cd web
npm run dev
```

前端启动后访问 `http://localhost:3000`，Express 代理层自动将 `/api/qimen/*`、`/api/history/*` 等请求转发至 Python 后端。

> 若 Python 后端未启动，前端代理将返回 502 错误。

## CLI 运行模式

除 Web 服务外，还支持命令行直接运行：

| 模式 | 命令 | 说明 |
|------|------|------|
| 初始化 | `python main.py --init` | 全量加载历史数据 + 排盘 + 统计基线 |
| 每日触发 | `python main.py --daily --lottery ssq` | 增量更新当日数据 + 生成参考号码 |
| 单次查询 | `python main.py --query --date 2026-04-21 --lottery ssq` | 指定日期排盘 + 策略号码 |

## 数据表结构

数据表会在首次运行时自动创建，无需手动导入 SQL 文件。

### 双色球表 (ssq)

| 字段 | 类型 | 说明 |
|------|------|------|
| red_1 ~ red_6 | TEXT | 红球号码1-6 |
| blue | TEXT | 蓝球号码 |
| no | TEXT | 期号 |
| date | TEXT | 开奖日期 |

### 大乐透表 (lotto)

| 字段 | 类型 | 说明 |
|------|------|------|
| red_1 ~ red_5 | TEXT | 前区号码1-5 |
| blue_1, blue_2 | TEXT | 后区号码1-2 |
| lotteryDrawNum | TEXT | 期号 |
| lotteryDrawTime | TEXT | 开奖日期 |

## 注意事项

1. 数据库文件 `caipiao.db` 会自动创建在项目根目录
2. 爬取过程中请保持网络连接稳定
3. 建议在虚拟环境中运行 Python，避免污染系统环境
4. 如需查看数据库内容，可使用 [DB Browser for SQLite](https://sqlitebrowser.org/) 等工具

## 免责声明

本项目仅供统计研究和技术探索，不构成任何投注建议。彩票开奖为独立随机事件，历史统计规律不等于未来预测有效。
