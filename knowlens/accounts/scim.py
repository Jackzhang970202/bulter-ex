# -*- coding: utf-8 -*-
"""Minimal SCIM 2.0 provisioning for local users.

Enable with ``KNOWLENS_SCIM_TOKEN``; every request must send
``Authorization: Bearer <token>``. Endpoints live under ``/scim/v2``.
"""
import os
import re

from fastapi import APIRouter, Body, HTTPException, Request

from .. import db
from ..platform import services
from . import service

router = APIRouter(prefix="/scim/v2", tags=["scim"])

BASE = "urn:ietf:params:scim:schemas:core:2.0:User"
LIST = "urn:ietf:params:scim:api:messages:2.0:ListResponse"


def _authorize(request: Request):
    token = os.environ.get("KNOWLENS_SCIM_TOKEN") or ""
    if not token:
        raise HTTPException(404, "SCIM 未启用")
    supplied = (request.headers.get("Authorization") or "")
    if supplied.lower().startswith("bearer "):
        supplied = supplied.split(" ", 1)[1].strip()
    if supplied != token:
        raise HTTPException(401, "SCIM token 无效")


def _user(row, membership=None):
    return {
        "schemas": [BASE],
        "id": row["id"],
        "userName": row.get("email") or row["id"],
        "name": {"formatted": row.get("name") or row["id"]},
        "emails": [{"value": row.get("email") or "", "primary": True}],
        "active": bool(row.get("active")),
        "groups": ([{"value": membership["tenant_id"],
                     "display": membership["role"]}] if membership else []),
        "meta": {"resourceType": "User", "location": "/scim/v2/Users/" +
                 row["id"]},
    }


def _membership(user_id):
    return db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                  "status='active' ORDER BY created_at LIMIT 1", (user_id,))


def _ensure_membership(user_id, role="editor"):
    existing = _membership(user_id)
    if existing:
        return existing
    tenant = "t_default"
    if not db.one("SELECT id FROM auth_tenants WHERE id=?", (tenant,)):
        db.x("INSERT INTO auth_tenants(id,name,plan,status,created_at) "
             "VALUES(?,?,?,?,?)", (tenant, "默认空间", "team", "active",
                                   services.now()))
    db.x("INSERT INTO auth_memberships(id,tenant_id,user_id,role,status,"
         "created_at) VALUES(?,?,?,?,?,?)",
         (services.uid("mb_"), tenant, user_id, role, "active",
          services.now()))
    return _membership(user_id)


@router.get("/ServiceProviderConfig")
def service_provider_config(request: Request):
    _authorize(request)
    return {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:"
                        "ServiceProviderConfig"],
            "patch": {"supported": True}, "filter": {"supported": True},
            "bulk": {"supported": False}, "changePassword": {"supported": False}}


@router.get("/Users")
def list_users(request: Request, filter: str = "", startIndex: int = 1,
               count: int = 100):
    _authorize(request)
    rows = db.q("SELECT * FROM pf_users ORDER BY created_at")
    match = re.search(r'userName\s+eq\s+"([^"]+)"', filter or "", re.I)
    if match:
        wanted = match.group(1).lower()
        rows = [row for row in rows
                if (row.get("email") or "").lower() == wanted]
    total = len(rows)
    start = max(0, int(startIndex or 1) - 1)
    page = rows[start:start + max(1, min(int(count or 100), 200))]
    return {"schemas": [LIST], "totalResults": total, "startIndex": start + 1,
            "itemsPerPage": len(page),
            "Resources": [_user(row, _membership(row["id"])) for row in page]}


@router.get("/Users/{user_id}")
def get_user(request: Request, user_id: str):
    _authorize(request)
    row = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not row:
        raise HTTPException(404, "用户不存在")
    return _user(row, _membership(user_id))


@router.post("/Users")
def create_user(request: Request, payload: dict = Body(default={})):
    _authorize(request)
    email = str(payload.get("userName") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(400, "userName 必须是邮箱")
    name = ((payload.get("name") or {}).get("formatted") or
            email.split("@")[0])
    active = 1 if payload.get("active", True) else 0
    row = db.one("SELECT * FROM pf_users WHERE lower(email)=lower(?)",
                 (email,))
    if row:
        db.x("UPDATE pf_users SET name=?,active=? WHERE id=?",
             (name, active, row["id"]))
        user_id = row["id"]
    else:
        user_id = services.uid("u_")
        db.x("INSERT INTO pf_users(id,name,role,email,active,created_at) "
             "VALUES(?,?,?,?,?,?)",
             (user_id, name, "editor", email, active, services.now()))
    role = "admin" if any(
        "admin" in str(group).lower()
        for group in payload.get("groups") or []) else "editor"
    membership = _ensure_membership(user_id, role)
    services.audit("scim", "scim.user.create", user_id, email)
    return _user(db.one("SELECT * FROM pf_users WHERE id=?", (user_id,)),
                 membership)


@router.put("/Users/{user_id}")
def replace_user(request: Request, user_id: str,
                 payload: dict = Body(default={})):
    _authorize(request)
    row = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not row:
        raise HTTPException(404, "用户不存在")
    name = (payload.get("name") or {}).get("formatted") or row["name"]
    active = 1 if payload.get("active", True) else 0
    db.x("UPDATE pf_users SET name=?,active=? WHERE id=?",
         (name, active, user_id))
    return _user(db.one("SELECT * FROM pf_users WHERE id=?", (user_id,)),
                 _membership(user_id))


@router.patch("/Users/{user_id}")
def patch_user(request: Request, user_id: str,
               payload: dict = Body(default={})):
    _authorize(request)
    row = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not row:
        raise HTTPException(404, "用户不存在")
    for operation in payload.get("Operations") or []:
        path = str(operation.get("path") or "").lower()
        value = operation.get("value")
        if path == "active" or (isinstance(value, dict) and "active" in value):
            active = value if not isinstance(value, dict) else value["active"]
            db.x("UPDATE pf_users SET active=? WHERE id=?",
                 (1 if active else 0, user_id))
        elif path == "name.formatted":
            db.x("UPDATE pf_users SET name=? WHERE id=?", (str(value), user_id))
    return _user(db.one("SELECT * FROM pf_users WHERE id=?", (user_id,)),
                 _membership(user_id))


@router.delete("/Users/{user_id}")
def delete_user(request: Request, user_id: str):
    _authorize(request)
    row = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not row:
        raise HTTPException(404, "用户不存在")
    db.x("UPDATE pf_users SET active=0 WHERE id=?", (user_id,))
    db.x("UPDATE auth_memberships SET status='disabled' WHERE user_id=?",
         (user_id,))
    db.x("UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND "
         "COALESCE(revoked_at,'')=''", (services.now(), user_id))
    services.audit("scim", "scim.user.delete", user_id, row.get("email") or "")
    return {"ok": True}