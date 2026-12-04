"""Gravity AI Optional Plugin — Game Server (Project JAIna / AzerothCore) FastMCP Server."""

from __future__ import annotations

import os
import socket
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict
from xml.sax.saxutils import escape as xml_escape

import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

mcp = FastMCP("Gravity GameServer Plugin")


@mcp.tool()
def gameserver_status() -> Dict[str, Any]:
    """Comprueba estado del puerto SOAP y lectura del log de Project JAIna (AzerothCore)."""
    soap_host = os.environ.get("PROJECT_JAINA_SOAP_HOST", "127.0.0.1")
    soap_port = int(os.environ.get("PROJECT_JAINA_SOAP_PORT", "7878"))
    server_dir = Path(os.environ.get("PROJECT_JAINA_DIR", r"E:\AzerothCore\server"))

    soap_up = False
    try:
        with socket.create_connection((soap_host, soap_port), timeout=1.5):
            soap_up = True
    except Exception:
        soap_up = False

    return {
        "server": "Project JAIna (AzerothCore 3.3.5a)",
        "server_dir_exists": server_dir.is_dir(),
        "soap_host": soap_host,
        "soap_port": soap_port,
        "soap_reachable": soap_up,
    }


@mcp.tool()
def gameserver_tail_log(lines: int = 30) -> Dict[str, Any]:
    """Lee las últimas líneas del log de Project JAIna leyendo solo los últimos 64 KB."""
    log_path = Path(os.environ.get("PROJECT_JAINA_LOG", r"E:\AzerothCore\server\Server.log"))
    if not log_path.is_file():
        return {"error": f"Log no encontrado en {log_path}"}
    n = min(max(int(lines or 30), 1), 150)
    size = log_path.stat().st_size
    read_from = max(0, size - 65536)
    with log_path.open("rb") as f:
        f.seek(read_from)
        chunk = f.read().decode("utf-8", errors="replace")
    all_lines = chunk.splitlines()
    if read_from > 0 and len(all_lines) > 1:
        all_lines = all_lines[1:]
    return {"path": str(log_path), "lines": all_lines[-n:]}


@mcp.tool()
def gameserver_soap_command(command: str) -> Dict[str, Any]:
    """Ejecuta un comando GM vía SOAP en AzerothCore (ej. 'server info')."""
    if not (command or "").strip():
        return {"error": "El comando SOAP no puede estar vacío."}
    host = os.environ.get("PROJECT_JAINA_SOAP_HOST", "127.0.0.1")
    port = int(os.environ.get("PROJECT_JAINA_SOAP_PORT", "7878"))
    user = os.environ.get("PROJECT_JAINA_SOAP_USER", "DARCK")
    password = os.environ.get("PROJECT_JAINA_SOAP_PASS", "")
    safe_cmd = xml_escape(command.strip())
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:ns1="urn:AC">'
        "<SOAP-ENV:Body><ns1:executeCommand><command>"
        f"{safe_cmd}"
        "</command></ns1:executeCommand></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )
    try:
        r = httpx.post(f"http://{host}:{port}/", auth=(user, password), content=envelope.encode("utf-8"), timeout=10.0)
        root = ET.fromstring(r.text)
        result_text = "".join(root.itertext()).strip()
        return {"status_code": r.status_code, "output": result_text}
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    mcp.run()
