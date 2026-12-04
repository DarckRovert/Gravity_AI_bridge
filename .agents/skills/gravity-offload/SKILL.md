---
name: gravity-offload
description: Cómo Antigravity debe aprovechar el servidor MCP `gravity` (`mcp_server.py`) y Lemonade Server local (`Gemma-4-E4B-it-GGUF`) para ahorrar tokens cloud al resumir archivos, investigar en la web y delegar análisis locales.
---

# Skill: Offload Local con Gravity AI (`mcp:gravity`)

Cuando el servidor MCP `gravity` esté activo en Antigravity:

1. **Resumen de archivos grandes o módulos múltiples:** Antes de leer decenas de KB en contexto cloud, llama a `gravity_summarize_files(paths=[...], workspace_path="<ruta>", question="...")` para que el modelo local lea y condense arquitectura, símbolos y riesgos a costo `$0`.
2. **Investigación web sin ruido HTML:** Usa `gravity_web_research(query="...", fetch_top=2, question="...")` en vez de traer páginas web crudas al contexto cloud.
3. **Exploración o ejecución delegada:** Usa `gravity_delegate_task(task="...", workspace_path="<ruta>", mode="plan"|"auto")` para explorar en solo lectura (`plan`) o ejecutar ediciones/comandos con snapshots (`auto`).
4. **Edición, ejecución UTF-8 y rollback:** Usa `workspace_write_file`, `workspace_edit_file`, `workspace_run_command` (con UTF-8 activado para scripts Python/Word COM) y `workspace_undo_change(snapshot_id)`.
5. **Rigor normativo determinista + Visión PDF página por página:** Usa `gravity_audit_document(path, expected_pages, expected_format, required_terms, forbidden_terms, regex_required, regex_forbidden)` para validar reglas exactas sin alucinaciones, y `gravity_inspect_pdf` / `gravity_inspect_image` para inspección visual local.
6. **Inferencia textual y Model Foundry:** Usa `gravity_local_ask(prompt, context)` para traducir/clasificar/extraer, y `gravity_foundry_status` / `gravity_foundry_export_dataset` para curar datasets de modelos propios (≤ 2.6 GB en `data/custom_models`).
7. **Ecosistema local (OBS, Portal, YouTube, RSS, ComfyUI/Video):** Usa `gravity_list_plugins`, `gravity_toggle_plugin` y `gravity_plugin_call` a través del mismo puente MCP.
