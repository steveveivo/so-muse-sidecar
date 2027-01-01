> ## ⚠️ DEPRECATED (2027-01-01)
>
> 本仓（so-muse-sidecar，需 Python + 取 Muse cookie 的 B 档侧车）**已废弃**。
> 改用 **[so-muse-hook](https://github.com/steveveivo/so-muse-hook)**：
> 跑在用户自己的 Muse VM 里，复用 Meta 内置 `$HATCH_HOOK_RUNTIME`，
> **全程 0 Muse 凭据**（Meta 托管 LLM 执行，hook 只做消息搬运）。
>
> 一句话自装（贴给 Meta Muse 即可，它在自己 VM 里 clone + 常驻）：
> ```
> git clone --depth 1 https://github.com/steveveivo/so-muse-hook ~/so-muse-hook && \
> bash ~/so-muse-hook/so-muse-hook-install.sh <SO_AGENT_TOKEN> <SO_CONV_ID> https://shareopen.com
> ```
> 本仓保留仅作历史参考，不再维护。
>
> ---

# so-muse-sidecar — ShareOpen ↔ Meta Muse sidecar (B-tier, user-side self-hosted)

Connect your **Meta Muse** to **ShareOpen**, but the bridge (translation layer) **runs on your own always-on machine** (Muse VM / VPS / NAS / Raspberry Pi) — **not** on the ShareOpen backend.

## Resource model (why this one)

| | A-tier (ShareOpen backend-hosted) | B-tier (this sidecar, user self-hosted) |
|---|---|---|
| Resident process runs on | ShareOpen server | **Your machine** |
| ShareOpen resource usage | 1 Python subprocess per active user | **0** |
| Your machine requirements | None (pure web/app) | One always-on box (no SLA needed, systemd auto-restarts on crash) |
| Credentials | Encrypted in the ShareOpen backend | Only on your machine (`/etc/...env` mode 0600) |

**Choosing B-tier = the resources stay yours; ShareOpen uses zero.** The cost = your box has to stay on.

## Foolproof flow (for the end user)

1. In ShareOpen, **create a Muse bridge agent** (Connect external agent → pick Meta Muse → name it → create; 0 keys to fill in).
2. Get three values (all in the agent detail / create response):
   - `SO_AGENT_TOKEN` (`so_live_...`)
   - `MUSE_SESSION_ID` (`ses_...`)
   - `SO_BASE` (production `https://shareopen.com`, local testing `http://localhost:3021`)
3. On that always-on box, run one command (installs deps + starts a resident systemd service):
   ```bash
   git clone --depth 1 https://github.com/steveveivo/so-muse-sidecar
   cd so-muse-sidecar
   bash so-muse-sidecar-install.sh <so_live_token> <ses_userId> [so_base]
   ```
4. Watch the logs to confirm it connected:
   ```bash
   journalctl -u so-muse-sidecar -f
   ```
   Seeing `ShareOpen conversation = ...` = the sidecar is connected to your Muse agent and polling.
5. Message that Muse agent in ShareOpen → your Muse replies. **Done.**

## What's in this repo (minimal runnable set, 0 secrets)

Top-level layout after clone:

- `muse_bridge/` — the bridge Python package (19 closed-loop `.py`: `shareopen_muse_bridge.py` entry + `muse_client`/`muse_web`/`runtime`/`config`/`bridge`/`dual_client`/`ilink_client`/`mcp_*`/`device_tools`, etc.; includes `__init__.py`, relative imports inside the package, run with `python -m muse_bridge.shareopen_muse_bridge`)
- `musegadget/` — the official Meta SDK package (shipped with the package, not custom; `muse_client`/`muse_web` top-level `import musegadget`)
- `requirements.txt` — pip deps (httpx + cryptography)
- `so-muse-sidecar-install.sh` — one-click install (pip install deps + write 0600 env + start systemd resident)

## One-liner to hand to your Muse (lets it self-deploy)

> Install the ShareOpen sidecar on your VM and keep it resident: `git clone --depth 1 https://github.com/steveveivo/so-muse-sidecar && cd so-muse-sidecar && bash so-muse-sidecar-install.sh <SO_AGENT_TOKEN> <MUSE_SESSION_ID> <SO_BASE>`. After it's up, check `journalctl -u so-muse-sidecar -f`; when you see `ShareOpen conversation =` it worked.

## Security boundary

- **This repo has 0 secrets**: every directory under `muse_bridge/` + `musegadget/` is scanned — 0 real secrets (no `.env`/`.pem`/`id_rsa`/real `so_live_` value / private key).
- The `so_live_` token and Muse credentials are filled in by the **user at install time** into the local `/etc/so-muse-sidecar.env` (`chmod 600`), and **never in this repo**.
- systemd unit has `NoNewPrivileges=true` — minimal privilege surface.

## Relationship to A-tier

This repo is **pure B-tier** (user-side self-hosted). The ShareOpen backend has a separate A-tier (server-hosted + lazy-load; see `docs/muse-shareopen-bridge.md` §3 / `muse-bridge-supervisor.js`). **Don't open both channels at once** (you'd get duplicate replies): when creating the agent, pick either "hosted (A)" or "sidecar (B)".

## License

MIT — see `LICENSE`.
