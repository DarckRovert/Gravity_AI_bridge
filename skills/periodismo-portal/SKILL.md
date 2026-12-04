---
name: periodismo-portal
description: Redacción periodística y publicación atómica en gravity-news-portal usando RSS, scraping, YouTube y portada visual (reemplaza noticia_portal y reporter_peru).
---

# Skill: Periodismo & Portal (`gravity-news-portal`)

1. **Captación de fuentes:** Usa `mcp_call(server="journalist", tool="rss_fetch_news", ...)` o `web_search` para localizar noticias recientes (Perú/Global/Tecnología).
2. **Lectura o transcripción:** Extrae cuerpo limpio con `scrape_article_url` o analiza videos con `youtube_analyze_url`.
3. **Portada opcional:** Si el artículo requiere imagen, genérala con el plugin `comfyui` (`comfyui_generate_image`, `fooocus_generate_image` o `image_generate_pollinations`) y súbela con `portal_upload_r2` si R2 está configurado.
4. **Publicación atómica:** Verifica los últimos artículos con `list_portal_articles` para evitar duplicados y publica con `publish_portal_article` completando `title`, `summary`, `content`, `category`, `region`, `tags` e `image_prompt`.
