---
name: subagentes-workflows
description: Guía para dividir investigaciones, auditorías de código o comparativas complejas en subagentes en paralelo mediante delegate_subagents.
---

# Skill: Orquestación de Subagentes

1. **Cuándo delegar:** Usa `delegate_subagents` cuando una petición tenga entre 2 y 4 subtareas independientes (por ejemplo: auditar backend, revisar frontend y contrastar documentación simultáneamente).
2. **Modo seguro:** Los subagentes corren aislados en modo solo-lectura (`plan`) con concurrencia acotada para proteger la memoria unificada del equipo.
3. **Síntesis final:** Consolida los hallazgos concretos devueltos por cada rol, resuelve contradicciones verificando archivos directamente con `read_file` y aplica cambios desde el agente principal si el modo es `build` o `auto`.
