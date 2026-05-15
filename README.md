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
cd /home/zhengxueen/workspace/caipiao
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
uvicorn api.app:app --host 0.0.0.0 --port 5001 --reload
```

后端启动后监听 `http://localhost:5001`，提供排盘、统计、历史数据等 API。

### 启动前端（Express + React）

```bash
cd web
npm run dev
```

前端启动后访问 `http://localhost:5174`，Express 代理层自动将 `/api/qimen/*`、`/api/history/*` 等请求转发至 Python 后端。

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

---

## 前端技术详情

### 技术栈

- **前端**: React 19 + TypeScript + TailwindCSS v4 + Recharts + Framer Motion + Lucide Icons
- **后端**: Express（代理层 + SQLite3 归档）+ Python FastAPI（排盘/统计引擎）
- **构建**: Vite 6 + tsx

### 功能模块

| Tab | 功能 | 说明 |
|-----|------|------|
| 时空推演 | 奇门排盘 + 5组参考号码 | 选择日期和彩种，展示九宫排盘、卡方检验结果、多维策略号码 |
| 走势统计 | 历史出号频次柱状图 | 支持双色球/大乐透切换，近30/50/100期范围 |
| 归档记录 | 已保存的推演记录 | 按彩种筛选，展示排盘摘要和综合策略号码 |

### API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/qimen/deduce` | 奇门排盘 + 策略号码生成 |
| POST | `/api/predictions/save` | 保存推演结果 |
| GET | `/api/predictions` | 获取已保存记录列表 |
| POST | `/api/predictions/feedback` | 策略反馈（有用/无用） |
| GET | `/api/history?type=ssq&range=30` | 历史出号频次数据 |

### 前端运行

```bash
cd web

# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 构建生产版本
npm run build

# 类型检查
npm run lint
```

> 推演、历史频次、统计查询通过 Express 代理转发至 Python FastAPI 后端（`api/app.py`），归档功能（`predictions/*`）由 Express + SQLite3 本地处理。

---

## 部署指南

### 端口配置

| 服务 | 端口 | 说明 |
|------|------|------|
| 后端 FastAPI | 5001 | uvicorn 运行（仅本地监听） |
| Nginx | 8002 | 生产环境反向代理 |
| 前端开发服务器 | 5174 | Vite/Express 开发模式 |

### 快速部署

#### 一键部署

```bash
cd /home/zhengxueen/workspace/caipiao
./deploy/deploy.sh install
```

#### 分步操作

```bash
# 查看状态
./deploy/deploy.sh status

# 更新部署
./deploy/deploy.sh update

# 启动服务
./deploy/deploy.sh start

# 停止服务
./deploy/deploy.sh stop
```

### 手动部署步骤

#### 1. 后端部署

```bash
# 进入项目目录
cd /home/zhengxueen/workspace/caipiao

# 创建并激活虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 启动后端（开发模式）
uvicorn api.app:app --host 0.0.0.0 --port 5001 --reload

# 或使用 systemd 服务（生产模式）
sudo systemctl start caipiao-backend
```

#### 2. 前端构建

```bash
# 进入前端目录
cd /home/zhengxueen/workspace/caipiao/web

# 安装依赖
npm install

# 生产构建
npm run build
# 产物位于 web/dist/
```

> 生产环境前端由 Nginx 直接托管静态文件，无需运行 `npm run dev` 或前端 systemd 服务。

#### 3. Nginx 配置（宝塔面板）

```bash
# 复制配置文件到宝塔站点目录
sudo cp deploy/nginx/caipiao.conf /www/server/panel/vhost/nginx/caipiao.conf

# 测试配置
sudo nginx -t

# 重载 Nginx
sudo nginx -s reload
```

#### 4. Systemd 服务

复制后端系统级服务文件：

```bash
sudo cp deploy/systemd/caipiao-backend.service /etc/systemd/system/
```

后端服务配置 (`deploy/systemd/caipiao-backend.service`)：

```ini
[Unit]
Description=奇门遁甲彩票统计系统 - FastAPI 后端服务
After=network.target

[Service]
Type=simple
User=zhengxueen
Group=zhengxueen
WorkingDirectory=/home/zhengxueen/workspace/caipiao
ExecStart=/home/zhengxueen/workspace/caipiao/.venv/bin/uvicorn api.app:app --host 127.0.0.1 --port 5001
Environment="PYTHONUNBUFFERED=1"
Environment="PYTHONDONTWRITEBYTECODE=1"
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=caipiao-backend

[Install]
WantedBy=multi-user.target
```

> 生产环境前端由 Nginx 直接托管静态文件，无需运行前端 systemd 服务。

#### 5. HTTPS 配置（推荐）

使用 Let's Encrypt 免费证书：

```bash
# 安装 certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书（替换 your-domain.com）
sudo certbot --nginx -d your-domain.com

# 自动续期测试
sudo certbot renew --dry-run
```

### 部署目录结构

```
deploy/
├── deploy.sh                 # 部署脚本
├── README.md                 # 本文档
├── nginx/
│   └── caipiao.conf         # Nginx 配置
└── systemd/
    └── caipiao-backend.service  # 后端 Systemd 服务配置
```

### Systemd 管理命令

```bash
# 重新加载配置
sudo systemctl daemon-reload

# 启动服务
sudo systemctl start caipiao-backend

# 开机自启
sudo systemctl enable caipiao-backend

# 查看状态
sudo systemctl status caipiao-backend

# 查看日志
sudo journalctl -u caipiao-backend -f
```

### 常见问题

#### Q: 后端服务启动失败

```bash
# 查看日志
sudo journalctl -u caipiao-backend -f

# 检查端口占用
ss -tlnp | grep 5001
```

#### Q: Nginx 502 错误

检查后端服务是否运行：
```bash
curl http://127.0.0.1:5001/health
```

#### Q: 前端无法访问 API

检查 CORS 配置和 Nginx 代理设置。

---

**注意**：前端开发模式（npm run dev）不适合生产环境，生产环境应构建静态文件后使用 nginx 等 Web 服务器托管。
