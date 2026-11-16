# -*- coding: utf-8 -*-
"""Provider-neutral model gateway: registry, routing, credentials and cost."""
import base64
import hashlib
import os
import threading
import uuid

from .. import config, db
from ..platform import services

LOCK = threading.Lock()
KEY_FILE = os.path.join(config.DATA, "gateway.key")
ENV_PRIMARY = "prv_env_primary"
ENV_FALLBACK = "prv_env_fallback"


class GatewayError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _uid(prefix):
    return prefix + uuid.uuid4().hex[:16]


def _fernet():
    from cryptography.fernet import Fernet
    os.makedirs(config.DATA, exist_ok=True)
    if not os.path.isfile(KEY_FILE):
        with open(KEY_FILE, "wb") as fh:
            fh.write(Fernet.generate_key())
        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass
    with open(KEY_FILE, "rb") as fh:
        return Fernet(fh.read().strip())


def encrypt_secret(secret):
    if not secret:
        return ""
    return _fernet().encrypt(str(secret).encode("utf-8")).decode("ascii")


def decrypt_secret(value):
    if not value:
        return ""
    try:
        return _fernet().decrypt(str(value).encode("ascii")).decode("utf-8")
    except Exception:
        return ""


def _provider(row):
    if not row:
        return None
    data = dict(row)
    credential = db.one("SELECT secret_enc FROM llm_credentials WHERE "
                        "provider_id=?", (data["id"],)) or {}
    data["has_secret"] = bool(data.get("source") == "env" or
                              credential.get("secret_enc"))
    data.pop("secret_enc", None)
    return data


def _model(row):
    if not row:
        return None
    data = dict(row)
    data["capabilities"] = services.jload(data.get("capabilities"), [])
    return data


def seed_env():
    """Expose the existing env channels as read-only providers/models."""
    now = services.now()
    pairs = ((ENV_PRIMARY, "主通道", config.MIMO),
             (ENV_FALLBACK, "备用通道", config.MAAS))
    for provider_id, name, channel in pairs:
        if not channel.get("base_url") or not channel.get("api_key"):
            continue
        db.x("INSERT OR IGNORE INTO llm_providers(id,tenant_id,name,kind,"
             "base_url,protocol,source,enabled,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?)",
             (provider_id, "t_default", name, "env",
              channel.get("base_url") or "", channel.get("protocol") or "openai",
              "env", 1, now, now))
        db.x("UPDATE llm_providers SET name=?,base_url=?,protocol=?,source='env',"
             "enabled=1,updated_at=? WHERE id=?",
             (name, channel.get("base_url") or "",
              channel.get("protocol") or "openai", now, provider_id))
        model = channel.get("model") or ""
        if not model:
            continue
        db.x("INSERT OR IGNORE INTO llm_models(id,provider_id,model,label,"
             "capabilities,context_window,max_output,price_in,price_out,"
             "enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
             ("mdl_" + provider_id, provider_id, model, name,
              services.jdump(["chat", "tools", "json", "stream"]), 0, 0, 0, 0,
              1, now))


def list_providers(tenant_id="t_default"):
    rows = db.q("SELECT * FROM llm_providers WHERE tenant_id=? OR source='env' "
                "ORDER BY source DESC, created_at", (tenant_id,))
    out = []
    for row in rows:
        data = _provider(row)
        data["models"] = list_models(tenant_id, provider_id=row["id"])
        data.pop("secret_enc", None)
        out.append(data)
    return out


def get_provider(provider_id, tenant_id="t_default"):
    row = db.one("SELECT * FROM llm_providers WHERE id=? AND "
                 "(tenant_id=? OR source='env')", (provider_id, tenant_id))
    if not row:
        raise GatewayError("MODEL_UNAVAILABLE", "提供商不存在", 404)
    return _provider(row)


def create_provider(tenant_id, name, kind="openai", base_url="",
                    protocol="", secret="", enabled=True):
    if not name or not base_url:
        raise GatewayError("MODEL_UNAVAILABLE", "名称和 base_url 不能为空", 400)
    protocol = protocol or ("anthropic" if kind == "anthropic" else "openai")
    provider_id = _uid("prv_")
    now = services.now()
    db.x("INSERT INTO llm_providers(id,tenant_id,name,kind,base_url,protocol,"
         "source,enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
         (provider_id, tenant_id or "t_default", name, kind or "openai",
          base_url.rstrip("/"), protocol, "db", 1 if enabled else 0, now, now))
    if secret:
        db.x("INSERT INTO llm_credentials(provider_id,secret_enc,key_version,"
             "updated_at) VALUES(?,?,?,?)",
             (provider_id, encrypt_secret(secret), 1, now))
    return get_provider(provider_id, tenant_id)


def update_provider(provider_id, tenant_id, payload):
    row = db.one("SELECT * FROM llm_providers WHERE id=? AND tenant_id=? AND "
                 "source<>'env'", (provider_id, tenant_id))
    if not row:
        raise GatewayError("MODEL_UNAVAILABLE", "提供商不存在或不可修改", 404)
    allowed = {"name", "kind", "base_url", "protocol", "enabled"}
    sets, args = [], []
    for key in allowed:
        if key in payload:
            value = payload[key]
            if key == "enabled":
                value = 1 if value else 0
            if key == "base_url":
                value = str(value or "").rstrip("/")
            sets.append(f"{key}=?")
            args.append(value)
    if sets:
        sets.append("updated_at=?")
        args.append(services.now())
        args.append(provider_id)
        db.x(f"UPDATE llm_providers SET {', '.join(sets)} WHERE id=?",
             tuple(args))
    if payload.get("secret"):
        db.x("INSERT INTO llm_credentials(provider_id,secret_enc,key_version,"
             "updated_at) VALUES(?,?,?,?) ON CONFLICT(provider_id) DO UPDATE "
             "SET secret_enc=excluded.secret_enc,key_version=key_version+1,"
             "updated_at=excluded.updated_at",
             (provider_id, encrypt_secret(payload["secret"]), 1, services.now()))
    return get_provider(provider_id, tenant_id)


def delete_provider(provider_id, tenant_id):
    row = db.one("SELECT * FROM llm_providers WHERE id=? AND tenant_id=? AND "
                 "source<>'env'", (provider_id, tenant_id))
    if not row:
        raise GatewayError("MODEL_UNAVAILABLE", "提供商不存在或不可删除", 404)
    db.x("DELETE FROM llm_models WHERE provider_id=?", (provider_id,))
    db.x("DELETE FROM llm_credentials WHERE provider_id=?", (provider_id,))
    db.x("DELETE FROM llm_providers WHERE id=?", (provider_id,))
    return {"ok": True}


def add_model(tenant_id, provider_id, model, label="", capabilities=None,
              context_window=0, max_output=0, price_in=0, price_out=0):
    get_provider(provider_id, tenant_id)
    if not model:
        raise GatewayError("MODEL_UNAVAILABLE", "model 不能为空", 400)
    model_id = _uid("mdl_")
    db.x("INSERT OR REPLACE INTO llm_models(id,provider_id,model,label,"
         "capabilities,context_window,max_output,price_in,price_out,enabled,"
         "created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (model_id, provider_id, model, label or model,
          services.jdump(capabilities or ["chat", "tools", "json", "stream"]),
          int(context_window or 0), int(max_output or 0),
          float(price_in or 0), float(price_out or 0), 1, services.now()))
    return _model(db.one("SELECT * FROM llm_models WHERE provider_id=? AND "
                         "model=?", (provider_id, model)))


def list_models(tenant_id="t_default", provider_id=""):
    sql = ("SELECT m.*, p.name AS provider_name, p.source AS provider_source, "
           "p.base_url, p.protocol, p.tenant_id AS provider_tenant "
           "FROM llm_models m JOIN llm_providers p ON p.id=m.provider_id "
           "WHERE m.enabled=1 AND (p.tenant_id=? OR p.source='env')")
    args = [tenant_id]
    if provider_id:
        sql += " AND m.provider_id=?"
        args.append(provider_id)
    sql += " ORDER BY p.source DESC, p.name, m.label"
    return [_model(r) for r in db.q(sql, tuple(args))]


def delete_model(tenant_id, model_id):
    row = db.one("SELECT m.*,p.tenant_id,p.source FROM llm_models m JOIN "
                 "llm_providers p ON p.id=m.provider_id WHERE m.id=?",
                 (model_id,))
    if not row or (row.get("source") == "env" or row.get("tenant_id") != tenant_id):
        raise GatewayError("MODEL_UNAVAILABLE", "模型不存在", 404)
    db.x("DELETE FROM llm_models WHERE id=?", (model_id,))
    return {"ok": True}


def _secret_for(provider):
    if provider.get("source") == "env":
        if provider["id"] == ENV_PRIMARY:
            return config.MIMO.get("api_key") or ""
        if provider["id"] == ENV_FALLBACK:
            return config.MAAS.get("api_key") or ""
        return ""
    row = db.one("SELECT secret_enc FROM llm_credentials WHERE provider_id=?",
                 (provider["id"],))
    return decrypt_secret((row or {}).get("secret_enc"))


def _channels_for(tenant_id, model=""):
    rows = db.q(
        "SELECT m.*,p.name AS provider_name,p.base_url,p.protocol,p.source,"
        "p.tenant_id AS provider_tenant FROM llm_models m JOIN llm_providers p "
        "ON p.id=m.provider_id WHERE m.enabled=1 AND p.enabled=1 AND "
        "(p.tenant_id=? OR p.source='env') ORDER BY p.source DESC", (tenant_id,))
    chosen = []
    if model:
        for row in rows:
            if model in (row["id"], row["model"], row["label"]):
                chosen = [row]
                break
    if not chosen:
        chosen = rows[:1]
    if not chosen:
        return None
    channels = []
    for row in chosen:
        provider = get_provider(row["provider_id"], tenant_id)
        secret = _secret_for(provider)
        if not secret and provider.get("kind") != "local":
            continue
        channels.append({
            "name": provider["name"], "protocol": row.get("protocol") or "openai",
            "model": row["model"], "base_url": provider["base_url"],
            "api_key": secret, "provider_id": provider["id"],
            "model_id": row["id"], "price_in": row.get("price_in") or 0,
            "price_out": row.get("price_out") or 0,
        })
    return channels or None


def tenant_for_user(user_id):
    try:
        from ..accounts import service as accounts
        membership = accounts._membership(user_id)
        return (membership or {}).get("tenant_id") or "t_default"
    except Exception:
        return "t_default"


def channels_for_user(user_id, model=""):
    try:
        from ..accounts import service as accounts
        membership = accounts._membership(user_id)
        tenant_id = (membership or {}).get("tenant_id") or "t_default"
        return _channels_for(tenant_id, model)
    except Exception:
        return None


def channels_for_tenant(tenant_id, model=""):
    return _channels_for(tenant_id, model)


def _price(channel, usage):
    price_in = float(channel.get("price_in") or 0)
    price_out = float(channel.get("price_out") or 0)
    return ((usage.get("in") or 0) * price_in +
            (usage.get("out") or 0) * price_out) / 1_000_000.0


def record_usage(tenant_id, user_id, channel, usage, task_id=""):
    if not channel:
        return
    cost = _price(channel, usage or {})
    db.x("INSERT INTO llm_usage(id,tenant_id,user_id,task_id,provider_id,model,"
         "in_tokens,out_tokens,cost,currency,created_at) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
         (_uid("lu_"), tenant_id or "t_default", user_id or "", task_id or "",
          channel.get("provider_id") or "", channel.get("model") or "",
          int((usage or {}).get("in") or 0), int((usage or {}).get("out") or 0),
          cost, "USD", services.now()))


def stream(tenant_id, user_id, messages, tools=None, model="",
           temperature=0.2, max_tokens=4000, task_id=""):
    from ..platform import llm_client
    try:
        channels = _channels_for(tenant_id, model)
    except Exception:
        channels = None
    if not channels:
        channels = None
    usage = {"in": 0, "out": 0}
    channel = channels[0] if channels else None
    for event in llm_client.stream(
            messages, tools=tools, model="" if channels else model,
            temperature=temperature, max_tokens=max_tokens,
            channels=channels):
        if event.get("type") == "usage":
            usage = {"in": event.get("in") or 0, "out": event.get("out") or 0}
        yield event
    if channel:
        record_usage(tenant_id, user_id, channel, usage, task_id)


def complete(tenant_id, user_id, messages, tools=None, model="",
             temperature=0.2, max_tokens=4000, task_id=""):
    check_budget(tenant_id)
    text = ""
    calls = []
    usage = {"in": 0, "out": 0}
    for event in stream(tenant_id, user_id, messages, tools, model, temperature,
                        max_tokens, task_id):
        if event.get("type") == "delta":
            text += event.get("text") or ""
        elif event.get("type") == "usage":
            usage = {"in": event.get("in") or 0, "out": event.get("out") or 0}
        elif event.get("type") == "tool_calls":
            calls = event.get("calls") or []
    return {"text": text, "tool_calls": calls, "usage": usage}


def get_budget(tenant_id="t_default"):
    row = db.one("SELECT * FROM llm_budgets WHERE tenant_id=?", (tenant_id,))
    budget = int(row["daily_tokens"]) if row else 0
    if not budget:
        try:
            budget = int(os.environ.get("KNOWLENS_DAILY_TOKENS") or 0)
        except ValueError:
            budget = 0
    return {"tenant": tenant_id, "daily_tokens": budget}


def tokens_today(tenant_id="t_default"):
    row = db.one("SELECT COALESCE(SUM(in_tokens+out_tokens),0) used "
                 "FROM llm_usage WHERE tenant_id=? AND "
                 "substr(created_at,1,10)=date('now','localtime')",
                 (tenant_id,)) or {}
    return int(row.get("used") or 0)


def set_budget(tenant_id, daily_tokens):
    tokens = max(0, int(daily_tokens or 0))
    db.x("INSERT INTO llm_budgets(tenant_id,daily_tokens,updated_at) "
         "VALUES(?,?,?) ON CONFLICT(tenant_id) DO UPDATE SET "
         "daily_tokens=excluded.daily_tokens,updated_at=excluded.updated_at",
         (tenant_id, tokens, services.now()))
    return budget_status(tenant_id)


def budget_status(tenant_id="t_default"):
    budget = get_budget(tenant_id)["daily_tokens"]
    used = tokens_today(tenant_id)
    return {"tenant": tenant_id, "daily_tokens": budget, "used_today": used,
            "remaining": max(0, budget - used) if budget else None,
            "exceeded": bool(budget and used >= budget)}


def check_budget(tenant_id="t_default"):
    status = budget_status(tenant_id)
    if status["exceeded"]:
        raise GatewayError(
            "BUDGET_EXCEEDED",
            "今日 token 预算已用尽（%s/%s），请联系管理员提高预算"
            % (status["used_today"], status["daily_tokens"]), 429)
    return status


def usage_summary(tenant_id="t_default", group_by="model", limit=50):
    column = {"model": "model", "provider": "provider_id",
              "user": "user_id", "task": "task_id"}.get(group_by, "model")
    rows = db.q(f"SELECT {column} AS key, COUNT(*) calls, "
                "SUM(in_tokens) in_tokens, SUM(out_tokens) out_tokens, "
                "SUM(cost) cost FROM llm_usage WHERE tenant_id=? "
                f"GROUP BY {column} ORDER BY cost DESC, calls DESC LIMIT ?",
                (tenant_id, max(1, min(int(limit or 50), 200))))
    return {"items": rows, "currency": "USD"}


def test_provider(provider_id, tenant_id):
    provider = get_provider(provider_id, tenant_id)
    secret = _secret_for(provider)
    if not secret:
        raise GatewayError("MODEL_UNAVAILABLE", "提供商没有密钥", 400)
    import requests
    url = provider["base_url"].rstrip("/") + "/models"
    headers = {"Authorization": "Bearer " + secret}
    if provider.get("protocol") == "anthropic":
        headers = {"x-api-key": secret, "anthropic-version": "2023-06-01"}
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        return {"ok": resp.status_code < 400, "status": resp.status_code,
                "body": resp.text[:500]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}