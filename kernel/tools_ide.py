"""Gravity V2 — IDE-Grade Workspace Tools (Safe Paths, Ripgrep, Diff Edit, Terminal, Git, Web)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import html2text
from bs4 import BeautifulSoup

from kernel.config import WorkspaceConfig, find_ripgrep
from kernel.file_history import FileHistoryManager


class WorkspacePathError(ValueError):
    """Raised when a path escapes the active workspace root."""


class IDEToolbox:
    """Scoped file, search, terminal, git, and web tools for an active workspace."""

    def __init__(self, workspace: WorkspaceConfig, session_id: str = "default") -> None:
        self.workspace = workspace
        self.root = Path(workspace.root_path).resolve()
        self.session_id = session_id
        self.history = FileHistoryManager(workspace)

    def resolve_safe(self, rel_path: str = ".") -> Path:
        raw = (rel_path or ".").strip()
        p = Path(raw)
        candidate = p.resolve() if p.is_absolute() else (self.root / p).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise WorkspacePathError(f"Acceso denegado fuera del workspace '{self.root}': {rel_path}")
        return candidate

    def rel(self, abs_path: Path) -> str:
        try:
            return str(abs_path.resolve().relative_to(self.root)).replace("\\", "/") or "."
        except Exception:
            return str(abs_path)

    # ── Read-only Tools ───────────────────────────────────────────────────────

    def list_dir(self, path: str = ".") -> Dict[str, Any]:
        target = self.resolve_safe(path)
        if not target.is_dir():
            return {"error": f"No es un directorio válido: {path}"}
        skip = {".git", "node_modules", "__pycache__", ".venv", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
        items: List[Dict[str, Any]] = []
        for entry in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            if entry.name in skip:
                continue
            items.append({
                "name": entry.name,
                "type": "dir" if entry.is_dir() else "file",
                "size": entry.stat().st_size if entry.is_file() else 0,
            })
            if len(items) >= 120:
                break
        return {"path": self.rel(target), "entries": items}

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> Dict[str, Any]:
        target = self.resolve_safe(path)
        if not target.is_file():
            return {"error": f"Archivo no encontrado: {path}"}
        ext = target.suffix.lower()
        if ext in {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".exe", ".dll", ".gguf", ".onnx", ".db", ".sqlite", ".zip", ".docx", ".xlsx"}:
            return {
                "error": (
                    f"'{self.rel(target)}' es un archivo binario ({ext}). "
                    "Usa `audit_document` / `inspect_pdf` para PDFs o `inspect_image` para imágenes."
                )
            }
        start = max(1, int(start_line or 1))
        end = min(start + 300, max(start, int(end_line or start + 199)))
        all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        sliced = all_lines[start - 1 : end]
        numbered = [f"{idx}: {line}" for idx, line in enumerate(sliced, start=start)]
        return {
            "path": self.rel(target),
            "total_lines": len(all_lines),
            "start_line": start,
            "end_line": min(end, len(all_lines)),
            "content": "\n".join(numbered),
        }

    def search_code(self, query: str, subpath: str = ".", max_results: int = 30) -> Dict[str, Any]:
        if not query:
            return {"error": "La consulta de búsqueda no puede estar vacía."}
        target = self.resolve_safe(subpath)
        rg_bin = find_ripgrep()
        limit = min(max(int(max_results or 30), 1), 80)

        if rg_bin:
            cmd = [
                rg_bin,
                "--line-number",
                "--no-heading",
                "--color=never",
                "--max-count=5",
                "-g", "!node_modules",
                "-g", "!.venv",
                "-g", "!.git",
                "-g", "!__pycache__",
                "-g", "!_integrations",
                "-g", "!data",
                "-g", "!web",
                "--",
                query,
                str(target),
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
                lines = [l for l in proc.stdout.splitlines() if l.strip()][:limit]
                matches = []
                for l in lines:
                    try:
                        # Convert absolute path prefix to workspace-relative
                        if str(self.root) in l:
                            l = l.replace(str(self.root) + os.sep, "").replace("\\", "/")
                    except Exception:
                        pass
                    matches.append(l)
                return {"engine": "ripgrep", "count": len(matches), "matches": matches}
            except Exception:
                pass

        # Pure-Python fallback
        matches = []
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "_integrations", "data", "web"}
        q_low = query.lower()
        for root_dir, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fn in files:
                fp = Path(root_dir) / fn
                if fp.suffix.lower() in {".png", ".jpg", ".exe", ".dll", ".gguf", ".onnx", ".sqlite", ".db", ".pyc"}:
                    continue
                try:
                    for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                        if q_low in line.lower():
                            matches.append(f"{self.rel(fp)}:{i}: {line.strip()[:160]}")
                            if len(matches) >= limit:
                                return {"engine": "python", "count": len(matches), "matches": matches}
                except Exception:
                    continue
        return {"engine": "python", "count": len(matches), "matches": matches}

    def git_status_diff(self) -> Dict[str, Any]:
        try:
            st = subprocess.run(
                ["git", "-C", str(self.root), "status", "-s"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
            df = subprocess.run(
                ["git", "-C", str(self.root), "diff", "--stat"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
            return {
                "status": st.stdout.strip() or "(limpio)",
                "diff_stat": df.stdout.strip() or "(sin cambios sin confirmar)",
                "returncode": st.returncode,
            }
        except Exception as e:
            return {"error": str(e)}

    async def web_fetch(self, url: str) -> Dict[str, Any]:
        if not url.startswith(("http://", "https://")):
            return {"error": "URL debe iniciar con http:// o https://"}
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                r = await client.get(url, headers={"User-Agent": "GravityV2/2.0"})
                r.raise_for_status()
            ctype = r.headers.get("content-type", "")
            if "html" in ctype.lower():
                soup = BeautifulSoup(r.text, "html.parser")
                for tag in soup(["script", "style", "noscript"]):
                    tag.decompose()
                conv = html2text.HTML2Text()
                conv.ignore_links = False
                conv.body_width = 0
                md = conv.handle(str(soup)).strip()
            else:
                md = r.text
            return {"url": str(r.url), "status": r.status_code, "markdown": md[:12000]}
        except Exception as e:
            return {"error": f"Error al obtener URL: {e}"}

    async def web_search(self, query: str, max_results: int = 8) -> Dict[str, Any]:
        """Busca información actualizada en internet (Brave API si hay clave -> DuckDuckGo HTML fallback)."""
        q = (query or "").strip()
        if not q:
            return {"error": "La consulta 'query' no puede estar vacía."}
        n = min(max(int(max_results or 8), 1), 15)
        brave_key = os.environ.get("BRAVE_API_KEY", "").strip()
        if brave_key:
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    r = await client.get(
                        "https://api.search.brave.com/res/v1/web/search",
                        params={"q": q, "count": n},
                        headers={"Accept": "application/json", "X-Subscription-Token": brave_key},
                    )
                    r.raise_for_status()
                    web_items = r.json().get("web", {}).get("results", [])[:n]
                    if web_items:
                        return {
                            "engine": "brave",
                            "query": q,
                            "count": len(web_items),
                            "results": [
                                {
                                    "title": x.get("title", ""),
                                    "url": x.get("url", ""),
                                    "snippet": x.get("description", ""),
                                }
                                for x in web_items
                            ],
                        }
            except Exception:
                pass

        try:
            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                r = await client.post(
                    "https://html.duckduckgo.com/html/",
                    data={"q": q, "kl": "es-es"},
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GravityAI/2.0"},
                )
                r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            results: List[Dict[str, str]] = []
            for block in soup.select(".result"):
                a = block.select_one("a.result__a")
                snip = block.select_one(".result__snippet")
                if not a:
                    continue
                href = a.get("href", "")
                if "uddg=" in href:
                    parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                    href = parsed.get("uddg", [href])[0]
                elif href.startswith("//"):
                    href = "https:" + href
                results.append(
                    {
                        "title": a.get_text(" ", strip=True),
                        "url": href,
                        "snippet": snip.get_text(" ", strip=True) if snip else "",
                    }
                )
                if len(results) >= n:
                    break
            return {"engine": "duckduckgo", "query": q, "count": len(results), "results": results}
        except Exception as e:
            return {"error": f"Error en web_search: {e}", "query": q}

    # ── Mutating Tools (Diff Preview + Snapshot + Execution) ──────────────────

    def preview_edit(self, path: str, target: str, replacement: str, replace_all: bool = False) -> Dict[str, Any]:
        if not target:
            return {"ok": False, "error": "El parámetro 'target' no puede estar vacío."}
        abs_p = self.resolve_safe(path)
        if not abs_p.is_file():
            return {"ok": False, "error": f"Archivo no existe: {path}"}
        old_text = abs_p.read_text(encoding="utf-8", errors="replace")
        if target not in old_text:
            return {"ok": False, "error": f"El texto objetivo no coincide exactamente en {path}."}
        occ = old_text.count(target)
        if occ > 1 and not replace_all:
            return {
                "ok": False,
                "error": (
                    f"Ambigüedad: '{self.rel(abs_p)}' tiene {occ} coincidencias exactas. "
                    "Incluye más contexto en target o usa replace_all=True."
                ),
            }
        new_text = old_text.replace(target, replacement) if replace_all else old_text.replace(target, replacement, 1)
        diff = self.history.unified_diff(self.rel(abs_p), old_text, new_text)
        res: Dict[str, Any] = {"ok": True, "abs_path": abs_p, "old_text": old_text, "new_text": new_text, "diff": diff}
        if occ > 1 and replace_all:
            res["replacements"] = occ
        return res

    def edit_file(self, path: str, target: str, replacement: str, replace_all: bool = False) -> Dict[str, Any]:
        prev = self.preview_edit(path, target, replacement, replace_all=replace_all)
        if not prev["ok"]:
            return {"error": prev["error"]}
        abs_p: Path = prev["abs_path"]
        snap = self.history.record_change(
            session_id=self.session_id,
            abs_path=abs_p,
            rel_path=self.rel(abs_p),
            old_text=prev["old_text"],
            new_text=prev["new_text"],
            existed=True,
        )
        abs_p.write_text(prev["new_text"], encoding="utf-8")
        out: Dict[str, Any] = {"ok": True, "path": self.rel(abs_p), "snapshot_id": snap["id"], "diff": snap["diff"]}
        if prev.get("replacements"):
            out["replacements"] = prev["replacements"]
        return out

    def preview_write(self, path: str, content: str) -> Dict[str, Any]:
        abs_p = self.resolve_safe(path)
        if abs_p.is_dir():
            return {"ok": False, "error": f"La ruta es un directorio existente: {path}"}
        existed = abs_p.is_file()
        old_text = abs_p.read_text(encoding="utf-8", errors="replace") if existed else ""
        diff = self.history.unified_diff(self.rel(abs_p), old_text, content)
        return {"ok": True, "abs_path": abs_p, "existed": existed, "old_text": old_text, "new_text": content, "diff": diff}

    def write_file(self, path: str, content: str) -> Dict[str, Any]:
        prev = self.preview_write(path, content)
        if not prev["ok"]:
            return {"error": prev["error"]}
        abs_p: Path = prev["abs_path"]
        abs_p.parent.mkdir(parents=True, exist_ok=True)
        snap = self.history.record_change(
            session_id=self.session_id,
            abs_path=abs_p,
            rel_path=self.rel(abs_p),
            old_text=prev["old_text"],
            new_text=content,
            existed=prev["existed"],
        )
        abs_p.write_text(content, encoding="utf-8")
        return {"ok": True, "path": self.rel(abs_p), "snapshot_id": snap["id"], "diff": snap["diff"]}

    async def run_terminal(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        t = min(max(int(timeout or 30), 1), 120)
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        ps_cmd = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {command}"
        try:
            proc = await asyncio.create_subprocess_exec(
                "powershell.exe", "-NoProfile", "-Command", ps_cmd,
                cwd=str(self.root),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=t)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return {"error": f"Comando excedió timeout de {t}s", "command": command}
            return {
                "exit_code": proc.returncode,
                "stdout": out_b.decode("utf-8", errors="replace")[:8000],
                "stderr": err_b.decode("utf-8", errors="replace")[:4000],
            }
        except Exception as e:
            return {"error": str(e)}


IDE_TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "Lista archivos y carpetas dentro del workspace activo.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Ruta relativa (default '.')."}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Lee líneas numeradas de un archivo dentro del workspace activo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Busca texto o patrones en el código del workspace usando ripgrep.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "subpath": {"type": "string"},
                    "max_results": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Edita quirúrgicamente un archivo reemplazando target exacto por replacement, guardando snapshot para Undo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "target": {"type": "string"},
                    "replacement": {"type": "string"},
                    "replace_all": {"type": "boolean"},
                },
                "required": ["path", "target", "replacement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Crea o sobrescribe un archivo en el workspace guardando snapshot previo para Undo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_terminal",
            "description": "Ejecuta un comando PowerShell dentro del directorio raíz del workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_status_diff",
            "description": "Muestra el estado actual de git y el resumen de cambios.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Descarga una página web y la convierte a Markdown limpio.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Busca información actualizada en internet (Brave Search / DuckDuckGo) devolviendo títulos, URLs y snippets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
]
