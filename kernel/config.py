"""Gravity V2 — Configuration & Isolated Project Workspaces."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

APP_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = APP_ROOT / "data"
WORKSPACES_DATA_DIR = DATA_DIR / "workspaces"
WORKSPACES_JSON = DATA_DIR / "workspaces.json"
CUSTOM_MODELS_DIR = DATA_DIR / "custom_models"

# Load root .env
load_dotenv(APP_ROOT / ".env", override=False)


class WorkspaceConfig(BaseModel):
    id: str
    name: str
    root_path: str
    memory_db: str
    memory_md: str
    snapshots_dir: str
    sessions_db: str
    created_at: str = ""


class AppSettings(BaseModel):
    lemonade_url: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_URL", "http://127.0.0.1:13305").rstrip("/")
    )
    lemonade_api_key: str = Field(default_factory=lambda: os.environ.get("LEMONADE_API_KEY", ""))
    default_model: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_DEFAULT_MODEL", "Gemma-4-E4B-it-GGUF")
    )
    fast_model: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_FAST_MODEL", "Gemma-4-E4B-it-GGUF")
    )
    vision_model: str = Field(
        default_factory=lambda: os.environ.get(
            "LEMONADE_VISION_MODEL",
            os.environ.get("LEMONADE_DEFAULT_MODEL", "Gemma-4-E4B-it-GGUF"),
        )
    )
    reasoning_model: str = Field(
        default_factory=lambda: os.environ.get(
            "LEMONADE_REASONING_MODEL",
            os.environ.get("LEMONADE_DEFAULT_MODEL", "Gemma-4-E4B-it-GGUF"),
        )
    )
    embed_model: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_EMBED_MODEL", "nomic-embed-text-v2-moe-GGUF")
    )
    stt_model: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_STT_MODEL", "Whisper-Large-v3-Turbo")
    )
    tts_model: str = Field(
        default_factory=lambda: os.environ.get("LEMONADE_TTS_MODEL", "kokoro-v1")
    )
    tts_voice: str = Field(default_factory=lambda: os.environ.get("LEMONADE_TTS_VOICE", "af_heart"))
    server_port: int = Field(default_factory=lambda: int(os.environ.get("GRAVITY_PORT", "7860")))


def find_ripgrep() -> Optional[str]:
    """Locate rg.exe in PATH or Bionic bundled utils."""
    in_path = shutil.which("rg")
    if in_path:
        return in_path
    bionic_rg = Path(os.path.expanduser("~")) / ".lmstudio" / "apps" / "bionic" / ".internal" / "utils" / "rg.exe"
    if bionic_rg.is_file():
        return str(bionic_rg)
    return None


def find_ffmpeg() -> Optional[str]:
    """Locate ffmpeg.exe in PATH or local _integrations/ffmpeg/bin."""
    in_path = shutil.which("ffmpeg")
    if in_path:
        return in_path
    bundled = APP_ROOT / "_integrations" / "ffmpeg" / "bin" / "ffmpeg.exe"
    if bundled.is_file():
        return str(bundled)
    return None


class WorkspaceManager:
    """Thread-safe manager for isolated project workspaces."""

    def __init__(self, json_path: Path = WORKSPACES_JSON, data_dir: Path = WORKSPACES_DATA_DIR) -> None:
        self._lock = threading.RLock()
        self.json_path = json_path
        self.data_dir = data_dir
        self._ensure_initialized()

    def _slug(self, text: str) -> str:
        s = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
        return s or "workspace"

    def _build_workspace(self, ws_id: str, name: str, root_path: str) -> WorkspaceConfig:
        ws_dir = self.data_dir / ws_id
        ws_dir.mkdir(parents=True, exist_ok=True)
        snaps = ws_dir / "snapshots"
        snaps.mkdir(parents=True, exist_ok=True)
        mem_md = ws_dir / "MEMORY.md"
        if not mem_md.exists():
            mem_md.write_text(f"# Memoria Viva — {name}\n\n", encoding="utf-8")
        from datetime import datetime, timezone

        return WorkspaceConfig(
            id=ws_id,
            name=name,
            root_path=str(Path(root_path).resolve()),
            memory_db=str(ws_dir / "memory.db"),
            memory_md=str(mem_md),
            snapshots_dir=str(snaps),
            sessions_db=str(ws_dir / "memory.db"),
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def _ensure_initialized(self) -> None:
        with self._lock:
            self.json_path.parent.mkdir(parents=True, exist_ok=True)
            self.data_dir.mkdir(parents=True, exist_ok=True)
            if not self.json_path.exists():
                default_ws = self._build_workspace("gravity-ai", "Gravity AI", str(APP_ROOT))
                self._write_all({"active_id": default_ws.id, "workspaces": [default_ws.model_dump()]})

    def _read_all(self) -> Dict:
        with self._lock:
            self._ensure_initialized()
            return json.loads(self.json_path.read_text(encoding="utf-8"))

    def _write_all(self, data: Dict) -> None:
        with self._lock:
            self.json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def list_workspaces(self) -> List[WorkspaceConfig]:
        data = self._read_all()
        return [WorkspaceConfig(**w) for w in data.get("workspaces", [])]

    def get_active_id(self) -> str:
        return self._read_all().get("active_id", "gravity-ai")

    def get(self, ws_id: Optional[str] = None) -> WorkspaceConfig:
        data = self._read_all()
        target_id = ws_id or data.get("active_id")
        for w in data.get("workspaces", []):
            if w["id"] == target_id:
                return WorkspaceConfig(**w)
        workspaces = data.get("workspaces", [])
        if workspaces:
            return WorkspaceConfig(**workspaces[0])
        raise ValueError("No workspaces configured")

    def create(self, name: str, root_path: str) -> WorkspaceConfig:
        resolved = Path(root_path).resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError(f"La ruta no existe o no es un directorio: {root_path}")
        with self._lock:
            data = self._read_all()
            base_id = self._slug(name)
            existing_ids = {w["id"] for w in data.get("workspaces", [])}
            ws_id = base_id
            idx = 2
            while ws_id in existing_ids:
                ws_id = f"{base_id}-{idx}"
                idx += 1
            ws = self._build_workspace(ws_id, name, str(resolved))
            data.setdefault("workspaces", []).append(ws.model_dump())
            data["active_id"] = ws.id
            self._write_all(data)
            return ws

    def set_active(self, ws_id: str) -> WorkspaceConfig:
        with self._lock:
            data = self._read_all()
            if not any(w["id"] == ws_id for w in data.get("workspaces", [])):
                raise ValueError(f"Workspace no encontrado: {ws_id}")
            data["active_id"] = ws_id
            self._write_all(data)
            return self.get(ws_id)

    def delete(self, ws_id: str) -> bool:
        with self._lock:
            data = self._read_all()
            workspaces = data.get("workspaces", [])
            if len(workspaces) <= 1:
                raise ValueError("No se puede eliminar el último workspace.")
            filtered = [w for w in workspaces if w["id"] != ws_id]
            if len(filtered) == len(workspaces):
                return False
            data["workspaces"] = filtered
            if data.get("active_id") == ws_id:
                data["active_id"] = filtered[0]["id"]
            self._write_all(data)
            return True


def list_custom_gguf_models() -> List[Dict[str, object]]:
    """Lists local custom .gguf models placed inside data/custom_models."""
    CUSTOM_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, object]] = []
    for p in sorted(CUSTOM_MODELS_DIR.rglob("*.gguf")):
        if not p.is_file():
            continue
        size_gb = round(p.stat().st_size / (1024 ** 3), 2)
        items.append({
            "name": p.stem,
            "filename": p.name,
            "path": str(p),
            "size_gb": size_gb,
        })
    return items


settings = AppSettings()
workspace_manager = WorkspaceManager()
