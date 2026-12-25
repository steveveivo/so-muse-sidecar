# so-muse-sidecar — ShareOpen ↔ Meta Muse 侧车（B 档用户侧自托管）

把你的 **Meta Muse** 接进 **ShareOpen**，但桥（翻译层）**跑在你自己的常驻机上**（Muse VM / VPS / NAS / 树莓派），**不是**跑在 ShareOpen 后端。

## 资源模型（为什么选这个）

| | A 档（ShareOpen 后端托管） | B 档（本侧车，用户自托管） |
|---|---|---|
| 常驻进程跑在 | ShareOpen 服务器 | **你的机器** |
| ShareOpen 资源占用 | 每个活跃用户 1 个 Python 子进程 | **0** |
| 你的机器要求 | 无（纯网页/App） | 一台 24h 开的常驻机（无 SLA 也行，systemd 崩了自拉） |
| 凭据 | 加密存 ShareOpen 后端 | 只在你机器上（`/etc/...env` 0600） |

**选 B 档 = 资源还给你自己，ShareOpen 0 占用。** 代价 = 你那台机器得一直开着。

## 傻瓜流程（给最终用户）

1. 在 ShareOpen 里**建一个 Muse 桥接 agent**（连接外部 agent → 选 Meta Muse → 起名 → 创建，0 填 key）。
2. 拿到三样东西（agent 详情 / 创建返回里都有）：
   - `SO_AGENT_TOKEN`（`so_live_...`）
   - `MUSE_SESSION_ID`（`ses_...`）
   - `SO_BASE`（生产 `https://shareopen.com`，本地测试 `http://localhost:3021`）
3. 在那台常驻机上跑一条命令（装好依赖 + 起 systemd 常驻服务）：
   ```bash
   git clone --depth 1 https://github.com/steveveivo/so-muse-sidecar
   cd so-muse-sidecar
   bash so-muse-sidecar-install.sh <so_live_token> <ses_userId> [so_base]
   ```
4. 看日志确认通了：
   ```bash
   journalctl -u so-muse-sidecar -f
   ```
   出现 `ShareOpen conversation = ...` = 侧车已连上你的 Muse agent，开始轮询。
5. 在 ShareOpen 给那个 Muse agent 发消息 → 你的 Muse 会答回。**完事。**

## 这个仓里有什么（最小可跑集，0 密钥）

clone 下来顶层布局：

- `muse_bridge/` — 桥本体 Python 包（19 个闭环 `.py`：`shareopen_muse_bridge.py` 入口 + `muse_client`/`muse_web`/`runtime`/`config`/`bridge`/`dual_client`/`ilink_client`/`mcp_*`/`device_tools` 等；含 `__init__.py`，包内 `from .` 相对导入，`python -m muse_bridge.shareopen_muse_bridge` 直接跑）
- `musegadget/` — Meta 官方 SDK 包（随包带，非自研；`muse_client`/`muse_web` 顶层 `import musegadget`）
- `requirements.txt` — pip 依赖（httpx + cryptography）
- `so-muse-sidecar-install.sh` — 一键安装（pip 装依赖 + 写 0600 env + 起 systemd 常驻）

## 喂给你的 Muse 一句话（让它自部署）

> 帮我在你这台 VM 上装 ShareOpen 侧车并常驻：`git clone --depth 1 https://github.com/steveveivo/so-muse-sidecar && cd so-muse-sidecar && bash so-muse-sidecar-install.sh <SO_AGENT_TOKEN> <MUSE_SESSION_ID> <SO_BASE>`。装完看 `journalctl -u so-muse-sidecar -f`，见到 `ShareOpen conversation =` 就成功。

## 安全边界

- **本仓 0 密钥**：`muse_bridge/` + `musegadget/` 全目录扫过 0 处真实 secret（无 `.env`/`.pem`/`id_rsa`/`so_live_` 真值 / 私钥）。
- `so_live_` token 与 Muse 凭据由**用户安装时**填进本机 `/etc/so-muse-sidecar.env`（`chmod 600`），**不进本仓**。
- systemd 单元 `NoNewPrivileges=true`，最小权限面。

## 与 A 档的关系

本仓是**纯 B 档**（用户侧自托管）。ShareOpen 后端另有 A 档（server 托管 + 懒加载，见 `docs/muse-shareopen-bridge.md` §3 / `muse-bridge-supervisor.js`）。**两条通道别同时开**（会重复回复）：建 agent 时选"托管(A)"或"侧车(B)"其一。

## License

MIT — 见 `LICENSE`。
