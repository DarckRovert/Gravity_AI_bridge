"""Gravity Model Foundry — Schema-Validated Teacher->Student Dataset Distillation."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import litellm

_APP_ROOT = Path(__file__).resolve().parent.parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from kernel.agent import EXTRA_TOOL_SCHEMAS  # noqa: E402
from kernel.model_foundry import sanitize_text  # noqa: E402
from kernel.tools_ide import IDE_TOOL_SCHEMAS  # noqa: E402

ALL_TOOLS = IDE_TOOL_SCHEMAS + EXTRA_TOOL_SCHEMAS
TOOL_INDEX: Dict[str, Dict[str, Any]] = {
    t["function"]["name"]: t["function"]["parameters"] for t in ALL_TOOLS
}


def validate_tool_call_record(record: Dict[str, Any]) -> bool:
    """Strictly validates that assistant tool_calls match real Gravity JSON schemas."""
    msgs = record.get("messages")
    if not isinstance(msgs, list) or len(msgs) < 2:
        return False
    for msg in msgs:
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            name = fn.get("name", "")
            schema = TOOL_INDEX.get(name)
            if not schema:
                return False
            raw_args = fn.get("arguments", "{}")
            try:
                parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                return False
            if not isinstance(parsed, dict):
                return False
            for req in schema.get("required") or []:
                if req not in parsed:
                    return False
    return True


async def distill_prompts(
    teacher_model: str,
    prompts: List[str],
    output_jsonl: Path,
) -> Dict[str, Any]:
    sys_teacher = (
        "Genera un ejemplo de entrenamiento de alta densidad en español para un agente local. "
        "Responde SOLO JSON válido con formato: "
        '{"messages":[{"role":"system","content":"..."},{"role":"user","content":"..."},'
        '{"role":"assistant","content":"","tool_calls":[{"id":"call_1","type":"function",'
        '"function":{"name":"...","arguments":"{...}"}}]}]}. '
        f"Herramientas válidas: {', '.join(sorted(TOOL_INDEX.keys()))}."
    )
    accepted = 0
    rejected = 0
    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with output_jsonl.open("a", encoding="utf-8") as out_f:
        for prompt in prompts:
            resp = await litellm.acompletion(
                model=teacher_model,
                messages=[
                    {"role": "system", "content": sys_teacher},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=1200,
            )
            raw = (resp.choices[0].message.content or "").strip()
            if raw.startswith("```"):
                raw = raw.strip("`").lstrip("json").strip()
            try:
                obj = json.loads(sanitize_text(raw))
            except json.JSONDecodeError:
                rejected += 1
                continue
            if validate_tool_call_record(obj):
                obj["tools"] = [t for t in ALL_TOOLS if t["function"]["name"] in TOOL_INDEX]
                out_f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                accepted += 1
            else:
                rejected += 1
    return {"accepted": accepted, "rejected": rejected, "output": str(output_jsonl)}


def main() -> None:
    p = argparse.ArgumentParser(description="Destila ejemplos Teacher->Student validados por esquema.")
    p.add_argument("--teacher", required=True, help="Modelo LiteLLM profesor, ej. gemini/gemini-2.5-flash")
    p.add_argument("--prompts-file", required=True, help="Archivo .txt con un escenario por línea")
    p.add_argument("--output", required=True, help="Archivo train.jsonl destino (append)")
    args = p.parse_args()

    lines = [l.strip() for l in Path(args.prompts_file).read_text(encoding="utf-8").splitlines() if l.strip()]
    res = asyncio.run(distill_prompts(args.teacher, lines, Path(args.output)))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
