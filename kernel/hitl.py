"""Gravity V2 — Async Human-in-the-Loop (HITL) Approval Manager."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Dict, List, Optional

SAFE_AUTO_TOOLS = frozenset({
    "list_dir",
    "read_file",
    "search_code",
    "git_status_diff",
    "web_fetch",
    "web_search",
    "memory_search",
    "save_memory",
    "load_skill",
    "delegate_subagents",
    "inspect_image",
    "inspect_pdf",
    "audit_document",
})
READ_ONLY_TOOLS = SAFE_AUTO_TOOLS

MUTATING_TOOLS = frozenset({
    "edit_file",
    "write_file",
    "run_terminal",
    "create_skill",
    "mcp_call",
})


class AsyncHITLManager:
    """Non-blocking asyncio.Event-based approval gate for mutating tool calls."""

    def __init__(self, timeout_seconds: float = 120.0) -> None:
        self.timeout_seconds = timeout_seconds
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._events: Dict[str, asyncio.Event] = {}
        self._decisions: Dict[str, str] = {}

    def evaluate_policy(self, mode: str, tool_name: str) -> str:
        """
        Returns:
          'allow'   -> execute immediately
          'block'   -> forbidden in current mode (e.g. plan mode)
          'confirm' -> require interactive HITL approval
        """
        m = (mode or "build").lower()
        if tool_name in READ_ONLY_TOOLS:
            return "allow"
        if m == "plan":
            return "block"
        if m == "auto":
            return "allow"
        # 'build' mode
        return "confirm"

    def create_request(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        session_id: str = "default",
        preview_diff: Optional[str] = None,
    ) -> Dict[str, Any]:
        req_id = uuid.uuid4().hex[:12]
        ev = asyncio.Event()
        record = {
            "id": req_id,
            "tool": tool_name,
            "arguments": arguments,
            "session_id": session_id,
            "preview_diff": preview_diff,
            "status": "pending",
            "created_at": time.time(),
        }
        self._pending[req_id] = record
        self._events[req_id] = ev
        return record

    async def wait_decision(
        self,
        req_id: str,
        timeout: Optional[float] = None,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> str:
        ev = self._events.get(req_id)
        if not ev:
            return "rejected"
        wait_ev = asyncio.create_task(ev.wait())
        tasks = {wait_ev}
        wait_cancel: Optional[asyncio.Task] = None
        if cancel_event is not None:
            wait_cancel = asyncio.create_task(cancel_event.wait())
            tasks.add(wait_cancel)

        try:
            done, pending = await asyncio.wait(
                tasks,
                timeout=timeout or self.timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for p in pending:
                p.cancel()
            if not done:
                decision = "timeout"
            elif wait_cancel is not None and wait_cancel in done and wait_ev not in done:
                decision = "cancelled"
            else:
                decision = self._decisions.pop(req_id, "rejected")
        finally:
            self._events.pop(req_id, None)
            self._pending.pop(req_id, None)
        return decision

    def decide(self, req_id: str, approved: bool) -> bool:
        ev = self._events.get(req_id)
        if not ev:
            return False
        self._decisions[req_id] = "approved" if approved else "rejected"
        if req_id in self._pending:
            self._pending[req_id]["status"] = self._decisions[req_id]
        ev.set()
        return True

    def list_pending(self) -> List[Dict[str, Any]]:
        return [
            {k: v for k, v in rec.items()}
            for rec in self._pending.values()
            if rec.get("status") == "pending"
        ]


hitl_manager = AsyncHITLManager()
