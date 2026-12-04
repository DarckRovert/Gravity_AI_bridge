"""Gravity AI Optional Plugin — Full OBS Studio WebSocket v5 FastMCP Server."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import websockets
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

mcp = FastMCP("Gravity OBS Plugin")


def _overlays_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "_integrations" / "obs_overlays"


def _safe_overlay_path(filename: str) -> Path:
    base = _overlays_dir().resolve()
    clean = re.sub(r"[^a-zA-Z0-9_.-]+", "_", Path(filename or "").name)
    if not clean or clean in {".", ".."}:
        raise ValueError("Nombre de overlay inválido.")
    if not clean.endswith(".html"):
        clean += ".html"
    candidate = (base / clean).resolve()
    if candidate.parent != base:
        raise ValueError("Ruta de overlay fuera de obs_overlays.")
    return candidate


def _compute_obs_auth(password: str, salt: str, challenge: str) -> str:
    """Computes OBS WebSocket v5 SHA-256 authentication challenge response."""
    secret_hash = hashlib.sha256(f"{password}{salt}".encode("utf-8")).digest()
    secret_b64 = base64.b64encode(secret_hash).decode("ascii")
    auth_hash = hashlib.sha256(f"{secret_b64}{challenge}".encode("utf-8")).digest()
    return base64.b64encode(auth_hash).decode("ascii")


def _obs_config() -> tuple[str, int, str]:
    host = os.environ.get("OBS_WS_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("OBS_WS_PORT", "4455") or "4455")
    password = os.environ.get("OBS_WS_PASSWORD", "")
    return host, port, password


async def _obs_rpc(calls: List[tuple[str, Optional[Dict[str, Any]]]]) -> Dict[str, Any]:
    """Executes one or more OBS WebSocket v5 requests inside a single authenticated session."""
    host, port, password = _obs_config()
    uri = f"ws://{host}:{port}"
    try:
        async with websockets.connect(uri, open_timeout=2.5, close_timeout=2.0) as ws:
            hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0))
            if hello.get("op") != 0:
                return {"ok": False, "error": f"Handshake inesperado de OBS: {hello}"}

            auth_info = hello.get("d", {}).get("authentication")
            identify_d: Dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
            if auth_info:
                if not password:
                    return {"ok": False, "error": "OBS requiere OBS_WS_PASSWORD en .env"}
                identify_d["authentication"] = _compute_obs_auth(
                    password, auth_info["salt"], auth_info["challenge"]
                )

            await ws.send(json.dumps({"op": 1, "d": identify_d}))
            identified = json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0))
            if identified.get("op") != 2:
                return {"ok": False, "error": f"Autenticación OBS fallida: {identified}"}

            results: List[Dict[str, Any]] = []
            for req_type, req_data in calls:
                req_id = uuid.uuid4().hex[:10]
                payload: Dict[str, Any] = {
                    "op": 6,
                    "d": {"requestType": req_type, "requestId": req_id},
                }
                if req_data:
                    payload["d"]["requestData"] = req_data
                await ws.send(json.dumps(payload))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=4.0))
                    if msg.get("op") == 7 and msg.get("d", {}).get("requestId") == req_id:
                        d = msg["d"]
                        status = d.get("requestStatus", {})
                        if not status.get("result", False):
                            return {
                                "ok": False,
                                "request": req_type,
                                "code": status.get("code"),
                                "error": status.get("comment") or f"OBS error {status.get('code')}",
                            }
                        results.append(d.get("responseData") or {})
                        break
            return {"ok": True, "host": host, "port": port, "results": results}
    except Exception as e:
        return {"ok": False, "host": host, "port": port, "error": f"OBS no accesible: {e}"}


@mcp.tool()
async def obs_status() -> Dict[str, Any]:
    """Verifica conexión real a OBS WebSocket v5: versión, escena actual, streaming y grabación."""
    res = await _obs_rpc([
        ("GetVersion", None),
        ("GetCurrentProgramScene", None),
        ("GetStreamStatus", None),
        ("GetRecordStatus", None),
    ])
    if not res.get("ok"):
        return {
            "connected": False,
            "host": res.get("host"),
            "port": res.get("port"),
            "password_configured": bool(os.environ.get("OBS_WS_PASSWORD")),
            "error": res.get("error"),
        }
    ver, scene, stream, rec = res["results"]
    return {
        "connected": True,
        "host": res["host"],
        "port": res["port"],
        "obs_version": ver.get("obsVersion"),
        "ws_version": ver.get("obsWebSocketVersion"),
        "current_scene": scene.get("currentProgramSceneName"),
        "streaming": stream.get("outputActive", False),
        "recording": rec.get("outputActive", False),
    }


@mcp.tool()
async def obs_list_scenes() -> Dict[str, Any]:
    """Lista las escenas disponibles en OBS y la escena activa."""
    res = await _obs_rpc([("GetSceneList", None)])
    if not res.get("ok"):
        return res
    data = res["results"][0]
    return {
        "ok": True,
        "current_scene": data.get("currentProgramSceneName"),
        "scenes": [s.get("sceneName") for s in data.get("scenes", [])],
    }


@mcp.tool()
async def obs_switch_scene(scene_name: str) -> Dict[str, Any]:
    """Cambia la escena de programa activa en OBS Studio."""
    if not (scene_name or "").strip():
        return {"ok": False, "error": "scene_name es obligatorio."}
    res = await _obs_rpc([("SetCurrentProgramScene", {"sceneName": scene_name.strip()})])
    if not res.get("ok"):
        return res
    return {"ok": True, "current_scene": scene_name.strip()}


@mcp.tool()
async def obs_list_scene_items(scene_name: str = "") -> Dict[str, Any]:
    """Lista todas las fuentes de una escena de OBS (o de la escena actual si se omite)."""
    target_scene = scene_name.strip()
    if not target_scene:
        cur = await _obs_rpc([("GetCurrentProgramScene", None)])
        if not cur.get("ok"):
            return cur
        target_scene = cur["results"][0].get("currentProgramSceneName", "")
    res = await _obs_rpc([("GetSceneItemList", {"sceneName": target_scene})])
    if not res.get("ok"):
        return res
    items = [
        {
            "id": it.get("sceneItemId"),
            "name": it.get("sourceName"),
            "enabled": it.get("sceneItemEnabled"),
            "type": it.get("inputKind") or it.get("sourceType"),
        }
        for it in res["results"][0].get("sceneItems", [])
    ]
    return {"ok": True, "scene_name": target_scene, "items": items}


@mcp.tool()
async def obs_set_source_visibility(scene_name: str, source: Union[int, str], visible: bool) -> Dict[str, Any]:
    """Muestra u oculta una fuente en una escena de OBS (por nombre o sceneItemId)."""
    sc = (scene_name or "").strip()
    if not sc:
        return {"ok": False, "error": "scene_name es obligatorio."}
    if isinstance(source, int) and not isinstance(source, bool):
        item_id = source
    else:
        lookup = await _obs_rpc([("GetSceneItemId", {"sceneName": sc, "sourceName": str(source)})])
        if not lookup.get("ok"):
            return lookup
        item_id = int(lookup["results"][0]["sceneItemId"])
    res = await _obs_rpc([
        ("SetSceneItemEnabled", {"sceneName": sc, "sceneItemId": item_id, "sceneItemEnabled": bool(visible)})
    ])
    if not res.get("ok"):
        return res
    return {"ok": True, "scene_name": sc, "scene_item_id": item_id, "visible": bool(visible)}


@mcp.tool()
async def obs_set_audio_mute(input_name: str, muted: bool) -> Dict[str, Any]:
    """Silencia o activa el audio de una fuente/entrada en OBS Studio."""
    if not (input_name or "").strip():
        return {"ok": False, "error": "input_name es obligatorio."}
    res = await _obs_rpc([("SetInputMute", {"inputName": input_name.strip(), "inputMuted": bool(muted)})])
    if not res.get("ok"):
        return res
    return {"ok": True, "input_name": input_name.strip(), "muted": bool(muted)}


@mcp.tool()
async def obs_set_audio_volume(input_name: str, volume_db: float) -> Dict[str, Any]:
    """Ajusta el volumen en dB (-60 a 0) de una entrada de audio en OBS Studio."""
    if not (input_name or "").strip():
        return {"ok": False, "error": "input_name es obligatorio."}
    db = max(-60.0, min(float(volume_db), 0.0))
    res = await _obs_rpc([("SetInputVolume", {"inputName": input_name.strip(), "inputVolumeDb": db})])
    if not res.get("ok"):
        return res
    return {"ok": True, "input_name": input_name.strip(), "volume_db": db}


@mcp.tool()
async def obs_stream_control(action: str = "toggle") -> Dict[str, Any]:
    """Controla la transmisión en OBS (start | stop | toggle)."""
    req_map = {"start": "StartStream", "stop": "StopStream", "toggle": "ToggleStream"}
    req = req_map.get(action.lower().strip())
    if not req:
        return {"ok": False, "error": "action debe ser start, stop o toggle."}
    res = await _obs_rpc([(req, None)])
    return {"ok": True, "action": action} if res.get("ok") else res


@mcp.tool()
async def obs_record_control(action: str = "toggle") -> Dict[str, Any]:
    """Controla la grabación local en OBS (start | stop | toggle)."""
    req_map = {"start": "StartRecord", "stop": "StopRecord", "toggle": "ToggleRecord"}
    req = req_map.get(action.lower().strip())
    if not req:
        return {"ok": False, "error": "action debe ser start, stop o toggle."}
    res = await _obs_rpc([(req, None)])
    return {"ok": True, "action": action} if res.get("ok") else res


@mcp.tool()
def obs_list_overlays() -> Dict[str, Any]:
    """Lista los overlays HTML/JS generados para OBS Browser Source."""
    overlays_dir = _overlays_dir()
    if not overlays_dir.is_dir():
        return {"overlays": []}
    files = [f.name for f in sorted(overlays_dir.glob("*.html"))]
    return {"directory": str(overlays_dir), "overlays": files}


@mcp.tool()
def obs_create_overlay(filename: str, html_content: str) -> Dict[str, Any]:
    """Crea o actualiza un overlay HTML en _integrations/obs_overlays/ para OBS Browser Source."""
    if not (html_content or "").strip():
        return {"error": "html_content no puede estar vacío."}
    target = _safe_overlay_path(filename)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_content, encoding="utf-8")
    return {"ok": True, "filename": target.name, "path": str(target)}


@mcp.tool()
def obs_delete_overlay(filename: str) -> Dict[str, Any]:
    """Elimina un overlay HTML de _integrations/obs_overlays/."""
    target = _safe_overlay_path(filename)
    if not target.is_file():
        return {"ok": False, "error": f"Overlay '{target.name}' no encontrado."}
    target.unlink()
    return {"ok": True, "deleted": target.name}


if __name__ == "__main__":
    mcp.run()
