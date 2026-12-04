"""Shared pytest fixtures for isolated Gravity V2 tests."""

from __future__ import annotations

from pathlib import Path
import pytest

from kernel.config import WorkspaceConfig


@pytest.fixture()
def temp_workspace(tmp_path: Path) -> WorkspaceConfig:
    proj = tmp_path / "sample_project"
    proj.mkdir()
    (proj / "hello.py").write_text("def greet(name: str) -> str:\n    return f'Hola {name}'\n", encoding="utf-8")
    (proj / "README.md").write_text("# Sample Project\nGravity V2 test workspace.\n", encoding="utf-8")

    ws_data = tmp_path / "ws_data"
    snaps = ws_data / "snapshots"
    snaps.mkdir(parents=True)
    mem_md = ws_data / "MEMORY.md"
    mem_md.write_text("# Memoria Viva — Sample\n\n", encoding="utf-8")

    return WorkspaceConfig(
        id="test-ws",
        name="Test Workspace",
        root_path=str(proj),
        memory_db=str(ws_data / "memory.db"),
        memory_md=str(mem_md),
        snapshots_dir=str(snaps),
        sessions_db=str(ws_data / "memory.db"),
    )
