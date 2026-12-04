# Guía de Contribución para Gravity AI

Gracias por contribuir a Gravity AI.

## Principios Invariantes
1. **Núcleo ligero:** Mantener `kernel/` enfocado y sin lógica acoplada a integraciones opcionales (usar `plugins/` FastMCP o `skills/` `SKILL.md`).
2. **Seguridad intacta:** No debilitar `AsyncHITLManager` (`kernel/hitl.py`) ni la contención de rutas (`IDEToolbox.resolve_safe()` en `kernel/tools_ide.py`).
3. **Local-first:** Toda nueva capacidad debe funcionar offline con Lemonade Server (`Gravity-Custom-4B-v1-IQ4_XS` con `enable_thinking=False`, `Gemma-4-E4B-it-GGUF` para visión, `nomic-embed-text-v2-moe-GGUF`, Whisper, Kokoro y soporte `python-docx`/`PyMuPDF`) o degradar limpiamente.
4. **Cero maquetas:** Cada cambio debe tener comportamiento real y pruebas reproducibles.

## Verificación antes de confirmar cambios
```powershell
.\.venv\Scripts\pytest.exe -v
cd frontend; npm.cmd run build
```
