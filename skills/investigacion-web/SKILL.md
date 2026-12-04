---
name: investigacion-web
description: Flujo de investigación profunda web + memoria híbrida + síntesis con citas verificadas (reemplaza investigacion_rapida.json de V1).
---

# Skill: Investigación Web & Síntesis

1. **Búsqueda inicial:** Llama a `web_search` con 2–3 variantes específicas de consulta para obtener URLs actualizadas.
2. **Contraste interno:** Ejecuta `memory_search` en el workspace activo para recuperar contexto previo relevante.
3. **Lectura profunda:** Usa `web_fetch` (o `mcp_call(server="journalist", tool="scrape_article_url", ...)` si está activo) sobre las 2–3 fuentes más sólidas.
4. **Opcional paralelo:** Si el tema tiene subtemas independientes, usa `delegate_subagents` (hasta 3 subagentes en paralelo) para auditar ángulos separados.
5. **Entrega:** Responde con conclusiones claras, evidencia verificada y enlaces directos a las fuentes consultadas; guarda hechos clave duraderos con `save_memory`.
