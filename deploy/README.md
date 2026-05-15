# 奇门遁甲彩票统计系统 - 部署指南

## 端口配置

| 服务 | 端口 | 说明 |
|------|------|------|
| 后端 FastAPI | 5001 | uvicorn 运行（仅本地监听） |
| Nginx | 8002 | 生产环境反向代理 |
| 前端开发服务器 | 5174 | Vite/Express 开发模式 |

## 快速部署

### 一键部署

```bash
cd /home/zhengxueen/workspace/caipiao
./deploy/deploy.sh install
```

### 分步操作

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

## 手动部署步骤

### 1. 后端部署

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

### 2. 前端构建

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

### 3. Nginx 配置（宝塔面板）

```bash
# 复制配置文件到宝塔站点目录
sudo cp deploy/nginx/caipiao.conf /www/server/panel/vhost/nginx/caipiao.conf

# 测试配置
sudo nginx -t

# 重载 Nginx
sudo nginx -s reload
```

### 4. Systemd 服务（仅后端）

```bash
# 复制服务文件
sudo cp deploy/systemd/caipiao-backend.service /etc/systemd/system/

# 重载 systemd
sudo systemctl daemon-reload

# 启用并启动服务
sudo systemctl enable caipiao-backend
sudo systemctl start caipiao-backend

# 查看状态
sudo systemctl status caipiao-backend
```

## 路径对比

| 项目 | 标准 Nginx | 宝塔面板 Nginx（本系统使用） |
|------|-----------|---------------------------|
| 主配置文件 | `/etc/nginx/nginx.conf` | `/www/server/nginx/conf/nginx.conf` |
| 站点配置目录 | `/etc/nginx/conf.d/` | `/www/server/panel/vhost/nginx/` |
| 错误日志 | `/var/log/nginx/error.log` | `/www/server/nginx/logs/error.log` |
| Nginx 二进制 | `/usr/sbin/nginx` | `/usr/bin/nginx` |

## HTTPS 配置（推荐）

使用 Let's Encrypt 免费证书：

```bash
# 安装 certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书（替换 your-domain.com）
sudo certbot --nginx -d your-domain.com

# 自动续期测试
sudo certbot renew --dry-run
```

## 目录结构

```
deploy/
├── deploy.sh                 # 部署脚本
├── README.md                 # 本文档
├── nginx/
│   └── caipiao.conf         # Nginx 配置
└── systemd/
    └── caipiao-backend.service  # 后端 Systemd 服务配置
```

## 管理命令

```bash
# 后端服务
sudo systemctl start caipiao-backend
sudo systemctl stop caipiao-backend
sudo systemctl restart caipiao-backend
sudo systemctl enable caipiao-backend
sudo systemctl status caipiao-backend

# Nginx
sudo nginx -s reload
sudo systemctl restart nginx

# 查看日志
sudo journalctl -u caipiao-backend -f
```

## 常见问题

### Q: 后端服务启动失败

```bash
# 查看日志
sudo journalctl -u caipiao-backend -f

# 检查端口占用
ss -tlnp | grep 5001
```

### Q: Nginx 502 错误

检查后端服务是否运行：
```bash
curl http://127.0.0.1:5001/health
```

### Q: 前端无法访问 API

检查 Nginx 代理配置是否正确，确保 `proxy_pass` 指向 `http://127.0.0.1:5001`。

## 开发环境

开发时分别启动前端和后端：

```bash
# 终端1 - 后端
cd /home/zhengxueen/workspace/caipiao
source .venv/bin/activate
uvicorn api.app:app --host 0.0.0.0 --port 5001 --reload

# 终端2 - 前端
cd /home/zhengxueen/workspace/caipiao/web
npm run dev
```

访问：http://localhost:5174