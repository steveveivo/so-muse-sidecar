# Muse 桥本地测试 (A档)

## 前置: 你的真实 Muse 凭据 (三样)
1. **cookies**: 桌面浏览器登 muse.ai 后, DevTools → Application → Cookies, 把
   muse.ai 域下所有 cookie 拼成 `k=v; k2=v2; ...` 一行 (或导出 Netscape 格式再拼)。
   关键: `hatch_sess` + `hatch_native_auth_device` (HttpOnly, 只有桌面浏览器能拿到)。
2. **session_id**: Muse 会话 id (VM session)。
3. **agent token**: 本地 dev server 起后, `POST /api/hermes/create-muse` 返回的 `so_live_` token。

## 步骤
```bash
# 1) 起本地 dev server (已含 muse 路由)
cd backend && { node server.js & } ;          # http://localhost:3021

# 2) 建 muse agent (拿 so_live_ token) —— 用你的 JWT
TOKEN=*** -s -X POST localhost:3021/api/hermes/create-muse \
  -H "Authorization: Bearer <你的JWT>" -H "Content-Type: application/json" \
  -d '{"name":"LocalMuse"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")

# 3) 存凭据 (加密入库, 起桥)
curl -s -X POST localhost:3021/api/muse-credentials \
  -H "Authorization: Bearer <你的JWT>" -H "Content-Type: application/json" \
  -d "{\"agent_id\":\"<create-muse 返回的 agent_id>\",\"session_id\":\"<你的Muse session>\",\"cookies\":\"<cookie串>\"}"

# 4) 开 supervisor 开关 + 真跑 worker (MUSE_BRIDGE_ENABLED=1 才起 worker)
MUSE_BRIDGE_ENABLED=1 MUSE_BRIDGE_BACKEND=web node server.js
```

## 单跑一个 worker (不经过 supervisor, 直接验翻译层)
```bash
cd tools
MUSE_SESSION_ID=<你的session> \
MUSE_WEB_COOKIE_FILE=/path/to/cookies.txt \
MUSE_BACKEND=web \
SO_AGENT_TOKEN=*** \
SO_CONVERSATION_ID=<create-muse 返回的 conversation_id> \
SO_BASE=http://localhost:3021 \
python3 -m muse_bridge.shareopen_muse_bridge
```
看到 `ShareOpen conversation = ...` + 轮询日志 = 翻译层通了。
然后往 ShareOpen 那个会话发消息, 应看到 `ShareOpen→Muse msg ...` + `Muse→ShareOpen reply`。

## 真连 Muse 的前提
- Muse 端要**在线** (VM 活跃 / 已配对), 否则 MuseClient.start() 连不上。
- cookies 过期就重登桌面 + 重新存凭据。
