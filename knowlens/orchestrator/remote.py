# -*- coding: utf-8 -*-
"""Remote assistant: control tasks from WeCom / QQ / generic IM webhooks."""
import hashlib
import hmac
import json
import threading

import requests

from .. import db
from ..platform import services, tools as pf_tools
from . import engine, tickets


def _decode(row):
    return row


def create_channel(name, kind="generic", reply_url="", secret="",
                   owner_id="u_admin", enabled=True, tenant_id="t_default"):
    channel_id = services.uid("rc_")
    db.x("INSERT INTO orch_remote_channels(id,name,kind,owner_id,token,"
         "reply_url,secret,enabled,created_at,tenant_id) "
         "VALUES(?,?,?,?,?,?,?,?,?,?)",
         (channel_id, name or kind, kind or "generic", owner_id or "u_admin",
          services.uid("rt_"), reply_url or "", secret or "",
          1 if enabled else 0, services.now(), tenant_id or "t_default"))
    return get_channel(channel_id)


def get_channel(channel_id):
    return db.one("SELECT * FROM orch_remote_channels WHERE id=?",
                  (channel_id,))


def by_token(token):
    return db.one("SELECT * FROM orch_remote_channels WHERE token=?",
                  (token,))


def list_channels(owner_id=""):
    sql = "SELECT * FROM orch_remote_channels"
    args = ()
    if owner_id:
        sql += " WHERE owner_id=?"
        args = (owner_id,)
    return db.q(sql + " ORDER BY created_at DESC", args)


def delete_channel(channel_id):
    db.x("DELETE FROM orch_remote_channels WHERE id=?", (channel_id,))


def messages(channel_id="", limit=100):
    sql = "SELECT * FROM orch_remote_messages"
    args = []
    if channel_id:
        sql += " WHERE channel_id=?"
        args.append(channel_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 300)))
    return db.q(sql, tuple(args))


def _send(channel, text):
    url = channel.get("reply_url") or ""
    if not url or not pf_tools.safe_url(url):
        return False
    kind = channel.get("kind") or "generic"
    if kind == "wecom":
        body = {"msgtype": "text", "text": {"content": text[:2000]}}
    elif kind == "qq":
        body = {"content": text[:2000]}
    else:
        body = {"text": text[:3000]}
    try:
        resp = requests.post(url, json=body, timeout=15,
                             allow_redirects=False)
        return 200 <= resp.status_code < 300
    except Exception:
        return False


def _reply_text(text, user_id):
    low = text.strip()
    if not low:
        return "请描述你要完成的任务。"
    if low in ("任务列表", "列表", "list"):
        rows = tickets.list_tickets(limit=8)
        if not rows:
            return "还没有任务。"
        return "\n".join("%s | %s | %s" % (t["id"], t["status"],
                                           t["title"]) for t in rows)
    head, _, rest = low.partition(" ")
    if head in ("查看", "status"):
        ticket = tickets.get(rest.strip())
        if not ticket:
            return "任务不存在。"
        return "%s | %s\n%s" % (ticket["id"], ticket["status"],
                                (ticket.get("output") or ticket.get("error")
                                 or ticket.get("progress") or "")[:1500])
    if head in ("接受", "accept"):
        row = engine.accept(rest.strip())
        return "已接受。" if row else "任务不存在。"
    if head in ("重试", "retry"):
        row = engine.retry(rest.strip())
        return "已重试。" if row else "任务不存在。"
    if head in ("继续", "reply"):
        tid, _, message = rest.partition(" ")
        if not tid or not message:
            return "用法：继续 <任务ID> <补充要求>"
        row = engine.reply(tid, message)
        return "已继续。" if row else "任务不存在。"
    if head in ("新建", "task"):
        goal = rest.strip() or text
    else:
        goal = text
    ticket = tickets.create(goal[:60], goal, user_id=user_id or "",
                            profile="worker", origin="remote")
    engine.start_async(ticket["id"])
    return "已创建任务 %s，正在执行。完成后可回复「查看 %s」。" % (
        ticket["id"], ticket["id"])


def handle(token, payload, signature=""):
    channel = by_token(token)
    if not channel or not channel.get("enabled"):
        return None
    if channel.get("secret"):
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        expected = hmac.new(channel["secret"].encode("utf-8"),
                            body.encode("utf-8"), hashlib.sha256).hexdigest()
        if signature and not hmac.compare_digest(expected, signature):
            return None
    text = (payload.get("text") or payload.get("message")
            or payload.get("content") or "").strip()
    user = str(payload.get("user") or payload.get("from") or "")
    external_id = str(payload.get("id") or payload.get("message_id") or "")
    if external_id:
        existing = db.one("SELECT * FROM orch_remote_messages WHERE "
                          "channel_id=? AND external_id=?",
                          (channel["id"], external_id))
        if existing:
            return {"reply": existing["reply"], "duplicate": True}
    reply = _reply_text(text, channel.get("owner_id") or "")
    db.x("INSERT INTO orch_remote_messages(id,channel_id,external_user,"
         "external_id,text,reply,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
         (services.uid("rm_"), channel["id"], user, external_id, text,
          reply, "handled", services.now()))
    if channel.get("reply_url"):
        threading.Thread(target=_send, args=(channel, reply),
                         daemon=True).start()
    return {"reply": reply}