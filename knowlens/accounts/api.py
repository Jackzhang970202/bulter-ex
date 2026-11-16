# -*- coding: utf-8 -*-
"""Local authentication and tenant endpoints."""
from fastapi import APIRouter, Body, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from ..platform import auth, services
from . import oidc, service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.AuthError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


def _set_cookie(response, token, days=7):
    response.set_cookie(service.SESSION_COOKIE, token, max_age=days * 86400,
                        httponly=True, samesite="lax", secure=False,
                        path="/")


@router.get("/status")
def status(request: Request):
    return service.status(request)


@router.post("/setup")
def setup(request: Request, response: Response,
          payload: dict = Body(default={})):
    if not service.status(request)["setup_required"]:
        raise HTTPException(409, "初始化已完成")
    result = _run(service.setup_admin, payload.get("name") or "管理员",
                  payload.get("email") or "", payload.get("password") or "")
    _set_cookie(response, result["token"])
    services.audit("u_admin", "auth.setup", "t_default", "")
    return {"ok": True, **result}


@router.post("/login")
def login(request: Request, response: Response,
          payload: dict = Body(default={})):
    result = _run(service.login, payload.get("identifier") or "",
                  payload.get("password") or "",
                  payload.get("device") or "", request.client.host if request.client else "",
                  payload.get("code") or "")
    _set_cookie(response, result["token"])
    services.audit(result["user"]["id"], "auth.login", result["tenant"], "")
    return {"ok": True, **result}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(service.SESSION_COOKIE) or ""
    if token:
        service.logout(token)
    response.delete_cookie(service.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    user = service.user_from_request(request)
    if not user and not service.enforced():
        try:
            user = auth.current_user(request)
        except Exception:
            user = None
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return {"user": user,
            "tenant": user.get("tenant_id") or "t_default",
            "enforced": service.enforced()}


@router.post("/mfa/setup")
def mfa_setup(request: Request):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.mfa_setup, user["id"])


@router.post("/mfa/enable")
def mfa_enable(request: Request, payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.mfa_enable, user["id"], payload.get("code") or "")


@router.post("/mfa/disable")
def mfa_disable(request: Request, payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.mfa_disable, user["id"],
                payload.get("password") or "", payload.get("code") or "")


@router.get("/oidc/status")
def oidc_status():
    settings = oidc.config()
    return {"enabled": settings["enabled"]}


@router.get("/oidc/start")
def oidc_start():
    try:
        return oidc.start()
    except oidc.OidcError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/oidc/callback")
def oidc_callback(code: str = "", state: str = "", next: str = "/tasks"):
    try:
        result = oidc.callback(code, state)
    except oidc.OidcError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")
    target = next if next.startswith("/") and not next.startswith("//") \
        else "/tasks"
    response = RedirectResponse(target, status_code=302)
    _set_cookie(response, result["token"])
    return response


@router.get("/sessions")
def list_sessions(request: Request):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    token, _ = service._session_token(request)
    return service.list_sessions(user["id"], token)


@router.delete("/sessions/{session_id}")
def revoke_session(request: Request, session_id: str):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    token, _ = service._session_token(request)
    return _run(service.revoke_session, user["id"], session_id, token)


@router.get("/tenants")
def list_tenants(request: Request):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.list_tenants, user["id"])


@router.post("/tenants")
def create_tenant(request: Request, payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.create_tenant, payload.get("name") or "", user["id"])


@router.get("/tenants/{tenant_id}/members")
def list_members(request: Request, tenant_id: str):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.list_members, user["id"], tenant_id)


@router.post("/tenants/{tenant_id}/members")
def invite_member(request: Request, tenant_id: str,
                  payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.invite_member, user["id"], tenant_id,
                payload.get("email") or "", payload.get("role") or "editor")


@router.patch("/tenants/{tenant_id}/members/{user_id}")
def update_member(request: Request, tenant_id: str, user_id: str,
                  payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.update_member, user["id"], tenant_id, user_id,
                payload.get("role"), payload.get("status"))


@router.delete("/tenants/{tenant_id}/members/{user_id}")
def remove_member(request: Request, tenant_id: str, user_id: str):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.remove_member, user["id"], tenant_id, user_id)


@router.post("/tenants/{tenant_id}/transfer")
def transfer_owner(request: Request, tenant_id: str,
                   payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return _run(service.transfer_owner, user["id"], tenant_id,
                payload.get("user_id") or "")


@router.post("/password")
def change_password(request: Request, response: Response,
                    payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    _run(service.change_password, user["id"],
         payload.get("old_password") or "", payload.get("new_password") or "")
    response.delete_cookie(service.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/api-keys")
def list_keys(request: Request):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return {"items": service.list_api_keys(user["id"])}


@router.post("/api-keys")
def create_key(request: Request, payload: dict = Body(default={})):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return service.create_api_key(user["id"], user["tenant_id"],
                                  payload.get("name") or "",
                                  int(payload.get("days") or 90))


@router.delete("/api-keys/{key_id}")
def revoke_key(request: Request, key_id: str):
    user = service.user_from_request(request)
    if not user:
        raise HTTPException(401, "AUTH_REQUIRED: 请先登录")
    return service.revoke_api_key(user["id"], key_id)