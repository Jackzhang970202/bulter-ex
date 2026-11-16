# -*- coding: utf-8 -*-
"""Local accounts, tenants, sessions and API keys."""
import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
import uuid
from datetime import datetime, timedelta

from .. import db
from ..platform import services

SESSION_COOKIE = "kl_session"
SESSION_DAYS = 7
ITERATIONS = 260000


class AuthError(Exception):
    def __init__(self, code, message, status=401):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _now():
    return services.now()


def _uid(prefix):
    return prefix + uuid.uuid4().hex[:18]


def hash_password(password):
    password = str(password or "")
    if len(password) < 8:
        raise AuthError("AUTH_INVALID", "密码至少 8 位", 400)
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 ITERATIONS)
    return "pbkdf2${}${}${}".format(ITERATIONS, salt.hex(), digest.hex())


def verify_password(password, stored):
    try:
        algorithm, iterations, salt_hex, digest_hex = str(stored).split("$", 3)
        if algorithm != "pbkdf2":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", str(password or "").encode("utf-8"),
                                     salt, int(iterations))
        return hmac.compare_digest(expected, actual)
    except Exception:
        return False


def _token_hash(token):
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def has_password():
    try:
        row = db.one("SELECT COUNT(*) c FROM pf_users WHERE "
                     "COALESCE(password_hash,'')<>'' AND active=1")
    except Exception:
        return False
    return bool(row and row["c"])


def auth_mode():
    return (os.environ.get("KNOWLENS_AUTH_MODE") or "auto").lower()


def enforced():
    mode = auth_mode()
    if mode in ("0", "off", "legacy", "false"):
        return False
    if mode in ("1", "on", "enforced", "true"):
        return True
    if os.environ.get("KNOWLENS_DESKTOP") == "1" and not has_password():
        return True
    return has_password()


def _membership(user_id, tenant_id=""):
    if tenant_id:
        row = db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                     "tenant_id=? AND status='active'", (user_id, tenant_id))
        if row:
            return row
    return db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                  "status='active' ORDER BY created_at LIMIT 1", (user_id,))


def decorate(user_id, tenant_id=""):
    user = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not user or not user.get("active"):
        return None
    membership = _membership(user_id, tenant_id)
    if not membership:
        return None
    data = dict(user)
    data["tenant_id"] = membership["tenant_id"]
    data["role"] = membership["role"]
    data.pop("password_hash", None)
    data.pop("mfa_secret", None)
    return data


def _session_token(request):
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip(), "bearer"
    key = (request.headers.get("X-API-Key") or "").strip()
    if key:
        return key, "api_key"
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        return token, "cookie"
    return "", ""


def user_from_request(request):
    token, kind = _session_token(request)
    if not token:
        return None
    digest = _token_hash(token)
    now = _now()
    if kind == "api_key":
        row = db.one("SELECT * FROM auth_api_keys WHERE key_hash=? AND "
                     "COALESCE(revoked_at,'')=''", (digest,))
        if not row:
            return None
        if row.get("expires_at") and row["expires_at"] < now:
            return None
        return decorate(row["user_id"], row["tenant_id"])
    row = db.one("SELECT * FROM auth_sessions WHERE token_hash=? AND "
                 "COALESCE(revoked_at,'')=''", (digest,))
    if not row:
        try:
            from . import pg_sync
            pg_row = pg_sync.session_from_pg(digest)
        except Exception:
            pg_row = None
        if not pg_row:
            return None
        if pg_row.get("expires_at") and str(pg_row["expires_at"]) < now:
            return None
        return decorate(pg_row["user_id"], pg_row["tenant_id"])
    if row.get("expires_at") and row["expires_at"] < now:
        return None
    return decorate(row["user_id"], row["tenant_id"])


def create_session(user_id, tenant_id, device="", ip="", days=SESSION_DAYS):
    token = secrets.token_urlsafe(32)
    now = datetime.now()
    expires = now + timedelta(days=max(1, min(int(days or SESSION_DAYS), 30)))
    session_id = _uid("as_")
    db.x("INSERT INTO auth_sessions(id,user_id,tenant_id,token_hash,device,ip,"
         "created_at,expires_at,revoked_at) VALUES(?,?,?,?,?,?,?,?,?)",
         (session_id, user_id, tenant_id, _token_hash(token), device or "",
          ip or "", now.strftime("%Y-%m-%d %H:%M:%S"),
          expires.strftime("%Y-%m-%d %H:%M:%S"), ""))
    try:
        from . import pg_sync
        pg_sync.sync_session(session_id)
    except Exception:
        pass
    return {"token": token, "expires_at": expires.strftime("%Y-%m-%d %H:%M:%S"),
            "tenant": tenant_id, "user": decorate(user_id, tenant_id)}


def _attempt_key(identifier, ip=""):
    return (str(identifier or "").strip().lower() + "|" + str(ip or ""))[:200]


def _check_lock(key):
    row = db.one("SELECT * FROM auth_attempts WHERE key=?", (key,))
    if row and row.get("locked_until") and row["locked_until"] > _now():
        raise AuthError("AUTH_LOCKED", "尝试次数过多，请 15 分钟后再试", 429)
    return row


def _fail_attempt(key):
    row = db.one("SELECT * FROM auth_attempts WHERE key=?", (key,))
    count = (int(row["count"]) if row else 0) + 1
    locked = ""
    if count >= 5:
        locked = (datetime.now() + timedelta(minutes=15)).strftime(
            "%Y-%m-%d %H:%M:%S")
        count = 0
    db.x("INSERT INTO auth_attempts(key,count,locked_until,updated_at) "
         "VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET count=excluded.count,"
         "locked_until=excluded.locked_until,updated_at=excluded.updated_at",
         (key, count, locked, _now()))


def _clear_attempt(key):
    db.x("DELETE FROM auth_attempts WHERE key=?", (key,))


def _totp(secret, at=None, step=30, digits=6):
    raw = (secret or "").strip().upper()
    key = base64.b32decode(raw + "=" * ((8 - len(raw) % 8) % 8))
    counter = int((time.time() if at is None else at) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(number % (10 ** digits)).zfill(digits)


def _verify_totp(secret, code):
    supplied = str(code or "").strip().replace(" ", "")
    if not supplied:
        return False
    now = time.time()
    return any(hmac.compare_digest(_totp(secret, now + drift), supplied)
               for drift in (-30, 0, 30))


def mfa_setup(user_id):
    user = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not user:
        raise AuthError("AUTH_INVALID", "账号不存在", 404)
    if user.get("mfa_enabled"):
        raise AuthError("MFA_ENABLED", "已启用动态验证码，请先关闭", 400)
    secret = base64.b32encode(os.urandom(20)).decode().rstrip("=")
    db.x("UPDATE pf_users SET mfa_secret=?,mfa_enabled=0 WHERE id=?",
         (secret, user_id))
    label = user.get("email") or user_id
    return {"secret": secret, "digits": 6, "period": 30,
            "otpauth": ("otpauth://totp/KnowLens:%s?secret=%s&issuer=KnowLens"
                        "&algorithm=SHA1&digits=6&period=30"
                        % (label, secret))}


def mfa_enable(user_id, code):
    user = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not user or not user.get("mfa_secret"):
        raise AuthError("MFA_NOT_SETUP", "请先生成动态验证码密钥", 400)
    if not _verify_totp(user["mfa_secret"], code):
        raise AuthError("MFA_INVALID", "动态验证码不正确", 400)
    db.x("UPDATE pf_users SET mfa_enabled=1 WHERE id=?", (user_id,))
    return {"ok": True, "enabled": True}


def mfa_disable(user_id, password, code):
    user = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not user:
        raise AuthError("AUTH_INVALID", "账号不存在", 404)
    if not user.get("mfa_enabled"):
        return {"ok": True, "enabled": False}
    if not verify_password(password, user.get("password_hash") or ""):
        raise AuthError("AUTH_INVALID", "密码错误", 400)
    if not _verify_totp(user.get("mfa_secret") or "", code):
        raise AuthError("MFA_INVALID", "动态验证码不正确", 400)
    db.x("UPDATE pf_users SET mfa_enabled=0,mfa_secret='' WHERE id=?",
         (user_id,))
    return {"ok": True, "enabled": False}


def login(identifier, password, device="", ip="", code=""):
    ident = str(identifier or "").strip()
    if not ident:
        raise AuthError("AUTH_INVALID", "请输入账号或邮箱", 400)
    key = _attempt_key(ident, ip)
    _check_lock(key)
    user = db.one("SELECT * FROM pf_users WHERE lower(email)=lower(?) OR id=?",
                  (ident, ident))
    if not user or not user.get("active"):
        _fail_attempt(key)
        raise AuthError("AUTH_INVALID", "账号或密码错误")
    if not user.get("password_hash"):
        _fail_attempt(key)
        raise AuthError("AUTH_INVALID", "该账号尚未设置密码，请先完成初始化")
    if not verify_password(password, user["password_hash"]):
        _fail_attempt(key)
        raise AuthError("AUTH_INVALID", "账号或密码错误")
    if user.get("mfa_enabled"):
        if not code:
            raise AuthError("MFA_REQUIRED", "请输入动态验证码", 401)
        if not _verify_totp(user.get("mfa_secret") or "", code):
            _fail_attempt(key)
            raise AuthError("MFA_INVALID", "动态验证码不正确")
    membership = _membership(user["id"])
    if not membership:
        raise AuthError("TENANT_FORBIDDEN", "账号未加入任何空间", 403)
    result = create_session(user["id"], membership["tenant_id"], device, ip)
    db.x("UPDATE pf_users SET last_login_at=? WHERE id=?", (_now(), user["id"]))
    _clear_attempt(key)
    return result


def setup_admin(name, email, password):
    if has_password():
        raise AuthError("AUTH_INVALID", "初始化已完成，请直接登录", 409)
    email = str(email or "").strip().lower()
    if not email or "@" not in email:
        raise AuthError("AUTH_INVALID", "请填写有效邮箱", 400)
    pwd = hash_password(password)
    user = db.one("SELECT * FROM pf_users WHERE id='u_admin'")
    if not user:
        db.x("INSERT INTO pf_users(id,name,role,email,active,created_at,"
             "password_hash) VALUES(?,?,?,?,?,?,?)",
             ("u_admin", name or "管理员", "admin", email, 1, _now(), pwd))
    else:
        db.x("UPDATE pf_users SET name=?,email=?,password_hash=?,active=1 "
             "WHERE id='u_admin'", (name or user.get("name") or "管理员",
                                    email, pwd))
    if not db.one("SELECT id FROM auth_tenants WHERE id='t_default'"):
        db.x("INSERT INTO auth_tenants(id,name,plan,status,created_at) "
             "VALUES('t_default','默认空间','team','active',?)", (_now(),))
    membership = db.one("SELECT * FROM auth_memberships WHERE user_id='u_admin' "
                        "AND tenant_id='t_default'")
    if membership:
        db.x("UPDATE auth_memberships SET role='owner',status='active' "
             "WHERE id=?", (membership["id"],))
    else:
        db.x("INSERT INTO auth_memberships(id,tenant_id,user_id,role,status,"
             "created_at) VALUES(?,?,?,?,?,?)",
             (_uid("mb_"), "t_default", "u_admin", "owner", "active", _now()))
    return create_session("u_admin", "t_default")


def logout(token):
    if token:
        digest = _token_hash(token)
        row = db.one("SELECT id FROM auth_sessions WHERE token_hash=?",
                     (digest,))
        db.x("UPDATE auth_sessions SET revoked_at=? WHERE token_hash=?",
             (_now(), digest))
        if row:
            try:
                from . import pg_sync
                pg_sync.revoke_session(row["id"])
            except Exception:
                pass
    return {"ok": True}


def change_password(user_id, old_password, new_password):
    user = db.one("SELECT * FROM pf_users WHERE id=?", (user_id,))
    if not user:
        raise AuthError("AUTH_INVALID", "用户不存在", 404)
    if user.get("password_hash") and not verify_password(old_password,
                                                         user["password_hash"]):
        raise AuthError("AUTH_INVALID", "原密码不正确", 400)
    db.x("UPDATE pf_users SET password_hash=? WHERE id=?",
         (hash_password(new_password), user_id))
    db.x("UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND "
         "COALESCE(revoked_at,'')=''", (_now(), user_id))
    try:
        from . import pg_sync
        pg_sync.sync_all()
    except Exception:
        pass
    return {"ok": True}


def create_api_key(user_id, tenant_id, name="", days=90):
    token = "kl_" + secrets.token_urlsafe(32)
    now = datetime.now()
    expires = now + timedelta(days=max(1, min(int(days or 90), 365)))
    key_id = _uid("ak_")
    db.x("INSERT INTO auth_api_keys(id,user_id,tenant_id,name,key_hash,scopes,"
         "created_at,expires_at,revoked_at) VALUES(?,?,?,?,?,?,?,?,?)",
         (key_id, user_id, tenant_id, name or "API Key", _token_hash(token), "",
          now.strftime("%Y-%m-%d %H:%M:%S"),
          expires.strftime("%Y-%m-%d %H:%M:%S"), ""))
    return {"id": key_id, "name": name or "API Key", "key": token,
            "expires_at": expires.strftime("%Y-%m-%d %H:%M:%S")}


def list_api_keys(user_id):
    rows = db.q("SELECT id,name,created_at,expires_at,revoked_at FROM "
                "auth_api_keys WHERE user_id=? ORDER BY created_at DESC",
                (user_id,))
    return rows


def revoke_api_key(user_id, key_id):
    db.x("UPDATE auth_api_keys SET revoked_at=? WHERE id=? AND user_id=?",
         (_now(), key_id, user_id))
    return {"ok": True}


def status(request=None):
    user = user_from_request(request) if request is not None else None
    return {"setup_required": not has_password(),
            "enforced": enforced(), "authenticated": bool(user),
            "user": user, "tenant": (user or {}).get("tenant_id", ""),
            "mode": auth_mode(),
            "desktop": os.environ.get("KNOWLENS_DESKTOP") == "1"}

ROLES = ("viewer", "editor", "admin", "owner")


def _require_role(user_id, tenant_id, roles=("owner", "admin")):
    row = db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                 "tenant_id=? AND status='active'", (user_id, tenant_id))
    if not row or row["role"] not in roles:
        raise AuthError("TENANT_FORBIDDEN", "需要空间管理员权限", 403)
    return row


def list_tenants(user_id):
    rows = db.q("SELECT t.id,t.name,t.plan,t.status,t.created_at,m.role "
                "FROM auth_tenants t JOIN auth_memberships m "
                "ON m.tenant_id=t.id WHERE m.user_id=? AND m.status='active' "
                "ORDER BY t.created_at", (user_id,))
    return {"items": rows}


def create_tenant(name, user_id):
    name = str(name or "").strip()
    if not name:
        raise AuthError("AUTH_INVALID", "空间名称不能为空", 400)
    tenant_id = _uid("t_")
    now = _now()
    db.x("INSERT INTO auth_tenants(id,name,plan,status,created_at) "
         "VALUES(?,?,?,?,?)", (tenant_id, name, "team", "active", now))
    db.x("INSERT INTO auth_memberships(id,tenant_id,user_id,role,status,"
         "created_at) VALUES(?,?,?,?,?,?)",
         (_uid("mb_"), tenant_id, user_id, "owner", "active", now))
    return db.one("SELECT * FROM auth_tenants WHERE id=?", (tenant_id,))


def list_members(actor_id, tenant_id):
    _require_role(actor_id, tenant_id,
                  ("owner", "admin", "editor", "viewer", "auditor"))
    rows = db.q("SELECT m.id,m.user_id,m.role,m.status,m.created_at,"
                "u.name,u.email,u.active FROM auth_memberships m "
                "LEFT JOIN pf_users u ON u.id=m.user_id "
                "WHERE m.tenant_id=? ORDER BY m.created_at", (tenant_id,))
    return {"items": rows, "tenant_id": tenant_id}


def invite_member(actor_id, tenant_id, email, role="editor"):
    _require_role(actor_id, tenant_id)
    role = role if role in ROLES else "editor"
    email = str(email or "").strip().lower()
    if not email or "@" not in email:
        raise AuthError("AUTH_INVALID", "请填写有效邮箱", 400)
    user = db.one("SELECT * FROM pf_users WHERE lower(email)=lower(?)",
                  (email,))
    if not user:
        user_id = _uid("u_")
        db.x("INSERT INTO pf_users(id,name,role,email,active,created_at) "
             "VALUES(?,?,?,?,?,?)",
             (user_id, email.split("@")[0], "editor", email, 1, _now()))
    else:
        user_id = user["id"]
    existing = db.one("SELECT * FROM auth_memberships WHERE user_id=? AND "
                      "tenant_id=?", (user_id, tenant_id))
    if existing:
        db.x("UPDATE auth_memberships SET role=?,status='active' WHERE id=?",
             (role, existing["id"]))
    else:
        db.x("INSERT INTO auth_memberships(id,tenant_id,user_id,role,status,"
             "created_at) VALUES(?,?,?,?,?,?)",
             (_uid("mb_"), tenant_id, user_id, role, "active", _now()))
    return {"user_id": user_id, "email": email, "role": role,
            "tenant_id": tenant_id}


def _owner_count(tenant_id):
    row = db.one("SELECT COUNT(*) c FROM auth_memberships WHERE tenant_id=? "
                 "AND role='owner' AND status='active'", (tenant_id,))
    return int(row["c"] if row else 0)


def update_member(actor_id, tenant_id, user_id, role=None, status=None):
    _require_role(actor_id, tenant_id)
    row = db.one("SELECT * FROM auth_memberships WHERE tenant_id=? AND "
                 "user_id=?", (tenant_id, user_id))
    if not row:
        raise AuthError("TENANT_NOT_FOUND", "成员不存在", 404)
    if row["role"] == "owner" and role and role != "owner" and \
            _owner_count(tenant_id) <= 1:
        raise AuthError("TENANT_LAST_OWNER", "至少保留一名 owner", 400)
    if role and role not in ROLES:
        raise AuthError("AUTH_INVALID", "角色不合法", 400)
    fields, args = [], []
    if role:
        fields.append("role=?")
        args.append(role)
    if status in ("active", "disabled"):
        if row["role"] == "owner" and status == "disabled" and \
                _owner_count(tenant_id) <= 1:
            raise AuthError("TENANT_LAST_OWNER", "至少保留一名 owner", 400)
        fields.append("status=?")
        args.append(status)
    if not fields:
        return db.one("SELECT * FROM auth_memberships WHERE id=?", (row["id"],))
    args.append(row["id"])
    db.x("UPDATE auth_memberships SET " + ",".join(fields) + " WHERE id=?",
         tuple(args))
    return db.one("SELECT * FROM auth_memberships WHERE id=?", (row["id"],))


def remove_member(actor_id, tenant_id, user_id):
    _require_role(actor_id, tenant_id)
    row = db.one("SELECT * FROM auth_memberships WHERE tenant_id=? AND "
                 "user_id=?", (tenant_id, user_id))
    if not row:
        raise AuthError("TENANT_NOT_FOUND", "成员不存在", 404)
    if row["role"] == "owner" and _owner_count(tenant_id) <= 1:
        raise AuthError("TENANT_LAST_OWNER", "至少保留一名 owner", 400)
    db.x("DELETE FROM auth_memberships WHERE id=?", (row["id"],))
    return {"ok": True}


def transfer_owner(actor_id, tenant_id, user_id):
    _require_role(actor_id, tenant_id, ("owner",))
    target = db.one("SELECT * FROM auth_memberships WHERE tenant_id=? AND "
                    "user_id=? AND status='active'", (tenant_id, user_id))
    if not target:
        raise AuthError("TENANT_NOT_FOUND", "成员不存在", 404)
    db.x("UPDATE auth_memberships SET role='admin' WHERE tenant_id=? AND "
         "user_id=?", (tenant_id, actor_id))
    db.x("UPDATE auth_memberships SET role='owner' WHERE id=?",
         (target["id"],))
    return {"ok": True, "owner": user_id}


def list_sessions(user_id, current_token=""):
    current_hash = _token_hash(current_token) if current_token else ""
    rows = db.q("SELECT id,device,ip,created_at,expires_at,revoked_at,"
                "token_hash FROM auth_sessions WHERE user_id=? AND "
                "COALESCE(revoked_at,'')='' ORDER BY created_at DESC",
                (user_id,))
    items = []
    for row in rows:
        items.append({"id": row["id"], "device": row.get("device") or "",
                      "ip": row.get("ip") or "",
                      "created_at": row.get("created_at"),
                      "expires_at": row.get("expires_at"),
                      "current": bool(current_hash and
                                      row.get("token_hash") == current_hash)})
    return {"items": items}


def revoke_session(user_id, session_id, current_token=""):
    row = db.one("SELECT * FROM auth_sessions WHERE id=? AND user_id=?",
                 (session_id, user_id))
    if not row:
        raise AuthError("AUTH_INVALID", "会话不存在", 404)
    db.x("UPDATE auth_sessions SET revoked_at=? WHERE id=?",
         (_now(), session_id))
    return {"ok": True}
