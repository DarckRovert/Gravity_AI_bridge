# Gravity AI — Workspace Rules (`F:\Gravity_AI_bridge`)

Reglas operativas permanentes para cualquier agente o sesión que trabaje sobre este repositorio.

## 1. Arquitectura Consolidada
- **Núcleo (`kernel/`):** `config.py`, `lemonade_client.py`, `model_router.py`, `doc_auditor.py`, `model_foundry.py`, `file_history.py`, `hitl.py`, `tools_ide.py`, `memory.py`, `skills.py`, `subagents.py`, `agent.py`, `mcp_hub.py`, `scheduler.py`, `gateway.py`.
- **Gravity Model Foundry (`foundry/`):** `train_gravity_model.py`, `Gravity_Model_Foundry.ipynb`, `distill_dataset.py`, `benchmark_model.py`. Despliegue local vía `lemonade config set extra_models_dir="F:\Gravity_AI_bridge\data\custom_models"`.
- **Servidor HTTP y SPA (`server/app.py`, `bridge_server.py`):** FastAPI en `http://127.0.0.1:7860`, sirviendo la SPA compilada en `web/` (fuente en `frontend/`).
- **Plugins FastMCP (`plugins/`):** `obs_mcp.py`, `journalist_mcp.py`, `comfyui_mcp.py` (ejecución bajo demanda, 0 RAM apagados). **`gameserver_mcp.py` permanece excluido/deshabilitado por decisión del usuario.**
- **Puente MCP Externo (`mcp_server.py`):** Servidor FastMCP stdio (`Gravity AI Ecosystem`) con lectura, escritura/edición con snapshot+undo, ejecución terminal UTF-8, auditoría determinista PDF/texto, inspección visual página a página, Foundry y control de plugins.
- **Lanzador:** `.\gravity.bat` (verifica/inicia Lemonade `:13305`, levanta FastAPI `:7860` y abre navegador al responder `/api/health`).
- **Respaldo histórico:** La V1 original permanece únicamente en la rama Git `v1-legacy-backup`. No recrear `gravity_v2/`, `core/` ni `api/`.

## 2. Hardware y Motor Local (Lemonade Server)
- **Endpoint local:** `http://127.0.0.1:13305` (AMD Ryzen 7 8700G, Radeon 780M Vulkan `4 GB` VRAM dedicada, `32 GB` RAM).
- **Modelos activos recomendados/descargados:**
  - Chat / Código / Tools / Visión: `Gemma-4-E4B-it-GGUF` (default por velocidad en iGPU: `~13.6–20.5 tok/s`).
  - Embeddings híbridos: `nomic-embed-text-v2-moe-GGUF`.
  - Voz STT / TTS: `Whisper-Large-v3-Turbo` (con transcodificación FFmpeg a WAV 16 kHz) y `kokoro-v1`.
- **Prompting iGPU:** Evitar prompts gigantes en bruto hacia Lemonade (`<= 6,000` chars o pre-digestión AST); para `Gemma-4-E4B`, usar `max_tokens >= 1800` si no quieres que `reasoning_content` agote el presupuesto antes del texto final.

## 3. Reglas de Seguridad y Calidad
- **Integridad HITL y Rutas:** No eludir `AsyncHITLManager` (`Plan` solo lectura, `Build` confirmación interactiva, `Auto`) ni `IDEToolbox.resolve_safe()` (`WorkspacePathError`).
- **Secretos:** Nunca commitear ni imprimir valores reales de `.env`, `_integrations/*creds*.json`, `_integrations/youtube_oauth.json` ni `data/`.
- **Cero maquetas/simulaciones:** Toda herramienta y endpoint debe usar comportamiento real verificable.
- **Schema Portal de Noticias (`F:\gravity-news-portal`):** Respetar el schema exacto (`id`, `title`, `excerpt`, `fullText`, `category`, `region`, `type`, `author`, `date`, `tags`, `readingTime`, `featured`, `image`, `image_prompt`).

## 4. Verificación Obligatoria tras Cambios
- Backend / Kernel / Plugins / MCP (`kernel/`, `plugins/`, `server/`, `mcp_server.py`):
  ```powershell
  .\.venv\Scripts\pytest.exe -v
  ```
- Frontend (`frontend/src/`):
  ```powershell
  cd frontend; npm.cmd run build
  ```
- Reportar únicamente rutas, símbolos y resultados directamente observados tras la última edición.
