# -*- coding: utf-8 -*-
"""Minimal OIDC authorization-code login (authorization endpoint + userinfo).

Configure with:
    KNOWLENS_OIDC_AUTH_URL, KNOWLENS_OIDC_TOKEN_URL, KNOWLENS_OIDC_USERINFO_URL
    KNOWLENS_OIDC_CLIENT_ID, KNOWLENS_OIDC_CLIENT_SECRET
    KNOWLENS_OIDC_REDIRECT_URI (default http://127.0.0.1:8633/api/auth/oidc/callback)
    KNOWLENS_OIDC_ADMIN_GROUPS="admins,owners"
    KNOWLENS_OIDC_TENANT (default t_default)
The exchange is server-to-server and the profile comes from the userinfo
endpoint over the configured URL (https in production).
"""
import os
import secrets
import time
import urllib.parse

import requests

from .. import db
from ..platform import services
from . import service

STATES = {}
STATE_TTL = 600


class OidcError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def config():
    issuer = (os.environ.get("KNOWLENS_OIDC_ISSUER") or "").rstrip("/")
    values = {
        "auth_url": os.environ.get("KNOWLENS_OIDC_AUTH_URL")
        or (issuer + "/authorize" if issuer else ""),
        "token_url": os.environ.get("KNOWLENS_OIDC_TOKEN_URL")
        or (issuer + "/token" if issuer else ""),
        "userinfo_url": os.environ.get("KNOWLENS_OIDC_USERINFO_URL")
        or (issuer + "/userinfo" if issuer else ""),
        "client_id": os.environ.get("KNOWLENS_OIDC_CLIENT_ID") or "",
        "client_secret": os.environ.get("KNOWLENS_OIDC_CLIENT_SECRET") or "",
        "redirect_uri": os.environ.get("KNOWLENS_OIDC_REDIRECT_URI")
        or "http://127.0.0.1:8633/api/auth/oidc/callback",
        "scope": os.environ.get("KNOWLENS_OIDC_SCOPE")
        or "openid email profile",
        "admin_groups": [item.strip() for item in (
            os.environ.get("KNOWLENS_OIDC_ADMIN_GROUPS") or "").split(",")
            if item.strip()],
        "tenant": os.environ.get("KNOWLENS_OIDC_TENANT") or "t_default",
    }
    values["enabled"] = bool(values["auth_url"] and values["token_url"]
                             and values["userinfo_url"]
                             and values["client_id"])
    return values


def start():
    settings = config()
    if not settings["enabled"]:
        raise OidcError("OIDC_DISABLED", "未配置 OIDC 单点登录", 400)
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(16)
    STATES[state] = {"created": time.time(), "nonce": nonce}
    query = urllib.parse.urlencode({
        "response_type": "code", "client_id": settings["client_id"],
        "redirect_uri": settings["redirect_uri"],
        "scope": settings["scope"], "state": state, "nonce": nonce})
    return {"url": settings["auth_url"] + "?" + query,
            "state": state, "enabled": True}


def _check_state(state):
    item = STATES.pop(state or "", None)
    if not item or time.time() - item["created"] > STATE_TTL:
        raise OidcError("OIDC_STATE_INVALID", "登录状态已失效，请重试", 400)


def callback(code, state):
    settings = config()
    if not settings["enabled"]:
        raise OidcError("OIDC_DISABLED", "未配置 OIDC 单点登录", 400)
    _check_state(state)
    if not code:
        raise OidcError("OIDC_CODE_MISSING", "缺少授权码", 400)
    try:
        token_resp = requests.post(settings["token_url"], data={
            "grant_type": "authorization_code", "code": code,
            "redirect_uri": settings["redirect_uri"],
            "client_id": settings["client_id"],
            "client_secret": settings["client_secret"],
        }, timeout=20)
    except Exception as exc:
        raise OidcError("OIDC_TOKEN_FAILED", f"令牌交换失败: {exc}", 502)
    if token_resp.status_code >= 400:
        raise OidcError("OIDC_TOKEN_FAILED",
                        f"令牌交换失败: HTTP {token_resp.status_code}", 502)
    token = token_resp.json()
    access = token.get("access_token") or ""
    if not access:
        raise OidcError("OIDC_TOKEN_FAILED", "令牌响应缺少 access_token", 502)
    try:
        info_resp = requests.get(settings["userinfo_url"], headers={
            "Authorization": "Bearer " + access}, timeout=20)
        info = info_resp.json()
    except Exception as exc:
        raise OidcError("OIDC_USERINFO_FAILED", f"获取用户信息失败: {exc}", 502)
    if info_resp.status_code >= 400:
        raise OidcError("OIDC_USERINFO_FAILED", "用户信息接口返回错误", 502)
    email = str(info.get("email") or "").strip().lower()
    if not email:
        raise OidcError("OIDC_USERINFO_FAILED", "用户信息缺少 email", 400)
    name = str(info.get("name") or info.get("preferred_username")
               or email.split("@")[0])
    groups = info.get("groups") or []
    if isinstance(groups, str):
        groups = [groups]
    admin = any(group in settings["admin_groups"] for group in groups)
    role = "owner" if admin else "editor"
    tenant = settings["tenant"]
    now = service._now()
    user = db.one("SELECT * FROM pf_users WHERE lower(email)=lower(?)",
                  (email,))
    if not user:
        user_id = service._uid("u_")
        db.x("INSERT INTO pf_users(id,name,role,email,active,created_at) "
             "VALUES(?,?,?,?,?,?)",
             (user_id, name, "editor", email, 1, now))
    else:
        user_id = user["id"]
        db.x("UPDATE pf_users SET name=?,active=1 WHERE id=?",
             (name or user["name"], user_id))
    membership = db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                        "tenant_id=?", (user_id, tenant))
    if membership:
        db.x("UPDATE auth_memberships SET role=?,status='active' WHERE id=?",
             (role, membership["id"]))
    else:
        if not db.one("SELECT id FROM auth_tenants WHERE id=?", (tenant,)):
            db.x("INSERT INTO auth_tenants(id,name,plan,status,created_at) "
                 "VALUES(?,?,?,?,?)", (tenant, "默认空间", "team", "active",
                                       now))
        db.x("INSERT INTO auth_memberships(id,tenant_id,user_id,role,status,"
             "created_at) VALUES(?,?,?,?,?,?)",
             (service._uid("mb_"), tenant, user_id, role, "active", now))
    result = service.create_session(user_id, tenant, device="oidc")
    services.audit(user_id, "auth.oidc.login", tenant, email)
    return result