"""Tests for FileHistory snapshots, unified diffs, and 1-click Undo."""

from pathlib import Path
from kernel.tools_ide import IDEToolbox


def test_edit_write_and_exact_undo(temp_workspace):
    box = IDEToolbox(temp_workspace, session_id="s1")

    # 1. Edit existing file -> snapshot -> undo restores original
    res_edit = box.edit_file("hello.py", "Hola {name}", "Saludos {name}")
    assert res_edit["ok"] is True
    assert "-    return f'Hola {name}'" in res_edit["diff"]
    assert "+    return f'Saludos {name}'" in res_edit["diff"]

    hello = Path(temp_workspace.root_path) / "hello.py"
    assert "Saludos {name}" in hello.read_text(encoding="utf-8")

    undo_res = box.history.undo(res_edit["snapshot_id"])
    assert undo_res["ok"] is True
    assert "Hola {name}" in hello.read_text(encoding="utf-8")

    # 2. Write new file -> snapshot -> undo deletes newly created file
    res_write = box.write_file("new_mod.py", "X = 42\n")
    assert res_write["ok"] is True
    new_f = Path(temp_workspace.root_path) / "new_mod.py"
    assert new_f.is_file()

    undo_new = box.history.undo(res_write["snapshot_id"])
    assert undo_new["ok"] is True
    assert not new_f.exists()
