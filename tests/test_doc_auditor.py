"""Tests for deterministic PDF/text auditing and base64 page rendering."""

from __future__ import annotations

import base64
from pathlib import Path

import pymupdf

from kernel.doc_auditor import audit_document_rules, inspect_pdf_metadata_and_text, render_pdf_pages_b64


def _make_sample_a4_pdf(path: Path, pages: int = 4, include_forbidden: bool = False) -> None:
    doc = pymupdf.open()
    for i in range(1, pages + 1):
        pg = doc.new_page(width=595, height=842)  # A4 in points
        lines = [f"Página {i} de {pages}", "Conforme a R.M. N° 172-2016-VIVIENDA."]
        if include_forbidden and i == 3:
            lines.append("Uso de informe Pericial en inventario.")
        pg.insert_text((72, 100), "\n".join(lines), fontsize=12)
    doc.save(str(path))
    doc.close()


def test_pdf_audit_pass_and_render_b64(tmp_path: Path):
    pdf_p = tmp_path / "propuesta_ok.pdf"
    _make_sample_a4_pdf(pdf_p, pages=4, include_forbidden=False)

    meta = inspect_pdf_metadata_and_text(pdf_p)
    assert meta["ok"] is True
    assert meta["page_count"] == 4
    assert all(p["format_guess"] == "A4" for p in meta["pages"])

    audit = audit_document_rules(
        pdf_p,
        expected_pages=4,
        expected_format="A4",
        required_terms=["R.M. N° 172-2016-VIVIENDA"],
        forbidden_terms=["Pericial", "Terminales Zebra"],
        regex_required=[r"Página\s+4\s+de\s+4"],
    )
    assert audit["ok"] is True
    assert audit["passed"] is True
    assert audit["violation_count"] == 0

    rendered = render_pdf_pages_b64(pdf_p, pages="1,3-4", dpi=100, max_width=800)
    assert rendered["ok"] is True
    assert [p["page"] for p in rendered["rendered_pages"]] == [1, 3, 4]
    raw_png = base64.b64decode(rendered["rendered_pages"][0]["image_b64"])
    assert raw_png.startswith(b"\x89PNG")


def test_pdf_audit_detects_violations(tmp_path: Path):
    pdf_p = tmp_path / "propuesta_bad.pdf"
    _make_sample_a4_pdf(pdf_p, pages=3, include_forbidden=True)

    audit = audit_document_rules(
        pdf_p,
        expected_pages=4,
        expected_format="A4",
        required_terms=["R.M. N° 172-2016-VIVIENDA", "TerminoInexistente"],
        forbidden_terms=["Pericial"],
    )
    assert audit["ok"] is True
    assert audit["passed"] is False
    rules_hit = {v["rule"] for v in audit["violations"]}
    assert "expected_pages" in rules_hit
    assert "required_term_missing" in rules_hit
    assert "forbidden_term_found" in rules_hit
