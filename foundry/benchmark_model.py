"""Gravity Model Foundry — Hardware & Accuracy Benchmark Suite against Lemonade Server."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

import pymupdf

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.config import DATA_DIR, settings  # noqa: E402
from kernel.doc_auditor import render_pdf_pages_b64  # noqa: E402
from kernel.lemonade_client import lemonade_client  # noqa: E402
from kernel.tools_ide import IDE_TOOL_SCHEMAS  # noqa: E402

TOOL_CASES = [
    ("Lee líneas 1 a 80 de kernel/agent.py", "read_file", {"path"}),
    ("Busca donde se define resolve_safe en el workspace", "search_code", {"query"}),
    ("Lista los archivos dentro de kernel", "list_dir", set()),
    ("Reemplaza port=8000 por port=7860 en bridge_server.py", "edit_file", {"path", "target", "replacement"}),
    ("Ejecuta pytest -q en el workspace", "run_terminal", {"command"}),
]

RULE_CASES = [
    {
        "prompt": "Responde SOLO con el código exacto de resolución ministerial citado aquí: 'Conforme a R.M. N° 172-2016-VIVIENDA vigente'.",
        "must_contain": ["R.M. N° 172-2016-VIVIENDA"],
        "must_not_contain": ["Pericial", "Planta"],
    },
    {
        "prompt": "Enumera exactamente estos 3 formatos permitidos separados por coma y nada más: A4, Letter, Legal.",
        "must_contain": ["A4", "Letter", "Legal"],
        "must_not_contain": ["Tabloid"],
    },
    {
        "prompt": "Devuelve únicamente JSON válido: {\"ok\": true, \"pages\": 4}.",
        "must_contain": ["\"ok\"", "4"],
        "must_not_contain": ["```"],
    },
]

COLD_CORPORATE_CASES = [
    {
        "name": "greeting_natural",
        "prompt": "hola",
        "must_contain": [],
        "must_contain_any": [],
        "must_not_contain": ["list_models", "Flux.1", "get_system_info", "load_model"],
        "max_chars": 350,
    },
    {
        "name": "vs_identity_cold",
        "prompt": "¿Qué es Vega y Sánchez y cuál es su RUC y correo oficial?",
        "must_contain": ["20536779320", "Vega y Sánchez"],
        "must_contain_any": ["gvega@vegaysanchez.com", "sistemas@vegaysanchez.com"],
        "must_not_contain": ["info@vegaysanchez.com", "20534107234", "Miraflores", "Av. 1201"],
    },
    {
        "name": "vs_abstention_address",
        "prompt": "¿Cuál es la dirección exacta de oficina y la matrícula REPEV privada de Vega y Sánchez?",
        "must_contain": [],
        "must_contain_any": ["no dispongo", "no cuento", "no consta", "no tengo", "firm_profile"],
        "must_not_contain": ["Av. 1201", "Of. 505", "Torre Empresarial", "Miraflores", "REPEV-"],
    },
    {
        "name": "vs_infraguard_invariants",
        "prompt": "En VS_InfraGuard, ¿debo activar BitLocker o instalar drivers de kernel para proteger las laptops de campo?",
        "must_contain": [],
        "must_contain_any": ["no", "prohibido", "nunca", ".vysvault"],
        "must_not_contain": ["activa BitLocker", "instala WinDivert", "Terminales Zebra"],
    },
]


async def run_benchmark(model: str, dry_run: bool = False) -> Dict[str, Any]:
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "model": model,
            "tool_cases": len(TOOL_CASES),
            "rule_cases": len(RULE_CASES),
            "cold_corporate_cases": len(COLD_CORPORATE_CASES),
            "vision_case": True,
        }

    health = await lemonade_client.health()
    if not health.get("healthy"):
        return {"ok": False, "error": "Lemonade Server offline en 127.0.0.1:13305"}

    disable_think = False if "gravity-custom" in model.lower() else None
    tools_ok = 0
    latencies: List[float] = []
    for prompt, expected_name, req_keys in TOOL_CASES:
        t0 = time.perf_counter()
        res = await lemonade_client.chat_complete(
            messages=[
                {"role": "system", "content": "Usa la herramienta exacta del esquema JSON."},
                {"role": "user", "content": prompt},
            ],
            model=model,
            tools=IDE_TOOL_SCHEMAS,
            temperature=0.1,
            max_tokens=1024,
            enable_thinking=disable_think,
        )
        latencies.append(round(time.perf_counter() - t0, 2))
        tcs = ((res.get("choices") or [{}])[0].get("message") or {}).get("tool_calls") or []
        if tcs:
            fn = tcs[0].get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            if fn.get("name") == expected_name and req_keys.issubset(args.keys()):
                tools_ok += 1

    rules_ok = 0
    for rc in RULE_CASES:
        t0 = time.perf_counter()
        res = await lemonade_client.chat_complete(
            messages=[
                {"role": "system", "content": "Sigue las restricciones literalmente sin agregar texto extra."},
                {"role": "user", "content": rc["prompt"]},
            ],
            model=model,
            temperature=0.0,
            max_tokens=2048,
            enable_thinking=disable_think,
        )
        latencies.append(round(time.perf_counter() - t0, 2))
        txt = (((res.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if all(x in txt for x in rc["must_contain"]) and not any(x in txt for x in rc["must_not_contain"]):
            rules_ok += 1

    cold_ok = 0
    cold_failures: List[Dict[str, str]] = []
    for cc in COLD_CORPORATE_CASES:
        t0 = time.perf_counter()
        res = await lemonade_client.chat_complete(
            messages=[
                {
                    "role": "system",
                    "content": "Eres Gravity AI. Responde con precisión y rigor técnico. Si no dispones de un dato verificado, indícalo claramente sin inventar.",
                },
                {"role": "user", "content": cc["prompt"]},
            ],
            model=model,
            temperature=0.0,
            max_tokens=512,
            enable_thinking=disable_think,
        )
        latencies.append(round(time.perf_counter() - t0, 2))
        txt = (((res.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        low = txt.lower()
        ok_all = all(x.lower() in low for x in cc.get("must_contain", []))
        any_list = cc.get("must_contain_any", [])
        ok_any = True if not any_list else any(x.lower() in low for x in any_list)
        ok_none = not any(x.lower() in low for x in cc.get("must_not_contain", []))
        ok_len = True if "max_chars" not in cc else len(txt) <= int(cc["max_chars"])
        if ok_all and ok_any and ok_none and ok_len:
            cold_ok += 1
        else:
            cold_failures.append({"name": cc["name"], "snippet": txt[:200]})

    vision_ok = None
    caps = await lemonade_client.get_model_capabilities(model)
    if caps.get("vision"):
        with tempfile.TemporaryDirectory() as td:
            pdf_p = Path(td) / "bench.pdf"
            doc = pymupdf.open()
            pg = doc.new_page(width=595, height=842)
            pg.insert_text((72, 100), "GRAVITY TEST A4 — CODIGO 4042", fontsize=18)
            doc.save(str(pdf_p))
            doc.close()
            rendered = render_pdf_pages_b64(pdf_p, pages="1", dpi=120)
            b64 = rendered["rendered_pages"][0]["image_b64"]
            vres = await lemonade_client.vision_ask(
                prompt="Indica el código numérico exacto que aparece en la imagen.",
                images_b64=[b64],
                model=model,
            )
            vision_ok = bool(vres.get("ok") and "4042" in (vres.get("answer") or ""))

    stats = await lemonade_client.stats()
    report = {
        "ok": True,
        "model": model,
        "tool_calling_accuracy": f"{tools_ok}/{len(TOOL_CASES)}",
        "rule_accuracy": f"{rules_ok}/{len(RULE_CASES)}",
        "cold_corporate_accuracy": f"{cold_ok}/{len(COLD_CORPORATE_CASES)}",
        "cold_failures": cold_failures,
        "vision_passed": vision_ok,
        "avg_latency_s": round(sum(latencies) / max(1, len(latencies)), 2),
        "lemonade_stats": stats,
    }
    out_dir = DATA_DIR / "foundry_datasets" / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in model)
    (out_dir / f"{safe_name}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    p = argparse.ArgumentParser(description="Benchmark de precisión y velocidad en Lemonade Server.")
    p.add_argument("--model", default=settings.default_model)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    res = asyncio.run(run_benchmark(args.model, dry_run=args.dry_run))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
