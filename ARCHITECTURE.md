# Gravity AI — Arquitectura Modular Local-First

> **Documento Maestro de Arquitectura**  
> Núcleo consolidado en `F:\Gravity_AI_bridge\` (`main`). El historial V1 legado permanece respaldado intacto en la rama Git `v1-legacy-backup`.

---

## 1. Evolución de V1 hacia la Arquitectura Actual

| Métrica | Estado en V1 (`v1-legacy-backup`) | Estado Actual (`main`) |
|---|---|---|
| **Volumen de código** | `core/` 157 archivos (~38k líneas), `api/` 29 (~10k), `tools/` 39, `frontend/` 44 (~13k) — **~72,000 líneas** | Núcleo mínimo enfocado: `kernel/` (`15` módulos), `foundry/`, `plugins/` (`FastMCP`), `server/app.py`, `frontend/` (`4` vistas) |
| **Stack estándar** | HTTP mixins manuales, JSON-RPC MCP manual, wrappers redundantes | **FastAPI**, **FastMCP**, **LiteLLM**, **APScheduler**, **SQLite FTS5**, **React 19 + Vite + Tailwind v4** |
| **Experiencia IDE** | ~40 paneles aislados | **4 vistas integradas**: Workspace IDE (explorador + diffs + undo + chat SSE), Memory & Skills, Automations, Models & MCP |

### Pilares del Ecosistema Local
1. **Hardware unificado AMD + Lemonade Server (`127.0.0.1:13305`)**: LLM por defecto **`Gravity-Custom-4B-v1-IQ4_XS`** (`2.42 GB`, entrenado desde `Qwen/Qwen3.5-4B` sobre Radeon 780M Vulkan `4 GB` VRAM / `32 GB` RAM con `enable_thinking=False` automático en `agent.py`/`lemonade_client.py`), Visión (`Gemma-4-E4B-it-GGUF`), Embeddings (`nomic-embed-text-v2-moe-GGUF`), Whisper STT (`Whisper-Large-v3-Turbo`) y Kokoro TTS (`kokoro-v1`).
2. **Plugins FastMCP bajo demanda (`plugins/`)**: OBS WebSocket v5 (`obs_mcp.py`), Portal / RSS / Firecrawl / YouTube / Cloudflare R2 (`journalist_mcp.py`) y Estudio Visual / Video (`comfyui_mcp.py` para ComfyUI, Fooocus, V2V, Pollinations y FFmpeg). Consumen **0 RAM** cuando están apagados. *(Nota: `gameserver_mcp.py` permanece deshabilitado/excluido por configuración).*
3. **Puente MCP Bidireccional (`mcp_server.py`)**: Permite a Antigravity IDE / VS Code descargar resumen AST + LLM de archivos, investigación web sintetizada, memoria híbrida y ejecución de plugins directamente a Lemonade.

---

## 2. Comparativa Funcional

| Capacidad | Hermes Agent | Antigravity IDE | Bionic | **Gravity AI** |
|---|---|---|---|---|
| **System prompt inmutable (KV-cache caliente)** | Sí | Sí | Parcial | **Sí** (clave en Radeon 780M Vulkan) |
| **Modos Plan / Build / Auto + HITL asíncrono** | Parcial | Sí | Parcial | **Sí** (`asyncio.Event` + UI inline) |
| **Edición quirúrgica con Diff Preview + Undo** | No visual | Sí | Básico | **Sí** (snapshots SQLite + rollback 1 clic) |
| **Bloques de razonamiento (`reasoning_content`)** | Sí | Sí | Sí | **Sí** (streaming SSE separado del texto) |
| **Skills estándar (`SKILL.md` carga bajo demanda)** | Sí | Sí | Sí | **Sí** (`skills/` + `.agents/skills/`) |
| **Memoria viva híbrida (`FTS5` + Embeddings + `MEMORY.md`)** | `FTS5` + `MEMORY.md` | Contexto de sesión | RAG local | **Ambos**: `FTS5` + `nomic-embed` + `MEMORY.md` |
| **Workspaces aislados por proyecto** | Perfiles | Sí | Proyectos | **Sí** (BD, memoria, historial y snapshots aislados) |
| **Ecosistema MCP bidireccional (Cliente + Servidor)** | Cliente | Cliente | Cliente | **Cliente + Servidor `FastMCP`** (`mcp_server.py`) |
| **Cron Scheduler + Gateway Telegram/Discord** | Sí | No | No | **Sí** (`APScheduler` + Telegram + Discord) |
| **Multimodal nativo 100% local** | Parcial | Nube | Parcial | **Sí** (Visión + Whisper + Kokoro vía Lemonade) |

---

## 3. Estructura Real del Repositorio (`F:\Gravity_AI_bridge`)

```text
F:\Gravity_AI_bridge\
├── AGENTS.md                 # Reglas permanentes del workspace para agentes
├── .antigravityrules         # Reglas operativas resumidas
├── .env.example              # Plantilla segura de variables de entorno
├── ARCHITECTURE.md           # Este documento
├── gravity.bat               # Lanzador principal (Lemonade :13305 + FastAPI :7860)
├── bridge_server.py          # Entrypoint Uvicorn
├── mcp_server.py             # Servidor FastMCP externo (Antigravity / VS Code)
├── requirements.txt          # Dependencias Python
├── pyproject.toml            # Configuración del proyecto y pytest
├── kernel/                   # Núcleo agéntico mínimo
│   ├── config.py             # Workspaces aislados, perfiles de modelo, custom_models, .env, rg y ffmpeg
│   ├── lemonade_client.py    # Cliente async/sync LLM + Visión + Stats + Pull + Embeddings + Whisper + Kokoro
│   ├── model_router.py       # Lemonade local (con fallback visual automático) + LiteLLM cloud
│   ├── doc_auditor.py        # Auditoría determinista PDF/DOCX/texto (páginas, A4, tablas/metadatos, regex) + Visión página/página
│   ├── model_foundry.py      # Curación/sanitización de datasets + corpus imatrix + gestión GGUF propios
│   ├── file_history.py       # Snapshots SQLite + Unified Diff + Undo
│   ├── hitl.py               # Aprobación asíncrona con asyncio.Event y cancelación
│   ├── tools_ide.py          # Herramientas IDE seguras (ripgrep, diff edit estricto, terminal UTF-8, git, web)
│   ├── subagents.py          # Delegación acotada de subagentes read-only (serializada en Lemonade local)
│   ├── memory.py             # Memoria viva (SQLite FTS5 + Embeddings + MEMORY.md + sesiones)
│   ├── skills.py             # Descubrimiento y carga bajo demanda de SKILL.md
│   ├── agent.py              # GravityAgent (KV-cache + AGENTS.md, Plan/Build/Auto, SSE, autocorrección JSON)
│   ├── mcp_hub.py            # Cliente FastMCP con caché y allowlists
│   ├── scheduler.py          # APScheduler persistente en SQLite
│   └── gateway.py            # Bot Telegram + Webhook Discord
├── foundry/                  # Gravity Model Foundry (fábrica de modelos propios ≤ 2.6 GB GGUF)
│   ├── train_gravity_model.py    # Fine-tuning local CPU o Unsloth FP16/BF16 LoRA + export GGUF (--no-mtp) + imatrix
│   ├── build_multi_repo_dataset.py # Constructor multi-repo (gravity_v5 / gravity_v6: V&S, InfraGuard, RED, Sovereign-Guard)
│   ├── seed_vs_memory.py         # Siembra idempotente de conocimiento V&S en memoria híbrida de workspace
│   ├── Gravity_Model_Foundry.ipynb # Notebook listo para Google Colab T4 / Kaggle 2xT4
│   ├── distill_dataset.py        # Destilación Teacher->Student validada por esquema JSON
│   └── benchmark_model.py        # Benchmark real de tok/s, TTFT, tool-calling, reglas y visión (con enable_thinking=False)
├── plugins/                  # Plugins FastMCP opcionales
│   ├── obs_mcp.py            # OBS Studio WebSocket v5 + overlays
│   ├── journalist_mcp.py     # Portal de noticias, RSS, Firecrawl/BS4, YouTube y R2
│   └── comfyui_mcp.py        # ComfyUI, Fooocus, Pollinations, V2V launcher y FFmpeg video
├── skills/                   # Skills estándar SKILL.md incluidas
├── server/app.py             # API REST/SSE FastAPI y servidor SPA
├── frontend/                 # Código fuente React 19 + TypeScript + Tailwind v4
├── web/                      # Build estático compilado servido en :7860
└── tests/                    # Suite pytest automatizada

---

## 4. Referencia Rápida de API, MCP y Skills

### Endpoints FastAPI (`server/app.py`, `http://127.0.0.1:7860`)
- **Salud y Workspaces:** `/api/health`, `/api/workspaces`, `/api/workspaces/activate`, `/api/workspace/tree`, `/api/workspace/file`, `/api/generated/{filename}`
- **Agente, HITL e Historial:** `/api/agent/stream` (SSE), `/api/agent/cancel/{run_id}`, `/api/sessions/*`, `/api/hitl/pending`, `/api/hitl/{req_id}/decide`, `/api/history`, `/api/history/{snapshot_id}/undo`
- **Memoria y Skills:** `/api/memory`, `/api/memory/search`, `/api/memory/md`, `/api/skills`
- **Lemonade, Foundry y Audio:** `/api/lemonade/status|stats|pull|load|unload`, `/api/foundry/status`, `/api/foundry/export-dataset`, `/api/audio/transcriptions`, `/api/audio/speech`
- **Plugins, Cron y Gateway:** `/api/engines/*`, `/api/plugins/*`, `/api/jobs/*`, `/api/gateway/status|test`

### 23 Herramientas MCP (`mcp_server.py`)
- **Offload y Búsqueda Local:** `lemonade_health`, `gravity_local_ask`, `gravity_summarize_files` (extracción limpia PDF/DOCX, `image_only_pages`, regla `[NO CONSTA EN EL DOCUMENTO]`), `gravity_delegate_task`, `gravity_web_research`
- **Auditoría y Visión:** `gravity_audit_document` (PDF, DOCX y texto), `gravity_inspect_image`, `gravity_inspect_pdf`
- **Workspace IDE y Memoria:** `workspace_search_memory`, `workspace_save_memory`, `workspace_list_skills`, `workspace_list_dir`, `workspace_read_file`, `workspace_search_code`, `workspace_write_file`, `workspace_edit_file`, `workspace_undo_change`, `workspace_run_command`
- **Foundry y Plugins:** `gravity_foundry_status`, `gravity_foundry_export_dataset`, `gravity_list_plugins`, `gravity_toggle_plugin`, `gravity_plugin_call`

### Inventario Real de Skills
- **`skills/`:** `code-refactor`, `ecosystem-ops`, `estudio-visual-video`, `investigacion-web`, `periodismo-portal`, `subagentes-workflows`
- **`.agents/skills/`:** `geopolitical_investigator`, `gravity-offload`, `journalist_writer`
```
