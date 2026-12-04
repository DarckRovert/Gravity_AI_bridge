# Gravity AI — Modular Local-First Agentic Workspace

Orquestador agéntico unificado construido sobre **Lemonade Server** (Ryzen + Radeon Vulkan), **FastAPI**, **FastMCP**, **LiteLLM**, **APScheduler** y **React 19**.

> Consulta [AGENTS.md](AGENTS.md) para reglas operativas y [ARCHITECTURE.md](ARCHITECTURE.md) para el detalle arquitectónico completo. (El historial anterior permanece respaldado en la rama Git `v1-legacy-backup`).

## Características Principales
- **Workspace IDE (`http://127.0.0.1:7860`)**: Modos `Plan`, `Build` (confirmación HITL asíncrona) y `Auto`, carga automática de `AGENTS.md` del proyecto activo, bloques de razonamiento colapsables, explorador de archivos, `ripgrep`, búsqueda web (`web_search`/`web_fetch`), subagentes acotados, edición quirúrgica con **Unified Diff Preview** y **Undo en 1 clic**.
- **Auditoría Determinista & Visión PDF (`kernel/doc_auditor.py`)**: Conteo exacto de páginas, verificación física de formato (`A4`/`Letter`), reglas literales/regex sin alucinaciones (`audit_document`) e inspección visual página por página de PDFs e imágenes (`inspect_pdf`, `inspect_image`).
- **Lemonade Server Nativo (`127.0.0.1:13305`)**: Enrutamiento por perfiles (`default` y `fast` con **`Gravity-Custom-4B-v1-IQ4_XS`** a `~19.4–21.3 tok/s` y `enable_thinking=False` automático en `gravity-custom`; `vision` con **`Gemma-4-E4B-it-GGUF`**), Embeddings (`nomic-embed-text-v2-moe-GGUF`), Whisper STT (`Whisper-Large-v3-Turbo`) y Kokoro TTS (`kokoro-v1`).
- **Gravity Model Foundry (`foundry/`)**: Curación multi-repositorio (`build_multi_repo_dataset.py` -> `gravity_v5`/`gravity_v6` cubriendo `PROYECTO VEGA Y SANCHEZ`, `VS_InfraGuard`, `PROYECTO RED`, `Sovereign-Guard` y `Gravity_AI_bridge`), entrenamiento LoRA local CPU o GPU (Unsloth/Colab), conversión GGUF (`--no-mtp`), calibración `llama-imatrix`, cuantización `IQ4_XS` y suite de benchmark (`benchmark_model.py`: `5/5` tool-calling, `3/3` reglas, `5/5` *grounded* en campo V&S).
- **Memoria Viva Híbrida**: `SQLite FTS5` + similitud coseno con embeddings locales + `MEMORY.md` aislado por proyecto.
- **Skills Estándar (`SKILL.md`)**: Carga bajo demanda en `skills/` y `.agents/skills/`.
- **Plugins FastMCP Opcionales (`plugins/`)**: OBS Studio WebSocket v5, Journalist (Portal/RSS/YouTube/Scraper/R2) y Visual/Video (ComfyUI/Fooocus/V2V/Pollinations/FFmpeg) con **0 RAM** cuando están apagados.
- **Puente MCP Externo (`mcp_server.py`)**: Conecta Antigravity IDE / VS Code con Gravity para lectura/resumen AST, edición con snapshot+undo, ejecución terminal UTF-8, auditoría determinista, visión PDF, Foundry y control de plugins.
- **Cron & Gateway**: `APScheduler` persistente + bot de Telegram y webhook de Discord configurables en `.env` (ver [.env.example](.env.example)).

## Inicio Rápido
```powershell
.\gravity.bat
```
O manualmente:
```powershell
.\.venv\Scripts\python.exe bridge_server.py
```
Abrir `http://127.0.0.1:7860`.

## Pruebas y Build
```powershell
.\.venv\Scripts\pytest.exe -v
cd frontend; npm.cmd run build
```
