"""Tests for IDE tools safety, ripgrep search, and Async HITL policy."""

import asyncio
from pathlib import Path
import pytest

from kernel.hitl import AsyncHITLManager
from kernel.subagents import run_subagent_batch
from kernel.tools_ide import IDEToolbox, WorkspacePathError


def test_path_traversal_blocked(temp_workspace):
    box = IDEToolbox(temp_workspace)
    with pytest.raises(WorkspacePathError):
        box.resolve_safe("../outside_secret.txt")
    with pytest.raises(WorkspacePathError):
        box.resolve_safe("C:/Windows/System32/drivers/etc/hosts")


def test_list_read_and_search_code_including_dash_query_and_dir_guard(temp_workspace):
    box = IDEToolbox(temp_workspace)
    # Create an ignored _integrations folder to verify search_code skips it
    ign = Path(temp_workspace.root_path) / "_integrations"
    ign.mkdir()
    (ign / "ignored.py").write_text("--port 9999\n", encoding="utf-8")
    (Path(temp_workspace.root_path) / "cli.py").write_text("ARGS = ['--port', '7860']\n", encoding="utf-8")

    listing = box.list_dir(".")
    names = {e["name"] for e in listing["entries"]}
    assert {"hello.py", "README.md", "cli.py"}.issubset(names)

    content = box.read_file("hello.py")
    assert "1: def greet" in content["content"]

    search = box.search_code("--port")
    assert search["count"] >= 1
    assert any("cli.py" in m for m in search["matches"])
    assert not any("_integrations" in m for m in search["matches"])

    # preview_write must reject directories
    (Path(temp_workspace.root_path) / "subdir").mkdir()
    pw = box.preview_write("subdir", "abc")
    assert pw["ok"] is False

    # preview_edit must reject empty target
    pe = box.preview_edit("hello.py", "", "x")
    assert pe["ok"] is False


@pytest.mark.asyncio
async def test_hitl_policy_and_async_decision_and_cancel():
    hitl = AsyncHITLManager(timeout_seconds=5.0)
    assert hitl.evaluate_policy("plan", "read_file") == "allow"
    assert hitl.evaluate_policy("plan", "web_search") == "allow"
    assert hitl.evaluate_policy("plan", "delegate_subagents") == "allow"
    assert hitl.evaluate_policy("plan", "save_memory") == "allow"
    assert hitl.evaluate_policy("plan", "edit_file") == "block"
    assert hitl.evaluate_policy("build", "edit_file") == "confirm"
    assert hitl.evaluate_policy("auto", "edit_file") == "allow"

    req = hitl.create_request("edit_file", {"path": "hello.py"}, session_id="s1")
    assert len(hitl.list_pending()) == 1

    async def _approve_later():
        await asyncio.sleep(0.05)
        assert hitl.decide(req["id"], True) is True

    task = asyncio.create_task(_approve_later())
    decision = await hitl.wait_decision(req["id"])
    await task
    assert decision == "approved"
    assert hitl.list_pending() == []

    # Cancel event must abort wait_decision immediately
    req2 = hitl.create_request("run_terminal", {"command": "dir"}, session_id="s1")
    cancel_ev = asyncio.Event()

    async def _cancel_soon():
        await asyncio.sleep(0.05)
        cancel_ev.set()

    ctask = asyncio.create_task(_cancel_soon())
    dec2 = await hitl.wait_decision(req2["id"], cancel_event=cancel_ev)
    await ctask
    assert dec2 == "cancelled"
    assert hitl.list_pending() == []


@pytest.mark.asyncio
async def test_web_search_and_subagent_validation(temp_workspace):
    box = IDEToolbox(temp_workspace)
    empty_ws = await box.web_search("   ")
    assert "error" in empty_ws
    empty_sub = await run_subagent_batch(temp_workspace, [])
    assert "error" in empty_sub
