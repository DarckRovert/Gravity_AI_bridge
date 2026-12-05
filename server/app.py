"""Gravity V2 — FastAPI Server & Static SPA Host."""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kernel.agent import GravityAgent, cancel_registry
from kernel.config import APP_ROOT, CUSTOM_MODELS_DIR, DATA_DIR, settings, workspace_manager
from kernel.doc_auditor import audit_document_rules
from kernel.file_history import FileHistoryManager
from kernel.gateway import gateway
from kernel.guardrails import sanitize_and_verify_response
from kernel.hitl import hitl_manager
from foundry.sync_legal_peru import build_grounding_context
from kernel.lemonade_client import lemonade_client
from kernel.mcp_hub import mcp_hub
from kernel.memory import WorkspaceMemory
from kernel.model_foundry import export_training_bundle, get_foundry_status
from kernel.scheduler import cron_scheduler
from kernel.skills import SkillRegistry
from kernel.tools_ide import IDEToolbox, WorkspacePathError
from plugins.comfyui_mcp import GENERATED_DIR, visual_engines_status, visual_start_engine

STATIC_DIR = APP_ROOT / "web"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cron_scheduler.start()
    gateway.start()
    try:
        yield
    finally:
        await gateway.stop()
        cron_scheduler.stop()


app = FastAPI(title="Gravity AI — Agentic Workspace", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:7860",
        "http://127.0.0.1:7860",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request Models ────────────────────────────────────────────────────────────


class WorkspaceCreateReq(BaseModel):
    name: str
    root_path: str


class WorkspaceActivateReq(BaseModel):
    id: str


class AgentStreamReq(BaseModel):
    workspace_id: Optional[str] = None
    session_id: Optional[str] = None
    mode: str = "build"
    model: Optional[str] = None
    content: Any
    temperature: float = 0.6


class HITLDecisionReq(BaseModel):
    approved: bool


class MemoryCreateReq(BaseModel):
    workspace_id: Optional[str] = None
    content: str
    category: str = "fact"
    tags: str = ""
    pinned: bool = False


class MemoryMdUpdateReq(BaseModel):
    workspace_id: Optional[str] = None
    content: str


class SkillCreateReq(BaseModel):
    name: str
    description: str
    instructions: str


class LoadModelReq(BaseModel):
    model: str


class SpeechReq(BaseModel):
    text: str
    voice: Optional[str] = None
    model: Optional[str] = None


class JobCreateReq(BaseModel):
    name: str
    cron_expr: str
    prompt: str
    workspace_id: Optional[str] = None
    notify_gateway: bool = False


class GatewayTestReq(BaseModel):
    channel: str = "discord"
    message: str = "Prueba desde Gravity AI"
    chat_id: Optional[str] = None


class PluginCreateReq(BaseModel):
    name: str
    description: str = ""
    command: str = ""
    args: List[str] = []
    url: str = ""
    allowed_tools: List[str] = []


class PullModelReq(BaseModel):
    model_name: str
    checkpoint: Optional[str] = None
    recipe: str = "llamacpp"


class AuditDocReq(BaseModel):
    path: str
    workspace_id: Optional[str] = None
    expected_pages: Optional[int] = None
    expected_format: Optional[str] = None
    required_terms: List[str] = []
    forbidden_terms: List[str] = []
    regex_required: List[str] = []
    regex_forbidden: List[str] = []
    case_sensitive: bool = False


class FoundryExportReq(BaseModel):
    workspace_id: Optional[str] = None
    version: str = "v1"
    max_sessions: int = 50


# ── Health & Workspaces ───────────────────────────────────────────────────────


@app.get("/api/health")
async def api_health():
    lem = await lemonade_client.health()
    ws = workspace_manager.get()
    return {
        "status": "ok",
        "version": "2.0.0",
        "active_workspace": ws.model_dump(),
        "lemonade": lem,
    }


@app.get("/api/workspaces")
def list_workspaces():
    return {
        "active_id": workspace_manager.get_active_id(),
        "workspaces": [w.model_dump() for w in workspace_manager.list_workspaces()],
    }


@app.post("/api/workspaces")
def create_workspace(req: WorkspaceCreateReq):
    try:
        ws = workspace_manager.create(req.name, req.root_path)
        return {"ok": True, "workspace": ws.model_dump()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/workspaces/activate")
def activate_workspace(req: WorkspaceActivateReq):
    try:
        ws = workspace_manager.set_active(req.id)
        return {"ok": True, "workspace": ws.model_dump()}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/api/workspaces/{ws_id}")
def delete_workspace(ws_id: str):
    try:
        ok = workspace_manager.delete(ws_id)
        return {"ok": ok}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/workspace/tree")
def workspace_tree(path: str = ".", workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    try:
        return IDEToolbox(ws).list_dir(path)
    except WorkspacePathError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/workspace/file")
def workspace_file(path: str, start_line: int = 1, end_line: int = 400, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    try:
        return IDEToolbox(ws).read_file(path, start_line=start_line, end_line=end_line)
    except WorkspacePathError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/generated/{filename}")
def get_generated_media(filename: str):
    base = GENERATED_DIR.resolve()
    target = (base / Path(filename).name).resolve()
    if target.parent != base or not target.is_file():
        raise HTTPException(status_code=404, detail="Archivo generado no encontrado")
    return FileResponse(str(target))


@app.get("/api/engines/status")
def engines_status():
    return visual_engines_status()


@app.post("/api/engines/{name}/start")
def engine_start(name: str):
    res = visual_start_engine(name)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "No se pudo iniciar el motor"))
    return res


# ── Agent Streaming, Sessions & Cancellation ──────────────────────────────────


@app.post("/api/agent/stream")
async def agent_stream(req: AgentStreamReq):
    ws = workspace_manager.get(req.workspace_id)
    run_id = uuid.uuid4().hex[:12]
    agent = GravityAgent(ws)

    async def _sse():
        async for ev in agent.stream_run(
            user_content=req.content,
            session_id=req.session_id,
            mode=req.mode,
            model=req.model,
            run_id=run_id,
            temperature=req.temperature,
        ):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(_sse(), media_type="text/event-stream")


@app.post("/api/agent/cancel/{run_id}")
def agent_cancel(run_id: str):
    return {"ok": cancel_registry.cancel(run_id), "run_id": run_id}


@app.get("/api/sessions")
def list_sessions(workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"sessions": WorkspaceMemory(ws).list_sessions()}


@app.get("/api/sessions/{session_id}/messages")
def session_messages(session_id: str, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"messages": WorkspaceMemory(ws).get_messages(session_id)}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"ok": WorkspaceMemory(ws).delete_session(session_id)}


# ── HITL & File History (Diffs + 1-Click Undo) ────────────────────────────────


@app.get("/api/hitl/pending")
def hitl_pending():
    return {"pending": hitl_manager.list_pending()}


@app.post("/api/hitl/{req_id}/decide")
def hitl_decide(req_id: str, req: HITLDecisionReq):
    ok = hitl_manager.decide(req_id, req.approved)
    if not ok:
        raise HTTPException(status_code=404, detail="Solicitud HITL no encontrada o expirada")
    return {"ok": True, "id": req_id, "approved": req.approved}


@app.get("/api/history")
def list_file_history(workspace_id: Optional[str] = None, session_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"history": FileHistoryManager(ws).list_history(session_id=session_id)}


@app.post("/api/history/{snapshot_id}/undo")
def undo_file_history(snapshot_id: str, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    res = FileHistoryManager(ws).undo(snapshot_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Error al revertir"))
    return res


# ── Living Memory & Standard Skills ───────────────────────────────────────────


@app.get("/api/memory")
def list_memories(workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"memories": WorkspaceMemory(ws).list_memories()}


@app.post("/api/memory")
async def create_memory(req: MemoryCreateReq):
    ws = workspace_manager.get(req.workspace_id)
    try:
        mem = await asyncio.to_thread(
            WorkspaceMemory(ws).save_memory,
            req.content,
            category=req.category,
            tags=req.tags,
            pinned=req.pinned,
        )
        return {"ok": True, "memory": mem}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/memory/{mem_id}")
def delete_memory(mem_id: str, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"ok": WorkspaceMemory(ws).delete_memory(mem_id)}


@app.get("/api/memory/search")
async def search_memory(q: str = "", top_k: int = 5, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    results = await asyncio.to_thread(WorkspaceMemory(ws).hybrid_search, q, top_k=top_k)
    return {"results": results}


@app.get("/api/memory/md")
def get_memory_md(workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    return {"content": WorkspaceMemory(ws).read_memory_md()}


@app.put("/api/memory/md")
def update_memory_md(req: MemoryMdUpdateReq):
    ws = workspace_manager.get(req.workspace_id)
    WorkspaceMemory(ws).write_memory_md(req.content)
    return {"ok": True}


@app.get("/api/skills")
def list_skills(workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    reg = SkillRegistry(ws)
    skills = []
    for s in reg.list_skills():
        full = reg.load_skill(s["name"])
        skills.append({**s, "instructions": (full or {}).get("instructions", "")})
    return {"skills": skills}


@app.post("/api/skills")
def create_skill(req: SkillCreateReq, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    try:
        return SkillRegistry(ws).create_skill(req.name, req.description, req.instructions)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/skills/{name}")
def delete_skill(name: str, workspace_id: Optional[str] = None):
    ws = workspace_manager.get(workspace_id)
    ok = SkillRegistry(ws).delete_skill(name)
    if not ok:
        raise HTTPException(status_code=404, detail="Skill no encontrada o protegida")
    return {"ok": True, "name": name}


# ── Lemonade Control & Multimodal Audio ───────────────────────────────────────


@app.get("/api/lemonade/status")
async def lemonade_status():
    health = await lemonade_client.health()
    sys_info: Dict[str, Any] = {}
    if health.get("healthy"):
        try:
            sys_info = await lemonade_client.system_info()
        except Exception:
            sys_info = {}
    amd_gpu = ((sys_info.get("devices") or {}).get("amd_gpu") or [{}])[0]
    return {
        "healthy": bool(health.get("healthy")),
        "active_model": health.get("model_loaded"),
        "loaded_models": health.get("all_models_loaded", []),
        "default_model": settings.default_model,
        "profiles": {
            "default": settings.default_model,
            "fast": settings.fast_model,
            "vision": settings.vision_model,
            "reasoning": settings.reasoning_model,
        },
        "version": health.get("version"),
        "devices": sys_info.get("devices", {}),
        "memory": sys_info.get("Physical Memory"),
        "vram_gb": amd_gpu.get("vram_gb"),
        "virtual_mem_gb": amd_gpu.get("virtual_mem_gb"),
    }


@app.get("/api/lemonade/stats")
async def lemonade_stats():
    st = await lemonade_client.stats()
    return {
        "stats": st,
        "custom_models_dir": str(CUSTOM_MODELS_DIR),
        "profiles": {
            "default": settings.default_model,
            "fast": settings.fast_model,
            "vision": settings.vision_model,
            "reasoning": settings.reasoning_model,
        },
    }


@app.post("/api/lemonade/pull")
async def lemonade_pull(req: PullModelReq):
    try:
        return await lemonade_client.pull_model(
            model_name=req.model_name,
            checkpoint=req.checkpoint,
            recipe=req.recipe,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al descargar {req.model_name}: {e}")


@app.post("/api/workspace/audit-pdf")
async def workspace_audit_pdf(req: AuditDocReq):
    ws = workspace_manager.get(req.workspace_id)
    try:
        abs_p = IDEToolbox(ws).resolve_safe(req.path)
    except WorkspacePathError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return await asyncio.to_thread(
        audit_document_rules,
        abs_p,
        req.expected_pages,
        req.expected_format,
        req.required_terms,
        req.forbidden_terms,
        req.regex_required,
        req.regex_forbidden,
        req.case_sensitive,
    )


@app.get("/api/foundry/status")
def foundry_status():
    return get_foundry_status()


@app.post("/api/foundry/export-dataset")
async def foundry_export_dataset(req: FoundryExportReq):
    ws = workspace_manager.get(req.workspace_id)
    return await asyncio.to_thread(
        export_training_bundle,
        ws,
        version=req.version,
        max_sessions=req.max_sessions,
    )


@app.get("/api/lemonade/models")
async def lemonade_models(show_all: bool = True):
    try:
        health = await lemonade_client.health()
        models = await lemonade_client.list_models(show_all=show_all)
        return {"active_model": health.get("model_loaded"), "data": models}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Lemonade no responde: {e}")


@app.post("/api/lemonade/load")
async def lemonade_load(req: LoadModelReq):
    try:
        return await lemonade_client.load_model(req.model)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al cargar {req.model}: {e}")


@app.post("/api/lemonade/unload")
async def lemonade_unload(model: Optional[str] = None):
    try:
        return await lemonade_client.unload_model(model)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al descargar modelo: {e}")


@app.post("/api/audio/transcriptions")
async def audio_transcribe(file: UploadFile = File(...), language: Optional[str] = Form(None)):
    raw = await file.read()
    try:
        return await lemonade_client.transcribe(raw, filename=file.filename or "audio.wav", language=language)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error Whisper: {e}")


@app.post("/api/audio/speech")
async def audio_speech(req: SpeechReq):
    try:
        audio = await lemonade_client.speak(req.text, voice=req.voice, model=req.model)
        return Response(content=audio, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error Kokoro TTS: {e}")


# ── MCP Plugins ───────────────────────────────────────────────────────────────


@app.get("/api/plugins")
def list_plugins():
    return {"plugins": mcp_hub.list_servers()}


@app.post("/api/plugins")
def add_plugin(req: PluginCreateReq):
    try:
        srv = mcp_hub.add_server(
            name=req.name,
            description=req.description,
            command=req.command,
            args=req.args,
            url=req.url,
            allowed_tools=req.allowed_tools,
        )
        return {"ok": True, "plugin": srv}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/plugins/{name}")
def delete_plugin(name: str):
    if not mcp_hub.delete_server(name):
        raise HTTPException(status_code=404, detail="Plugin MCP no encontrado")
    return {"ok": True, "name": name}


@app.post("/api/plugins/{name}/toggle")
def toggle_plugin(name: str):
    try:
        srv = mcp_hub.toggle_server(name)
        return {"ok": True, "plugin": srv}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/plugins/{name}/tools")
async def plugin_tools(name: str):
    try:
        tools = await mcp_hub.list_server_tools(name)
        return {"plugin": name, "tools": tools}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


# ── Cron Automations & Gateway ────────────────────────────────────────────────


@app.get("/api/jobs")
def list_jobs():
    return {"jobs": cron_scheduler.list_jobs()}


@app.post("/api/jobs")
def create_job(req: JobCreateReq):
    try:
        job = cron_scheduler.create_job(
            name=req.name,
            cron_expr=req.cron_expr,
            prompt=req.prompt,
            workspace_id=req.workspace_id,
            notify_gateway=req.notify_gateway,
        )
        return {"ok": True, "job": job}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/jobs/{job_id}/toggle")
def toggle_job(job_id: str):
    job = cron_scheduler.toggle_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    return {"ok": True, "job": job}


@app.post("/api/jobs/{job_id}/run")
async def run_job_now(job_id: str):
    return await cron_scheduler.execute_job(job_id)


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    return {"ok": cron_scheduler.delete_job(job_id)}


@app.get("/api/gateway/status")
def gateway_status():
    return gateway.status()


@app.post("/api/gateway/test")
async def gateway_test(req: GatewayTestReq):
    if req.channel == "discord":
        return await gateway.send_discord(req.message)
    if req.channel == "telegram":
        if not req.chat_id:
            raise HTTPException(status_code=400, detail="chat_id requerido para Telegram")
        return await gateway.send_telegram(req.chat_id, req.message)
    raise HTTPException(status_code=400, detail="Canal no soportado")


# ── OpenAI-Compatible Local Host (/v1) ────────────────────────────────────────


class OpenAIChatReq(BaseModel):
    model: str = "gravity-enterprise"
    messages: List[Dict[str, Any]]
    temperature: float = 0.2
    max_tokens: int = 1024
    stream: bool = False


def _check_gateway_api_key(request: Request) -> None:
    expected = os.environ.get("GRAVITY_API_KEY", "").strip()
    if not expected:
        return
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Invalid or missing Gravity API key")


@app.get("/v1/models")
async def openai_list_models(request: Request):
    _check_gateway_api_key(request)
    models_data = [{"id": "gravity-enterprise", "object": "model", "owned_by": "gravity-ai"}]
    try:
        listed = await lemonade_client.list_models()
        for m in listed:
            mid = m.get("id")
            if mid and mid != "gravity-enterprise":
                models_data.append({"id": mid, "object": "model", "owned_by": "lemonade-local"})
    except Exception:
        pass
    return {"object": "list", "data": models_data}


@app.post("/v1/chat/completions")
async def openai_chat_completions(req: OpenAIChatReq, request: Request):
    _check_gateway_api_key(request)
    target_model = settings.default_model if req.model in ("gravity-enterprise", "default", "") else req.model

    last_user = ""
    for msg in reversed(req.messages):
        if msg.get("role") == "user" and isinstance(msg.get("content"), str):
            last_user = msg["content"]
            break

    grounding = build_grounding_context(last_user)
    enriched_messages: List[Dict[str, Any]] = []
    has_system = any(m.get("role") == "system" for m in req.messages)
    if has_system:
        injected = False
        for m in req.messages:
            if not injected and m.get("role") == "system":
                enriched_messages.append({"role": "system", "content": f"{m.get('content', '')}\n\n{grounding}".strip()})
                injected = True
            else:
                enriched_messages.append(m)
    else:
        enriched_messages.append({"role": "system", "content": grounding})
        enriched_messages.extend(req.messages)

    disable_think = False if "gravity-custom" in target_model.lower() else None
    temp = min(float(req.temperature), 0.25)
    raw_res = await lemonade_client.chat_complete(
        messages=enriched_messages,
        model=target_model,
        temperature=temp,
        max_tokens=req.max_tokens,
        enable_thinking=disable_think,
    )

    choices = raw_res.get("choices") or [{}]
    first_msg = (choices[0].get("message") or {}) if choices else {}
    raw_content = first_msg.get("content") or ""
    checked = sanitize_and_verify_response(raw_content)

    return {
        "id": raw_res.get("id") or f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": target_model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": checked["text"]},
                "finish_reason": choices[0].get("finish_reason", "stop") if choices else "stop",
            }
        ],
        "usage": raw_res.get("usage") or {},
        "gravity_guardrail": {"modified": checked["modified"], "violations": checked["violations"]},
    }


# ── Static SPA Serving ────────────────────────────────────────────────────────

if (STATIC_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(STATIC_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str, request: Request):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Endpoint not found")
    if full_path:
        candidate = (STATIC_DIR / full_path).resolve()
        if STATIC_DIR.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(str(candidate))
    idx = STATIC_DIR / "index.html"
    if idx.is_file():
        return FileResponse(str(idx))
    return {"message": "Gravity AI API online. Build UI into web/."}
