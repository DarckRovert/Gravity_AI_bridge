"""Tests for standard SKILL.md discovery, progressive disclosure, YAML safety, and deletion."""

from pathlib import Path
from kernel.skills import SkillRegistry


def test_skill_discovery_and_progressive_disclosure(temp_workspace):
    ws_skill = Path(temp_workspace.root_path) / ".agents" / "skills" / "custom-qa" / "SKILL.md"
    ws_skill.parent.mkdir(parents=True)
    ws_skill.write_text("---\nname: custom-qa\ndescription: Prueba de skill local\n---\n\nEjecuta pytest siempre.\n", encoding="utf-8")

    reg = SkillRegistry(temp_workspace)
    catalog = reg.list_skills()
    names = {s["name"] for s in catalog}
    assert "code-refactor" in names
    assert "ecosystem-ops" in names
    assert "custom-qa" in names
    assert all("instructions" not in s for s in catalog)

    loaded = reg.load_skill("custom-qa")
    assert loaded is not None
    assert "Ejecuta pytest siempre." in loaded["instructions"]


def test_skill_create_yaml_special_chars_and_delete(temp_workspace):
    reg = SkillRegistry(temp_workspace)
    desc = 'Usa "MCP": conecta Obsidian & Git sin errores'
    created = reg.create_skill("tmp-yaml-test", desc, "Paso 1: probar.")
    assert created["ok"] is True

    loaded = reg.load_skill("tmp-yaml-test")
    assert loaded is not None
    assert loaded["description"] == desc
    assert "Paso 1: probar." in loaded["instructions"]

    assert reg.delete_skill("tmp-yaml-test") is True
    assert reg.load_skill("tmp-yaml-test") is None
