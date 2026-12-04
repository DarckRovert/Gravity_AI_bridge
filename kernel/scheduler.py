"""Gravity V2 — Persistent APScheduler Cron Engine."""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from kernel.config import DATA_DIR, workspace_manager
from kernel.gateway import gateway

JOBS_DB = DATA_DIR / "scheduler.db"


class CronScheduler:
    """SQLite-backed APScheduler for automated recurring agent prompts & skills."""

    def __init__(self, db_path: Path = JOBS_DB) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._scheduler = AsyncIOScheduler()
        self._started = False
        self._init_db()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cron_jobs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    cron_expr TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    notify_gateway INTEGER NOT NULL DEFAULT 0,
                    last_run_at REAL,
                    last_result TEXT DEFAULT '',
                    created_at REAL NOT NULL
                )
                """
            )

    def start(self) -> None:
        if self._started:
            return
        self._scheduler = AsyncIOScheduler()
        self._scheduler.start()
        self._started = True
        for job in self.list_jobs():
            if job["enabled"]:
                self._register_apscheduler_job(job)

    def stop(self) -> None:
        if self._started:
            self._scheduler.shutdown(wait=False)
            self._started = False

    def _register_apscheduler_job(self, job: Dict[str, Any]) -> None:
        if not self._started:
            return
        jid = job["id"]
        if self._scheduler.get_job(jid):
            self._scheduler.remove_job(jid)
        if not job.get("enabled"):
            return
        try:
            trigger = CronTrigger.from_crontab(job["cron_expr"])
            self._scheduler.add_job(self.execute_job, trigger, id=jid, args=[jid], replace_existing=True)
        except Exception:
            pass

    def create_job(
        self,
        name: str,
        cron_expr: str,
        prompt: str,
        workspace_id: Optional[str] = None,
        enabled: bool = True,
        notify_gateway: bool = False,
    ) -> Dict[str, Any]:
        # Validate cron expression eagerly
        CronTrigger.from_crontab(cron_expr)
        ws_id = workspace_id or workspace_manager.get_active_id()
        jid = uuid.uuid4().hex[:10]
        now = time.time()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO cron_jobs (id, name, cron_expr, prompt, workspace_id, enabled, notify_gateway, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (jid, name.strip(), cron_expr.strip(), prompt.strip(), ws_id, 1 if enabled else 0, 1 if notify_gateway else 0, now),
            )
        job = self.get_job(jid)
        assert job is not None
        self._register_apscheduler_job(job)
        return job

    def list_jobs(self) -> List[Dict[str, Any]]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM cron_jobs ORDER BY created_at DESC").fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "cron_expr": r["cron_expr"],
                "prompt": r["prompt"],
                "workspace_id": r["workspace_id"],
                "enabled": bool(r["enabled"]),
                "notify_gateway": bool(r["notify_gateway"]),
                "last_run_at": r["last_run_at"],
                "last_result": r["last_result"] or "",
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        for j in self.list_jobs():
            if j["id"] == job_id:
                return j
        return None

    def toggle_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self.get_job(job_id)
        if not job:
            return None
        new_state = not job["enabled"]
        with self._lock, self._conn() as conn:
            conn.execute("UPDATE cron_jobs SET enabled = ? WHERE id = ?", (1 if new_state else 0, job_id))
        updated = self.get_job(job_id)
        if updated:
            self._register_apscheduler_job(updated)
        return updated

    def delete_job(self, job_id: str) -> bool:
        if self._started and self._scheduler.get_job(job_id):
            self._scheduler.remove_job(job_id)
        with self._lock, self._conn() as conn:
            cur = conn.execute("DELETE FROM cron_jobs WHERE id = ?", (job_id,))
            return cur.rowcount > 0

    async def execute_job(self, job_id: str) -> Dict[str, Any]:
        from kernel.agent import GravityAgent

        job = self.get_job(job_id)
        if not job:
            return {"ok": False, "error": "Job no encontrado"}

        ws = workspace_manager.get(job["workspace_id"])
        agent = GravityAgent(ws, max_steps=8)
        output = await agent.run_text(job["prompt"], mode="auto", session_id=f"cron-{job_id}")
        now = time.time()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE cron_jobs SET last_run_at = ?, last_result = ? WHERE id = ?",
                (now, output[:4000], job_id),
            )

        if job["notify_gateway"]:
            await gateway.broadcast_result(job["name"], output[:1500])

        return {"ok": True, "job_id": job_id, "output": output}


cron_scheduler = CronScheduler()
