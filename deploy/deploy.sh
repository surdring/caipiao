#!/bin/bash
# 奇门遁甲彩票统计系统部署脚本
# 使用方法: ./deploy.sh [install|update|start|stop|status]

set -e

PROJECT_DIR="/home/zhengxueen/workspace/caipiao"
VENV_DIR="$PROJECT_DIR/.venv"
WEB_DIR="$PROJECT_DIR/web"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查虚拟环境
check_venv() {
    if [ ! -d "$VENV_DIR" ]; then
        log_info "创建 Python 虚拟环境..."
        python3 -m venv "$VENV_DIR"
        source "$VENV_DIR/bin/activate"
        pip install --upgrade pip
        pip install -r "$PROJECT_DIR/requirements.txt"
    else
        log_info "虚拟环境已存在"
    fi
}

# 安装后端依赖
install_backend() {
    log_info "安装后端依赖..."
    source "$VENV_DIR/bin/activate"
    pip install -r "$PROJECT_DIR/requirements.txt"
    log_info "后端依赖安装完成"
}

# 构建前端
build_frontend() {
    log_info "构建前端..."
    cd "$WEB_DIR"

    # 检查 node_modules
    if [ ! -d "node_modules" ]; then
        log_info "安装前端依赖..."
        npm install
    fi

    # 设置生产环境变量
    export NODE_ENV=production
    export PYTHON_API_URL="http://127.0.0.1:5001"

    # 构建
    npm run build
    log_info "前端构建完成: $WEB_DIR/dist"
}

# 安装 Systemd 服务（仅后端）
install_systemd() {
    log_info "安装后端 Systemd 服务..."
    sudo cp "$PROJECT_DIR/deploy/systemd/caipiao-backend.service" /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable caipiao-backend
    log_info "后端 Systemd 服务已启用"
}

# 安装 Nginx 配置（宝塔面板路径）
install_nginx() {
    log_info "安装 Nginx 配置..."

    if ! command -v nginx &> /dev/null; then
        log_warn "Nginx 未安装，正在安装..."
        sudo apt update
        sudo apt install -y nginx
    fi

    sudo cp "$PROJECT_DIR/deploy/nginx/caipiao.conf" /www/server/panel/vhost/nginx/caipiao.conf

    # 测试配置
    sudo nginx -t

    log_info "Nginx 配置安装完成"
}

# 启动服务
start_services() {
    log_info "启动后端服务..."
    sudo systemctl start caipiao-backend

    log_info "重载 Nginx..."
    sudo nginx -s reload

    log_info "服务已启动"
    status
}

# 停止服务
stop_services() {
    log_info "停止服务..."
    sudo systemctl stop caipiao-backend 2>/dev/null || true
    log_info "服务已停止"
}

# 查看状态
status() {
    echo ""
    echo "========== 服务状态 =========="
    echo ""
    echo "--- 后端服务 (FastAPI) ---"
    sudo systemctl status caipiao-backend --no-pager 2>/dev/null || log_warn "后端服务未安装"
    echo ""
    echo "--- Nginx ---"
    sudo systemctl status nginx --no-pager 2>/dev/null || log_warn "Nginx 未运行"
    echo ""
    echo "--- 端口监听 ---"
    ss -tlnp | grep -E ':(8002|5001)\s' || log_warn "无相关端口监听"
    echo ""
}

# 完整安装
install() {
    log_info "开始完整部署..."
    check_venv
    install_backend
    build_frontend
    install_systemd
    install_nginx
    start_services
    log_info "部署完成！"
    log_info "访问地址: http://$(hostname -I | awk '{print $1}'):8002"
}

# 更新部署
update() {
    log_info "开始更新部署..."
    stop_services
    install_backend
    build_frontend
    start_services
    log_info "更新完成！"
}

# 主入口
case "$1" in
    install)
        install
        ;;
    update)
        update
        ;;
    start)
        start_services
        ;;
    stop)
        stop_services
        ;;
    status)
        status
        ;;
    *)
        echo "使用方法: $0 {install|update|start|stop|status}"
        echo ""
        echo "  install  - 完整安装部署"
        echo "  update   - 更新代码并重启服务"
        echo "  start    - 启动服务"
        echo "  stop     - 停止服务"
        echo "  status   - 查看服务状态"
        exit 1
        ;;
esac