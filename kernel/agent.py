"""Gravity V2 — Core Agent Loop.
- Immutable system prompt per turn/session for warm llama.cpp KV-cache
- Modes: plan (read-only), build (interactive HITL on mutations), auto (full auto)
- Progressive skill disclosure + hybrid memory + IDE tools + MCP Hub
- Mid-flight cancellation by run_id
"""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from kernel.config import WorkspaceConfig, settings, workspace_manager
from kernel.doc_auditor import audit_document_rules, inspect_visual_file
from kernel.hitl import hitl_manager
from kernel.mcp_hub import mcp_hub
from kernel.memory import WorkspaceMemory
from kernel.model_router import model_router
from kernel.skills import SkillRegistry
from kernel.subagents import run_subagent_batch
from kernel.tools_ide import IDE_TOOL_SCHEMAS, IDEToolbox

EXTRA_TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "memory_search",
            "description": "Busca hechos, decisiones y preferencias en la memoria viva híbrida del workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Guarda un hecho, regla o preferencia importante en la memoria persistente del workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                    "category": {"type": "string", "description": "fact | rule | preference | decision"},
                    "pinned": {"type": "boolean"},
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "load_skill",
            "description": "Carga bajo demanda las instrucciones completas de una skill del catálogo SKILL.md.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_skill",
            "description": "Crea una nueva skill reutilizable SKILL.md en el catálogo de Gravity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "instructions": {"type": "string"},
                },
                "required": ["name", "description", "instructions"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mcp_call",
            "description": "Invoca una herramienta en un plugin o servidor MCP activado.",
            "parameters": {
                "type": "object",
                "properties": {
                    "server": {"type": "string"},
                    "tool": {"type": "string"},
                    "arguments": {"type": "object"},
                },
                "required": ["server", "tool"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delegate_subagents",
            "description": "Lanza hasta 4 subagentes especializados de solo lectura (investigación, auditoría, análisis web/código) y sintetiza sus hallazgos.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "role": {"type": "string"},
                                "task": {"type": "string"},
                                "model": {"type": "string"},
                            },
                            "required": ["task"],
                        },
                    },
                    "max_concurrency": {"type": "integer"},
                },
                "required": ["tasks"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "audit_document",
            "description": "Audita de forma 100% determinista un PDF o texto: conteo exacto de páginas, formato A4/Letter, términos obligatorios/prohibidos y regex.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "expected_pages": {"type": "integer"},
                    "expected_format": {"type": "string", "description": "Ej. A4 o Letter"},
                    "required_terms": {"type": "array", "items": {"type": "string"}},
                    "forbidden_terms": {"type": "array", "items": {"type": "string"}},
                    "regex_required": {"type": "array", "items": {"type": "string"}},
                    "regex_forbidden": {"type": "array", "items": {"type": "string"}},
                    "case_sensitive": {"type": "boolean"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_image",
            "description": "Inspecciona visualmente una imagen PNG/JPG/WebP usando el modelo de visión local.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "prompt": {"type": "string"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_pdf",
            "description": "Renderiza páginas de un PDF y realiza inspección visual página por página (márgenes, cortes, tablas, legibilidad).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "prompt": {"type": "string"},
                    "pages": {"type": "string", "description": "Ej. '1-4' o '1,3'. Vacío = todas (máx 12)."},
                    "dpi": {"type": "integer"},
                },
                "required": ["path"],
            },
        },
    },
]


class RunCancelRegistry:
    """Tracks cancellation events for active agent runs."""

    def __init__(self) -> None:
        self._flags: Dict[str, asyncio.Event] = {}

    def register(self, run_id: str) -> asyncio.Event:
        ev = asyncio.Event()
        self._flags[run_id] = ev
        return ev

    def cancel(self, run_id: str) -> bool:
        ev = self._flags.get(run_id)
        if ev:
            ev.set()
            return True
        return False

    def unregister(self, run_id: str) -> None:
        self._flags.pop(run_id, None)


cancel_registry = RunCancelRegistry()


class GravityAgent:
    """Platform-agnostic async streaming agent powering Web UI, Gateway, and Scheduler."""

    def __init__(self, workspace: Optional[WorkspaceConfig] = None, max_steps: int = 12, allow_subagents: bool = True) -> None:
        self.workspace = workspace or workspace_manager.get()
        self.max_steps = max_steps
        self.allow_subagents = allow_subagents

    def _load_workspace_rules(self, max_chars: int = 2400) -> str:
        root = Path(self.workspace.root_path)
        parts: List[str] = []
        for fname in ("AGENTS.md", ".antigravityrules"):
            fp = root / fname
            if fp.is_file():
                try:
                    txt = fp.read_text(encoding="utf-8", errors="replace").strip()
                    if txt:
                        parts.append(f"[{fname}]\n{txt}")
                except Exception:
                    continue
        if not parts:
            return "Sin archivo AGENTS.md específico en este workspace."
        joined = "\n\n".join(parts)
        if len(joined) > max_chars:
            return joined[:max_chars] + "\n... [AGENTS.md truncado]"
        return joined

    def build_system_prompt(self, mode: str, skills: SkillRegistry, memory: WorkspaceMemory, mcp_catalog: List[Dict[str, Any]]) -> str:
        """Constructs an immutable system prompt once at the start of the run to preserve KV-cache."""
        mem_md = memory.read_memory_md().strip()
        if len(mem_md) > 2500:
            mem_md = mem_md[:2500] + "\n..."
        ws_rules = self._load_workspace_rules()
        skills_idx = skills.compact_catalog_prompt()
        mcp_lines = "\n".join(
            f"- `{t['server']}.{t['name']}`: {t['description']}" for t in mcp_catalog
        ) or "Ningún plugin MCP activo actualmente."

        return (
            f"Eres **Gravity AI**, un ingeniero y orquestador agéntico local-first.\n"
            f"Workspace activo: `{self.workspace.name}` (`{self.workspace.root_path}`)\n"
            f"Modo de ejecución actual: **{mode.upper()}** "
            f"({'solo lectura' if mode == 'plan' else 'ediciones/comandos requieren confirmación HITL' if mode == 'build' else 'ejecución autónoma'}).\n\n"
            f"### Reglas del Proyecto (AGENTS.md)\n{ws_rules}\n\n"
            f"### Memoria Viva (MEMORY.md)\n{mem_md}\n\n"
            f"### Catálogo de Skills (usa `load_skill` bajo demanda)\n{skills_idx}\n\n"
            f"### Plugins MCP Activos (usa `mcp_call`)\n{mcp_lines}\n\n"
            f"Reglas:\n"
            f"1. Inspecciona archivos con `list_dir`, `search_code` y `read_file` antes de editar.\n"
            f"2. Usa `edit_file` para cambios quirúrgicos (cada cambio genera snapshot para Undo).\n"
            f"3. Para validar páginas PDF, formatos o términos obligatorios/prohibidos, usa `audit_document` y `inspect_pdf`.\n"
            f"4. Responde en español claro y conciso salvo que el usuario pida otro idioma."
        )

    def _allowed_schemas(self, mode: str, has_mcp: bool) -> List[Dict[str, Any]]:
        all_schemas = IDE_TOOL_SCHEMAS + EXTRA_TOOL_SCHEMAS
        if not has_mcp:
            all_schemas = [s for s in all_schemas if s["function"]["name"] != "mcp_call"]
        if not self.allow_subagents:
            all_schemas = [s for s in all_schemas if s["function"]["name"] != "delegate_subagents"]
        if (mode or "build").lower() == "plan":
            blocked = {"edit_file", "write_file", "run_terminal", "create_skill", "mcp_call"}
            return [s for s in all_schemas if s["function"]["name"] not in blocked]
        return all_schemas

    @staticmethod
    def _summarize_user_content(user_content: Any) -> str:
        if isinstance(user_content, str):
            return user_content
        if isinstance(user_content, list):
            texts: List[str] = []
            has_img = False
            for part in user_content:
                if isinstance(part, dict):
                    if part.get("type") == "text" and part.get("text"):
                        texts.append(str(part["text"]))
                    elif part.get("type") == "image_url":
                        has_img = True
            joined = " ".join(texts).strip()
            return f"{joined} [Imagen adjunta]".strip() if has_img else (joined or "Mensaje")
        return str(user_content)

    async def stream_run(
        self,
        user_content: Any,
        session_id: Optional[str] = None,
        mode: str = "build",
        model: Optional[str] = None,
        run_id: Optional[str] = None,
        temperature: float = 0.6,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        rid = run_id or uuid.uuid4().hex[:12]
        cancel_ev = cancel_registry.register(rid)
        chosen_model = model or settings.default_model
        memory = WorkspaceMemory(self.workspace)
        skills = SkillRegistry(self.workspace)

        text_preview = self._summarize_user_content(user_content)
        sid = memory.ensure_session(session_id, title=text_preview[:48] or "Sesión", mode=mode, model=chosen_model)
        toolbox = IDEToolbox(self.workspace, session_id=sid)

        yield {"type": "run_started", "run_id": rid, "session_id": sid, "model": chosen_model, "mode": mode}

        try:
            mcp_catalog = await mcp_hub.list_enabled_tools_catalog()
            sys_prompt = self.build_system_prompt(mode, skills, memory, mcp_catalog)

            past_rows = memory.get_messages(sid, limit=30)
            history: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
            for row in past_rows:
                history.append({"role": row["role"], "content": row["content"]})

            history.append({"role": "user", "content": user_content})
            memory.append_message(sid, "user", text_preview)

            schemas = self._allowed_schemas(mode, has_mcp=bool(mcp_catalog))
            final_text = ""
            final_reasoning = ""
            recorded_tools: List[Dict[str, Any]] = []

            for step in range(1, self.max_steps + 1):
                if cancel_ev.is_set():
                    memory.append_message(sid, "assistant", "[Ejecución cancelada por el usuario.]")
                    yield {"type": "cancelled", "run_id": rid}
                    return

                yield {"type": "status", "message": f"Paso {step}/{self.max_steps}"}
                turn_content = ""
                turn_reasoning = ""
                tool_calls: List[Dict[str, Any]] = []

                use_thinking: Optional[bool] = False if "gravity-custom" in chosen_model.lower() else None
                async for ev in model_router.stream_turn(
                    messages=history,
                    model=chosen_model,
                    tools=schemas,
                    temperature=temperature,
                    max_tokens=2048,
                    enable_thinking=use_thinking,
                ):
                    if cancel_ev.is_set():
                        memory.append_message(sid, "assistant", "[Ejecución cancelada por el usuario.]")
                        yield {"type": "cancelled", "run_id": rid}
                        return
                    if ev["type"] == "reasoning_delta":
                        turn_reasoning += ev["content"]
                        yield ev
                    elif ev["type"] == "token_delta":
                        turn_content += ev["content"]
                        yield ev
                    elif ev["type"] == "turn_complete":
                        turn_content = ev.get("content") or turn_content
                        turn_reasoning = ev.get("reasoning") or turn_reasoning
                        tool_calls = ev.get("tool_calls") or []

                if not tool_calls:
                    final_text = turn_content.strip() or (
                        "(El modelo finalizó sin texto visible; revisa el razonamiento interno o reintenta.)"
                        if turn_reasoning
                        else "(Sin respuesta del modelo.)"
                    )
                    final_reasoning = turn_reasoning
                    memory.append_message(sid, "assistant", final_text, reasoning=final_reasoning, tool_events=recorded_tools)
                    yield {"type": "done", "run_id": rid, "session_id": sid, "content": final_text, "reasoning": final_reasoning}
                    return

                assistant_msg: Dict[str, Any] = {"role": "assistant", "content": turn_content or None, "tool_calls": tool_calls}
                history.append(assistant_msg)

                for tc in tool_calls:
                    tc_id = tc.get("id") or uuid.uuid4().hex[:8]
                    fn = tc.get("function") or {}
                    fn_name = fn.get("name", "")
                    raw_args = fn.get("arguments") or "{}"
                    parse_err: Optional[str] = None
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                        if not isinstance(parsed_args, dict):
                            parse_err = f"Los argumentos para '{fn_name}' deben ser un objeto JSON."
                            parsed_args = {}
                    except json.JSONDecodeError as exc:
                        parse_err = f"Argumentos JSON inválidos para '{fn_name}': {exc}. Reintenta con JSON válido."
                        parsed_args = {}

                    yield {"type": "tool_call", "id": tc_id, "name": fn_name, "arguments": parsed_args}

                    policy = hitl_manager.evaluate_policy(mode, fn_name)
                    preview_diff: Optional[str] = None
                    preview_err: Optional[str] = parse_err

                    if not preview_err:
                        try:
                            if fn_name == "edit_file":
                                prev = toolbox.preview_edit(
                                    parsed_args.get("path", ""),
                                    parsed_args.get("target", ""),
                                    parsed_args.get("replacement", ""),
                                    replace_all=bool(parsed_args.get("replace_all", False)),
                                )
                                if prev.get("ok"):
                                    preview_diff = prev.get("diff")
                            elif fn_name == "write_file":
                                prev = toolbox.preview_write(
                                    parsed_args.get("path", ""),
                                    parsed_args.get("content", ""),
                                )
                                if prev.get("ok"):
                                    preview_diff = prev.get("diff")
                        except Exception as prev_exc:
                            preview_err = str(prev_exc)

                    if preview_diff:
                        yield {"type": "diff_preview", "id": tc_id, "path": parsed_args.get("path", ""), "diff": preview_diff}

                    if preview_err:
                        res_obj: Any = {"error": preview_err}
                    elif policy == "block":
                        res_obj = {"error": f"Herramienta '{fn_name}' bloqueada en modo PLAN."}
                    elif policy == "confirm":
                        req = hitl_manager.create_request(fn_name, parsed_args, session_id=sid, preview_diff=preview_diff)
                        yield {"type": "hitl_request", "request": req}
                        decision = await hitl_manager.wait_decision(req["id"], cancel_event=cancel_ev)
                        if decision == "cancelled" or cancel_ev.is_set():
                            memory.append_message(sid, "assistant", "[Ejecución cancelada durante confirmación HITL.]", tool_events=recorded_tools)
                            yield {"type": "cancelled", "run_id": rid}
                            return
                        if decision != "approved":
                            res_obj = {"error": f"Acción '{fn_name}' no aprobada ({decision})."}
                        else:
                            res_obj = await self._dispatch_tool(fn_name, parsed_args, toolbox, memory, skills)
                    else:
                        res_obj = await self._dispatch_tool(fn_name, parsed_args, toolbox, memory, skills)

                    res_str = json.dumps(res_obj, ensure_ascii=False, default=str) if not isinstance(res_obj, str) else res_obj
                    recorded_entry: Dict[str, Any] = {"id": tc_id, "name": fn_name, "arguments": parsed_args, "result": res_str[:2000]}
                    if preview_diff:
                        recorded_entry["diff"] = preview_diff
                    recorded_tools.append(recorded_entry)
                    yield {"type": "tool_result", "id": tc_id, "name": fn_name, "result": res_str[:2500]}
                    hist_str = res_str if len(res_str) <= 6000 else res_str[:6000] + "\n... [truncado para preservar KV-cache]"
                    history.append({"role": "tool", "tool_call_id": tc_id, "content": hist_str})

            err_msg = "Se alcanzó el máximo de pasos del agente sin respuesta final."
            memory.append_message(sid, "assistant", f"[Error: {err_msg}]", tool_events=recorded_tools)
            yield {"type": "error", "message": err_msg}
        except Exception as e:
            memory.append_message(sid, "assistant", f"[Error: {e}]")
            yield {"type": "error", "message": str(e)}
        finally:
            cancel_registry.unregister(rid)

    async def _dispatch_tool(
        self,
        name: str,
        args: Dict[str, Any],
        toolbox: IDEToolbox,
        memory: WorkspaceMemory,
        skills: SkillRegistry,
    ) -> Any:
        try:
            if name == "list_dir":
                return toolbox.list_dir(args.get("path", "."))
            if name == "read_file":
                return toolbox.read_file(args.get("path", ""), args.get("start_line", 1), args.get("end_line", 200))
            if name == "search_code":
                return await asyncio.to_thread(
                    toolbox.search_code, args.get("query", ""), args.get("subpath", "."), args.get("max_results", 30)
                )
            if name == "edit_file":
                return toolbox.edit_file(
                    args.get("path", ""),
                    args.get("target", ""),
                    args.get("replacement", ""),
                    replace_all=bool(args.get("replace_all", False)),
                )
            if name == "write_file":
                return toolbox.write_file(args.get("path", ""), args.get("content", ""))
            if name == "run_terminal":
                return await toolbox.run_terminal(args.get("command", ""), args.get("timeout", 30))
            if name == "git_status_diff":
                return await asyncio.to_thread(toolbox.git_status_diff)
            if name == "web_fetch":
                return await toolbox.web_fetch(args.get("url", ""))
            if name == "web_search":
                return await toolbox.web_search(args.get("query", ""), int(args.get("max_results", 8) or 8))
            if name == "delegate_subagents":
                if not self.allow_subagents:
                    return {"error": "Los subagentes no pueden delegar subagentes anidados."}
                return await run_subagent_batch(
                    self.workspace,
                    args.get("tasks", []),
                    max_concurrency=int(args.get("max_concurrency", 2) or 2),
                )
            if name == "memory_search":
                return await asyncio.to_thread(
                    memory.hybrid_search, args.get("query", ""), int(args.get("top_k", 5) or 5)
                )
            if name == "save_memory":
                return await asyncio.to_thread(
                    memory.save_memory,
                    args.get("content", ""),
                    args.get("category", "fact"),
                    "",
                    bool(args.get("pinned", False)),
                )
            if name == "load_skill":
                sk = skills.load_skill(args.get("name", ""))
                return sk or {"error": f"Skill '{args.get('name')}' no encontrada."}
            if name == "create_skill":
                return skills.create_skill(args.get("name", ""), args.get("description", ""), args.get("instructions", ""))
            if name == "mcp_call":
                return await mcp_hub.call_tool(args.get("server", ""), args.get("tool", ""), args.get("arguments"))
            if name == "audit_document":
                abs_p = toolbox.resolve_safe(args.get("path", ""))
                return await asyncio.to_thread(
                    audit_document_rules,
                    abs_p,
                    args.get("expected_pages"),
                    args.get("expected_format"),
                    args.get("required_terms"),
                    args.get("forbidden_terms"),
                    args.get("regex_required"),
                    args.get("regex_forbidden"),
                    bool(args.get("case_sensitive", False)),
                )
            if name == "inspect_image":
                abs_p = toolbox.resolve_safe(args.get("path", ""))
                prompt = str(args.get("prompt") or "Describe en detalle la imagen, texto legible y diseño.").strip()
                return await inspect_visual_file(abs_p, prompt=prompt)
            if name == "inspect_pdf":
                abs_p = toolbox.resolve_safe(args.get("path", ""))
                prompt = str(args.get("prompt") or "Revisa diseño, márgenes, tablas cortadas y legibilidad.").strip()
                return await inspect_visual_file(
                    abs_p,
                    prompt=prompt,
                    pages=args.get("pages"),
                    dpi=int(args.get("dpi", 140) or 140),
                )
            return {"error": f"Herramienta desconocida: {name}"}
        except Exception as e:
            return {"error": str(e)}

    async def run_text(self, prompt: str, mode: str = "auto", model: Optional[str] = None, session_id: Optional[str] = None) -> str:
        """Convenience helper for Scheduler and Gateway."""
        final = ""
        async for ev in self.stream_run(prompt, session_id=session_id, mode=mode, model=model):
            if ev.get("type") == "done":
                final = ev.get("content", "")
            elif ev.get("type") == "error":
                final = f"Error: {ev.get('message')}"
        return final
