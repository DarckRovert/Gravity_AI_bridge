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


def test_docx_audit_paragraphs_tables_headers_and_metadata(tmp_path: Path):
    import docx

    docx_p = tmp_path / "propuesta_vs.docx"
    document = docx.Document()
    document.core_properties.author = "Vega y Sánchez Consultores S.A.C."
    document.core_properties.comments = "Control interno Modelo Dorado"
    section = document.sections[0]
    section.header.paragraphs[0].text = "R.M. N° 172-2016-VIVIENDA"
    section.footer.paragraphs[0].text = "RUC 20536779320"
    document.add_paragraph("Propuesta Técnica para SERMOLPLAST S.A.C.")
    tbl = document.add_table(rows=1, cols=2)
    tbl.cell(0, 0).text = "Servicio"
    tbl.cell(0, 1).text = "Tasación Predio Urbano"
    document.save(str(docx_p))

    audit = audit_document_rules(
        docx_p,
        required_terms=[
            "SERMOLPLAST S.A.C.",
            "Tasación Predio Urbano",
            "R.M. N° 172-2016-VIVIENDA",
            "RUC 20536779320",
            "Vega y Sánchez Consultores S.A.C.",
            "Control interno Modelo Dorado",
        ],
        forbidden_terms=["Terminales Zebra"],
    )
    assert audit["ok"] is True
    assert audit["is_pdf"] is False
    assert audit["is_docx"] is True
    assert audit["passed"] is True
    assert audit["details"]["docx"]["metadata"]["author"] == "Vega y Sánchez Consultores S.A.C."


async def test_mcp_summarize_files_clean_pdf_and_image_only_page(tmp_path: Path, monkeypatch):
    import mcp_server

    pdf_p = tmp_path / "cliente.pdf"
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)  # Page 1: image-only / empty text
    pg2 = doc.new_page(width=595, height=842)
    pg2.insert_text(
        (72, 100),
        "CLIENTE: NUMERA PERU S.A.C.\nRUC: 20601234567\nDIRECCION: Av. Industrial 450, Ate, Lima.",
        fontsize=11,
    )
    doc.save(str(pdf_p))
    doc.close()

    captured = {}

    async def fake_health():
        return {"healthy": True}

    async def fake_chat_complete(messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return {"choices": [{"message": {"content": "NUMERA PERU S.A.C. RUC 20601234567."}}]}

    monkeypatch.setattr(mcp_server.lemonade_client, "health", fake_health)
    monkeypatch.setattr(mcp_server.lemonade_client, "chat_complete", fake_chat_complete)

    res = await mcp_server.gravity_summarize_files(
        paths=["cliente.pdf"],
        question="Extrae RUC y dirección.",
        workspace_path=str(tmp_path),
        model="Gravity-Custom-4B-v1-IQ4_XS",
    )
    assert res["ok"] is True
    assert res["image_only_pages"] == {"cliente.pdf": [1]}
    assert res["raw_chars"] < 500  # clean extracted text, not raw PDF binary
    user_ctx = captured["messages"][1]["content"]
    assert "PÁGINA EN IMAGEN / SIN TEXTO EXTRAÍBLE" in user_ctx
    assert "NUMERA PERU S.A.C." in user_ctx
    assert "[NO CONSTA EN EL DOCUMENTO]" in captured["messages"][0]["content"]
    assert captured["kwargs"].get("enable_thinking") is False
