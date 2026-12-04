# Gravity AI — Workspace Rules (`F:\Gravity_AI_bridge`)

Reglas operativas permanentes para cualquier agente o sesión que trabaje sobre este repositorio.

## 1. Arquitectura Consolidada
- **Núcleo (`kernel/`):** `config.py`, `lemonade_client.py`, `model_router.py`, `doc_auditor.py`, `model_foundry.py`, `file_history.py`, `hitl.py`, `tools_ide.py`, `memory.py`, `skills.py`, `subagents.py`, `agent.py`, `mcp_hub.py`, `scheduler.py`, `gateway.py`.
- **Gravity Model Foundry (`foundry/`):** `train_gravity_model.py`, `build_multi_repo_dataset.py`, `seed_vs_memory.py`, `Gravity_Model_Foundry.ipynb`, `distill_dataset.py`, `benchmark_model.py`. Despliegue local vía `lemonade config set extra_models_dir="F:\Gravity_AI_bridge\data\custom_models"`. Datasets curados en `data/foundry_datasets/` (`gravity_v5` usado para entrenar `4B-v1`, y `gravity_v6` con conocimiento ampliado de `portal_web`).
- **Servidor HTTP y SPA (`server/app.py`, `bridge_server.py`):** FastAPI en `http://127.0.0.1:7860`, sirviendo la SPA compilada en `web/` (fuente en `frontend/`).
- **Plugins FastMCP (`plugins/`):** `obs_mcp.py`, `journalist_mcp.py`, `comfyui_mcp.py` (ejecución bajo demanda, 0 RAM apagados). **`gameserver_mcp.py` permanece excluido/deshabilitado por decisión del usuario.**
- **Puente MCP Externo (`mcp_server.py`):** Servidor FastMCP stdio (`Gravity AI Ecosystem`) con lectura, escritura/edición con snapshot+undo, ejecución terminal UTF-8, auditoría determinista PDF/texto, inspección visual página a página, Foundry y control de plugins.
- **Lanzador:** `.\gravity.bat` (verifica/inicia Lemonade `:13305`, levanta FastAPI `:7860` y abre navegador al responder `/api/health`).
- **Respaldo histórico:** La V1 original permanece únicamente en la rama Git `v1-legacy-backup`. No recrear `gravity_v2/`, `core/` ni `api/`.

## 2. Hardware y Motor Local (Lemonade Server)
- **Endpoint local:** `http://127.0.0.1:13305` (AMD Ryzen 7 8700G, Radeon 780M Vulkan `4 GB` VRAM dedicada, `32 GB` RAM).
- **Modelos activos recomendados/descargados:**
  - Chat / Código / Tools (default y fast): `Gravity-Custom-4B-v1-IQ4_XS` (`2.42 GB`, entrenado desde `Qwen/Qwen3.5-4B` con `gravity_v5`, `~19.4–21.3 tok/s`, `5/5` tool-calling, `3/3` reglas, `5/5` *grounded* en `PROYECTO VEGA Y SANCHEZ`).
  - Visión / Fallback: `Gemma-4-E4B-it-GGUF` (enrutamiento automático cuando hay imágenes; `~13.6–20.5 tok/s`).
  - Embeddings híbridos: `nomic-embed-text-v2-moe-GGUF`.
  - Voz STT / TTS: `Whisper-Large-v3-Turbo` (con transcodificación FFmpeg a WAV 16 kHz) y `kokoro-v1`.
- **Prompting iGPU y `enable_thinking`:** Evitar prompts gigantes en bruto hacia Lemonade (`<= 6,000` chars o pre-digestión AST). Para modelos `gravity-custom`, `kernel/agent.py` y `foundry/benchmark_model.py` envían automáticamente `chat_template_kwargs: {"enable_thinking": false}` vía `lemonade_client.py` para respuestas directas sin agotar `max_tokens` en `<think>`. Para `Gemma-4-E4B`, usar `max_tokens >= 1800` si no se desactiva razonamiento.
- **Uso en campo (0 errores):** El modelo `Gravity-Custom-4B-v1-IQ4_XS` debe operarse dentro de Gravity AI (`http://127.0.0.1:7860`, donde `GravityAgent` inyecta `AGENTS.md`, memoria vectorial FTS5+embeddings y herramientas de lectura), no en memoria fría sin contexto.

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
