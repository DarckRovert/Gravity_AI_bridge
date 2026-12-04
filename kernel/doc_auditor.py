"""Gravity AI — Deterministic Document Auditor & Visual PDF/Image Inspector."""

from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf
from PIL import Image

from kernel.lemonade_client import lemonade_client

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"})


def _guess_page_format(width_mm: float, height_mm: float) -> str:
    if 207.0 <= width_mm <= 213.0 and 294.0 <= height_mm <= 300.0:
        return "A4"
    if 294.0 <= width_mm <= 300.0 and 207.0 <= height_mm <= 213.0:
        return "A4_landscape"
    if 213.0 <= width_mm <= 219.0 and 276.0 <= height_mm <= 282.0:
        return "Letter"
    return "Custom"


def parse_page_spec(pages: Optional[str], total_pages: int) -> List[int]:
    """Parses '1,3,4' or '1-4' into sorted deduplicated 1-based page indices."""
    if total_pages <= 0:
        return []
    raw = (pages or "").strip()
    if not raw:
        return list(range(1, min(total_pages, 12) + 1))

    selected: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-", 1)
            try:
                start = int(bounds[0].strip())
                end = int(bounds[1].strip())
            except ValueError:
                continue
            lo, hi = min(start, end), max(start, end)
            for p in range(max(1, lo), min(total_pages, hi) + 1):
                selected.add(p)
        else:
            try:
                p = int(token)
                if 1 <= p <= total_pages:
                    selected.add(p)
            except ValueError:
                continue
    return sorted(selected)[:12]


def inspect_pdf_metadata_and_text(abs_path: Path) -> Dict[str, Any]:
    """Extracts exact page count, physical page sizes in mm, format guess, and text per page."""
    if not abs_path.is_file():
        return {"ok": False, "error": f"Archivo no encontrado: {abs_path.name}"}
    try:
        doc = pymupdf.open(str(abs_path))
    except Exception as e:
        return {"ok": False, "error": f"No se pudo abrir el PDF: {e}"}

    try:
        pages_info: List[Dict[str, Any]] = []
        full_chunks: List[str] = []
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            w_mm = round(rect.width * 25.4 / 72.0, 1)
            h_mm = round(rect.height * 25.4 / 72.0, 1)
            txt = page.get_text("text") or ""
            pages_info.append({
                "page": idx,
                "width_mm": w_mm,
                "height_mm": h_mm,
                "format_guess": _guess_page_format(w_mm, h_mm),
                "text": txt,
            })
            full_chunks.append(txt)
        return {
            "ok": True,
            "path": str(abs_path),
            "page_count": len(pages_info),
            "pages": pages_info,
            "full_text": "\n".join(full_chunks),
        }
    finally:
        doc.close()


def inspect_docx_metadata_and_text(abs_path: Path) -> Dict[str, Any]:
    """Extracts paragraphs, tables, headers/footers, and core_properties from a .docx file."""
    if not abs_path.is_file():
        return {"ok": False, "error": f"Archivo no encontrado: {abs_path.name}"}
    try:
        import docx  # python-docx
    except ImportError as e:
        return {"ok": False, "error": f"python-docx no está instalado: {e}"}

    try:
        document = docx.Document(str(abs_path))
    except Exception as e:
        return {"ok": False, "error": f"No se pudo abrir el DOCX: {e}"}

    units: List[tuple[str, int, str]] = []
    full_chunks: List[str] = []

    p_idx = 0
    for para in document.paragraphs:
        txt = (para.text or "").strip()
        if txt:
            p_idx += 1
            units.append(("paragraph", p_idx, txt))
            full_chunks.append(txt)

    t_idx = 0
    for table in document.tables:
        t_idx += 1
        row_texts: List[str] = []
        for row in table.rows:
            cells = [re.sub(r"\s+", " ", (c.text or "")).strip() for c in row.cells]
            line = " | ".join(c for c in cells if c)
            if line:
                row_texts.append(line)
        if row_texts:
            tbl_txt = "\n".join(row_texts)
            units.append(("table", t_idx, tbl_txt))
            full_chunks.append(tbl_txt)

    for s_idx, section in enumerate(document.sections, start=1):
        for hf_kind, hf in (("header", section.header), ("footer", section.footer)):
            if hf is None:
                continue
            hf_parts = [(p.text or "").strip() for p in hf.paragraphs if (p.text or "").strip()]
            for tbl in getattr(hf, "tables", []):
                for row in tbl.rows:
                    cells = [re.sub(r"\s+", " ", (c.text or "")).strip() for c in row.cells]
                    line = " | ".join(c for c in cells if c)
                    if line:
                        hf_parts.append(line)
            if hf_parts:
                hf_txt = " | ".join(hf_parts)
                units.append((hf_kind, s_idx, hf_txt))
                full_chunks.append(f"[{hf_kind.upper()} S{s_idx}] {hf_txt}")

    cp = document.core_properties
    meta = {
        "author": str(cp.author or "").strip(),
        "title": str(cp.title or "").strip(),
        "subject": str(cp.subject or "").strip(),
        "comments": str(cp.comments or "").strip(),
        "last_modified_by": str(cp.last_modified_by or "").strip(),
    }
    meta_lines = [f"{k}: {v}" for k, v in meta.items() if v]
    if meta_lines:
        meta_txt = " | ".join(meta_lines)
        units.append(("metadata", 1, meta_txt))
        full_chunks.insert(0, f"[METADATA] {meta_txt}")

    return {
        "ok": True,
        "path": str(abs_path),
        "units": units,
        "full_text": "\n".join(full_chunks),
        "metadata": meta,
        "paragraph_count": p_idx,
        "table_count": t_idx,
        "section_count": len(document.sections),
    }


def _encode_pil_png_b64(img: Image.Image, max_width: int) -> tuple[str, int, int]:
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if max_width > 0 and img.width > max_width:
        ratio = max_width / float(img.width)
        new_h = max(1, int(round(img.height * ratio)))
        img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, img.width, img.height


def render_pdf_pages_b64(
    abs_path: Path,
    pages: Optional[str] = None,
    dpi: int = 140,
    max_width: int = 1400,
) -> Dict[str, Any]:
    """Renders selected PDF pages to resized PNG base64 images for local vision inspection."""
    if not abs_path.is_file():
        return {"ok": False, "error": f"Archivo no encontrado: {abs_path.name}"}
    clamped_dpi = max(72, min(int(dpi or 140), 220))
    try:
        doc = pymupdf.open(str(abs_path))
    except Exception as e:
        return {"ok": False, "error": f"No se pudo abrir el PDF: {e}"}

    try:
        total = len(doc)
        target_pages = parse_page_spec(pages, total)
        if not target_pages:
            return {"ok": False, "error": "El PDF no tiene páginas válidas en el rango solicitado."}
        rendered: List[Dict[str, Any]] = []
        for pno in target_pages:
            page = doc[pno - 1]
            rect = page.rect
            w_mm = round(rect.width * 25.4 / 72.0, 1)
            h_mm = round(rect.height * 25.4 / 72.0, 1)
            pix = page.get_pixmap(dpi=clamped_dpi, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            b64, out_w, out_h = _encode_pil_png_b64(img, max_width=max_width)
            rendered.append({
                "page": pno,
                "width": out_w,
                "height": out_h,
                "width_mm": w_mm,
                "height_mm": h_mm,
                "format_guess": _guess_page_format(w_mm, h_mm),
                "image_b64": b64,
            })
        return {"ok": True, "page_count": total, "rendered_pages": rendered}
    finally:
        doc.close()


def _snippet(text: str, start: int, end: int, pad: int = 45) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return " ".join(text[lo:hi].splitlines()).strip()


def audit_document_rules(
    abs_path: Path,
    expected_pages: Optional[int] = None,
    expected_format: Optional[str] = None,
    required_terms: Optional[List[str]] = None,
    forbidden_terms: Optional[List[str]] = None,
    regex_required: Optional[List[str]] = None,
    regex_forbidden: Optional[List[str]] = None,
    case_sensitive: bool = False,
) -> Dict[str, Any]:
    """Runs 100% deterministic rule checks (pages, format, terms, regex) on PDF or text files."""
    if not abs_path.is_file():
        return {"ok": False, "error": f"Archivo no encontrado: {abs_path.name}"}

    suffix = abs_path.suffix.lower()
    is_pdf = suffix == ".pdf"
    is_docx = suffix == ".docx"
    units: List[tuple[str, int, str]] = []  # (label, index, text)
    page_count: Optional[int] = None
    page_formats: List[Dict[str, Any]] = []
    docx_meta: Optional[Dict[str, Any]] = None
    violations: List[Dict[str, Any]] = []

    if is_pdf:
        meta = inspect_pdf_metadata_and_text(abs_path)
        if not meta.get("ok"):
            return meta
        page_count = int(meta["page_count"])
        for pg in meta["pages"]:
            units.append(("page", int(pg["page"]), str(pg["text"])))
            page_formats.append({
                "page": pg["page"],
                "width_mm": pg["width_mm"],
                "height_mm": pg["height_mm"],
                "format_guess": pg["format_guess"],
            })

        if expected_pages and int(expected_pages) > 0 and page_count != int(expected_pages):
            violations.append({
                "rule": "expected_pages",
                "expected": int(expected_pages),
                "actual": page_count,
                "message": f"Se esperaban {expected_pages} páginas, pero el PDF tiene {page_count}.",
            })

        exp_fmt = (expected_format or "").strip()
        if exp_fmt:
            bad_fmt = [pf for pf in page_formats if pf["format_guess"].lower() != exp_fmt.lower()]
            if bad_fmt:
                violations.append({
                    "rule": "expected_format",
                    "expected": exp_fmt,
                    "mismatched_pages": bad_fmt,
                    "message": f"{len(bad_fmt)} página(s) no coinciden con formato {exp_fmt}.",
                })
    elif is_docx:
        dmeta = inspect_docx_metadata_and_text(abs_path)
        if not dmeta.get("ok"):
            return dmeta
        units = list(dmeta["units"])
        docx_meta = {
            "metadata": dmeta["metadata"],
            "paragraph_count": dmeta["paragraph_count"],
            "table_count": dmeta["table_count"],
            "section_count": dmeta["section_count"],
        }
    else:
        raw_text = abs_path.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(raw_text.splitlines(), start=1):
            units.append(("line", idx, line))

    flags = 0 if case_sensitive else re.IGNORECASE

    req_found: List[Dict[str, Any]] = []
    req_missing: List[str] = []
    for term in (required_terms or []):
        t = str(term or "")
        if not t:
            continue
        pat = re.compile(re.escape(t), flags)
        hits: List[Dict[str, Any]] = []
        for kind, idx, txt in units:
            for m in pat.finditer(txt):
                hits.append({kind: idx, "snippet": _snippet(txt, m.start(), m.end())})
                if len(hits) >= 10:
                    break
            if len(hits) >= 10:
                break
        if hits:
            req_found.append({"term": t, "hits": hits})
        else:
            req_missing.append(t)
            violations.append({
                "rule": "required_term_missing",
                "term": t,
                "message": f"Falta término obligatorio: '{t}'.",
            })

    forb_hits: List[Dict[str, Any]] = []
    for term in (forbidden_terms or []):
        t = str(term or "")
        if not t:
            continue
        pat = re.compile(re.escape(t), flags)
        hits = []
        for kind, idx, txt in units:
            for m in pat.finditer(txt):
                hits.append({kind: idx, "snippet": _snippet(txt, m.start(), m.end())})
                if len(hits) >= 20:
                    break
            if len(hits) >= 20:
                break
        if hits:
            forb_hits.append({"term": t, "hits": hits})
            violations.append({
                "rule": "forbidden_term_found",
                "term": t,
                "hits": hits,
                "message": f"Término prohibido detectado '{t}' ({len(hits)} ocurrencia(s)).",
            })

    regex_req_missing: List[str] = []
    for expr in (regex_required or []):
        try:
            pat = re.compile(expr, flags)
        except re.error as e:
            violations.append({"rule": "regex_error", "pattern": expr, "message": f"Regex inválida: {e}"})
            continue
        matched = any(pat.search(txt) for _, _, txt in units)
        if not matched:
            regex_req_missing.append(expr)
            violations.append({
                "rule": "regex_required_missing",
                "pattern": expr,
                "message": f"Patrón obligatorio no encontrado: '{expr}'.",
            })

    regex_forb_hits: List[Dict[str, Any]] = []
    for expr in (regex_forbidden or []):
        try:
            pat = re.compile(expr, flags)
        except re.error as e:
            violations.append({"rule": "regex_error", "pattern": expr, "message": f"Regex inválida: {e}"})
            continue
        hits = []
        for kind, idx, txt in units:
            for m in pat.finditer(txt):
                hits.append({kind: idx, "match": m.group(0), "snippet": _snippet(txt, m.start(), m.end())})
                if len(hits) >= 20:
                    break
            if len(hits) >= 20:
                break
        if hits:
            regex_forb_hits.append({"pattern": expr, "hits": hits})
            violations.append({
                "rule": "regex_forbidden_found",
                "pattern": expr,
                "hits": hits,
                "message": f"Patrón prohibido encontrado '{expr}' ({len(hits)} ocurrencia(s)).",
            })

    result: Dict[str, Any] = {
        "ok": True,
        "path": str(abs_path),
        "is_pdf": is_pdf,
        "is_docx": is_docx,
        "passed": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "summary": {
            "page_count": page_count,
            "required_missing_count": len(req_missing),
            "forbidden_found_count": len(forb_hits),
            "regex_required_missing_count": len(regex_req_missing),
            "regex_forbidden_found_count": len(regex_forb_hits),
        },
        "details": {
            "page_formats": page_formats,
            "required_found": req_found,
            "required_missing": req_missing,
            "forbidden_hits": forb_hits,
            "regex_forbidden_hits": regex_forb_hits,
        },
    }
    if is_docx and docx_meta is not None:
        result["details"]["docx"] = docx_meta
    return result


async def inspect_visual_file(
    abs_path: Path,
    prompt: str,
    pages: Optional[str] = None,
    dpi: int = 140,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Performs visual inspection of an image or PDF (page-by-page) via Lemonade vision model."""
    if not abs_path.is_file():
        return {"ok": False, "error": f"Archivo no encontrado: {abs_path.name}"}

    ext = abs_path.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        try:
            with Image.open(abs_path) as img:
                b64, w, h = _encode_pil_png_b64(img, max_width=1600)
        except Exception as e:
            return {"ok": False, "error": f"No se pudo abrir la imagen: {e}"}
        vis = await lemonade_client.vision_ask(
            prompt=prompt,
            images_b64=[b64],
            model=model,
            system="Eres un inspector visual técnico. Reporta únicamente elementos, textos y defectos visuales realmente observables en la imagen.",
        )
        if not vis.get("ok"):
            return vis
        return {
            "ok": True,
            "type": "image",
            "path": str(abs_path),
            "dimensions": {"width": w, "height": h},
            "model": vis["model"],
            "analysis": vis["answer"],
        }

    if ext == ".pdf":
        rendered = render_pdf_pages_b64(abs_path, pages=pages, dpi=dpi, max_width=1400)
        if not rendered.get("ok"):
            return rendered
        reports: List[Dict[str, Any]] = []
        used_model = model or ""
        for pg in rendered["rendered_pages"]:
            pno = pg["page"]
            page_prompt = (
                f"Página {pno} de {rendered['page_count']} (formato {pg['format_guess']}, "
                f"{pg['width_mm']}x{pg['height_mm']} mm).\n"
                f"Checklist de inspección visual: {prompt}"
            )
            vis = await lemonade_client.vision_ask(
                prompt=page_prompt,
                images_b64=[pg["image_b64"]],
                model=model,
                system=(
                    "Eres un auditor visual de documentos PDF. Evalúa márgenes, cortes de texto, "
                    "tablas desbordadas, solapamientos, alineación y legibilidad con total precisión."
                ),
            )
            if not vis.get("ok"):
                return {
                    "ok": False,
                    "type": "pdf",
                    "page_count": rendered["page_count"],
                    "failed_page": pno,
                    "partial_reports": reports,
                    "error": vis.get("error", "Error en inspección visual"),
                }
            used_model = vis["model"]
            reports.append({
                "page": pno,
                "format_guess": pg["format_guess"],
                "width_mm": pg["width_mm"],
                "height_mm": pg["height_mm"],
                "analysis": vis["answer"],
            })
        return {
            "ok": True,
            "type": "pdf",
            "path": str(abs_path),
            "page_count": rendered["page_count"],
            "inspected_pages": len(reports),
            "model": used_model,
            "page_reports": reports,
        }

    return {"ok": False, "error": f"Extensión no soportada para inspección visual: {ext}"}
