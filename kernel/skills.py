"""Gravity V2 — Standard SKILL.md Registry & On-Demand Progressive Disclosure."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from kernel.config import APP_ROOT, WorkspaceConfig

BUILTIN_SKILLS_DIR = APP_ROOT / "skills"
LOCAL_AGENTS_SKILLS_DIR = APP_ROOT / ".agents" / "skills"


def _parse_skill_md(path: Path, source: str) -> Optional[Dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None

    name = path.parent.name
    description = ""
    body = raw

    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.DOTALL)
    if m:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
            name = str(meta.get("name") or name).strip()
            description = str(meta.get("description") or "").strip()
            body = m.group(2).strip()
        except Exception:
            pass

    if not description:
        first_line = next((l.strip("# ").strip() for l in body.splitlines() if l.strip()), "")
        description = first_line[:160] or f"Skill {name}"

    return {
        "name": name,
        "description": description,
        "source": source,
        "path": str(path),
        "instructions": body,
    }


class SkillRegistry:
    """Discovers and serves SKILL.md files with progressive disclosure."""

    def __init__(self, workspace: Optional[WorkspaceConfig] = None) -> None:
        self.workspace = workspace

    def _search_roots(self) -> List[tuple[str, Path]]:
        roots: List[tuple[str, Path]] = [
            ("builtin", BUILTIN_SKILLS_DIR),
            ("agents", LOCAL_AGENTS_SKILLS_DIR),
        ]
        if self.workspace:
            ws_skills = Path(self.workspace.root_path) / ".agents" / "skills"
            if ws_skills.resolve() not in {BUILTIN_SKILLS_DIR.resolve(), LOCAL_AGENTS_SKILLS_DIR.resolve()}:
                roots.append(("workspace", ws_skills))
        return roots

    def list_skills(self) -> List[Dict[str, Any]]:
        found: Dict[str, Dict[str, Any]] = {}
        for source, root in self._search_roots():
            if not root.is_dir():
                continue
            for skill_file in sorted(root.glob("*/SKILL.md")):
                parsed = _parse_skill_md(skill_file, source)
                if parsed:
                    found[parsed["name"]] = {k: v for k, v in parsed.items() if k != "instructions"}
        return list(found.values())

    def load_skill(self, name: str) -> Optional[Dict[str, Any]]:
        target = (name or "").strip().lower()
        for source, root in self._search_roots():
            if not root.is_dir():
                continue
            for skill_file in root.glob("*/SKILL.md"):
                parsed = _parse_skill_md(skill_file, source)
                if parsed and parsed["name"].lower() == target:
                    return parsed
        return None

    def create_skill(self, name: str, description: str, instructions: str) -> Dict[str, Any]:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
        if not slug:
            raise ValueError("Nombre de skill inválido.")
        skill_dir = BUILTIN_SKILLS_DIR / slug
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_path = skill_dir / "SKILL.md"
        frontmatter = yaml.safe_dump(
            {"name": slug, "description": (description or slug).strip()},
            sort_keys=False,
            allow_unicode=True,
        ).strip()
        content = f"---\n{frontmatter}\n---\n\n{instructions.strip()}\n"
        skill_path.write_text(content, encoding="utf-8")
        return {"ok": True, "name": slug, "description": (description or slug).strip(), "path": str(skill_path)}

    def delete_skill(self, name: str) -> bool:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "").strip().lower()).strip("-")
        if not slug:
            return False
        target = (BUILTIN_SKILLS_DIR / slug).resolve()
        if BUILTIN_SKILLS_DIR.resolve() not in target.parents or not target.is_dir():
            return False
        import shutil
        shutil.rmtree(target)
        return True

    def compact_catalog_prompt(self) -> str:
        skills = self.list_skills()
        if not skills:
            return "Ninguna skill registrada."
        lines = [f"- `{s['name']}`: {s['description']}" for s in skills]
        return "\n".join(lines)
