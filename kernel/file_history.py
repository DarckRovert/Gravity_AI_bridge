"""Gravity V2 — File History, Snapshots, Unified Diffs, and 1-Click Undo."""

from __future__ import annotations

import difflib
import hashlib
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from kernel.config import WorkspaceConfig


class FileHistoryManager:
    """Snapshots files before mutation and restores them cleanly on undo."""

    def __init__(self, workspace: WorkspaceConfig) -> None:
        self.workspace = workspace
        self.db_path = Path(workspace.memory_db)
        self.snapshots_dir = Path(workspace.snapshots_dir)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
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
                CREATE TABLE IF NOT EXISTS file_history (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    snapshot_path TEXT NOT NULL,
                    existed INTEGER NOT NULL,
                    diff_text TEXT NOT NULL,
                    undone INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                )
                """
            )

    def unified_diff(self, rel_path: str, old_text: str, new_text: str) -> str:
        lines = list(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile=f"a/{rel_path}",
                tofile=f"b/{rel_path}",
                lineterm="",
            )
        )
        return "\n".join(l.rstrip("\n") for l in lines)

    def record_change(
        self,
        session_id: str,
        abs_path: Path,
        rel_path: str,
        old_text: str,
        new_text: str,
        existed: bool,
    ) -> Dict[str, Any]:
        snap_id = uuid.uuid4().hex[:12]
        sess_dir = self.snapshots_dir / (session_id or "default")
        sess_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(rel_path.encode("utf-8")).hexdigest()[:8]
        snap_file = sess_dir / f"{int(time.time())}_{digest}_{snap_id}.bak"
        snap_file.write_text(old_text if existed else "", encoding="utf-8")

        diff_text = self.unified_diff(rel_path, old_text, new_text)
        now = time.time()

        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO file_history (id, session_id, file_path, snapshot_path, existed, diff_text, undone, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (snap_id, session_id or "default", str(abs_path), str(snap_file), 1 if existed else 0, diff_text, now),
            )

        return {
            "id": snap_id,
            "file_path": rel_path,
            "existed": existed,
            "diff": diff_text,
            "created_at": now,
        }

    def list_history(self, limit: int = 50, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._conn() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM file_history WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM file_history ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        root = Path(self.workspace.root_path).resolve()
        out: List[Dict[str, Any]] = []
        for r in rows:
            p = Path(r["file_path"])
            try:
                rel = str(p.resolve().relative_to(root))
            except Exception:
                rel = str(p)
            out.append(
                {
                    "id": r["id"],
                    "session_id": r["session_id"],
                    "file_path": rel,
                    "existed": bool(r["existed"]),
                    "diff": r["diff_text"],
                    "undone": bool(r["undone"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    def undo(self, snapshot_id: str) -> Dict[str, Any]:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM file_history WHERE id = ?", (snapshot_id,)).fetchone()
            if not row:
                return {"ok": False, "error": f"Snapshot '{snapshot_id}' no encontrado."}
            if row["undone"]:
                return {"ok": False, "error": f"Snapshot '{snapshot_id}' ya fue revertido."}

            target = Path(row["file_path"])
            snap = Path(row["snapshot_path"])
            if row["existed"]:
                if not snap.exists():
                    return {"ok": False, "error": "Archivo de snapshot faltante."}
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(snap.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                if target.exists():
                    target.unlink()

            conn.execute("UPDATE file_history SET undone = 1 WHERE id = ?", (snapshot_id,))

        return {"ok": True, "id": snapshot_id, "file_path": row["file_path"], "restored": bool(row["existed"])}
