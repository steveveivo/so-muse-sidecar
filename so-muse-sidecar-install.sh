#!/usr/bin/env bash
# so-muse-sidecar-install.sh — ShareOpen 侧车装到"用户自己的常驻机"(A档 server 或 用户 VPS/NAS/树莓派)
# 用法: bash so-muse-sidecar-install.sh <so_agent_token> <session_id> [so_base]
#   so_agent_token: ***_ 开头的 ShareOpen 桥接 agent token (SO 里建 Muse agent 后, agent 详情"获取Token" 或 create-muse 返回的 token)
#   session_id:     该用户的 Muse 会话 id (create-muse 返回体的 session_id, 默认 ses_<user_id>)
#   so_base:        默认 https://shareopen.com (本地测试用 http://localhost:3021)
#
# 装完后: sidecar 常驻轮询 SO inbox → 灌用户 Muse → 回复回 SO。用户 0 操作。
# 资源: 占一台常驻机的 1 个 python 进程 (约 30-50MB) + 一条到 Muse 的 WebSocket 长连。
set -euo pipefail

TOKEN="${1:?用法: so-muse-sidecar-install.sh <so_agent_token> <session_id> [so_base]}"
SESSION="${2:?缺 session_id}"
SO_BASE="${3:-https://shareopen.com}"
PY="${MUSE_SIDECAR_PY:-python3}"

echo "[1/4] 检查 python3"
command -v "$PY" >/dev/null || { echo "  ✗ 没找到 $PY"; exit 1; }
echo "  ✓ $PY -> $($PY --version 2>&1)"

echo "[2/4] 装依赖 (httpx + cryptography)"
"$PY" -m pip install --quiet --upgrade pip 2>/dev/null || true
"$PY" -m pip install --quiet httpx cryptography 2>&1 | tail -3 || {
  echo "  ✗ pip 装 httpx 失败 — 手动: $PY -m pip install httpx cryptography"; exit 1;
}

echo "[3/4] 拉 ShareOpen 桥源码 (tools/muse-bridge)"
INSTALL_DIR="${MUSE_SIDECAR_DIR:-$HOME/shareopen-muse-sidecar}"
mkdir -p "$INSTALL_DIR"
# 从 ShareOpen GitHub 拉 (公开仓库, 免登录)
REPO="${MUSE_SIDECAR_REPO:-https://github.com/steveveivo/so-muse-sidecar}"
# 注: 仓库公开 (匿名 git 可拉, 已验 ls-remote OK)。
# **npm 不是 git 的替代** —— npm 是 JS/TS 包管理器, 拉不了 Python 桥源码
# (shareopen_muse_bridge.py + muse_client.py 是 .py, 且无 JS 依赖可装)。
# 桥本体 = git clone 公开仓库取 tools/muse-bridge/。
# 若仓库转私有, 用 MUSE_SIDECAR_REPO 指向可匿名拉的位置 / 本地路径 / 私有 git+token URL。
git clone --depth 1 "$REPO" "$INSTALL_DIR/repo" 2>/dev/null || {
  echo "  ⚠ git clone 失败 (可能仓库私有/网络) — 若已在本机有 ShareOpen 仓库, 设 MUSE_SIDECAR_REPO 指向本地路径"
  exit 1
}
cd "$INSTALL_DIR/repo"
# 建包软链 (目录连字符 → -m 方式 import 必需)
[ -e tools/muse_bridge ] || ln -s tools/muse-bridge tools/muse_bridge
# musegadget 顶层软链
[ -e tools/musegadget ] || ln -s tools/muse-bridge/musegadget tools/musegadget 2>/dev/null || true
BRIDGE_DIR="$INSTALL_DIR/repo/tools"
echo "  ✓ 桥源码 -> $BRIDGE_DIR"

echo "[4/4] 写 env 文件 (0600, token 不外泄) + systemd 服务"
ENV_FILE="$INSTALL_DIR/env"
cat > "$ENV_FILE" <<EOF
SO_BASE=$SO_BASE
SO_AGENT_TOKEN=$TOKEN
MUSE_SESSION_ID=$SESSION
MUSE_BACKEND=web
EOF
chmod 600 "$ENV_FILE"

UNIT=/etc/systemd/system/so-muse-sidecar.service
cat > "$UNIT" <<EOF
[Unit]
Description=ShareOpen Muse bridge sidecar
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$BRIDGE_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$PY -m muse_bridge.shareopen_muse_bridge
Restart=always
RestartSec=5
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable so-muse-sidecar
systemctl restart so-muse-sidecar
sleep 2
systemctl is-active so-muse-sidecar && echo "  ✓ 侧车已起 + 开机自启" || { echo "  ✗ 起失败"; journalctl -u so-muse-sidecar -n 30; exit 1; }
echo "  看日志: journalctl -u so-muse-sidecar -f  (应见 'ShareOpen conversation = ...')"
echo "完成。ShareOpen 给该 agent 发消息, 它就会被你的 Muse 答回。"
