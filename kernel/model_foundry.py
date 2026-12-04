"""Gravity Model Foundry — Dataset Curation, Secret Sanitization & Local Custom GGUF Management."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from kernel.config import APP_ROOT, CUSTOM_MODELS_DIR, DATA_DIR, WorkspaceConfig, list_custom_gguf_models
from kernel.skills import SkillRegistry
from kernel.tools_ide import IDE_TOOL_SCHEMAS

FOUNDRY_DIR = APP_ROOT / "foundry"
DATASETS_DIR = DATA_DIR / "foundry_datasets"

BASE_PRESETS: Dict[str, Dict[str, Any]] = {
    "qwen35-2b": {
        "id": "qwen35-2b",
        "hf_model": "unsloth/Qwen3.5-2B",
        "load_in_4bit": False,
        "quant": "Q4_K_M",
        "target_gb": 1.6,
        "vision": True,
        "notes": "Máxima velocidad en 780M, 262K ctx híbrido DeltaNet, visión + tool-calling.",
    },
    "gemma4-e2b": {
        "id": "gemma4-e2b",
        "hf_model": "unsloth/Gemma-4-E2B",
        "load_in_4bit": False,
        "quant": "Q4_K_M",
        "target_gb": 2.3,
        "vision": True,
        "notes": "Visión nativa PDF de primera clase y TTFT ultrabajo.",
    },
    "qwen35-4b": {
        "id": "qwen35-4b",
        "hf_model": "unsloth/Qwen3.5-4B",
        "load_in_4bit": False,
        "quant": "IQ4_XS",
        "target_gb": 2.5,
        "vision": True,
        "notes": "Mayor capacidad normativa dentro de 4 GB VRAM usando IQ4_XS + imatrix.",
    },
}

_SECRET_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_GEMINI_KEY]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"nvapi-[A-Za-z0-9_-]{20,}"), "[REDACTED_NVIDIA_KEY]"),
    (re.compile(r"fc-[A-Za-z0-9]{16,}"), "[REDACTED_FIRECRAWL_KEY]"),
    (re.compile(r"xox[baprs]-[0-9A-Za-z-]{16,}"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"), "[REDACTED_TELEGRAM_TOKEN]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._-]{16,}"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(r"(?im)^([A-Z0-9_]*(?:API_KEY|SECRET|TOKEN|PASSWORD|ACCESS_KEY)[A-Z0-9_]*\s*=\s*)([^\r\n#]+)"),
        r"\1[REDACTED]",
    ),
]


def sanitize_text(text: str) -> str:
    """Redacts API keys, tokens, and .env credentials before exporting training data."""
    out = text or ""
    for pat, repl in _SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _curated_seed_examples() -> List[Dict[str, Any]]:
    sys_msg = (
        "Eres Gravity AI, un ingeniero y auditor técnico local-first. "
        "Responde en español técnico preciso, usa herramientas exactamente según su esquema JSON "
        "y valida documentos normativos de forma determinista."
    )
    compact_tools = [
        t for t in IDE_TOOL_SCHEMAS
        if t["function"]["name"] in {"list_dir", "read_file", "search_code", "edit_file", "run_terminal"}
    ] + [
        {
            "type": "function",
            "function": {
                "name": "audit_document",
                "description": "Audita determinísticamente páginas, formato y términos obligatorios/prohibidos de un PDF o texto.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "expected_pages": {"type": "integer"},
                        "expected_format": {"type": "string"},
                        "required_terms": {"type": "array", "items": {"type": "string"}},
                        "forbidden_terms": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "inspect_pdf",
                "description": "Inspecciona visualmente las páginas de un PDF para detectar cortes, desbordes o tablas rotas.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "prompt": {"type": "string"},
                        "pages": {"type": "string"},
                    },
                    "required": ["path"],
                },
            },
        },
    ]

    return [
        {
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Lee las primeras 100 líneas de server/app.py antes de proponer cambios."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_seed_1",
                            "type": "function",
                            "function": {
                                "name": "read_file",
                                "arguments": json.dumps({"path": "server/app.py", "start_line": 1, "end_line": 100}, ensure_ascii=False),
                            },
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "call_seed_1", "content": '{"path":"server/app.py","total_lines":571}'},
                {"role": "assistant", "content": "He leído las líneas 1-100 de `server/app.py` (total 571 líneas). Indica qué ajuste deseas aplicar."},
            ],
            "tools": compact_tools,
        },
        {
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Valida que propuesta.pdf tenga exactamente 4 páginas A4, cite R.M. N° 172-2016-VIVIENDA y no contenga la palabra Pericial."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_seed_2",
                            "type": "function",
                            "function": {
                                "name": "audit_document",
                                "arguments": json.dumps(
                                    {
                                        "path": "propuesta.pdf",
                                        "expected_pages": 4,
                                        "expected_format": "A4",
                                        "required_terms": ["R.M. N° 172-2016-VIVIENDA"],
                                        "forbidden_terms": ["Pericial"],
                                    },
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "call_seed_2", "content": '{"ok":true,"passed":true,"summary":{"page_count":4}}'},
                {"role": "assistant", "content": "Auditoría determinista `PASS`: `propuesta.pdf` tiene 4 páginas A4, incluye `R.M. N° 172-2016-VIVIENDA` y no contiene `Pericial`."},
            ],
            "tools": compact_tools,
        },
        {
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Revisa visualmente la página 1 y 2 de propuesta.pdf por cortes o tablas desbordadas."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_seed_3",
                            "type": "function",
                            "function": {
                                "name": "inspect_pdf",
                                "arguments": json.dumps(
                                    {"path": "propuesta.pdf", "pages": "1-2", "prompt": "Verifica márgenes, tablas cortadas y legibilidad."},
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    ],
                },
            ],
            "tools": compact_tools,
        },
        {
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Cambia DEFAULT_PORT = 8000 por DEFAULT_PORT = 7860 en config.py de forma quirúrgica."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_seed_4",
                            "type": "function",
                            "function": {
                                "name": "edit_file",
                                "arguments": json.dumps(
                                    {"path": "config.py", "target": "DEFAULT_PORT = 8000", "replacement": "DEFAULT_PORT = 7860"},
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    ],
                },
            ],
            "tools": compact_tools,
        },
        {
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "Ejecuta el script generar_propuesta.py en el workspace actual."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_seed_5",
                            "type": "function",
                            "function": {
                                "name": "run_terminal",
                                "arguments": json.dumps({"command": "python generar_propuesta.py", "timeout": 60}, ensure_ascii=False),
                            },
                        }
                    ],
                },
            ],
            "tools": compact_tools,
        },
    ]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def export_training_bundle(
    workspace: WorkspaceConfig,
    version: str = "v1",
    max_sessions: int = 60,
) -> Dict[str, Any]:
    """Exports sanitized train.jsonl, calibration_corpus.txt, and manifest.json for Unsloth + llama-imatrix."""
    slug_ver = re.sub(r"[^a-zA-Z0-9_-]+", "-", (version or "v1").strip().lower()).strip("-") or "v1"
    out_dir = DATASETS_DIR / f"gravity_{slug_ver}"
    out_dir.mkdir(parents=True, exist_ok=True)

    samples: List[Dict[str, Any]] = list(_curated_seed_examples())
    calibration_chunks: List[str] = []

    root = Path(workspace.root_path)
    for fname in ("AGENTS.md", ".antigravityrules"):
        fp = root / fname
        if fp.is_file():
            txt = sanitize_text(fp.read_text(encoding="utf-8", errors="replace")).strip()
            if txt:
                calibration_chunks.append(f"# {fname}\n{txt[:4000]}")
                samples.append({
                    "messages": [
                        {"role": "system", "content": "Eres Gravity AI. Cumple estrictamente las reglas normativas del proyecto."},
                        {"role": "user", "content": f"Resume las reglas obligatorias definidas en {fname} para este proyecto."},
                        {"role": "assistant", "content": txt[:2400]},
                    ]
                })

    skills = SkillRegistry(workspace)
    for sk in skills.list_skills():
        loaded = skills.load_skill(sk["name"])
        if loaded and loaded.get("instructions"):
            instr = sanitize_text(loaded["instructions"]).strip()
            calibration_chunks.append(f"# Skill {sk['name']}\n{instr[:2000]}")
            samples.append({
                "messages": [
                    {"role": "system", "content": "Eres Gravity AI. Sigue los flujos operativos definidos en las skills."},
                    {"role": "user", "content": f"¿Cómo debes proceder al ejecutar la skill '{sk['name']}'?"},
                    {"role": "assistant", "content": instr[:1800]},
                ]
            })

    # Extract real successful user/assistant turns from memory.db
    db_path = Path(workspace.memory_db)
    session_turns_added = 0
    if db_path.is_file():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            sess_rows = conn.execute(
                "SELECT id FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (max(1, int(max_sessions or 60)),),
            ).fetchall()
            for sr in sess_rows:
                msg_rows = conn.execute(
                    "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id ASC",
                    (sr["id"],),
                ).fetchall()
                convo: List[Dict[str, str]] = [
                    {"role": "system", "content": "Eres Gravity AI, asistente técnico local-first preciso y conciso."}
                ]
                for mr in msg_rows:
                    role = mr["role"]
                    content = sanitize_text(str(mr["content"] or "")).strip()
                    if role not in ("user", "assistant") or not content:
                        continue
                    if role == "assistant" and content.startswith("Error:"):
                        continue
                    convo.append({"role": role, "content": content[:3000]})
                    calibration_chunks.append(content[:1200])
                if len(convo) >= 3 and any(m["role"] == "assistant" for m in convo):
                    samples.append({"messages": convo})
                    session_turns_added += 1
        except Exception:
            pass
        finally:
            conn.close()

    # Add curated JSON + Python + Spanish technical blocks to calibration corpus
    for s in samples[:8]:
        calibration_chunks.append(json.dumps(s, ensure_ascii=False))

    train_path = out_dir / "train.jsonl"
    with train_path.open("w", encoding="utf-8") as f:
        for item in samples:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    calib_path = out_dir / "calibration_corpus.txt"
    calib_text = sanitize_text("\n\n---\n\n".join(calibration_chunks))
    calib_path.write_text(calib_text + "\n", encoding="utf-8")

    manifest = {
        "version": slug_ver,
        "workspace_id": workspace.id,
        "workspace_root": workspace.root_path,
        "recommended_preset": "qwen35-2b",
        "sample_count": len(samples),
        "session_conversations_included": session_turns_added,
        "train_jsonl": str(train_path),
        "train_sha256": _sha256_file(train_path),
        "calibration_corpus": str(calib_path),
        "calibration_sha256": _sha256_file(calib_path),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    return {"ok": True, "output_dir": str(out_dir), "manifest": manifest}


def get_foundry_status() -> Dict[str, Any]:
    """Returns custom GGUFs, exported training bundles, presets, and foundry script paths."""
    CUSTOM_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)

    datasets: List[Dict[str, Any]] = []
    for d in sorted(DATASETS_DIR.iterdir(), reverse=True):
        if not d.is_dir() or d.name == "benchmarks":
            continue
        mf = d / "manifest.json"
        if mf.is_file():
            try:
                datasets.append(json.loads(mf.read_text(encoding="utf-8")))
            except Exception:
                datasets.append({"version": d.name, "output_dir": str(d)})

    return {
        "custom_models_dir": str(CUSTOM_MODELS_DIR),
        "custom_models": list_custom_gguf_models(),
        "datasets_dir": str(DATASETS_DIR),
        "datasets": datasets,
        "presets": list(BASE_PRESETS.values()),
        "foundry_files": {
            "train_script": str(FOUNDRY_DIR / "train_gravity_model.py"),
            "notebook": str(FOUNDRY_DIR / "Gravity_Model_Foundry.ipynb"),
            "distill_script": str(FOUNDRY_DIR / "distill_dataset.py"),
            "benchmark_script": str(FOUNDRY_DIR / "benchmark_model.py"),
        },
        "lemonade_extra_dir_cmd": f'lemonade config set extra_models_dir="{CUSTOM_MODELS_DIR}"',
    }
