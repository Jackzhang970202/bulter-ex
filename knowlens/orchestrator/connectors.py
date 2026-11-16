# -*- coding: utf-8 -*-
"""Connectors and outbox: deliver task results to in-app notifications or webhooks."""
import hashlib
import hmac
import json
import threading
import time

import requests

from .. import db
from ..platform import services, tools as pf_tools


def _decode(row):
    if not row:
        return None
    row["config"] = services.jload(row.get("config"), {})
    return row


def create(name, kind="webhook", config=None, enabled=True,
           tenant_id="t_default"):
    connector_id = services.uid("cn_")
    db.x("INSERT INTO orch_connectors(id,name,kind,tenant_id,config,enabled,"
         "created_at) VALUES(?,?,?,?,?,?,?)",
         (connector_id, name or kind, kind or "webhook",
          tenant_id or "t_default", services.jdump(config or {}),
          1 if enabled else 0, services.now()))
    return get(connector_id)


def get(connector_id):
    return _decode(db.one("SELECT * FROM orch_connectors WHERE id=?",
                          (connector_id,)))


def list_connectors(tenant_id=None):
    if tenant_id:
        rows = db.q("SELECT * FROM orch_connectors WHERE tenant_id=? "
                    "ORDER BY created_at DESC", (tenant_id,))
    else:
        rows = db.q("SELECT * FROM orch_connectors ORDER BY created_at DESC")
    return [_decode(r) for r in rows]


def delete(connector_id):
    db.x("DELETE FROM orch_connectors WHERE id=?", (connector_id,))


def enqueue(ticket, connector_id):
    if not connector_id or not get(connector_id):
        return None
    payload = {
        "ticket_id": ticket["id"], "title": ticket.get("title") or "",
        "user_id": ticket.get("user_id") or "",
        "status": ticket.get("status") or "", "goal": ticket.get("goal") or "",
        "output": (ticket.get("output") or "")[:20000],
        "error": ticket.get("error") or "",
        "updated_at": ticket.get("updated_at") or "",
    }
    outbox_id = services.uid("ob_")
    db.x("INSERT INTO orch_outbox(id,ticket_id,connector_id,status,payload,"
         "attempts,created_at) VALUES(?,?,?,?,?,?,?)",
         (outbox_id, ticket["id"], connector_id, "pending",
          services.jdump(payload), 0, services.now()))
    threading.Thread(target=dispatch, args=(outbox_id,), daemon=True).start()
    return outbox_id


def dispatch(outbox_id):
    row = db.one("SELECT * FROM orch_outbox WHERE id=?", (outbox_id,))
    if not row or row["status"] == "sent":
        return row
    connector = get(row["connector_id"])
    if not connector or not connector.get("enabled"):
        db.x("UPDATE orch_outbox SET status='skipped',error=?,sent_at=? "
             "WHERE id=?", ("连接器不存在或已停用", services.now(), outbox_id))
        return db.one("SELECT * FROM orch_outbox WHERE id=?", (outbox_id,))
    payload = services.jload(row.get("payload"), {})
    attempts = int(row.get("attempts") or 0)
    error = ""
    for attempt in range(attempts, 3):
        try:
            if connector["kind"] == "inapp":
                services.notify(
                    payload.get("user_id") or "u_admin", "task",
                    payload.get("title") or "任务完成",
                    (payload.get("output") or payload.get("error") or "")[:1500],
                    "/tasks")
                ok = True
            elif connector["kind"] == "webhook":
                ok = _post_webhook(connector, payload)
            elif connector["kind"] == "wecom":
                ok = _post_simple(connector, payload, "wecom")
            elif connector["kind"] == "slack":
                ok = _post_simple(connector, payload, "slack")
            elif connector["kind"] in ("feishu", "dingtalk"):
                ok = _post_simple(connector, payload, connector["kind"])
            else:
                raise ValueError(f"未知连接器类型: {connector['kind']}")
            if ok:
                db.x("UPDATE orch_outbox SET status='sent',attempts=?,"
                     "error='',sent_at=? WHERE id=?",
                     (attempt + 1, services.now(), outbox_id))
                return db.one("SELECT * FROM orch_outbox WHERE id=?",
                              (outbox_id,))
            error = "HTTP 非 2xx"
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        attempts = attempt + 1
        db.x("UPDATE orch_outbox SET attempts=?,error=? WHERE id=?",
             (attempts, error[:1000], outbox_id))
        time.sleep(min(2 * (attempt + 1), 6))
    db.x("UPDATE orch_outbox SET status='failed',attempts=?,error=? WHERE id=?",
         (attempts, error[:1000], outbox_id))
    return db.one("SELECT * FROM orch_outbox WHERE id=?", (outbox_id,))


def _post_simple(connector, payload, kind):
    config = connector.get("config") or {}
    url = config.get("url") or ""
    if not url or not pf_tools.safe_url(url):
        raise ValueError("webhook URL 缺失或不允许访问")
    text = (payload.get("title") or "任务") + "\n" + \
           (payload.get("output") or payload.get("error") or payload.get(
               "text") or "")
    secret = str(config.get("secret") or "")
    body = {"text": text[:3000]}
    if kind in ("wecom", "dingtalk"):
        body = {"msgtype": "text", "text": {"content": text[:2000]}}
        if kind == "dingtalk" and secret:
            import base64
            stamp = str(int(time.time() * 1000))
            sign = base64.b64encode(hmac.new(
                secret.encode("utf-8"),
                ("%s\n%s" % (stamp, secret)).encode("utf-8"),
                hashlib.sha256).digest()).decode()
            sep = "&" if "?" in url else "?"
            url = url + sep + "timestamp=" + stamp + "&sign=" + sign
    elif kind == "feishu":
        body = {"msg_type": "text", "content": {"text": text[:3000]}}
        if secret:
            import base64
            stamp = str(int(time.time()))
            body["timestamp"] = stamp
            body["sign"] = base64.b64encode(hmac.new(
                ("%s\n%s" % (stamp, secret)).encode("utf-8"), b"",
                hashlib.sha256).digest()).decode()
    resp = requests.post(url, json=body, timeout=20,
                         allow_redirects=False)
    return 200 <= resp.status_code < 300


def _post_webhook(connector, payload):
    config = connector.get("config") or {}
    url = config.get("url") or ""
    if not url or not pf_tools.safe_url(url):
        raise ValueError("webhook URL 缺失或不允许访问")
    body = json.dumps(payload, ensure_ascii=False, default=str)
    headers = {"Content-Type": "application/json"}
    secret = config.get("secret") or ""
    if secret:
        signature = hmac.new(secret.encode("utf-8"), body.encode("utf-8"),
                             hashlib.sha256).hexdigest()
        headers["X-KnowLens-Signature"] = signature
    resp = requests.post(url, data=body.encode("utf-8"), headers=headers,
                         timeout=20, allow_redirects=False)
    return 200 <= resp.status_code < 300


def test_connector(connector):
    payload = {"title": "KnowLens 连接器测试", "output": "这是一条测试消息。",
               "ticket_id": "", "status": "test", "user_id": "u_admin"}
    if connector["kind"] == "inapp":
        services.notify("u_admin", "task", payload["title"],
                        payload["output"], "/tasks")
        return {"ok": True}
    if connector["kind"] == "webhook":
        return {"ok": _post_webhook(connector, payload)}
    if connector["kind"] in ("wecom", "slack", "feishu", "dingtalk"):
        return {"ok": _post_simple(connector, payload, connector["kind"])}
    raise ValueError("文档源不支持测试，请使用“同步文档”")


def dispatch_pending(limit=20):
    rows = db.q("SELECT id FROM orch_outbox WHERE status='pending' "
                "ORDER BY created_at LIMIT ?", (max(1, int(limit)),))
    for row in rows:
        dispatch(row["id"])
    return len(rows)


def list_outbox(ticket_id="", limit=50):
    sql = "SELECT * FROM orch_outbox WHERE 1=1 "
    args = []
    if ticket_id:
        sql += "AND ticket_id=? "
        args.append(ticket_id)
    sql += "ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    rows = db.q(sql, tuple(args))
    for row in rows:
        row["payload"] = services.jload(row.get("payload"), {})
    return rows