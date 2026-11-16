# -*- coding: utf-8 -*-
"""DLP inspection endpoint (preview before sending)."""
from fastapi import APIRouter, Body, HTTPException, Request

from .. import db
from ..platform import auth, services
from . import dlp

router = APIRouter(prefix="/api/security", tags=["security"])


@router.get("/dlp/policy")
def get_policy(request: Request):
    auth.current_user(request)
    return {**dlp.policy(), "types_supported": list(dlp.TYPES)}


@router.put("/dlp/policy")
def set_policy(request: Request, payload: dict = Body(default={})):
    user = auth.require(request, "admin")
    mode = str(payload.get("mode") or "redact").lower()
    if mode not in ("redact", "block"):
        raise HTTPException(400, "mode 只能是 redact/block")
    types = payload.get("types")
    if types is None:
        types = list(dlp.TYPES)
    types = [name for name in types if name in dlp.TYPES]
    if not types:
        raise HTTPException(400, "至少保留一种敏感类型")
    enabled = 1 if payload.get("enabled", True) else 0
    db.x("INSERT INTO dlp_policies(tenant_id,mode,types,enabled,updated_at) "
         "VALUES(?,?,?,?,?) ON CONFLICT(tenant_id) DO UPDATE SET "
         "mode=excluded.mode,types=excluded.types,enabled=excluded.enabled,"
         "updated_at=excluded.updated_at",
         ("t_default", mode, services.jdump(types), enabled, services.now()))
    services.audit(user["id"], "security.dlp.policy", "t_default", mode)
    return dlp.policy()


@router.post("/dlp/scan")
def scan(request: Request, payload: dict = Body(default={})):
    auth.require(request, "viewer")
    text = str(payload.get("text") or "")[:100000]
    findings = dlp.scan(text)
    return {"enabled": dlp.enabled(), "mode": dlp.mode(),
            "count": len(findings), "findings": findings,
            "preview": dlp.scrub(text)}