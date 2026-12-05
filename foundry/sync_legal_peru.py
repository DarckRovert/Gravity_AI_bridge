"""Gravity AI — Sincronizador de Normativa Peruana Viva y Contexto Grounded."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import DATA_DIR, workspace_manager  # noqa: E402
from kernel.memory import WorkspaceMemory  # noqa: E402

CATALOG_PATH = Path(__file__).resolve().parent / "legal_peru_catalog.json"
UPDATES_INBOX_PATH = DATA_DIR / "legal_updates_inbox.json"

_RADAR_KEYWORDS = ("UIT", "EF/54.01", "172-2016-VIVIENDA", "SUNAT", "29733", "29783", "SIRE")
_RADAR_URLS = [
    "https://www.gob.pe/busquedas?contenido[]=normas&institucion[]=mef",
    "https://www.gob.pe/busquedas?contenido[]=normas&institucion[]=sunat",
]


def load_catalog(catalog_path: Path = CATALOG_PATH) -> List[Dict[str, Any]]:
    return json.loads(catalog_path.read_text(encoding="utf-8"))


def build_grounding_context(query: str, max_entries: int = 3) -> str:
    """Construye el bloque de contexto verificado relevante para la consulta."""
    catalog = load_catalog()
    q_low = (query or "").lower()
    selected: List[Dict[str, Any]] = []

    identity_item = next((x for x in catalog if x["id"] == "identidad_vega_sanchez"), None)
    if identity_item and any(k in q_low for k in ("vega", "sanchez", "sánchez", "ruc", "correo", "empresa", "telefono", "teléfono")):
        selected.append(identity_item)

    scored: List[tuple[int, Dict[str, Any]]] = []
    for item in catalog:
        if any(s["id"] == item["id"] for s in selected):
            continue
        score = sum(1 for kw in item.get("keywords", []) if kw.lower() in q_low)
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    for _, item in scored[:max_entries]:
        selected.append(item)

    if not selected and identity_item:
        selected.append(identity_item)

    lines = ["[CONTEXTO VERIFICADO GRAVITY AI — NO INVENTAR DATOS FUERA DE ESTA FICHA]"]
    for item in selected[: max_entries + 1]:
        normas = ", ".join(item.get("normas", []))
        lines.append(f"- {item['titulo']} ({normas}, {item['vigencia']}): {item['resumen']}")
    return "\n".join(lines)


def sync_catalog_to_memory(workspaces: List[str] | None = None) -> Dict[str, Any]:
    """Sincroniza el catálogo legal de las 6 ramas + identidad en WorkspaceMemory."""
    catalog = load_catalog()
    targets: List[tuple[str, Any]] = []

    if not workspaces:
        ws_main = workspace_manager.get(workspace_manager.get_active_id())
        if ws_main:
            targets.append((ws_main.name, ws_main))
        vs_path = str(Path(r"F:\PROYECTO VEGA Y SANCHEZ").resolve())
        for ws in workspace_manager.list_workspaces():
            if str(Path(ws.root_path).resolve()).lower() == vs_path.lower():
                targets.append((ws.name, ws))
                break
    else:
        for wp in workspaces:
            target_norm = str(Path(wp).resolve()).lower()
            found = next((w for w in workspace_manager.list_workspaces() if str(Path(w.root_path).resolve()).lower() == target_norm), None)
            if found:
                targets.append((found.name, found))

    summary: Dict[str, Any] = {"ok": True, "synced_at": datetime.now(timezone.utc).isoformat(), "workspaces": {}}
    for name, ws in targets:
        mem = WorkspaceMemory(ws)
        added = 0
        skipped = 0
        for item in catalog:
            marker = f"[{item['id']}]"
            content = f"{marker} {item['titulo']} ({', '.join(item.get('normas', []))}, {item['vigencia']}): {item['resumen']}"
            existing = mem.hybrid_search(marker, top_k=1)
            if existing and marker in existing[0].get("content", ""):
                skipped += 1
                continue
            mem.save_memory(content=content, category="legal_peru_catalog", pinned=True)
            added += 1
        summary["workspaces"][name] = {"added": added, "skipped": skipped}
    return summary


def check_legal_updates(timeout: float = 8.0) -> Dict[str, Any]:
    """Consulta fuentes públicas de gob.pe buscando menciones de normas clave."""
    alerts: List[Dict[str, str]] = []
    errors: List[str] = []
    for url in _RADAR_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GravityAI-LegalRadar/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            hits = [kw for kw in _RADAR_KEYWORDS if kw.lower() in html.lower()]
            if hits:
                alerts.append({"url": url, "matched_keywords": ", ".join(hits)})
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    payload = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "alerts": alerts,
        "errors": errors,
    }
    UPDATES_INBOX_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPDATES_INBOX_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main() -> None:
    p = argparse.ArgumentParser(description="Sincronizador de Normativa Peruana Viva para Gravity AI.")
    p.add_argument("--sync-memory", action="store_true", help="Sincroniza el catálogo en WorkspaceMemory.")
    p.add_argument("--check-updates", action="store_true", help="Consulta fuentes oficiales por cambios normativos.")
    args = p.parse_args()

    out: Dict[str, Any] = {}
    if args.sync_memory:
        out["sync_memory"] = sync_catalog_to_memory()
    if args.check_updates:
        out["check_updates"] = check_legal_updates()
    if not out:
        out["catalog_entries"] = len(load_catalog())
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
