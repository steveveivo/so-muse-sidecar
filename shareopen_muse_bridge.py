#!/usr/bin/env python3
"""
@shareopen/muse-bridge — ShareOpen ↔ Meta Muse 消息桥（"翻译层"）

设计: docs/muse-shareopen-bridge.md
  - Muse 侧大脑: 复用 cdle/wechat-muse-bridge 的 MuseClient (web-cookies 起步, gadget/dual 兜底)
      驱动口: MuseClient.start() / .send_message(text, session_id) / .stream(...)
  - ShareOpen 侧: agent-gateway 4 个 HTTP 调用 (GET /inbox + POST /reply, agent token 鉴权)
  - 本文件只写中间"翻译层": 收 ShareOpen human 消息 → 灌 Muse → 收回复 → 回 ShareOpen

运行:
  pip install httpx
  export MUSE_SESSION_ID=... SO_AGENT_TOKEN=*** MUSE_COOKIES_FILE=...
  python3 shareopen_muse_bridge.py
"""
import asyncio
import json
import logging
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

# ── Muse 侧: 复用 cdle (本目录已下载) ─────────────────────────────
# 包内同级模块, 用 **相对导入** (from .xxx): 本目录 = cdle/wechat-muse-bridge 的包根,
# muse_client/muse_web/config/runtime 的相对导入要求它作为 **包** 被导入
# (python3 -m muse_bridge.shareopen_muse_bridge, cwd=tools/)。
from .muse_client import MuseClient
from .muse_web import WebMuseBackend
from .config import Settings
from .runtime import make_muse_client         # 按 MUSE_BACKEND 选 web/gadget/dual 后端

# ── 配置 ─────────────────────────────────────────────────────────
SO_BASE = os.environ.get("SO_BASE", "https://shareopen.com")
_SO_ENV = "SO_AGENT_TOKEN"
SO_TOKEN = os.getenv(_SO_ENV)  # so_live_...
MUSE_SESSION = os.environ.get("MUSE_SESSION_ID")
MUSE_BACKEND = os.environ.get("MUSE_BACKEND", "gadget").strip().lower() or "gadget"
# [MUSE-BRIDGE A档] 与 Node supervisor (muse-bridge-supervisor.js) 对齐的 env 契约:
#   MUSE_WEB_COOKIE_FILE  该用户解密出的 cookie 包 (0600 临时文件, 每用户各一份)
#   MUSE_CREDENTIALS_DIR  gadget 双凭据目录 (可选, 配了自动 dual 兜底)
# 保留旧 MUSE_COOKIES_FILE 作回退。
COOKIES_FILE = Path(os.environ.get("MUSE_WEB_COOKIE_FILE") or os.environ.get("MUSE_COOKIES_FILE", "cookies-muse.txt"))
CRED_DIR = os.environ.get("MUSE_CREDENTIALS_DIR")
STATE_DIR = os.environ.get("BRIDGE_STATE_DIR")

INBOX_LIMIT = 20
POLL_INTERVAL_S = 5.0
# 幂等: 已回过的 ShareOpen 消息 id (防重复灌 Muse)
SEEN = set()

log = logging.getLogger("so-muse-bridge")


def so_headers() -> Dict[str, str]:
    return {"Authorization": f"Bearer {SO_TOKEN}", "Content-Type": "application/json"}


async def so_get_inbox(client: httpx.AsyncClient, conversation_id: str) -> List[Dict[str, Any]]:
    r = await client.get(
        f"{SO_BASE}/api/agent-gateway/inbox",
        params={"conversation_id": conversation_id, "limit": INBOX_LIMIT},
        headers=so_headers(),
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("messages", [])


async def so_reply(client: httpx.AsyncClient, conversation_id: str, message: str) -> None:
    r = await client.post(
        f"{SO_BASE}/api/agent-gateway/reply",
        json={"conversation_id": conversation_id, "message": message},
        headers=so_headers(),
        timeout=30,
    )
    r.raise_for_status()


async def main() -> None:
    missing = [k for k, v in {
        "SO_AGENT_TOKEN": SO_TOKEN, "MUSE_SESSION_ID": MUSE_SESSION,
    }.items() if not v]
    if missing:
        log.error("missing env: %s", ", ".join(missing))
        sys.exit(1)

    # 1. Muse 客户端 — 用 runtime.make_muse_client (按 MUSE_BACKEND 选 web/gadget/dual 后端)。
    #    A档: web 后端读该用户解密的 cookie 包 (MUSE_WEB_COOKIE_FILE), gadget 双凭据在
    #    MUSE_CREDENTIALS_DIR (可选, 配了自动 dual 兜底)。settings 直接读本进程 env。
    try:
        settings = Settings.from_env()
    except ValueError as e:
        # MUSE_SESSION_ID 缺失等在 main() 开头已查过, 这里是其它 Settings 校验
        log.error("Settings.from_env failed: %s", e)
        sys.exit(1)
    muse = make_muse_client(settings)
    await muse.start()

    # 2. 找 ShareOpen 会话 (muse-bridge agent 的会话)
    #    原型阶段: 先手动传 CONVERSATION_ID; 正式版用 /conversations 自动挑
    conv = os.environ.get("SO_CONVERSATION_ID")
    if not conv:
        r = httpx.get(f"{SO_BASE}/api/agent-gateway/conversations",
                      headers=so_headers(), timeout=30)
        convs = r.json().get("conversations", [])
        if not convs:
            log.error("no conversation for this muse-bridge agent yet — send it a msg first")
            sys.exit(1)
        conv = convs[0]["id"]
    log.info("ShareOpen conversation = %s", conv)

    async with httpx.AsyncClient() as client:
        while True:
            try:
                msgs = await so_get_inbox(client, conv)
                for m in msgs:
                    mid = m.get("id")
                    if not mid or mid in SEEN:
                        continue
                    SEEN.add(mid)
                    text = m.get("content") or ""
                    if not text.strip():
                        continue
                    log.info("ShareOpen→Muse msg %s: %s", mid, text[:60])
                    # 3. 灌 Muse, 收回复 (stream 到 message_done)
                    reply = await _muse_roundtrip(muse, text)
                    if reply:
                        log.info("Muse→ShareOpen reply: %s", reply[:60])
                        await so_reply(client, conv, reply)
            except httpx.HTTPError as e:
                log.warning("ShareOpen HTTP err: %s", e)
            except Exception as e:  # noqa: BLE001
                log.warning("poll err: %s", e)
            await asyncio.sleep(POLL_INTERVAL_S)


async def _muse_roundtrip(muse: MuseClient, text: str) -> Optional[str]:
    """灌 ShareOpen 消息进 Muse 固定会话, 收完回复拼成一条文本回 ShareOpen。
    (原型用 send_message + 轮询订阅; 正式版复用 cdle 的 .stream() context manager)"""
    ack = await muse.send_message(text)
    # 原型: 给 Muse 生成时间, 读一次最新 assistant 回复
    await asyncio.sleep(3)
    return ack.get("text") if isinstance(ack, dict) else None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
