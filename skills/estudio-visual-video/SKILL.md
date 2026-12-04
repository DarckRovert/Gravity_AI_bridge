---
name: estudio-visual-video
description: Pipeline completo de generación visual (ComfyUI, Fooocus, Pollinations) y montaje de video H.264 con FFmpeg y voz Kokoro (reemplaza video_cinema e imagen_con_contexto).
---

# Skill: Estudio Visual & Video

1. **Verifica motores:** Ejecuta `mcp_call(server="comfyui", tool="visual_engines_status", arguments={})` para comprobar ComfyUI (`:8188`), Fooocus (`:7861`), V2V (`:7863`) y FFmpeg.
2. **Arranque bajo demanda:** Si el usuario pide generación local y el motor está offline, arráncalo con `visual_start_engine(engine="comfyui" | "fooocus" | "v2v")`.
3. **Generación de imágenes:** Prioriza `comfyui_generate_image` (local Vulkan/DirectML) o `fooocus_generate_image`; usa `image_generate_pollinations` cuando no haya motor local activo.
4. **Video slideshow:** Genera narración TTS (`/api/audio/speech` o audio proporcionado) y combina secuencias de imágenes + audio en `.mp4` mediante `video_create_slideshow`.
