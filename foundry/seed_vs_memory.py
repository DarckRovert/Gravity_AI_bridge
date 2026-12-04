"""Siembra idempotente de conocimiento corporativo y técnico de Vega y Sánchez Consultores S.A.C.
en la memoria híbrida (SQLite FTS5 + Embeddings) de un workspace de Gravity AI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import WorkspaceConfig, workspace_manager  # noqa: E402
from kernel.memory import WorkspaceMemory  # noqa: E402

DEFAULT_VS_WORKSPACE = r"F:\PROYECTO VEGA Y SANCHEZ"

VS_KNOWLEDGE_CARDS: List[Dict[str, str]] = [
    {
        "category": "project_knowledge",
        "tags": "vega_y_sanchez,corporativo,ruc,contacto",
        "content": (
            "Vega y Sánchez Consultores S.A.C. (RUC 20536779320) es una firma peruana de ingeniería patrimonial "
            "con más de 16 años de trayectoria continua (2010–2026) y 50+ organizaciones clientes (33 en tasaciones y "
            "29 en inventarios corporativos). Sede: Calle Central Mz. B Lt. 17 Of. 301, Urb. Los Girasoles, La Molina, "
            "Lima, Perú. Tel/WhatsApp: +51 997 754 542. Correo: gvega@vegaysanchez.com. Web: https://www.vegaysanchez.com "
            "y portal técnico https://vegaysanchez.github.io/."
        ),
    },
    {
        "category": "project_knowledge",
        "tags": "tasaciones,rnt,ross_heidecke,repev_sbs",
        "content": (
            "Tasaciones Reglamentarias Vega & Sánchez: rige el RNT (R.M. N° 172-2016-VIVIENDA y modificatorias "
            "R.M. N° 424-2017, 124-2020, 186-2021-VIVIENDA) y respaldo REPEV SBS N° 03225-2021. "
            "Predios urbanos: Título II (Capítulos I–V, Arts. 4°–37°, Art. 24° comparables, Art. 34.2 obras en proceso). "
            "Bienes muebles, maquinaria, equipos y flotas: Título V — Capítulo I (Arts. 114°–125°, flujo VSN -> Ot/RES -> "
            "depreciación D(E/T) Ross-Heidecke -> Go Tabla N° 14 -> VC). Pólizas TREC a Valor de Reposición a Nuevo (VRN). "
            "Prohibido citar Título IV, Art. 129°, D.S. 008-2021-VIVIENDA, 880-97 o 1515-2000."
        ),
    },
    {
        "category": "project_knowledge",
        "tags": "inventarios,nic16,nic2,sunat,ple",
        "content": (
            "Inventarios Físicos y Saneamiento Tributario SUNAT: (1) Activo Fijo (NIC 16, SBN, RAEE, PLE 070100/070400): "
            "etiquetado 3M poliéster plata Code 128B/QR o placas metálicas remachadas, jerarquías Padre-Hijo y cruce "
            "algorítmico ERP (SAP, Oracle, Concar, Spring). (2) Existencias (NIC 2, PLE 120100): doble conteo ciego, FEFO, "
            "mermas/desmedros. (3) Digitación y escaneo 1:1 (facturas, DUAs, leasing), reconstrucción PLE 7.1 (36 campos), "
            "expedientes de baja Art. 43° LIR (IR 29.5%), Cuenta 339 Obras en Curso, cédula NIC 12 y fehaciencia RTF."
        ),
    },
    {
        "category": "project_knowledge",
        "tags": "sgaf,campo,pwa,desktop,firma_tactil",
        "content": (
            "Plataforma SGAF v5.5.0 (propia, 0 licencias externas, cifrado AES-256 + RSA 2048-bit, 316 tests): "
            "Modo 1 Laptops Windows (`sgaf_desktop/main.py`, `sgaf_desktop/sgaf_desktop.py`, conexión a `sgaf_hub/server.py` "
            "puerto 8765, conciliación húngara/scipy de 15k bienes en ~2.2s y 50k+ en ~8s, Firma Táctil en Pantalla en "
            "sgaf_desktop.py:1033-1041). Modo 2 Terminal PWA Brigada de Campo offline-first Android/iOS (`portal_web/index.html`, "
            "HID/cámara, GPS, foto dual forense, QR HMAC-SHA256). El SGAF-V&S nunca usa ni menciona terminales Zebra."
        ),
    },
    {
        "category": "rule",
        "tags": "modelo_dorado,propuestas,uso_interno",
        "content": (
            "Reglas Modelo Dorado de Propuestas V&S: exactamente 4 páginas A4 (márgenes 1.5 / 1.4 / 1.2 / 1.2 cm) y "
            "tipografía única Calibri (cero Segoe UI). Cartera exclusiva: 33 clientes de tasaciones y 29 clientes corporativos "
            "de inventarios. Prohibido incluir archivos de Uso_Interno_VS/ (Checklist_Revision_Interna_*, "
            "Contexto_Editable_*.yaml, 0_Presentacion_Ejecutiva_Socios_VS.html, SGAF_Host_Vega_y_Sanchez.html) en "
            "EXPEDIENTE_COMPLETO_VEGA_Y_SANCHEZ.zip ni Entregables_Para_Envio/."
        ),
    },
]


def resolve_target_workspace(workspace_path: str) -> WorkspaceConfig:
    target = Path(workspace_path).resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Workspace no encontrado: {target}")
    for existing in workspace_manager.list_workspaces():
        if Path(existing.root_path).resolve() == target:
            return existing
    wid = f"adhoc-{hashlib.sha1(str(target).encode('utf-8')).hexdigest()[:10]}"
    return workspace_manager._build_workspace(wid, target.name or "workspace", str(target))


def seed_vs_memory(workspace_path: str = DEFAULT_VS_WORKSPACE, query_check: str = "tasación RNT Ross-Heidecke") -> Dict[str, object]:
    ws = resolve_target_workspace(workspace_path)
    mem = WorkspaceMemory(ws)
    existing_contents = {m["content"].strip() for m in mem.list_memories(limit=500)}

    added = 0
    skipped = 0
    for card in VS_KNOWLEDGE_CARDS:
        content = card["content"].strip()
        if content in existing_contents:
            skipped += 1
            continue
        mem.save_memory(
            content=content,
            category=card["category"],
            tags=card["tags"],
            pinned=True,
        )
        existing_contents.add(content)
        added += 1

    hits = mem.hybrid_search(query_check, top_k=2)
    return {
        "ok": True,
        "workspace_id": ws.id,
        "workspace_root": ws.root_path,
        "added": added,
        "skipped": skipped,
        "total_cards": len(VS_KNOWLEDGE_CARDS),
        "sample_search_hits": [{"id": h["id"], "score": h.get("score"), "category": h["category"]} for h in hits],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Siembra conocimiento V&S en memoria híbrida de Gravity AI.")
    parser.add_argument("--workspace", default=DEFAULT_VS_WORKSPACE, help="Ruta raíz del workspace destino.")
    args = parser.parse_args()
    print(json.dumps(seed_vs_memory(args.workspace), indent=2, ensure_ascii=False))
