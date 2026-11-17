# -*- coding: utf-8 -*-
"""Skill catalog + installer for the fused desktop app.

The catalog stays in ``services/knowledge/catalog/open_skills.json``. Installing a
skill writes a standard ``SKILL.md`` into ``~/.knowlens/skills/<slug>/``, which is
one of the agent's native discovery roots, so the next session can load it
without restarting the app.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException

from . import config

router = APIRouter(prefix="/api/knowlens-skills", tags=["skills"])

CATALOG_PATH = Path(config.ROOT) / "catalog" / "open_skills.json"
SKILLS_ROOT = Path(os.environ.get("KNOWLENS_SKILLS_DIR") or (Path.home() / ".knowlens" / "skills"))


def _slug(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    return value.strip("-.")[:64] or "skill"


def _catalog():
    if not CATALOG_PATH.exists():
        return []
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return data.get("skills") or []


def _frontmatter(item: dict) -> str:
    def quoted(value: str) -> str:
        return '"' + str(value or "").replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = ["---", "name: " + _slug(item.get("name") or item.get("id")),
             "description: " + quoted(item.get("description"))]
    description = item.get("description")
    if description:
        lines.append("when_to_use: " + quoted(description))
    if item.get("license"):
        lines.append("license: " + quoted(item["license"]))
    meta = {
        "source": item.get("repo") or "",
        "source_url": item.get("source_url") or "",
        "category": item.get("category") or "",
    }
    lines.append("metadata:")
    for key, value in meta.items():
        if value:
            lines.append("  %s: %s" % (key, quoted(value)))
    lines.append("---")
    return "\n".join(lines)


def _skill_markdown(item: dict) -> str:
    title = item.get("title") or item.get("name") or item.get("id")
    body = [f"# {title}", "", item.get("description") or ""]
    if item.get("source_url"):
        body += ["", f"Source: {item['source_url']}"]
    return _frontmatter(item) + "\n\n" + "\n".join(body).strip() + "\n"


@router.get("/catalog")
def catalog(q: str = "", limit: int = 200, offset: int = 0):
    items = _catalog()
    text = (q or "").strip().lower()
    if text:
        items = [
            item for item in items
            if text in (item.get("name") or "").lower()
            or text in (item.get("description") or "").lower()
            or text in (item.get("category") or "").lower()
        ]
    total = len(items)
    window = items[offset:offset + max(1, min(limit, 500))]
    return {"total": total, "items": window}


@router.get("/installed")
def installed():
    if not SKILLS_ROOT.exists():
        return {"root": str(SKILLS_ROOT), "items": []}
    items = []
    for entry in sorted(SKILLS_ROOT.iterdir()):
        skill = entry / "SKILL.md"
        if entry.is_dir() and skill.exists():
            items.append({"slug": entry.name, "path": str(skill)})
    return {"root": str(SKILLS_ROOT), "items": items}


@router.post("/install")
def install(payload: dict = Body(default={})):
    skill_id = (payload.get("id") or payload.get("slug") or "").strip()
    if not skill_id:
        raise HTTPException(400, "id 不能为空")
    items = _catalog()
    item = next(
        (row for row in items
         if row.get("id") == skill_id or row.get("name") == skill_id),
        None,
    )
    if not item:
        raise HTTPException(404, "技能不存在")
    slug = _slug(item.get("name") or item.get("id"))
    target = SKILLS_ROOT / slug
    target.mkdir(parents=True, exist_ok=True)
    path = target / "SKILL.md"
    path.write_text(_skill_markdown(item), encoding="utf-8")
    return {"ok": True, "slug": slug, "path": str(path)}


@router.post("/uninstall")
def uninstall(payload: dict = Body(default={})):
    slug = _slug(payload.get("slug") or payload.get("id") or "")
    target = SKILLS_ROOT / slug
    if not target.exists():
        raise HTTPException(404, "技能未安装")
    skill = target / "SKILL.md"
    if skill.exists():
        skill.unlink()
    try:
        target.rmdir()
    except OSError:
        pass
    return {"ok": True}