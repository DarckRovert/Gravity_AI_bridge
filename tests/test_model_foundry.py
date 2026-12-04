"""Tests for Gravity Model Foundry dataset curation, secret sanitization, and notebook validity."""

from __future__ import annotations

import json
from pathlib import Path

from foundry.distill_dataset import validate_tool_call_record
from kernel.config import APP_ROOT
from kernel.memory import WorkspaceMemory
from kernel.model_foundry import export_training_bundle, get_foundry_status, sanitize_text


def test_secret_sanitization():
    raw = (
        "OPENAI_API_KEY=sk-proj-1234567890abcdef123456\n"
        "TELEGRAM_BOT_TOKEN=123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456\n"
        "Gemini key: AIzaSyD12345678901234567890123456\n"
        "Header: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    )
    clean = sanitize_text(raw)
    assert "sk-proj-" not in clean
    assert "123456789:ABCDE" not in clean
    assert "AIzaSyD" not in clean
    assert "eyJhbGciOi" not in clean


def test_export_training_bundle_and_notebook_valid(temp_workspace, tmp_path: Path, monkeypatch):
    import kernel.model_foundry as mf

    monkeypatch.setattr(mf, "DATASETS_DIR", tmp_path / "foundry_datasets")
    mem = WorkspaceMemory(temp_workspace)
    sid = mem.ensure_session(None, title="Test Session", mode="build", model="Gemma-4-E4B-it-GGUF")
    mem.append_message(sid, "user", "Mi clave secreta es sk-abcdef1234567890abcdef, analiza el proyecto.")
    mem.append_message(sid, "assistant", "Análisis completado sin errores.")

    res = export_training_bundle(temp_workspace, version="vtest", max_sessions=10)
    assert res["ok"] is True
    manifest = res["manifest"]
    assert manifest["sample_count"] >= 5
    assert manifest["session_conversations_included"] == 1

    train_lines = Path(manifest["train_jsonl"]).read_text(encoding="utf-8").splitlines()
    assert len(train_lines) == manifest["sample_count"]
    for ln in train_lines:
        rec = json.loads(ln)
        assert "messages" in rec and isinstance(rec["messages"], list)
        assert "sk-abcdef" not in ln
        if any("tool_calls" in m for m in rec["messages"]):
            assert validate_tool_call_record(rec) is True

    calib = Path(manifest["calibration_corpus"]).read_text(encoding="utf-8")
    assert "sk-abcdef" not in calib and len(calib) > 200

    nb = json.loads((APP_ROOT / "foundry" / "Gravity_Model_Foundry.ipynb").read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4 and len(nb["cells"]) >= 4

    status = get_foundry_status()
    assert "presets" in status and len(status["presets"]) == 3
