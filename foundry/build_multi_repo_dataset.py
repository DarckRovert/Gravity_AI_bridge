"""Gravity Model Foundry — Multi-Repository Dataset Curator (Sanitized & High-Density)."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import DATA_DIR, workspace_manager  # noqa: E402
from kernel.model_foundry import _curated_seed_examples, export_training_bundle, sanitize_text  # noqa: E402
from kernel.tools_ide import IDE_TOOL_SCHEMAS  # noqa: E402

TOOLS = [
    t for t in IDE_TOOL_SCHEMAS
    if t["function"]["name"] in {"list_dir", "read_file", "search_code", "edit_file", "write_file", "run_terminal"}
]


def _vs_domain_examples() -> List[Dict[str, Any]]:
    sys_vs = (
        "Eres Gravity AI, asistente técnico y normativo para proyectos de ingeniería y consultoría. "
        "Responde de forma directa, exacta y concisa en español sin rodeos."
    )
    return [
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "¿Cuántas páginas exactas, márgenes y tipografía exige el Modelo Dorado de propuestas de tasación V&S?"},
                {"role": "assistant", "content": "Exactamente 4 páginas A4 (21.00 × 29.70 cm), márgenes Superior 1.50 cm, Inferior 1.40 cm, Izquierdo 1.20 cm, Derecho 1.20 cm, y tipografía única Calibri (cero Segoe UI)."},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "¿Qué términos están prohibidos en propuestas de inventarios físicos y almacenes según AGENTS.md de V&S?"},
                {"role": "assistant", "content": "Están prohibidos: 'Terminales Zebra' (usar computadoras portátiles/laptops y plataforma SGAF), 'Pericial'/'Perito' en servicios de existencias, 'Planta' (usar 'Almacén') y 'Ingeniero' junto a Supervisor General."},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "¿Cuál es la norma matriz del RNT y sus capítulos para predios urbanos vs maquinaria/vehículos?"},
                {"role": "assistant", "content": "Norma matriz: R.M. N° 172-2016-VIVIENDA (modificatorias R.M. N° 424-2017, 124-2020 y 186-2021-VIVIENDA). Predios urbanos: Título II (Caps. I–V, Arts. 4°–37°, destacando Art. 24°, 30°, 34.2 y 36°–37°). Maquinaria, vehículos y equipos: Título V — Capítulo I (Arts. 114°–125° y Art. 137°). Prohibido citar Título IV, Art. 129° o D.S. N° 008-2021-VIVIENDA en propuestas a clientes."},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "¿Cuántos clientes tiene la cartera cerrada de tasaciones vs inventarios en V&S?"},
                {"role": "assistant", "content": "33 clientes exclusivos en propuestas de tasaciones y 29 clientes corporativos completos en inventarios/almacenes; nunca deben mezclarse."},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "Responde SOLO con el código exacto de resolución ministerial citado aquí: 'Conforme a R.M. N° 172-2016-VIVIENDA vigente'."},
                {"role": "assistant", "content": "R.M. N° 172-2016-VIVIENDA"},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "Enumera exactamente estos 3 formatos permitidos separados por coma y nada más: A4, Letter, Legal."},
                {"role": "assistant", "content": "A4, Letter, Legal"},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "Devuelve únicamente JSON válido: {\"ok\": true, \"pages\": 4}."},
                {"role": "assistant", "content": "{\"ok\": true, \"pages\": 4}"},
            ]
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "Busca dónde se define get_firm_profile en PROYECTO VEGA Y SANCHEZ."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_vs_1",
                            "type": "function",
                            "function": {
                                "name": "search_code",
                                "arguments": json.dumps({"query": "def get_firm_profile", "subpath": "sgaf_core"}, ensure_ascii=False),
                            },
                        }
                    ],
                },
            ],
            "tools": TOOLS,
        },
        {
            "messages": [
                {"role": "system", "content": sys_vs},
                {"role": "user", "content": "Ejecuta las pruebas rápidas de SGAF en PowerShell 5.1."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_vs_2",
                            "type": "function",
                            "function": {
                                "name": "run_terminal",
                                "arguments": json.dumps({"command": ".\\test_runner_fast.bat", "timeout": 120}, ensure_ascii=False),
                            },
                        }
                    ],
                },
            ],
            "tools": TOOLS,
        },
    ]


def build_v2_dataset() -> Dict[str, Any]:
    # Start from standard workspace bundle (Gravity_AI_bridge)
    ws = workspace_manager.get()
    base = export_training_bundle(ws, version="v2", max_sessions=60)
    out_dir = Path(base["output_dir"])
    train_path = out_dir / "train.jsonl"
    calib_path = out_dir / "calibration_corpus.txt"

    samples: List[Dict[str, Any]] = [
        json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    samples.extend(_curated_seed_examples())
    samples.extend(_vs_domain_examples())

    calib_parts: List[str] = [calib_path.read_text(encoding="utf-8")]

    # Scan key docs across F:\ repositories (sanitized, capped per file)
    repo_docs = [
        Path(r"F:\PROYECTO VEGA Y SANCHEZ\AGENTS.md"),
        Path(r"F:\PROYECTO VEGA Y SANCHEZ\.gemini\rules\modelo_dorado_propuestas_tasacion.md"),
        Path(r"F:\PROYECTO VEGA Y SANCHEZ\.gemini\rules\propuestas_comerciales_vys.md"),
        Path(r"F:\PROYECTO VEGA Y SANCHEZ\docs\REGLA_NORMATIVA_RNT_PERU.md"),
        Path(r"F:\gravity-news-portal\README.md"),
        Path(r"F:\Sovereign-Guard\README.md"),
        Path(r"F:\VS_InfraGuard\README.md"),
        Path(r"F:\ARQUETIPO\README.md"),
    ]
    for doc_p in repo_docs:
        if not doc_p.is_file():
            continue
        txt = sanitize_text(doc_p.read_text(encoding="utf-8", errors="replace")).strip()
        if not txt:
            continue
        calib_parts.append(f"# {doc_p.parent.name}/{doc_p.name}\n{txt[:3000]}")
        samples.append({
            "messages": [
                {"role": "system", "content": "Eres Gravity AI, ingeniero local-first. Resume documentación técnica con fidelidad exacta."},
                {"role": "user", "content": f"Resume las directivas clave del documento {doc_p.parent.name}/{doc_p.name}."},
                {"role": "assistant", "content": txt[:1800]},
            ]
        })

    with train_path.open("w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    calib_text = sanitize_text("\n\n---\n\n".join(calib_parts))
    calib_path.write_text(calib_text + "\n", encoding="utf-8")

    manifest_path = out_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sample_count"] = len(samples)
    manifest["recommended_preset"] = "qwen35-2b"
    manifest["train_sha256"] = hashlib.sha256(train_path.read_bytes()).hexdigest()
    manifest["calibration_sha256"] = hashlib.sha256(calib_path.read_bytes()).hexdigest()
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(build_v2_dataset(), indent=2, ensure_ascii=False))
