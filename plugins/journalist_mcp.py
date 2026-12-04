"""Gravity AI Optional Plugin — Journalist Portal, RSS, Firecrawl/Scraper, YouTube & Cloudflare R2 FastMCP Server."""

from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

mcp = FastMCP("Gravity Journalist Plugin")


def _portal_dir() -> Path:
    return Path(os.environ.get("GRAVITY_PORTAL_DIR", r"F:\gravity-news-portal"))


def _feed_path(feed: str) -> Path:
    mapping = {"news": "news.json", "essays": "essays.json", "science": "science.json"}
    key = (feed or "news").strip().lower()
    if key not in mapping:
        raise ValueError(f"Feed inválido '{feed}'. Debe ser: news, essays o science.")
    return _portal_dir() / "src" / "data" / mapping[key]


def _slugify(text: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")[:56] or "articulo"


@mcp.tool()
def list_portal_articles(feed: str = "news", limit: int = 10) -> Dict[str, Any]:
    """Lista los últimos artículos publicados en gravity-news-portal (news | essays | science)."""
    path = _feed_path(feed)
    if not path.is_file():
        return {"error": f"No existe el feed en {path}"}
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    items: List[Dict[str, Any]] = data if isinstance(data, list) else data.get("articles", [])
    n = min(max(int(limit or 10), 1), 30)
    return {
        "feed": feed,
        "total": len(items),
        "items": [
            {
                "id": x.get("id") or x.get("slug"),
                "title": x.get("title"),
                "category": x.get("category"),
                "date": x.get("date"),
                "image": x.get("image"),
            }
            for x in items[:n]
        ],
    }


@mcp.tool()
def publish_portal_article(
    title: str,
    summary: str,
    content: str,
    category: str = "IA & Tecnología",
    feed: str = "news",
    region: str = "Global",
    author: str = "Gravity AI — Unidad de Investigación",
    image: str = "",
    image_prompt: str = "",
    tags: Optional[List[str]] = None,
    featured: bool = False,
) -> Dict[str, Any]:
    """Publica un artículo con el schema exacto de gravity-news-portal de forma atómica."""
    if not (title or "").strip() or not (content or "").strip():
        return {"error": "title y content son obligatorios."}
    path = _feed_path(feed)
    if not path.is_file():
        return {"error": f"No existe el feed en {path}"}
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    items = data if isinstance(data, list) else data.get("articles", [])

    base_slug = _slugify(title)
    existing_ids = {str(x.get("id") or x.get("slug") or "") for x in items}
    article_id = base_slug
    idx = 2
    while article_id in existing_ids:
        article_id = f"{base_slug}-{idx}"
        idx += 1

    clean_content = content.strip()
    reading_time = max(1, round(len(clean_content.split()) / 180))
    article_type = {"news": "news", "essays": "essay", "science": "science"}.get(feed, "news")

    article = {
        "id": article_id,
        "title": title.strip(),
        "excerpt": (summary or clean_content[:200]).strip(),
        "fullText": clean_content,
        "category": category.strip() or "General",
        "region": region.strip() or "Global",
        "type": article_type,
        "author": author.strip() or "Gravity AI",
        "date": datetime.now(timezone.utc).isoformat(),
        "tags": tags if isinstance(tags, list) else [],
        "readingTime": reading_time,
        "featured": bool(featured),
        "image": image.strip() or f"/images/{article_id}.jpg",
        "image_prompt": image_prompt.strip(),
    }
    items.insert(0, article)
    payload_out = items if isinstance(data, list) else {**data, "articles": items}
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload_out, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)
    return {"ok": True, "id": article_id, "slug": article_id, "feed": feed}


@mcp.tool()
def delete_portal_article(article_id: str, feed: str = "news") -> Dict[str, Any]:
    """Elimina un artículo por id o slug del feed indicado en gravity-news-portal."""
    target = (article_id or "").strip()
    if not target:
        return {"error": "article_id es obligatorio."}
    path = _feed_path(feed)
    if not path.is_file():
        return {"error": f"No existe el feed en {path}"}
    data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    items = data if isinstance(data, list) else data.get("articles", [])
    kept = [x for x in items if (x.get("id") or x.get("slug")) != target]
    if len(kept) == len(items):
        return {"ok": False, "error": f"Artículo '{target}' no encontrado en {feed}."}
    payload_out = kept if isinstance(data, list) else {**data, "articles": kept}
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload_out, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)
    return {"ok": True, "deleted": target, "feed": feed}


@mcp.tool()
def rss_fetch_news(query: str = "", url: str = "", max_items: int = 8) -> Dict[str, Any]:
    """Lee noticias desde un feed RSS/Atom o consulta Google News RSS (ideal Perú/global)."""
    n = min(max(int(max_items or 8), 1), 20)
    target_url = (url or "").strip()
    if not target_url:
        q = urllib.parse.quote((query or "inteligencia artificial tecnologia").strip())
        target_url = f"https://news.google.com/rss/search?q={q}&hl=es-419&gl=PE&ceid=PE:es-419"
    try:
        r = httpx.get(target_url, timeout=12.0, follow_redirects=True, headers={"User-Agent": "GravityAI/2.0"})
        r.raise_for_status()
        root = ET.fromstring(r.text)
        items: List[Dict[str, str]] = []
        for node in root.findall(".//item")[:n]:
            desc = BeautifulSoup(node.findtext("description") or "", "html.parser").get_text(" ", strip=True)
            items.append({
                "title": html.unescape(node.findtext("title") or "").strip(),
                "link": (node.findtext("link") or "").strip(),
                "pubDate": (node.findtext("pubDate") or "").strip(),
                "summary": desc[:400],
            })
        if not items:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall(".//atom:entry", ns)[:n]:
                link_el = entry.find("atom:link", ns)
                items.append({
                    "title": html.unescape(entry.findtext("atom:title", "", ns)).strip(),
                    "link": link_el.attrib.get("href", "") if link_el is not None else "",
                    "pubDate": entry.findtext("atom:updated", "", ns).strip(),
                    "summary": "",
                })
        return {"ok": True, "url": target_url, "count": len(items), "items": items}
    except Exception as e:
        return {"ok": False, "error": f"Error leyendo RSS: {e}"}


@mcp.tool()
def scrape_article_url(url: str, max_chars: int = 8000) -> Dict[str, Any]:
    """Extrae título y texto limpio de un artículo web (Firecrawl API si existe clave -> BeautifulSoup fallback)."""
    if not (url or "").startswith(("http://", "https://")):
        return {"error": "url debe comenzar con http:// o https://"}
    limit = min(max(int(max_chars or 8000), 500), 25000)
    fc_key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if fc_key:
        try:
            r = httpx.post(
                "https://api.firecrawl.dev/v1/scrape",
                headers={"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"},
                json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
                timeout=20.0,
            )
            if r.status_code == 200:
                d = r.json().get("data", {})
                md = (d.get("markdown") or "").strip()
                if md:
                    return {
                        "ok": True,
                        "engine": "firecrawl",
                        "url": url,
                        "title": d.get("metadata", {}).get("title", ""),
                        "content": md[:limit],
                    }
        except Exception:
            pass

    try:
        r = httpx.get(url, timeout=15.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 GravityAI/2.0"})
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        for tag in soup(["script", "style", "noscript", "nav", "footer", "aside", "header"]):
            tag.decompose()
        text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True))
        return {"ok": True, "engine": "beautifulsoup", "url": str(r.url), "title": title, "content": text[:limit]}
    except Exception as e:
        return {"ok": False, "error": f"No se pudo extraer contenido: {e}"}


def _extract_yt_video_id(url: str) -> Optional[str]:
    m = re.search(r"(?:v=|/shorts/|youtu\.be/|/embed/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def _clean_caption_payload(raw: str) -> str:
    """Normalizes YouTube timedtext XML or WebVTT captions into clean prose."""
    if raw.lstrip().startswith("<"):
        try:
            root = ET.fromstring(raw)
            chunks = [html.unescape("".join(el.itertext())).replace("\n", " ").strip() for el in root.findall(".//text")]
            return " ".join(c for c in chunks if c)
        except ET.ParseError:
            pass
    lines: List[str] = []
    seen = set()
    for line in raw.splitlines():
        s = re.sub(r"<[^>]+>", "", line).strip()
        if not s or s.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in s or s.isdigit():
            continue
        s = html.unescape(s)
        if s not in seen:
            seen.add(s)
            lines.append(s)
    return " ".join(lines)


@mcp.tool()
def youtube_analyze_url(url: str, max_chars: int = 12000) -> Dict[str, Any]:
    """Extrae metadatos y transcripción/subtítulos reales de un video de YouTube sin dependencias externas."""
    vid = _extract_yt_video_id(url)
    if not vid:
        return {"ok": False, "error": "URL de YouTube inválida (no se detectó ID de 11 caracteres)."}
    watch_url = f"https://www.youtube.com/watch?v={vid}&hl=es"
    try:
        r = httpx.get(
            watch_url,
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Accept-Language": "es-419,es;q=0.9,en;q=0.8"},
        )
        r.raise_for_status()
        match = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.*?\});\s*(?:var|const|let|<\/script>)", r.text, re.DOTALL)
        if not match:
            return {"ok": False, "error": "No se pudo localizar ytInitialPlayerResponse en YouTube."}
        player = json.loads(match.group(1))
        details = player.get("videoDetails", {})
        tracks = player.get("captions", {}).get("playerCaptionsTracklistRenderer", {}).get("captionTracks", [])

        chosen_track = None
        for pref in ("es", "en"):
            chosen_track = next((t for t in tracks if str(t.get("languageCode", "")).startswith(pref)), None)
            if chosen_track:
                break
        if not chosen_track and tracks:
            chosen_track = tracks[0]

        transcript = ""
        lang = ""
        try:
            from youtube_transcript_api import YouTubeTranscriptApi

            ytt = YouTubeTranscriptApi()
            try:
                fetched = ytt.fetch(vid, languages=["es-419", "es", "en"])
                lang = getattr(fetched, "language_code", "") or "es/en"
                transcript = " ".join(getattr(sn, "text", "") for sn in fetched).strip()
            except Exception:
                tlist = ytt.list(vid)
                first_tr = next(iter(tlist), None)
                if first_tr is not None:
                    lang = getattr(first_tr, "language_code", "")
                    fetched = first_tr.fetch()
                    transcript = " ".join(getattr(sn, "text", "") for sn in fetched).strip()
        except Exception:
            pass

        if not transcript and chosen_track and chosen_track.get("baseUrl"):
            lang = chosen_track.get("languageCode", "")
            cap_res = httpx.get(chosen_track["baseUrl"], timeout=12.0)
            if cap_res.status_code == 200 and cap_res.text.strip():
                transcript = _clean_caption_payload(cap_res.text)

        return {
            "ok": True,
            "video_id": vid,
            "title": details.get("title", ""),
            "author": details.get("author", ""),
            "length_seconds": int(details.get("lengthSeconds") or 0),
            "views": details.get("viewCount", ""),
            "description": (details.get("shortDescription") or "")[:1500],
            "transcript_language": lang,
            "transcript": transcript[: min(max(int(max_chars or 12000), 1000), 30000)],
            "has_transcript": bool(transcript),
        }
    except Exception as e:
        return {"ok": False, "error": f"Error analizando YouTube: {e}"}


@mcp.tool()
def portal_upload_r2(local_file_path: str, object_key: str = "") -> Dict[str, Any]:
    """Sube un archivo local (imagen/media) a Cloudflare R2 vía boto3 usando credenciales .env."""
    src = Path(local_file_path)
    if not src.is_file():
        return {"ok": False, "error": f"Archivo local no encontrado: {local_file_path}"}
    access_key = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
    endpoint = os.environ.get("R2_ENDPOINT", "").strip()
    bucket = os.environ.get("R2_BUCKET", "").strip()
    if not (access_key and secret_key and endpoint and bucket):
        return {
            "ok": False,
            "error": "Faltan variables R2_ENDPOINT y R2_BUCKET (o credenciales) en .env para subir a R2.",
        }
    try:
        import boto3

        key = (object_key or src.name).lstrip("/")
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
        )
        s3.upload_file(str(src), bucket, key)
        public_base = os.environ.get("R2_PUBLIC_URL", "").rstrip("/")
        return {
            "ok": True,
            "bucket": bucket,
            "key": key,
            "public_url": f"{public_base}/{key}" if public_base else f"{endpoint.rstrip('/')}/{bucket}/{key}",
        }
    except Exception as e:
        return {"ok": False, "error": f"Error subiendo a R2: {e}"}


if __name__ == "__main__":
    mcp.run()
