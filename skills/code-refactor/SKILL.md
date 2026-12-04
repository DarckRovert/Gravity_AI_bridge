---
name: code-refactor
description: Metodología segura para auditar, refactorizar módulos grandes, generar diffs limpios y validar con pytest sin romper compatibilidad.
---

# Skill: Refactorización Segura de Código

1. **Explora antes de editar:** Usa `list_dir`, `search_code` y `read_file` para localizar exactamente las funciones y sus consumidores.
2. **Cambios quirúrgicos:** Prefiere `edit_file` frente a reescribir archivos completos, así los diffs son claros y reversibles vía File History.
3. **Elimina duplicación:** Si dos bloques comparten lógica, extrae un helper reutilizable o parametriza.
4. **Verifica siempre:** Ejecuta tests (`pytest`) o comandos de compilación (`tsc`, `vite build`) vía `run_terminal` después de editar.
