# Política de Seguridad

Este repositorio implementa controles estrictos de aislamiento y aprobación para ejecución agéntica local.

## Salvaguardas Activas
- **HITL Asíncrono (`kernel/hitl.py`):** Las herramientas mutantes (`edit_file`, `write_file`, `run_terminal`, `create_skill`, `mcp_call`) están bloqueadas en modo `plan` y requieren aprobación interactiva explícita en modo `build`.
- **Contención de Rutas (`kernel/tools_ide.py`):** Toda operación sobre archivos del workspace pasa por `IDEToolbox.resolve_safe()` (`WorkspacePathError`), bloqueando path traversal hacia rutas fuera del proyecto activo.
- **Secretos fuera de Git:** `.env`, `data/`, `_integrations/*creds*.json` y `_integrations/youtube_oauth.json` están excluidos en `.gitignore`.

## Reporte de Vulnerabilidades
Si detectas un mecanismo para eludir `AsyncHITLManager`, escapar de `resolve_safe()` o exponer credenciales en texto plano, repórtalo de forma privada sin publicar secretos ni exploits en issues públicos.
