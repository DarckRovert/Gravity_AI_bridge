"""Gravity V2 — Living Hybrid Memory (SQLite FTS5 + Lemonade Embeddings + MEMORY.md + Sessions)."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from kernel.config import WorkspaceConfig
from kernel.lemonade_client import lemonade_client


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class WorkspaceMemory:
    """Isolated per-workspace hybrid memory and chat session persistence."""

    def __init__(self, workspace: WorkspaceConfig) -> None:
        self.workspace = workspace
        self.db_path = Path(workspace.memory_db)
        self.memory_md_path = Path(workspace.memory_md)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'fact',
                    tags TEXT NOT NULL DEFAULT '',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    embedding TEXT,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(id UNINDEXED, content, category, tags)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'build',
                    model TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    reasoning TEXT DEFAULT '',
                    tool_events TEXT DEFAULT '[]',
                    created_at REAL NOT NULL
                )
                """
            )

    # ── Memory CRUD & Hybrid Search ───────────────────────────────────────────

    def _try_embed(self, text: str) -> Optional[List[float]]:
        try:
            vecs = lemonade_client.embed_sync([text])
            return vecs[0] if vecs else None
        except Exception:
            return None

    def save_memory(
        self,
        content: str,
        category: str = "fact",
        tags: str = "",
        pinned: bool = False,
        compute_embedding: bool = True,
    ) -> Dict[str, Any]:
        cleaned = (content or "").strip()
        if not cleaned:
            raise ValueError("El contenido de la memoria no puede estar vacío.")
        mem_id = uuid.uuid4().hex[:12]
        now = time.time()
        vec = self._try_embed(cleaned) if compute_embedding else None
        vec_json = json.dumps(vec) if vec else None

        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO memories (id, content, category, tags, pinned, embedding, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (mem_id, cleaned, category, tags, 1 if pinned else 0, vec_json, now),
            )
            conn.execute(
                "INSERT INTO memories_fts (id, content, category, tags) VALUES (?, ?, ?, ?)",
                (mem_id, cleaned, category, tags),
            )

        if pinned or category in ("rule", "preference", "decision"):
            self._append_to_memory_md(cleaned, category)

        return {
            "id": mem_id,
            "content": cleaned,
            "category": category,
            "tags": tags,
            "pinned": pinned,
            "has_embedding": vec is not None,
            "created_at": now,
        }

    def _append_to_memory_md(self, content: str, category: str) -> None:
        existing = self.read_memory_md()
        bullet = f"- [{category}] {content}"
        if bullet not in existing:
            updated = (existing.rstrip() + "\n" + bullet + "\n").lstrip("\n")
            self.memory_md_path.write_text(updated, encoding="utf-8")

    def read_memory_md(self) -> str:
        if not self.memory_md_path.exists():
            return f"# Memoria Viva — {self.workspace.name}\n\n"
        return self.memory_md_path.read_text(encoding="utf-8")

    def write_memory_md(self, text: str) -> None:
        self.memory_md_path.write_text(text, encoding="utf-8")

    def _remove_from_memory_md(self, content: str, category: str) -> None:
        if not self.memory_md_path.exists():
            return
        bullet = f"- [{category}] {content}"
        lines = self.read_memory_md().splitlines()
        filtered = [ln for ln in lines if ln.strip() != bullet]
        if len(filtered) != len(lines):
            self.memory_md_path.write_text("\n".join(filtered).rstrip() + "\n", encoding="utf-8")

    def list_memories(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock, self._conn() as conn:
            rows = conn.execute(
                "SELECT id, content, category, tags, pinned, embedding IS NOT NULL as has_emb, created_at FROM memories ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "content": r["content"],
                "category": r["category"],
                "tags": r["tags"],
                "pinned": bool(r["pinned"]),
                "has_embedding": bool(r["has_emb"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def delete_memory(self, mem_id: str) -> bool:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT content, category FROM memories WHERE id = ?", (mem_id,)).fetchone()
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
            conn.execute("DELETE FROM memories_fts WHERE id = ?", (mem_id,))
            deleted = cur.rowcount > 0
        if deleted and row:
            self._remove_from_memory_md(row["content"], row["category"])
        return deleted

    def hybrid_search(self, query: str, top_k: int = 5, use_embeddings: bool = True) -> List[Dict[str, Any]]:
        """Combines FTS5 keyword matching with cosine similarity from Lemonade embeddings."""
        if not query.strip():
            return self.list_memories(limit=top_k)

        fts_scores: Dict[str, float] = {}
        # Build safe FTS5 OR query from alphanumeric tokens
        tokens = [t for t in "".join(c if c.isalnum() else " " for c in query).split() if len(t) >= 2]
        with self._lock, self._conn() as conn:
            if tokens:
                fts_q = " OR ".join(f'"{t}"' for t in tokens[:8])
                try:
                    fts_rows = conn.execute(
                        "SELECT id, bm25(memories_fts) AS rank FROM memories_fts WHERE memories_fts MATCH ? LIMIT 30",
                        (fts_q,),
                    ).fetchall()
                    for idx, r in enumerate(fts_rows):
                        # bm25() in SQLite is negative (more negative = better)
                        fts_scores[r["id"]] = max(0.2, 1.0 - idx * 0.05)
                except sqlite3.OperationalError:
                    pass

            all_rows = conn.execute(
                "SELECT id, content, category, tags, pinned, embedding, created_at FROM memories"
            ).fetchall()

        q_vec = self._try_embed(query) if use_embeddings else None
        scored: List[Dict[str, Any]] = []
        for r in all_rows:
            mid = r["id"]
            kw = fts_scores.get(mid, 0.0)
            if kw == 0.0 and query.lower() in r["content"].lower():
                kw = 0.65
            sem = 0.0
            if q_vec and r["embedding"]:
                try:
                    sem = max(0.0, _cosine_similarity(q_vec, json.loads(r["embedding"])))
                except Exception:
                    sem = 0.0

            if q_vec:
                score = 0.55 * sem + 0.45 * kw
            else:
                score = kw

            if score > 0.05 or r["pinned"]:
                scored.append(
                    {
                        "id": mid,
                        "content": r["content"],
                        "category": r["category"],
                        "tags": r["tags"],
                        "pinned": bool(r["pinned"]),
                        "score": round(score + (0.1 if r["pinned"] else 0.0), 4),
                        "created_at": r["created_at"],
                    }
                )

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    # ── Sessions & Message History ────────────────────────────────────────────

    def create_session(self, title: str = "Nueva sesión", mode: str = "build", model: str = "") -> Dict[str, Any]:
        sid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, mode, model, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, title, mode, model, now, now),
            )
        return {"id": sid, "title": title, "mode": mode, "model": model, "created_at": now, "updated_at": now}

    def ensure_session(self, session_id: Optional[str], title: str = "Sesión", mode: str = "build", model: str = "") -> str:
        if not session_id:
            return self.create_session(title=title, mode=mode, model=model)["id"]
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                now = time.time()
                conn.execute(
                    "INSERT INTO sessions (id, title, mode, model, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (session_id, title, mode, model, now, now),
                )
        return session_id

    def list_sessions(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self._lock, self._conn() as conn:
            rows = conn.execute("SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def delete_session(self, session_id: str) -> bool:
        with self._lock, self._conn() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cur.rowcount > 0

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        reasoning: str = "",
        tool_events: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        now = time.time()
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, reasoning, tool_events, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, role, content, reasoning, json.dumps(tool_events or [], ensure_ascii=False), now),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))

    def get_messages(self, session_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT id, session_id, role, content, reasoning, tool_events, created_at
                    FROM messages WHERE session_id = ?
                    ORDER BY id DESC LIMIT ?
                ) ORDER BY id ASC
                """,
                (session_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["tool_events"] = json.loads(d.get("tool_events") or "[]")
            except Exception:
                d["tool_events"] = []
            out.append(d)
        return out
