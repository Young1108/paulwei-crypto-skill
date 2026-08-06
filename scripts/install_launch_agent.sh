#!/usr/bin/env bash
# 把 paper 交易机器人注册为 macOS 用户级常驻服务：
#   - 开机自启
#   - 进程崩溃自动拉起
#   - 不随任何终端/会话退出而停止
# 用法：bash scripts/install_launch_agent.sh
set -euo pipefail

PLIST="$HOME/Library/LaunchAgents/com.paulwei.paper-server.plist"

if [[ ! -f "$PLIST" ]]; then
  echo "未找到 $PLIST，请先创建（或运行 WorkBuddy 生成）。" >&2
  exit 1
fi

launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 1
launchctl print "gui/$(id -u)/com.paulwei.paper-server" | grep -E "state =|pid =" | head -4

echo ""
echo "✔ 已注册 com.paulwei.paper-server（开机自启 + 崩溃自动拉起）。"
echo "  访问：http://127.0.0.1:8787"
echo "  停止：launchctl bootout \"gui/\$(id -u)\" \"$PLIST\""
