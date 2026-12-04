"""Gravity V2 — Multi-Channel Gateway (Telegram Long-Polling Bot + Discord Webhook)."""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict, Optional

import httpx

from kernel.config import workspace_manager


class MultiChannelGateway:
    """Connects GravityAgent to Telegram (interactive bot) and Discord (webhooks)."""

    def __init__(self) -> None:
        self.telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        allowed_raw = (
            os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS")
            or os.environ.get("TELEGRAM_ALLOWED_USERS")
            or ""
        ).strip()
        self.allowed_chat_ids = {x.strip() for x in allowed_raw.split(",") if x.strip()}
        self.discord_webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        mode_cfg = os.environ.get("TELEGRAM_AGENT_MODE", "plan").strip().lower()
        self.telegram_mode = mode_cfg if mode_cfg in {"plan", "auto"} else "plan"
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._offset = 0

    def status(self) -> Dict[str, Any]:
        return {
            "telegram": {
                "configured": bool(self.telegram_token),
                "running": self._running,
                "restricted_chats": len(self.allowed_chat_ids),
            },
            "discord": {
                "configured": bool(self.discord_webhook),
            },
        }

    async def send_discord(self, message: str) -> Dict[str, Any]:
        if not self.discord_webhook:
            return {"ok": False, "error": "DISCORD_WEBHOOK_URL no configurado en .env"}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(self.discord_webhook, json={"content": message[:1900]})
                r.raise_for_status()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def send_telegram(self, chat_id: str, text: str) -> Dict[str, Any]:
        if not self.telegram_token:
            return {"ok": False, "error": "TELEGRAM_BOT_TOKEN no configurado en .env"}
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(url, json={"chat_id": chat_id, "text": text[:4000]})
                r.raise_for_status()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def broadcast_result(self, title: str, body: str) -> None:
        msg = f"**[Gravity AI — {title}]**\n{body}"
        if self.discord_webhook:
            await self.send_discord(msg)
        if self.telegram_token and self.allowed_chat_ids:
            for cid in self.allowed_chat_ids:
                await self.send_telegram(cid, msg)

    def start(self) -> None:
        if not self.telegram_token or self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._poll_telegram_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _poll_telegram_loop(self) -> None:
        from kernel.agent import GravityAgent

        url = f"https://api.telegram.org/bot{self.telegram_token}/getUpdates"
        while self._running:
            try:
                async with httpx.AsyncClient(timeout=35.0) as client:
                    r = await client.get(url, params={"timeout": 25, "offset": self._offset})
                    if r.status_code != 200:
                        await asyncio.sleep(5)
                        continue
                    data = r.json()
                for upd in data.get("result", []):
                    self._offset = max(self._offset, upd["update_id"] + 1)
                    msg = upd.get("message") or {}
                    chat_id = str((msg.get("chat") or {}).get("id", ""))
                    text = (msg.get("text") or "").strip()
                    if not chat_id or not text:
                        continue
                    if self.allowed_chat_ids and chat_id not in self.allowed_chat_ids:
                        continue
                    agent = GravityAgent(workspace_manager.get())
                    reply = await agent.run_text(text, mode=self.telegram_mode, session_id=f"tg-{chat_id}")
                    await self.send_telegram(chat_id, reply or "(sin respuesta)")
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(5)


gateway = MultiChannelGateway()
