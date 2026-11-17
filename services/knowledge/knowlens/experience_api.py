# -*- coding: utf-8 -*-
"""Experience center API for the fused desktop app.

Scope model:
- ``scope=workspace`` (default): data is isolated by the caller's workspace key.
- ``scope=global``: one shared experience set for the whole app.

The existing ``candidates``/``rules``/``profiles``/``digests`` tables key rows by
``space_id``. We map a workspace to ``ws:<key>`` and global to ``global`` so the
old data model keeps working without a migration.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, HTTPException

from . import db, evolution

router = APIRouter(prefix="/api/experience", tags=["experience"])

MAX_CONTEXT_CHARACTERS = 24000


def resolve_space_id(workspace: str | None, scope: str | None) -> str:
    if (scope or "").strip().lower() == "global":
        return "global"
    key = (workspace or "").strip() or "default"
    return "ws:" + key


def _rules(space_id: str):
    return db.q(
        "SELECT id, statement, ex_bad, ex_good, status, source, created_at "
        "FROM rules WHERE space_id=? AND status='active' ORDER BY id",
        (space_id,),
    )


def build_context(space_id: str) -> str:
    parts = []
    rules = _rules(space_id)
    if rules:
        parts.append("## 经验规则（已审核）")
        for row in rules[:80]:
            line = "- [R%s] %s" % (row["id"], row["statement"])
            if row.get("ex_bad") or row.get("ex_good"):
                line += "（例 ✗%s ✓%s）" % (row.get("ex_bad") or "", row.get("ex_good") or "")
            parts.append(line)
    digest = evolution.current_digest(space_id)
    if digest and (digest.get("content") or "").strip():
        parts.append("\n## 经验发行版 v%s" % digest.get("ver"))
        parts.append(digest["content"])
    text = "\n".join(parts).strip()
    return text[:MAX_CONTEXT_CHARACTERS]


DEFAULT_SETTINGS = {
    "scope": "workspace",
    "auto_extract": False,
    "inject_limit": MAX_CONTEXT_CHARACTERS,
}


def _settings_row(space_id: str):
    return db.one(
        "SELECT * FROM profiles WHERE space_id=? AND name='experience_settings' "
        "ORDER BY updated_at DESC LIMIT 1",
        (space_id,),
    )


@router.get("/settings")
def get_settings(workspace: str = "", scope: str = "workspace"):
    space_id = resolve_space_id(workspace, scope)
    row = _settings_row(space_id)
    data = dict(DEFAULT_SETTINGS)
    if row:
        try:
            data.update(json.loads(row["content"] or "{}"))
        except Exception:
            pass
    return {"space_id": space_id, "settings": data}


@router.post("/settings")
def save_settings(payload: dict = Body(default={})):
    space_id = resolve_space_id(payload.get("workspace"), payload.get("scope"))
    current = dict(DEFAULT_SETTINGS)
    row = _settings_row(space_id)
    if row:
        try:
            current.update(json.loads(row["content"] or "{}"))
        except Exception:
            pass
    for key in ("scope", "auto_extract", "inject_limit"):
        if key in payload:
            current[key] = payload[key]
    now = db.now()
    if row:
        db.x("UPDATE profiles SET content=?, updated_at=? WHERE id=?",
             (json.dumps(current, ensure_ascii=False), now, row["id"]))
    else:
        db.x(
            "INSERT INTO profiles(id, space_id, name, content, ttl_days, updated_at) "
            "VALUES(?,?,?,?,?,?)",
            (db.new_id("prof"), space_id, "experience_settings",
             json.dumps(current, ensure_ascii=False), 0, now),
        )
    return {"space_id": space_id, "settings": current}


@router.get("/context")
def get_context(workspace: str = "", scope: str = "workspace"):
    space_id = resolve_space_id(workspace, scope)
    return {"space_id": space_id, "text": build_context(space_id)}


@router.get("/candidates")
def list_candidates(workspace: str = "", scope: str = "workspace",
                    status: str = "pending"):
    space_id = resolve_space_id(workspace, scope)
    rows = db.q(
        "SELECT * FROM candidates WHERE space_id=? AND status=? "
        "ORDER BY updated_at DESC, created_at DESC LIMIT 500",
        (space_id, status),
    )
    return {"space_id": space_id, "items": rows}


@router.post("/candidates")
def add_candidate(payload: dict = Body(default={})):
    workspace = payload.get("workspace") or ""
    scope = payload.get("scope") or "workspace"
    statement = (payload.get("statement") or "").strip()
    if not statement:
        raise HTTPException(400, "statement 不能为空")
    space_id = resolve_space_id(workspace, scope)
    kind = (payload.get("kind") or "experience").strip()
    dedup = payload.get("dedup_key") or statement[:200]
    existing = db.one(
        "SELECT id, times_seen FROM candidates WHERE space_id=? AND kind=? AND dedup_key=?",
        (space_id, kind, dedup),
    )
    now = db.now()
    if existing:
        db.x(
            "UPDATE candidates SET times_seen=times_seen+1, updated_at=? WHERE id=?",
            (now, existing["id"]),
        )
        return {"id": existing["id"], "updated": True}
    cid = db.new_id("cand")
    db.x(
        "INSERT INTO candidates(id, space_id, kind, statement, ex_bad, ex_good, "
        "evidence, source, status, dedup_key, times_seen, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?)",
        (
            cid, space_id, kind, statement,
            payload.get("ex_bad") or "", payload.get("ex_good") or "",
            json.dumps(payload.get("evidence") or [], ensure_ascii=False),
            payload.get("source") or "api", "pending", dedup, now, now,
        ),
    )
    return {"id": cid, "updated": False}


@router.post("/candidates/{candidate_id}/approve")
def approve_candidate(candidate_id: str, payload: dict = Body(default={})):
    row = db.one("SELECT * FROM candidates WHERE id=?", (candidate_id,))
    if not row:
        raise HTTPException(404, "候选不存在")
    statement = (payload.get("statement") or row["statement"] or "").strip()
    if payload.get("statement") or payload.get("ex_bad") is not None or payload.get("ex_good") is not None:
        result = evolution.edit_approve(
            candidate_id, statement,
            payload.get("ex_bad") or "", payload.get("ex_good") or "",
        )
    else:
        result = evolution.approve_candidate(candidate_id)
    evolution.render(row["space_id"])
    return result or {"ok": True}


@router.post("/candidates/{candidate_id}/reject")
def reject_candidate(candidate_id: str):
    evolution.reject_candidate(candidate_id)
    return {"ok": True}


@router.get("/rules")
def list_rules(workspace: str = "", scope: str = "workspace"):
    space_id = resolve_space_id(workspace, scope)
    return {"space_id": space_id, "items": _rules(space_id)}


@router.post("/rules")
def add_rule(payload: dict = Body(default={})):
    statement = (payload.get("statement") or "").strip()
    if not statement:
        raise HTTPException(400, "statement 不能为空")
    space_id = resolve_space_id(payload.get("workspace"), payload.get("scope"))
    db.x(
        "INSERT INTO rules(space_id, statement, ex_bad, ex_good, status, source, created_at) "
        "VALUES(?,?,?,?, 'active', ?, ?)",
        (space_id, statement, payload.get("ex_bad") or "",
         payload.get("ex_good") or "", payload.get("source") or "manual", db.now()),
    )
    evolution.render(space_id)
    return {"ok": True}


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, workspace: str = "", scope: str = "workspace"):
    space_id = resolve_space_id(workspace, scope)
    db.x("DELETE FROM rules WHERE id=? AND space_id=?", (rule_id, space_id))
    evolution.render(space_id)
    return {"ok": True}


@router.get("/digest")
def get_digest(workspace: str = "", scope: str = "workspace"):
    space_id = resolve_space_id(workspace, scope)
    current = evolution.current_digest(space_id)
    versions = db.q(
        "SELECT id, ver, bytes, active, created_at FROM digests "
        "WHERE space_id=? ORDER BY ver DESC LIMIT 50",
        (space_id,),
    )
    return {"space_id": space_id, "current": current, "versions": versions}


@router.post("/digest/rollback")
def rollback_digest(payload: dict = Body(default={})):
    space_id = resolve_space_id(payload.get("workspace"), payload.get("scope"))
    digest_id = payload.get("digest_id") or ""
    if not digest_id:
        raise HTTPException(400, "digest_id 不能为空")
    evolution.rollback(space_id, digest_id)
    return {"ok": True}