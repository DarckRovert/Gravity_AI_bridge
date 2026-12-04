"""Gravity V2 — FastMCP Hub (Client for Optional Plugins & External MCP Servers)."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastmcp import Client

from kernel.config import APP_ROOT, DATA_DIR

MCP_SERVERS_JSON = DATA_DIR / "mcp_servers.json"
PLUGINS_DIR = APP_ROOT / "plugins"


def _default_mcp_servers() -> Dict[str, Any]:
    return {
        "servers": [
            {
                "name": "obs",
                "description": "Control de OBS Studio vía WebSocket (escenas, grabación, overlays).",
                "command": "python",
                "args": [str(PLUGINS_DIR / "obs_mcp.py")],
                "enabled": False,
                "allowed_tools": [],
            },
            {
                "name": "journalist",
                "description": "Lectura y publicación de artículos en gravity-news-portal.",
                "command": "python",
                "args": [str(PLUGINS_DIR / "journalist_mcp.py")],
                "enabled": False,
                "allowed_tools": [],
            },
            {
                "name": "comfyui",
                "description": "Salud e inferencia visual en ComfyUI / Fooocus locales.",
                "command": "python",
                "args": [str(PLUGINS_DIR / "comfyui_mcp.py")],
                "enabled": False,
                "allowed_tools": [],
            },
        ]
    }


class MCPHub:
    """Registry and FastMCP client dispatcher with per-server enable flags and allowlists."""

    def __init__(self, config_path: Path = MCP_SERVERS_JSON) -> None:
        self.config_path = config_path
        self._lock = threading.RLock()
        self._tools_cache: Dict[str, tuple[float, List[Dict[str, Any]]]] = {}
        self._ensure_config()

    def _ensure_config(self) -> None:
        with self._lock:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            if not self.config_path.exists():
                self.config_path.write_text(
                    json.dumps(_default_mcp_servers(), indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

    def _read(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_config()
            return json.loads(self.config_path.read_text(encoding="utf-8"))

    def _write(self, data: Dict[str, Any]) -> None:
        with self._lock:
            self.config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def list_servers(self) -> List[Dict[str, Any]]:
        return [s for s in self._read().get("servers", []) if s.get("name") != "gameserver"]

    def get_server(self, name: str) -> Optional[Dict[str, Any]]:
        for srv in self.list_servers():
            if srv["name"] == name:
                return srv
        return None

    def toggle_server(self, name: str, enabled: Optional[bool] = None) -> Dict[str, Any]:
        with self._lock:
            data = self._read()
            for srv in data.get("servers", []):
                if srv["name"] == name:
                    srv["enabled"] = (not srv.get("enabled", False)) if enabled is None else bool(enabled)
                    self._write(data)
                    self._tools_cache.pop(name, None)
                    return srv
        raise ValueError(f"Plugin MCP no encontrado: {name}")

    def add_server(
        self,
        name: str,
        description: str = "",
        command: str = "",
        args: Optional[List[str]] = None,
        url: str = "",
        allowed_tools: Optional[List[str]] = None,
        enabled: bool = True,
    ) -> Dict[str, Any]:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "").strip().lower()).strip("-")
        if not slug:
            raise ValueError("Nombre de servidor MCP inválido.")
        if not command and not url:
            raise ValueError("Debes indicar 'command' o 'url' para el servidor MCP.")
        with self._lock:
            data = self._read()
            if any(s["name"] == slug for s in data.get("servers", [])):
                raise ValueError(f"El servidor MCP '{slug}' ya existe.")
            entry: Dict[str, Any] = {
                "name": slug,
                "description": description.strip() or f"Servidor MCP {slug}",
                "enabled": enabled,
                "allowed_tools": allowed_tools or [],
                "custom": True,
            }
            if url:
                entry["url"] = url.strip()
            else:
                entry["command"] = command.strip()
                entry["args"] = args or []
            data.setdefault("servers", []).append(entry)
            self._write(data)
            self._tools_cache.pop(slug, None)
            return entry

    def delete_server(self, name: str) -> bool:
        with self._lock:
            data = self._read()
            servers = data.get("servers", [])
            filtered = [s for s in servers if s["name"] != name]
            if len(filtered) == len(servers):
                return False
            data["servers"] = filtered
            self._write(data)
            self._tools_cache.pop(name, None)
            return True

    def _client_config(self, srv: Dict[str, Any]) -> Dict[str, Any]:
        if srv.get("url"):
            return {"mcpServers": {srv["name"]: {"url": srv["url"]}}}
        cmd = sys.executable if srv.get("command") == "python" else srv["command"]
        return {
            "mcpServers": {
                srv["name"]: {
                    "command": cmd,
                    "args": srv.get("args", []),
                }
            }
        }

    async def list_server_tools(self, name: str, force_refresh: bool = False) -> List[Dict[str, Any]]:
        srv = self.get_server(name)
        if not srv:
            raise ValueError(f"Servidor MCP no encontrado: {name}")
        cached = self._tools_cache.get(name)
        if not force_refresh and cached and (time.time() - cached[0]) < 60.0:
            return cached[1]
        allow = set(srv.get("allowed_tools") or [])
        client = Client(self._client_config(srv))
        async with client:
            tools = await client.list_tools()
            out = []
            for t in tools:
                if allow and t.name not in allow:
                    continue
                out.append({
                    "name": t.name,
                    "description": t.description or "",
                    "inputSchema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", {}) or {},
                })
            self._tools_cache[name] = (time.time(), out)
            return out

    async def list_enabled_tools_catalog(self) -> List[Dict[str, Any]]:
        catalog: List[Dict[str, Any]] = []
        for srv in self.list_servers():
            if not srv.get("enabled"):
                continue
            try:
                tools = await self.list_server_tools(srv["name"])
                for t in tools:
                    catalog.append({"server": srv["name"], **t})
            except Exception:
                continue
        return catalog

    async def call_tool(self, server: str, tool: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        srv = self.get_server(server)
        if not srv:
            return {"error": f"Plugin MCP '{server}' no existe."}
        if not srv.get("enabled"):
            return {"error": f"Plugin MCP '{server}' está desactivado. Actívalo en Models & Plugins."}
        allow = set(srv.get("allowed_tools") or [])
        if allow and tool not in allow:
            return {"error": f"Herramienta '{tool}' no permitida en allowlist de '{server}'."}

        client = Client(self._client_config(srv))
        async with client:
            res = await client.call_tool(tool, arguments or {})
            if hasattr(res, "data") and res.data is not None:
                return res.data
            content = getattr(res, "content", None) or []
            texts = [getattr(c, "text", str(c)) for c in content]
            return "\n".join(texts) if texts else {"ok": True}


mcp_hub = MCPHub()
