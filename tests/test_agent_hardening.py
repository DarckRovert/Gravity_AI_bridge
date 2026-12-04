"""Tests for GravityAgent hardening, strict edit_file, UTF-8 terminal, and ModelRouter profiles."""

from __future__ import annotations

from pathlib import Path
import pytest

from kernel.agent import GravityAgent
from kernel.config import settings
from kernel.memory import WorkspaceMemory
from kernel.model_router import ModelRouter
from kernel.skills import SkillRegistry
from kernel.tools_ide import IDEToolbox


def test_agent_injects_workspace_agents_md(temp_workspace):
    root = Path(temp_workspace.root_path)
    (root / "AGENTS.md").write_text("REGLA ESTRICTA: Nunca usar Terminales Zebra.", encoding="utf-8")
    agent = GravityAgent(temp_workspace)
    prompt = agent.build_system_prompt(
        "plan",
        SkillRegistry(temp_workspace),
        WorkspaceMemory(temp_workspace),
        [],
    )
    assert "REGLA ESTRICTA: Nunca usar Terminales Zebra." in prompt
    assert "audit_document" in prompt


def test_edit_file_rejects_ambiguous_target_unless_replace_all(temp_workspace):
    box = IDEToolbox(temp_workspace)
    box.write_file("dup.txt", "alpha = 1\nbeta = 2\nalpha = 1\n")

    amb = box.edit_file("dup.txt", "alpha = 1", "alpha = 9")
    assert "error" in amb and "Ambigüedad" in amb["error"]

    ok_all = box.edit_file("dup.txt", "alpha = 1", "alpha = 9", replace_all=True)
    assert ok_all["ok"] is True and ok_all["replacements"] == 2
    assert "alpha = 9" in Path(temp_workspace.root_path, "dup.txt").read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_run_terminal_utf8_and_agent_malformed_tool_json_recovery(temp_workspace, monkeypatch):
    box = IDEToolbox(temp_workspace)
    res = await box.run_terminal('python -c "print(\'R.M. N° 172-2016-VIVIENDA Perú\')"')
    assert res["exit_code"] == 0
    assert "N°" in res["stdout"] and "Perú" in res["stdout"]

    calls = {"n": 0}

    async def _fake_stream_turn(messages, model=None, tools=None, temperature=0.6, max_tokens=None, profile="default", enable_thinking=None):
        calls["n"] += 1
        if calls["n"] == 1:
            yield {
                "type": "turn_complete",
                "content": "",
                "reasoning": "",
                "tool_calls": [
                    {"id": "tc1", "type": "function", "function": {"name": "read_file", "arguments": "{bad json"}}
                ],
            }
        else:
            last_tool_msg = messages[-1]
            assert last_tool_msg["role"] == "tool"
            assert "Argumentos JSON inválidos" in last_tool_msg["content"]
            yield {"type": "turn_complete", "content": "Corregido.", "reasoning": "", "tool_calls": []}

    from kernel import agent as agent_mod
    monkeypatch.setattr(agent_mod.model_router, "stream_turn", _fake_stream_turn)

    ag = GravityAgent(temp_workspace, max_steps=4)
    events = [ev async for ev in ag.stream_run("hola", mode="plan")]
    assert any(e.get("type") == "done" and e.get("content") == "Corregido." for e in events)


def test_model_router_profiles_and_vision_fallback(monkeypatch):
    router = ModelRouter()
    monkeypatch.setattr(settings, "default_model", "MiniCPM5-15B-A2.5B")
    monkeypatch.setattr(settings, "vision_model", "Gemma-4-E2B-GGUF")
    monkeypatch.setattr(settings, "fast_model", "Qwen3.5-2B-GGUF")

    assert router.resolve_model(profile="fast") == "Qwen3.5-2B-GGUF"
    assert router.resolve_model(profile="vision") == "Gemma-4-E2B-GGUF"
    assert router.resolve_model(requested="MiniCPM5-15B-A2.5B", has_images=True) == "Gemma-4-E2B-GGUF"
    assert router.messages_have_images([{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}}]}])


@pytest.mark.asyncio
async def test_binary_read_guard_and_agent_error_session_parity(temp_workspace, monkeypatch):
    box = IDEToolbox(temp_workspace)
    pdf_p = Path(temp_workspace.root_path) / "doc.pdf"
    pdf_p.write_bytes(b"%PDF-1.4\n")
    res = box.read_file("doc.pdf")
    assert "error" in res and "binario" in res["error"]

    async def _boom(*args, **kwargs):
        raise RuntimeError("boom_llm")
        yield {}  # pragma: no cover

    from kernel import agent as agent_mod
    monkeypatch.setattr(agent_mod.model_router, "stream_turn", _boom)

    ag = GravityAgent(temp_workspace, max_steps=2)
    events = [ev async for ev in ag.stream_run("hola", mode="plan")]
    assert any(e.get("type") == "error" for e in events)
    sid = next(e["session_id"] for e in events if e.get("type") == "run_started")
    msgs = WorkspaceMemory(temp_workspace).get_messages(sid)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert "boom_llm" in msgs[-1]["content"]

    import plugins.journalist_mcp as jm
    with pytest.raises(ValueError):
        jm._feed_path("invalid_feed")
