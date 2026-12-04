"""Gravity AI — Bounded Subagent Orchestrator (Parallel & Sequential Read-Only Delegation)."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from kernel.config import WorkspaceConfig, settings
from kernel.model_router import model_router


async def run_subagent_batch(
    workspace: WorkspaceConfig,
    tasks: List[Dict[str, Any]],
    model: Optional[str] = None,
    max_concurrency: int = 2,
) -> Dict[str, Any]:
    """
    Executes up to 4 read-only subagent tasks in parallel/bounded concurrency.
    Subagents operate strictly in 'plan' mode and cannot spawn nested subagents.
    Serializes automatically when targeting local Lemonade (max_models.llm=1).
    """
    from kernel.agent import GravityAgent

    if not tasks:
        return {"error": "Debes proporcionar al menos una subtarea en 'tasks'."}

    bounded_tasks = tasks[:4]
    all_cloud = all(
        model_router.is_cloud_model(str(t.get("model") or model or settings.default_model))
        for t in bounded_tasks
    )
    effective_concurrency = max(1, min(int(max_concurrency or 2), 3)) if all_cloud else 1
    sem = asyncio.Semaphore(effective_concurrency)

    async def _run_one(idx: int, spec: Dict[str, Any]) -> Dict[str, Any]:
        role = str(spec.get("role") or f"Subagente-{idx + 1}").strip()
        goal = str(spec.get("task") or "").strip()
        sub_model = str(spec.get("model") or model or "").strip() or None
        if not goal:
            return {"role": role, "ok": False, "error": "Tarea vacía."}

        async with sem:
            agent = GravityAgent(workspace=workspace, max_steps=6, allow_subagents=False)
            prompt = (
                f"[Rol asignado: {role}]\n"
                f"Ejecuta esta subtarea de análisis/investigación de forma autónoma y devuelve "
                f"un resultado concreto, verificable y conciso:\n\n{goal}"
            )
            output = await agent.run_text(prompt, mode="plan", model=sub_model)
            return {
                "role": role,
                "model": sub_model or "default",
                "ok": not output.startswith("Error:"),
                "output": output[:4000],
            }

    results = await asyncio.gather(*(_run_one(i, t) for i, t in enumerate(bounded_tasks)))
    return {"count": len(results), "results": results}
