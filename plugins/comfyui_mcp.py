"""Gravity AI Optional Plugin — Visual & Video Studio (ComfyUI, Fooocus, Pollinations, V2V & FFmpeg)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Dict, List

import httpx
from fastmcp import FastMCP

mcp = FastMCP("Gravity ComfyUI/Fooocus Plugin")

APP_ROOT = Path(__file__).resolve().parent.parent
INTEGRATIONS_DIR = APP_ROOT / "_integrations"
GENERATED_DIR = APP_ROOT / "data" / "generated"

_pollinations_blocked_until: float = 0.0


def _find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    bundled = INTEGRATIONS_DIR / "ffmpeg" / "bin" / "ffmpeg.exe"
    return str(bundled) if bundled.is_file() else None


def _safe_output_file(name: str, default_ext: str) -> Path:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    clean = re.sub(r"[^a-zA-Z0-9_.-]+", "_", Path(name or f"gen_{uuid.uuid4().hex[:8]}{default_ext}").name)
    if not clean or clean in {".", ".."}:
        clean = f"gen_{uuid.uuid4().hex[:8]}{default_ext}"
    if not Path(clean).suffix:
        clean += default_ext
    return GENERATED_DIR / clean


@mcp.tool()
def visual_engines_status() -> Dict[str, Any]:
    """Verifica si ComfyUI (:8188), Fooocus (:7861) o V2V Engine (:7863) están activos localmente."""
    status: Dict[str, Any] = {}
    checks = [
        ("comfyui", "http://127.0.0.1:8188/system_stats"),
        ("fooocus", "http://127.0.0.1:7861/"),
        ("v2v", "http://127.0.0.1:7863/"),
    ]
    for name, url in checks:
        try:
            r = httpx.get(url, timeout=1.5)
            status[name] = {"online": r.status_code < 400, "status_code": r.status_code, "url": url}
        except Exception:
            status[name] = {"online": False, "url": url}
    status["ffmpeg_available"] = bool(_find_ffmpeg())
    return status


@mcp.tool()
def visual_start_engine(engine: str) -> Dict[str, Any]:
    """Arranca uno de los motores visuales locales instalados en _integrations (comfyui | fooocus | v2v)."""
    bats = {
        "comfyui": INTEGRATIONS_DIR / "ComfyUI_windows_portable" / "run_amd_gpu.bat",
        "fooocus": INTEGRATIONS_DIR / "Fooocus" / "run_amd.bat",
        "v2v": INTEGRATIONS_DIR / "v2v_engine" / "run_v2v.bat",
    }
    key = (engine or "").strip().lower()
    bat = bats.get(key)
    if not bat:
        return {"ok": False, "error": "engine debe ser 'comfyui', 'fooocus' o 'v2v'."}
    if not bat.is_file():
        return {"ok": False, "error": f"No existe el lanzador: {bat}"}
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    proc = subprocess.Popen(["cmd.exe", "/c", str(bat)], cwd=str(bat.parent), creationflags=flags)
    return {"ok": True, "engine": key, "pid": proc.pid, "launcher": str(bat)}


@mcp.tool()
def comfyui_queue_status() -> Dict[str, Any]:
    """Consulta la cola actual de generación en ComfyUI."""
    try:
        r = httpx.get("http://127.0.0.1:8188/queue", timeout=2.0)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": f"ComfyUI no responde en 127.0.0.1:8188 ({e})"}


@mcp.tool()
def comfyui_list_checkpoints() -> Dict[str, Any]:
    """Lista los checkpoints disponibles en ComfyUI (CheckpointLoaderSimple)."""
    try:
        r = httpx.get("http://127.0.0.1:8188/object_info/CheckpointLoaderSimple", timeout=3.0)
        r.raise_for_status()
        info = r.json()
        ckpts = info.get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {}).get("ckpt_name", [[]])[0]
        return {"checkpoints": ckpts}
    except Exception as e:
        return {"error": f"No se pudo consultar checkpoints de ComfyUI ({e})"}


@mcp.tool()
def comfyui_submit_prompt(prompt_workflow: Dict[str, Any]) -> Dict[str, Any]:
    """Envía un grafo JSON de workflow a la cola de ComfyUI (/prompt)."""
    if not isinstance(prompt_workflow, dict) or not prompt_workflow:
        return {"error": "prompt_workflow debe ser un diccionario JSON válido."}
    try:
        r = httpx.post("http://127.0.0.1:8188/prompt", json={"prompt": prompt_workflow}, timeout=10.0)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": f"Error enviando prompt a ComfyUI ({e})"}


@mcp.tool()
def comfyui_generate_image(
    prompt: str,
    negative_prompt: str = "text, watermark, blurry, low quality",
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    cfg: float = 7.0,
    checkpoint: str = "",
    output_name: str = "",
    timeout_s: int = 180,
) -> Dict[str, Any]:
    """Genera una imagen txt2img end-to-end en ComfyUI local y la guarda en data/generated/."""
    if not (prompt or "").strip():
        return {"ok": False, "error": "prompt es obligatorio."}
    ckpt = (checkpoint or "").strip()
    if not ckpt:
        listed = comfyui_list_checkpoints()
        ckpts = listed.get("checkpoints") or []
        if not ckpts:
            return {"ok": False, "error": listed.get("error") or "No hay checkpoints disponibles en ComfyUI."}
        ckpt = ckpts[0]

    seed = int(time.time() * 1000) % 2_147_483_647
    w = max(256, min(int(width), 2048))
    h = max(256, min(int(height), 2048))
    workflow = {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "cfg": float(cfg),
                "denoise": 1,
                "latent_image": ["5", 0],
                "model": ["4", 0],
                "negative": ["7", 0],
                "positive": ["6", 0],
                "sampler_name": "euler",
                "scheduler": "normal",
                "seed": seed,
                "steps": max(1, min(int(steps), 60)),
            },
        },
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"batch_size": 1, "height": h, "width": w}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": prompt}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": negative_prompt}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "gravity", "images": ["8", 0]}},
    }
    sub = comfyui_submit_prompt(workflow)
    prompt_id = sub.get("prompt_id")
    if not prompt_id:
        return {"ok": False, "error": sub.get("error") or "ComfyUI no devolvió prompt_id."}

    deadline = time.time() + max(10, min(int(timeout_s), 600))
    while time.time() < deadline:
        time.sleep(1.5)
        try:
            hist = httpx.get(f"http://127.0.0.1:8188/history/{prompt_id}", timeout=5.0)
        except httpx.RequestError:
            continue
        if hist.status_code != 200:
            continue
        entry = hist.json().get(prompt_id)
        if not entry:
            continue
        for node_out in entry.get("outputs", {}).values():
            images = node_out.get("images") or []
            if images:
                img_meta = images[0]
                view_r = httpx.get(
                    "http://127.0.0.1:8188/view",
                    params={
                        "filename": img_meta["filename"],
                        "subfolder": img_meta.get("subfolder", ""),
                        "type": img_meta.get("type", "output"),
                    },
                    timeout=15.0,
                )
                view_r.raise_for_status()
                out_path = _safe_output_file(output_name or f"comfy_{prompt_id[:8]}.png", ".png")
                out_path.write_bytes(view_r.content)
                return {
                    "ok": True,
                    "provider": "comfyui",
                    "checkpoint": ckpt,
                    "prompt_id": prompt_id,
                    "path": str(out_path),
                    "url": f"/api/generated/{out_path.name}",
                }
    return {"ok": False, "error": f"Timeout esperando salida de ComfyUI ({prompt_id})."}


@mcp.tool()
def fooocus_generate_image(
    prompt: str,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 1024,
    performance: str = "Speed",
    output_name: str = "",
) -> Dict[str, Any]:
    """Envía una generación a Fooocus local (:7861) vía API REST/Gradio si está activo."""
    if not (prompt or "").strip():
        return {"ok": False, "error": "prompt es obligatorio."}
    try:
        probe = httpx.get("http://127.0.0.1:7861/", timeout=2.0)
        if probe.status_code >= 400:
            return {"ok": False, "error": "Fooocus respondió con error HTTP."}
    except Exception:
        return {"ok": False, "error": "Fooocus no está ejecutándose en 127.0.0.1:7861 (usa visual_start_engine('fooocus'))."}

    payload = {
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "performance_selection": performance,
        "aspect_ratios_selection": f"{width}×{height}",
        "image_number": 1,
    }
    try:
        r = httpx.post("http://127.0.0.1:7861/v1/generation/text-to-image", json=payload, timeout=180.0)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
            out_path = _safe_output_file(output_name or f"fooocus_{uuid.uuid4().hex[:8]}.png", ".png")
            out_path.write_bytes(r.content)
            return {"ok": True, "provider": "fooocus", "path": str(out_path), "url": f"/api/generated/{out_path.name}"}
        if r.status_code == 200:
            return {"ok": True, "provider": "fooocus", "response": r.json()}
        return {"ok": False, "error": f"Fooocus API devolvió HTTP {r.status_code}: {r.text[:300]}"}
    except Exception as e:
        return {"ok": False, "error": f"Error invocando Fooocus: {e}"}


@mcp.tool()
def image_generate_pollinations(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    model: str = "flux",
    output_name: str = "",
) -> Dict[str, Any]:
    """Genera una imagen en la nube sin API key usando Pollinations (flux | turbo) con cooldown 402."""
    global _pollinations_blocked_until
    if time.time() < _pollinations_blocked_until:
        rem = int(_pollinations_blocked_until - time.time())
        return {"ok": False, "error": f"Pollinations en cooldown por rate-limit 402 ({rem}s restantes)."}
    if not (prompt or "").strip():
        return {"ok": False, "error": "prompt es obligatorio."}

    encoded = urllib.parse.quote(prompt.strip())
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={int(width)}&height={int(height)}&model={model}&nologo=true"
    try:
        r = httpx.get(url, timeout=90.0, follow_redirects=True, headers={"User-Agent": "GravityAI/2.0"})
        if r.status_code == 402:
            _pollinations_blocked_until = time.time() + 300.0
            return {"ok": False, "error": "Pollinations devolvió 402 (cooldown de 300s activado)."}
        r.raise_for_status()
        out_path = _safe_output_file(output_name or f"poll_{uuid.uuid4().hex[:8]}.jpg", ".jpg")
        out_path.write_bytes(r.content)
        return {
            "ok": True,
            "provider": f"pollinations/{model}",
            "path": str(out_path),
            "url": f"/api/generated/{out_path.name}",
            "bytes": len(r.content),
        }
    except Exception as e:
        return {"ok": False, "error": f"Error Pollinations: {e}"}


@mcp.tool()
def video_create_slideshow(
    image_paths: List[str],
    audio_path: str = "",
    output_name: str = "",
    seconds_per_image: float = 4.0,
) -> Dict[str, Any]:
    """Crea un video MP4 H.264 real usando FFmpeg combinando imágenes locales y pista de audio opcional."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        return {"ok": False, "error": "FFmpeg no encontrado en PATH ni _integrations/ffmpeg/."}
    valid_imgs = [Path(p) for p in (image_paths or []) if Path(p).is_file()]
    if not valid_imgs:
        return {"ok": False, "error": "Debes proporcionar al menos una ruta de imagen existente."}

    dur = max(0.5, min(float(seconds_per_image or 4.0), 30.0))
    out_path = _safe_output_file(output_name or f"video_{uuid.uuid4().hex[:8]}.mp4", ".mp4")
    list_file = GENERATED_DIR / f"concat_{uuid.uuid4().hex[:8]}.txt"
    try:
        lines: List[str] = []
        for img in valid_imgs:
            safe_p = str(img.resolve()).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{safe_p}'")
            lines.append(f"duration {dur}")
        safe_last = str(valid_imgs[-1].resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{safe_last}'")
        list_file.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
        ]
        has_audio = bool(audio_path and Path(audio_path).is_file())
        if has_audio:
            cmd.extend(["-i", str(Path(audio_path).resolve())])
        cmd.extend([
            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
            "-c:v", "libx264", "-r", "24",
        ])
        if has_audio:
            cmd.extend(["-c:a", "aac", "-shortest"])
        cmd.append(str(out_path))

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0 or not out_path.is_file():
            return {"ok": False, "error": f"FFmpeg falló ({proc.returncode}): {proc.stderr[-500:]}"}
        return {
            "ok": True,
            "path": str(out_path),
            "url": f"/api/generated/{out_path.name}",
            "bytes": out_path.stat().st_size,
        }
    finally:
        if list_file.exists():
            list_file.unlink()


if __name__ == "__main__":
    mcp.run()
