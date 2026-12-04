"""Gravity AI — External FastMCP Server (Token-Saving Offload + Workspace + Plugins).
Allows Antigravity IDE, VS Code, or Claude Code to offload heavy reading, local LLM tasks,
web research synthesis, hybrid memory, and local MCP plugins onto Gravity + Lemonade Server.
"""

from __future__ import annotations

import ast
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_APP_ROOT = Path(__file__).resolve().parent
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from fastmcp import FastMCP  # noqa: E402

from kernel.agent import GravityAgent  # noqa: E402
from kernel.config import WorkspaceConfig, settings, workspace_manager  # noqa: E402
from kernel.doc_auditor import (  # noqa: E402
    audit_document_rules,
    inspect_docx_metadata_and_text,
    inspect_pdf_metadata_and_text,
    inspect_visual_file,
)
from kernel.file_history import FileHistoryManager  # noqa: E402
from kernel.lemonade_client import lemonade_client  # noqa: E402
from kernel.mcp_hub import mcp_hub  # noqa: E402
from kernel.memory import WorkspaceMemory  # noqa: E402
from kernel.model_foundry import export_training_bundle, get_foundry_status  # noqa: E402
from kernel.skills import SkillRegistry  # noqa: E402
from kernel.tools_ide import IDEToolbox, WorkspacePathError  # noqa: E402

mcp = FastMCP("Gravity AI Ecosystem")


def _resolve_ws(workspace_path: str = "") -> WorkspaceConfig:
    wp = (workspace_path or "").strip()
    if wp:
        p = Path(wp).resolve()
        if p.is_dir():
            for existing in workspace_manager.list_workspaces():
                if Path(existing.root_path).resolve() == p:
                    return existing
            wid = f"adhoc-{hashlib.sha1(str(p).encode('utf-8')).hexdigest()[:10]}"
            return workspace_manager._build_workspace(wid, p.name or "workspace", str(p))
    return workspace_manager.get()


async def _ensure_lemonade_online() -> bool:
    """Checks Lemonade Server health and starts local LemonadeServer.exe if offline."""
    h = await lemonade_client.health()
    if h.get("healthy"):
        return True
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    exe = Path(os.environ.get("LOCALAPPDATA", "")) / "lemonade_server" / "bin" / "LemonadeServer.exe"
    if not exe.is_file():
        return False
    try:
        import asyncio
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.Popen([str(exe)], creationflags=flags)
        for _ in range(16):
            await asyncio.sleep(0.5)
            h2 = await lemonade_client.health()
            if h2.get("healthy"):
                return True
    except Exception:
        return False
    return False


def _est_tokens(text: str) -> int:
    return max(1, len(text) // 4) if text else 0


@mcp.tool()
async def lemonade_health() -> Dict[str, Any]:
    """Devuelve el estado actual de Lemonade Server, modelo activo y modelo por defecto."""
    await _ensure_lemonade_online()
    data = await lemonade_client.health()
    data["default_model"] = settings.default_model
    return data


@mcp.tool()
async def gravity_local_ask(
    prompt: str,
    context: str = "",
    system: str = "Eres Gravity AI local. Haz un razonamiento interno muy breve y responde de forma técnica, precisa y concisa.",
    model: str = "",
    max_tokens: int = 2000,
    temperature: float = 0.2,
) -> Dict[str, Any]:
    """Ejecuta inferencia 100% local en Lemonade (0 tokens cloud) para resumir, extraer, traducir o redactar."""
    if not (prompt or "").strip():
        return {"ok": False, "error": "prompt es obligatorio."}
    chosen = (model or "").strip() or settings.default_model
    if not await _ensure_lemonade_online():
        return {"ok": False, "model": chosen, "error": "Lemonade Server no responde en 127.0.0.1:13305."}
    user_msg = f"{prompt.strip()}\n\n--- CONTEXTO ---\n{context.strip()}" if context.strip() else prompt.strip()
    t0 = time.perf_counter()
    try:
        res = await lemonade_client.chat_complete(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ],
            model=chosen,
            temperature=float(temperature),
            max_tokens=max(256, min(int(max_tokens or 2000), 4096)),
            enable_thinking=False if "gravity-custom" in chosen.lower() else None,
        )
        dt = round(time.perf_counter() - t0, 2)
        choice = res.get("choices", [{}])[0]
        msg = choice.get("message", {})
        answer = (msg.get("content") or "").strip()
        if not answer:
            return {
                "ok": False,
                "model": chosen,
                "elapsed_s": dt,
                "finish_reason": choice.get("finish_reason"),
                "error": f"El modelo devolvió contenido vacío (finish_reason={choice.get('finish_reason')}).",
            }
        in_tok = _est_tokens(user_msg)
        out_tok = _est_tokens(answer)
        return {
            "ok": True,
            "model": chosen,
            "elapsed_s": dt,
            "answer": answer,
            "raw_input_tokens_est": in_tok,
            "returned_tokens_est": out_tok,
            "tokens_saved_est": max(0, in_tok - out_tok),
            "lemonade_usage": res.get("usage", {}),
        }
    except Exception as e:
        return {"ok": False, "model": chosen, "error": str(e)}


def _compact_file_digest(rel_path: str, text: str, max_chars: int = 2200) -> str:
    """Reduces source files cleanly (AST skeleton for .py) so local GPU stays fast and accurate."""
    lines = text.splitlines()
    if rel_path.endswith(".py"):
        try:
            tree = ast.parse(text)
            out: List[str] = [f"### {rel_path} ({len(lines)} líneas)"]
            doc = ast.get_docstring(tree)
            if doc:
                out.append(f'Doc: {doc.splitlines()[0][:140]}')
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    cdoc = (ast.get_docstring(node) or "").splitlines()[:1]
                    methods = [
                        f"{m.name}({len(m.args.args)}a)@{m.lineno}"
                        for m in node.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    ]
                    out.append(f"class {node.name}@{node.lineno}: " + (", ".join(methods[:18]) or "pass"))
                    if cdoc:
                        out.append(f"  # {cdoc[0][:120]}")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in node.args.args[:6]]
                    fdoc = (ast.get_docstring(node) or "").splitlines()[:1]
                    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                    sig = f"{prefix} {node.name}({', '.join(args)})@{node.lineno}"
                    out.append(f"{sig} — {fdoc[0][:100]}" if fdoc else sig)
            joined = "\n".join(out)
            if len(joined) <= max_chars:
                return joined
            return joined[:max_chars] + "\n..."
        except SyntaxError:
            pass
    snippet = text[:max_chars]
    return f"### {rel_path} ({len(lines)} líneas)\n```\n{snippet}\n```"


@mcp.tool()
async def gravity_summarize_files(
    paths: List[str],
    question: str = "Resume arquitectura, símbolos principales y rol de cada archivo.",
    workspace_path: str = "",
    model: str = "",
) -> Dict[str, Any]:
    """Pre-digiere archivos localmente (texto limpio PDF/DOCX/AST + modelo local) con regla estricta anti-alucinación."""
    if not paths:
        return {"ok": False, "error": "paths debe incluir al menos un archivo relativo."}
    ws = _resolve_ws(workspace_path)
    box = IDEToolbox(ws)
    chunks: List[str] = []
    errors: List[str] = []
    image_only_pages: Dict[str, List[int]] = {}
    raw_chars = 0
    selected_paths = paths[:8]
    budget = 8000
    per_file_budget = max(1200, min(4000, budget // max(1, len(selected_paths))))

    for rel in selected_paths:
        try:
            abs_p = box.resolve_safe(rel)
            if not abs_p.is_file():
                errors.append(f"No encontrado: {rel}")
                continue
            rel_name = box.rel(abs_p)
            ext = abs_p.suffix.lower()

            if ext == ".pdf":
                meta = inspect_pdf_metadata_and_text(abs_p)
                if not meta.get("ok"):
                    errors.append(f"{rel_name}: {meta.get('error', 'error PDF')}")
                    continue
                page_blocks: List[str] = []
                img_pages: List[int] = []
                for pg in meta["pages"]:
                    pno = int(pg["page"])
                    ptxt = str(pg.get("text") or "").strip()
                    if len(ptxt) < 50:
                        img_pages.append(pno)
                        page_blocks.append(
                            f"[Página {pno}: PÁGINA EN IMAGEN / SIN TEXTO EXTRAÍBLE — usar gravity_inspect_pdf si se requieren datos visuales]"
                        )
                    else:
                        page_blocks.append(f"[Página {pno}]\n{ptxt}")
                if img_pages:
                    image_only_pages[rel_name] = img_pages
                txt = "\n\n".join(page_blocks)
                raw_chars += len(txt)
                if len(txt) > per_file_budget:
                    digest = (
                        f"=== {rel_name} (PDF {meta['page_count']} págs, truncado {per_file_budget}/{len(txt)} chars) ===\n"
                        + txt[:per_file_budget]
                    )
                else:
                    digest = f"=== {rel_name} (PDF {meta['page_count']} págs) ===\n{txt}"
            elif ext == ".docx":
                dmeta = inspect_docx_metadata_and_text(abs_p)
                if not dmeta.get("ok"):
                    errors.append(f"{rel_name}: {dmeta.get('error', 'error DOCX')}")
                    continue
                txt = str(dmeta.get("full_text") or "")
                raw_chars += len(txt)
                if len(txt) > per_file_budget:
                    digest = (
                        f"=== {rel_name} (DOCX, truncado {per_file_budget}/{len(txt)} chars) ===\n"
                        + txt[:per_file_budget]
                    )
                else:
                    digest = f"=== {rel_name} (DOCX) ===\n{txt}"
            else:
                txt = abs_p.read_text(encoding="utf-8", errors="replace")
                raw_chars += len(txt)
                digest = _compact_file_digest(rel_name, txt, max_chars=per_file_budget)

            if sum(len(c) for c in chunks) + len(digest) <= budget + 500:
                chunks.append(digest)
        except WorkspacePathError as e:
            errors.append(str(e))

    if not chunks:
        return {"ok": False, "error": "No se pudo leer ningún archivo válido.", "details": errors}

    joined = "\n\n".join(chunks)
    res = await gravity_local_ask(
        prompt=f"Basado ÚNICAMENTE en el texto extraído de cada archivo, responde de forma concisa y separada por archivo: {question}",
        context=joined,
        system=(
            "Eres un analista técnico y documental preciso. Responde ÚNICAMENTE con datos que aparezcan literalmente "
            "en el texto extraído de cada archivo. Si un dato solicitado (RUC, dirección, contacto, monto, fecha, símbolo) "
            "no aparece literalmente en el texto de un documento, responde '[NO CONSTA EN EL DOCUMENTO]' — "
            "PROHIBIDO inventar, completar o copiar datos de otro archivo."
        ),
        model=model,
        max_tokens=2000,
        temperature=0.1,
    )
    if not res.get("ok"):
        return res
    summary = res["answer"]
    return {
        "ok": True,
        "workspace": ws.root_path,
        "files_read": len(chunks),
        "skipped": errors,
        "image_only_pages": image_only_pages,
        "model": res["model"],
        "elapsed_s": res["elapsed_s"],
        "raw_chars": raw_chars,
        "digest_chars": len(joined),
        "summary_chars": len(summary),
        "tokens_saved_est": max(0, _est_tokens("x" * raw_chars) - _est_tokens(summary)),
        "summary": summary,
    }


@mcp.tool()
async def gravity_delegate_task(
    task: str,
    workspace_path: str = "",
    model: str = "",
    max_steps: int = 8,
    mode: str = "plan",
) -> Dict[str, Any]:
    """Delega una tarea exploratoria (mode='plan') o autónoma con snapshots (mode='auto') al agente completo de Gravity."""
    if not (task or "").strip():
        return {"ok": False, "error": "task es obligatorio."}
    run_mode = "auto" if (mode or "").strip().lower() == "auto" else "plan"
    ws = _resolve_ws(workspace_path)
    chosen = (model or "").strip() or settings.default_model
    if not await _ensure_lemonade_online():
        return {"ok": False, "model": chosen, "error": "Lemonade Server no responde en 127.0.0.1:13305."}
    t0 = time.perf_counter()
    agent = GravityAgent(workspace=ws, max_steps=max(2, min(int(max_steps or 8), 12)), allow_subagents=False)
    tools_used: List[str] = []
    answer = ""
    reasoning = ""
    err_msg = ""

    async for ev in agent.stream_run(task.strip(), mode=run_mode, model=chosen):
        et = ev.get("type")
        if et == "tool_call":
            tools_used.append(ev.get("name", ""))
        elif et == "done":
            answer = ev.get("content", "")
            reasoning = ev.get("reasoning", "")
        elif et == "error":
            err_msg = ev.get("message", "Error desconocido")

    dt = round(time.perf_counter() - t0, 2)
    if err_msg:
        return {"ok": False, "model": chosen, "elapsed_s": dt, "tools_used": tools_used, "error": err_msg}
    return {
        "ok": True,
        "workspace": ws.root_path,
        "model": chosen,
        "elapsed_s": dt,
        "tools_used": tools_used,
        "answer": answer,
        "reasoning_chars": len(reasoning),
    }


@mcp.tool()
async def gravity_web_research(
    query: str,
    fetch_top: int = 2,
    question: str = "",
    model: str = "",
) -> Dict[str, Any]:
    """Busca en internet, descarga las páginas principales y las sintetiza localmente en Lemonade ahorrando tokens HTML cloud."""
    if not (query or "").strip():
        return {"ok": False, "error": "query es obligatorio."}
    ws = _resolve_ws()
    box = IDEToolbox(ws)
    search_res = await box.web_search(query.strip(), max_results=6)
    items = search_res.get("results") or []
    if not items:
        return {"ok": False, "error": search_res.get("error") or "Sin resultados web."}

    fetched: List[Dict[str, str]] = []
    raw_chars = 0
    for item in items[: max(0, min(int(fetch_top or 2), 3))]:
        url = item.get("url", "")
        if not url.startswith(("http://", "https://")):
            continue
        page = await box.web_fetch(url)
        md = page.get("markdown", "")
        if md:
            raw_chars += len(md)
            fetched.append({"title": item.get("title", ""), "url": url, "markdown": md[:1800]})

    snippets_txt = "\n".join(f"- {x['title']} ({x['url']}): {x['snippet'][:180]}" for x in items[:5])
    pages_txt = "\n\n".join(f"## {p['title']} ({p['url']})\n{p['markdown']}" for p in fetched)
    context = f"### Snippets:\n{snippets_txt}\n\n### Extractos:\n{pages_txt}"[:5000]

    focus = question.strip() or f"Sintetiza hallazgos concretos sobre: {query.strip()}"
    synth = await gravity_local_ask(
        prompt=f"{focus}\nIncluye las URLs fuente relevantes.",
        context=context,
        system="Eres un investigador técnico conciso. Haz un razonamiento breve y sintetiza únicamente datos presentes en las fuentes.",
        model=model,
        max_tokens=2000,
        temperature=0.2,
    )
    if not synth.get("ok"):
        return {"ok": True, "engine": search_res.get("engine"), "results": items, "summary_error": synth.get("error")}

    return {
        "ok": True,
        "engine": search_res.get("engine"),
        "sources": [{"title": x.get("title"), "url": x.get("url")} for x in items],
        "pages_fetched": len(fetched),
        "raw_web_chars": raw_chars,
        "summary_chars": len(synth["answer"]),
        "tokens_saved_est": max(0, _est_tokens(context) - _est_tokens(synth["answer"])),
        "summary": synth["answer"],
    }


@mcp.tool()
def gravity_list_plugins() -> List[Dict[str, Any]]:
    """Lista los plugins FastMCP disponibles en Gravity AI y su estado (enabled)."""
    return [s for s in mcp_hub.list_servers() if s.get("name") != "gameserver"]


@mcp.tool()
def gravity_toggle_plugin(plugin: str, enabled: bool = True) -> Dict[str, Any]:
    """Activa o desactiva un plugin MCP de Gravity (obs, journalist, comfyui) bajo demanda."""
    name = (plugin or "").strip()
    if name == "gameserver":
        return {"ok": False, "error": "El plugin gameserver está excluido por configuración del usuario."}
    try:
        srv = mcp_hub.toggle_server(name, enabled=bool(enabled))
        return {"ok": True, "plugin": srv}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


@mcp.tool()
async def gravity_plugin_call(plugin: str, tool: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
    """Ejecuta una herramienta de un plugin MCP activo de Gravity (obs, journalist, comfyui, etc.)."""
    return await mcp_hub.call_tool(plugin, tool, arguments or {})


@mcp.tool()
def workspace_search_memory(query: str, top_k: int = 5, workspace_path: str = "") -> List[Dict[str, Any]]:
    """Busca en la memoria viva híbrida (FTS5 + embeddings) del workspace de Gravity."""
    ws = _resolve_ws(workspace_path)
    return WorkspaceMemory(ws).hybrid_search(query, top_k=top_k)


@mcp.tool()
def workspace_save_memory(content: str, category: str = "fact", pinned: bool = False, workspace_path: str = "") -> Dict[str, Any]:
    """Guarda un hecho, regla o decisión en la memoria persistente del workspace."""
    ws = _resolve_ws(workspace_path)
    return WorkspaceMemory(ws).save_memory(content, category=category, pinned=pinned)


@mcp.tool()
def workspace_list_skills(workspace_path: str = "") -> List[Dict[str, Any]]:
    """Lista las skills SKILL.md disponibles en Gravity AI."""
    ws = _resolve_ws(workspace_path)
    return SkillRegistry(ws).list_skills()


@mcp.tool()
def workspace_list_dir(path: str = ".", workspace_path: str = "") -> Dict[str, Any]:
    """Lista archivos y carpetas dentro del workspace."""
    ws = _resolve_ws(workspace_path)
    try:
        return IDEToolbox(ws).list_dir(path)
    except WorkspacePathError as e:
        return {"error": str(e)}


@mcp.tool()
def workspace_read_file(path: str, start_line: int = 1, end_line: int = 120, workspace_path: str = "") -> Dict[str, Any]:
    """Lee líneas numeradas de un archivo dentro del workspace."""
    ws = _resolve_ws(workspace_path)
    try:
        return IDEToolbox(ws).read_file(path, start_line=start_line, end_line=end_line)
    except WorkspacePathError as e:
        return {"error": str(e)}


@mcp.tool()
def workspace_search_code(query: str, subpath: str = ".", workspace_path: str = "") -> Dict[str, Any]:
    """Busca código dentro del workspace usando ripgrep."""
    ws = _resolve_ws(workspace_path)
    try:
        return IDEToolbox(ws).search_code(query, subpath=subpath)
    except WorkspacePathError as e:
        return {"error": str(e)}


@mcp.tool()
def workspace_write_file(path: str, content: str, workspace_path: str = "") -> Dict[str, Any]:
    """Crea o sobrescribe un archivo dentro del workspace guardando snapshot previo para Undo."""
    ws = _resolve_ws(workspace_path)
    try:
        return IDEToolbox(ws, session_id="mcp").write_file(path, content)
    except WorkspacePathError as e:
        return {"error": str(e)}


@mcp.tool()
def workspace_edit_file(
    path: str,
    target: str,
    replacement: str,
    replace_all: bool = False,
    workspace_path: str = "",
) -> Dict[str, Any]:
    """Edita quirúrgicamente un archivo dentro del workspace guardando snapshot para Undo."""
    ws = _resolve_ws(workspace_path)
    try:
        return IDEToolbox(ws, session_id="mcp").edit_file(path, target, replacement, replace_all=replace_all)
    except WorkspacePathError as e:
        return {"error": str(e)}


@mcp.tool()
def workspace_undo_change(snapshot_id: str, workspace_path: str = "") -> Dict[str, Any]:
    """Revierte un cambio previo realizado en el workspace usando su snapshot_id."""
    ws = _resolve_ws(workspace_path)
    return FileHistoryManager(ws).undo(snapshot_id)


@mcp.tool()
async def workspace_run_command(command: str, timeout: int = 60, workspace_path: str = "") -> Dict[str, Any]:
    """Ejecuta un comando PowerShell dentro de la raíz del workspace (UTF-8 activado para scripts Python/Word COM)."""
    ws = _resolve_ws(workspace_path)
    if not (command or "").strip():
        return {"error": "command es obligatorio."}
    return await IDEToolbox(ws, session_id="mcp").run_terminal(command, timeout=timeout)


@mcp.tool()
def gravity_audit_document(
    path: str,
    expected_pages: int = 0,
    expected_format: str = "",
    required_terms: Optional[List[str]] = None,
    forbidden_terms: Optional[List[str]] = None,
    regex_required: Optional[List[str]] = None,
    regex_forbidden: Optional[List[str]] = None,
    case_sensitive: bool = False,
    workspace_path: str = "",
) -> Dict[str, Any]:
    """Audita de forma 100% determinista un PDF, DOCX o texto: páginas exactas, formato A4/Letter, tablas, metadatos, términos obligatorios/prohibidos y regex."""
    ws = _resolve_ws(workspace_path)
    try:
        abs_p = IDEToolbox(ws).resolve_safe(path)
    except WorkspacePathError as e:
        return {"ok": False, "error": str(e)}
    return audit_document_rules(
        abs_p,
        expected_pages=expected_pages or None,
        expected_format=expected_format or None,
        required_terms=required_terms,
        forbidden_terms=forbidden_terms,
        regex_required=regex_required,
        regex_forbidden=regex_forbidden,
        case_sensitive=case_sensitive,
    )


@mcp.tool()
async def gravity_inspect_image(
    path: str,
    prompt: str = "Describe en detalle lo que ves, errores visuales, texto legible y diseño.",
    workspace_path: str = "",
    model: str = "",
) -> Dict[str, Any]:
    """Inspecciona visualmente una imagen dentro del workspace usando el modelo de visión local en Lemonade."""
    ws = _resolve_ws(workspace_path)
    try:
        abs_p = IDEToolbox(ws).resolve_safe(path)
    except WorkspacePathError as e:
        return {"ok": False, "error": str(e)}
    if not await _ensure_lemonade_online():
        return {"ok": False, "error": "Lemonade Server no responde en 127.0.0.1:13305."}
    return await inspect_visual_file(abs_p, prompt=prompt, model=model or None)


@mcp.tool()
async def gravity_inspect_pdf(
    path: str,
    prompt: str = "Revisa diseño, márgenes, tablas cortadas, texto desbordado y legibilidad.",
    pages: str = "",
    dpi: int = 140,
    workspace_path: str = "",
    model: str = "",
) -> Dict[str, Any]:
    """Renderiza páginas de un PDF e inspecciona visualmente página por página usando el modelo de visión local."""
    ws = _resolve_ws(workspace_path)
    try:
        abs_p = IDEToolbox(ws).resolve_safe(path)
    except WorkspacePathError as e:
        return {"ok": False, "error": str(e)}
    if not await _ensure_lemonade_online():
        return {"ok": False, "error": "Lemonade Server no responde en 127.0.0.1:13305."}
    return await inspect_visual_file(abs_p, prompt=prompt, pages=pages or None, dpi=dpi, model=model or None)


@mcp.tool()
def gravity_foundry_status() -> Dict[str, Any]:
    """Lista modelos propios GGUF en data/custom_models, datasets exportados y presets de Gravity Model Foundry."""
    return get_foundry_status()


@mcp.tool()
def gravity_foundry_export_dataset(
    workspace_path: str = "",
    version: str = "v1",
    max_sessions: int = 50,
) -> Dict[str, Any]:
    """Exporta train.jsonl, calibration_corpus.txt y manifest.json sanitizados para entrenar un modelo propio Gravity."""
    ws = _resolve_ws(workspace_path)
    return export_training_bundle(ws, version=version, max_sessions=max_sessions)


if __name__ == "__main__":
    mcp.run(show_banner=False)
