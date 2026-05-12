#!/bin/bash

# ============================================
# 重置机器码脚本
# 适用于 Linux 系统
# ============================================

set -e  # 遇到错误立即退出

echo "============================================"
echo "  机器码重置工具"
echo "============================================"
echo ""

# 检查是否为 root 用户
if [ "$EUID" -ne 0 ]; then 
    echo "请使用 sudo 运行此脚本"
    echo "示例: sudo $0"
    exit 1
fi

# 确认操作
read -p "确定要重置机器码吗？这会修改 /etc/machine-id (y/n): " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "操作已取消"
    exit 0
fi

MACHINE_ID_FILE="/etc/machine-id"
BACKUP_FILE="/etc/machine-id.bak.$(date +%Y%m%d_%H%M%S)"

echo ""
echo "步骤 1/4: 备份原机器码..."
if [ -f "$MACHINE_ID_FILE" ]; then
    cp "$MACHINE_ID_FILE" "$BACKUP_FILE"
    echo "✓ 备份已保存到: $BACKUP_FILE"
else
    echo "⚠ 未找到原机器码文件，跳过备份"
fi

echo ""
echo "步骤 2/4: 删除原机器码..."
rm -f "$MACHINE_ID_FILE"
echo "✓ 已删除原机器码"

echo ""
echo "步骤 3/4: 生成新的机器码..."
if command -v systemd-machine-id-setup &> /dev/null; then
    systemd-machine-id-setup
else
    if command -v dbus-uuidgen &> /dev/null; then
        dbus-uuidgen > "$MACHINE_ID_FILE"
        chmod 444 "$MACHINE_ID_FILE"
    else
        echo "错误: 未找到 systemd-machine-id-setup 或 dbus-uuidgen"
        echo "正在尝试手动生成..."
        uuidgen > "$MACHINE_ID_FILE"
        chmod 444 "$MACHINE_ID_FILE"
    fi
fi
echo "✓ 新机器码已生成"

echo ""
echo "步骤 4/4: 显示新机器码..."
NEW_ID=$(cat "$MACHINE_ID_FILE")
echo "新的机器码: $NEW_ID"

echo ""
echo "============================================"
echo "  完成！"
echo "============================================"
echo ""
echo "建议重启系统以使更改完全生效"
echo "如需恢复，运行: sudo cp $BACKUP_FILE $MACHINE_ID_FILE"
echo ""
