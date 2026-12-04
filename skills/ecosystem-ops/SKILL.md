---
name: ecosystem-ops
description: Operación del ecosistema local AMD + Lemonade Server (LLM, Visión, Whisper, Kokoro, Embeddings) y plugins MCP opcionales (OBS, Journalist, ComfyUI).
---

# Skill: Operaciones del Ecosistema Local

1. **Lemonade Server (`127.0.0.1:13305`):** Motor central unificado sobre Vulkan (`Gravity-Custom-4B-v1-IQ4_XS` con `enable_thinking=False` para chat/código/herramientas, `Gemma-4-E4B-it-GGUF` para visión, `Whisper-Large-v3-Turbo` para STT, `kokoro-v1` para TTS, `nomic-embed-text-v2-moe-GGUF` para embeddings).
2. **Eficiencia de KV-Cache:** Mantén el modo y modelo constantes durante una tarea para evitar recargar pesos innecesariamente en los 4 GB de VRAM dedicada / 32 GB RAM.
3. **Plugins bajo demanda:** Activa los plugins MCP de OBS, Journalist o ComfyUI solo cuando la tarea requiera controlar esas aplicaciones (`gameserver_mcp.py` permanece excluido).
