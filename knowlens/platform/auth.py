# -*- coding: utf-8 -*-
"""Lightweight identity: X-User-Id header, three roles, audit helper."""
from fastapi import HTTPException, Request

from .. import db

ROLE_RANK = {"viewer": 1, "auditor": 1, "editor": 2, "admin": 3, "owner": 4}


def current_user(request: Request) -> dict:
    from ..accounts import service as accounts
    user = accounts.user_from_request(request)
    if user:
        return user
    if accounts.enforced():
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    # Migration-only fallback. Production sets KNOWLENS_AUTH_MODE=enforced
    # once the first password is configured.
    uid = (request.headers.get("X-User-Id")
           or request.query_params.get("user_id") or "u_admin").strip()
    row = db.one("SELECT * FROM pf_users WHERE id=?", (uid,))
    if not row or not row.get("active"):
        raise HTTPException(401, f"未知用户: {uid}")
    return row


def require(request: Request, role: str = "editor") -> dict:
    user = current_user(request)
    if ROLE_RANK.get(user["role"], 0) < ROLE_RANK.get(role, 2):
        raise HTTPException(403, f"需要 {role} 及以上权限")
    return user


def can(user: dict, role: str) -> bool:
    return ROLE_RANK.get(user.get("role"), 0) >= ROLE_RANK.get(role, 2)