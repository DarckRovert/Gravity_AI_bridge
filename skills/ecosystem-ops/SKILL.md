---
name: ecosystem-ops
description: Operación del ecosistema local AMD + Lemonade Server (LLM, Whisper, Kokoro, Embeddings) y plugins MCP opcionales (OBS, GameServers, ComfyUI).
---

# Skill: Operaciones del Ecosistema Local

1. **Lemonade Server (`127.0.0.1:13305`):** Motor central unificado sobre Vulkan (`Gemma-4-E4B-it-GGUF` para chat/código/herramientas/visión, `Whisper-Large-v3-Turbo` para STT, `kokoro-v1` para TTS, `nomic-embed-text-v2-moe-GGUF` para embeddings).
2. **Eficiencia de KV-Cache:** Mantén el modo y modelo constantes durante una tarea para evitar recargar pesos innecesariamente en la memoria unificada de 32 GB.
3. **Plugins bajo demanda:** Activa los plugins MCP de OBS, GameServers, Journalist o ComfyUI solo cuando la tarea requiera controlar esas aplicaciones.
