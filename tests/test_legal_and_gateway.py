"""Tests para el Catálogo Legal Perú, Guardrails y Host OpenAI /v1 de Gravity AI."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from foundry.sync_legal_peru import build_grounding_context, load_catalog
from kernel.guardrails import sanitize_and_verify_response
from server.app import app


def test_legal_catalog_covers_six_branches_and_corporate_invariants() -> None:
    catalog = load_catalog()
    ids = {item["id"] for item in catalog}
    expected = {
        "identidad_vega_sanchez",
        "vs_infraguard_invariants",
        "tasaciones_rnt",
        "bienes_estatales_dga_raee",
        "tributario_sunat_niif",
        "societario_lgs",
        "proteccion_datos_nda",
        "laboral_sst_campo",
    }
    assert expected.issubset(ids)
    ctx = build_grounding_context("Cuál es el RUC de Vega y Sánchez y la UIT 2026?")
    assert "20536779320" in ctx
    assert "5,500.00" in ctx


def test_guardrail_sanitizes_hallucinated_ruc_email_and_terms() -> None:
    bad = (
        "Vega y Sánchez (RUC 20534107234), correo info@vegaysanchez.com, "
        "oficina Av. 1201, Of. 505, Miraflores, usa Terminales Zebra."
    )
    res = sanitize_and_verify_response(bad)
    assert res["modified"] is True
    assert "20536779320" in res["text"]
    assert "gvega@vegaysanchez.com" in res["text"]
    assert "computadoras portátiles / laptops" in res["text"]
    assert "20534107234" not in res["text"]
    assert "info@vegaysanchez.com" not in res["text"]
    assert "Av. 1201" not in res["text"]


def test_openai_v1_gateway_injects_context_and_applies_guardrail() -> None:
    client = TestClient(app)
    with patch("server.app.lemonade_client.list_models", new=AsyncMock(return_value=[{"id": "Gravity-Custom-4B-v3-IQ4_XS"}])):
        r_models = client.get("/v1/models")
        assert r_models.status_code == 200
        ids = [m["id"] for m in r_models.json()["data"]]
        assert "gravity-enterprise" in ids

    fake_llm_reply = {
        "id": "chatcmpl-test",
        "choices": [{"message": {"role": "assistant", "content": "RUC 20534107234 y correo info@vegaysanchez.com"}, "finish_reason": "stop"}],
        "usage": {"total_tokens": 10},
    }
    mock_chat = AsyncMock(return_value=fake_llm_reply)
    with patch("server.app.lemonade_client.chat_complete", new=mock_chat):
        r_chat = client.post(
            "/v1/chat/completions",
            json={"model": "gravity-enterprise", "messages": [{"role": "user", "content": "que es vega y sanchez?"}]},
        )
        assert r_chat.status_code == 200
        data = r_chat.json()
        content = data["choices"][0]["message"]["content"]
        assert "20536779320" in content
        assert "gvega@vegaysanchez.com" in content
        assert data["gravity_guardrail"]["modified"] is True
        sent_messages = mock_chat.call_args.kwargs["messages"]
        assert any("20536779320" in m["content"] for m in sent_messages if m["role"] == "system")
