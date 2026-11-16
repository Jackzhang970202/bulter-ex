# -*- coding: utf-8 -*-
"""Task triggers: recurring schedules and inbound webhooks."""
import datetime as dt
import threading
import time

from .. import db
from ..platform import scheduler, services
from . import engine, tickets

_thread = None
_lock = threading.Lock()


def _decode(row):
    if not row:
        return None
    row["skill_ids"] = services.jload(row.get("skill_ids"), [])
    row["kb_ids"] = services.jload(row.get("kb_ids"), [])
    return row


def create(name, cron, title="", goal="", profile="worker", agent_id="",
           skill_ids=None, space_id="", kb_ids=None, connector_id="",
           approval_mode="auto", enabled=True, mode="craft", model="",
           kind="schedule", run_at="", tenant_id="t_default", event_name=""):
    trigger_id = services.uid("tg_")
    next_run = ""
    if kind == "event":
        if not str(event_name or "").strip():
            raise ValueError("事件触发器需要 event_name")
        kind = "event"
        cron = ""
    elif kind == "once":
        if not run_at:
            raise ValueError("单次任务需要 run_at")
        next_run = run_at
        cron = ""
    else:
        kind = "schedule"
        if cron:
            scheduler.parse(cron)
            next_run = scheduler.compute_next(cron).strftime(
                "%Y-%m-%d %H:%M:%S")
    db.x("INSERT INTO orch_triggers(id,name,kind,cron,event_name,enabled,title,goal,"
         "profile,agent_id,skill_ids,space_id,kb_ids,connector_id,"
         "approval_mode,mode,model,token,next_run,last_run,created_at,"
         "tenant_id) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
         (trigger_id, name or title or "定时任务", kind, cron or "",
          str(event_name or ""),
          1 if enabled else 0, title or name or "", goal or "",
          profile or "worker", agent_id or "",
          services.jdump(skill_ids or []), space_id or "",
          services.jdump(kb_ids or []), connector_id or "",
          approval_mode or "auto", mode or "craft", model or "",
          services.uid("wh_"), next_run, "", services.now(),
          tenant_id or "t_default"))
    return get(trigger_id)


def get(trigger_id):
    return _decode(db.one("SELECT * FROM orch_triggers WHERE id=?",
                          (trigger_id,)))


def list_triggers(tenant_id=None):
    if tenant_id:
        rows = db.q("SELECT * FROM orch_triggers WHERE tenant_id=? "
                    "ORDER BY created_at DESC", (tenant_id,))
    else:
        rows = db.q("SELECT * FROM orch_triggers ORDER BY created_at DESC")
    return [_decode(r) for r in rows]


def update(trigger_id, **fields):
    row = get(trigger_id)
    if not row:
        return None
    allowed = {"name", "enabled", "title", "goal", "profile", "agent_id",
               "skill_ids", "space_id", "kb_ids", "connector_id",
               "approval_mode", "cron", "mode", "model", "event_name"}
    sets, args = [], []
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key == "skill_ids" or key == "kb_ids":
            value = services.jdump(value or [])
        if key == "enabled":
            value = 1 if value else 0
        sets.append(f"{key}=?")
        args.append(value)
    if "cron" in fields:
        scheduler.parse(fields["cron"] or "")
        sets.append("next_run=?")
        args.append(scheduler.compute_next(fields["cron"]).strftime(
            "%Y-%m-%d %H:%M:%S"))
    if not sets:
        return row
    args.append(trigger_id)
    db.x(f"UPDATE orch_triggers SET {', '.join(sets)} WHERE id=?", tuple(args))
    return get(trigger_id)


def delete(trigger_id):
    db.x("DELETE FROM orch_triggers WHERE id=?", (trigger_id,))


def _ticket_from_trigger(trigger, origin="schedule", origin_ref="",
                         overrides=None):
    overrides = overrides or {}
    ticket = tickets.create(
        title=overrides.get("title") or trigger["title"] or trigger["name"],
        goal=overrides.get("goal") or trigger["goal"] or trigger["name"],
        user_id=overrides.get("user_id") or "",
        profile=overrides.get("profile") or trigger["profile"] or "worker",
        agent_id=overrides.get("agent_id") or trigger["agent_id"] or "",
        skill_ids=overrides.get("skill_ids") or trigger["skill_ids"],
        space_id=overrides.get("space_id") or trigger["space_id"] or "",
        kb_ids=overrides.get("kb_ids") or trigger["kb_ids"],
        connector_id=overrides.get("connector_id") or
        trigger["connector_id"] or "",
        trigger_id=trigger["id"],
        approval_mode=overrides.get("approval_mode") or
        trigger["approval_mode"] or "auto",
        mode=overrides.get("mode") or trigger.get("mode") or "craft",
        model=overrides.get("model") or trigger.get("model") or "",
        origin=origin, origin_ref=origin_ref)
    engine.start_async(ticket["id"])
    return ticket


def run_now(trigger_id):
    trigger = get(trigger_id)
    if not trigger:
        return None
    next_run = trigger.get("next_run") or ""
    enabled = 1
    if trigger.get("kind") == "once":
        next_run = ""
        enabled = 0
    elif trigger.get("cron"):
        next_run = scheduler.compute_next(trigger["cron"]).strftime(
            "%Y-%m-%d %H:%M:%S")
    db.x("UPDATE orch_triggers SET last_run=?,next_run=?,enabled=? "
         "WHERE id=?",
         (services.now(), next_run, enabled, trigger_id))
    return _ticket_from_trigger(trigger, origin="schedule")


def tick():
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = db.q("SELECT * FROM orch_triggers WHERE enabled=1 AND "
                "next_run!='' AND next_run<=? LIMIT 5", (now,))
    made = 0
    for row in rows:
        trigger = _decode(row)
        if trigger.get("kind") == "once":
            db.x("UPDATE orch_triggers SET enabled=0,next_run='',last_run=? "
                 "WHERE id=?", (services.now(), trigger["id"]))
            _ticket_from_trigger(trigger, origin="schedule")
            made += 1
            continue
        try:
            next_run = scheduler.compute_next(trigger["cron"]).strftime(
                "%Y-%m-%d %H:%M:%S")
        except Exception:
            db.x("UPDATE orch_triggers SET enabled=0 WHERE id=?",
                 (trigger["id"],))
            continue
        db.x("UPDATE orch_triggers SET next_run=?,last_run=? WHERE id=?",
             (next_run, services.now(), trigger["id"]))
        _ticket_from_trigger(trigger, origin="schedule")
        made += 1
    return made


def _loop():
    while True:
        try:
            tick()
        except Exception:
            pass
        time.sleep(20)


def start():
    global _thread
    with _lock:
        if _thread and _thread.is_alive():
            return
        _thread = threading.Thread(target=_loop, name="orch-triggers",
                                   daemon=True)
        _thread.start()


def by_token(token):
    row = db.one("SELECT * FROM orch_triggers WHERE token=?", (token,))
    return _decode(row)


def webhook_fire(token, payload):
    trigger = by_token(token)
    if not trigger or not trigger.get("enabled"):
        return None
    external_id = str(payload.get("id") or payload.get("event_id") or "")
    if external_id:
        existing = db.one("SELECT * FROM orch_tickets WHERE trigger_id=? "
                          "AND origin_ref=? ORDER BY created_at LIMIT 1",
                          (trigger["id"], external_id))
        if existing:
            return _decode(existing)
    return _ticket_from_trigger(
        trigger, origin="webhook", origin_ref=external_id,
        overrides={k: payload.get(k) for k in
                   ("title", "goal", "profile", "agent_id", "skill_ids",
                    "space_id", "kb_ids", "connector_id", "approval_mode")
                   if payload.get(k) is not None})

def fire_event(event, tenant_id="t_default", key="", payload=None):
    """Fire all enabled event triggers; an optional key deduplicates delivery."""
    event = str(event or "").strip()
    if not event:
        raise ValueError("事件名不能为空")
    key = str(key or "").strip()
    if key and db.one("SELECT key FROM orch_event_keys WHERE key=?", (key,)):
        return {"duplicate": True, "event": event, "fired": 0, "tickets": []}
    if key:
        db.x("INSERT INTO orch_event_keys(key,event,created_at) VALUES(?,?,?)",
             (key, event, services.now()))
    rows = db.q("SELECT * FROM orch_triggers WHERE kind='event' AND "
                "event_name=? AND enabled=1 AND tenant_id=?", (event, tenant_id))
    made = []
    for row in rows:
        trigger = _decode(row)
        ticket = _ticket_from_trigger(trigger, origin="event")
        if ticket:
            made.append(ticket["id"])
        db.x("UPDATE orch_triggers SET last_run=? WHERE id=?",
             (services.now(), trigger["id"]))
    return {"duplicate": False, "event": event, "fired": len(made),
            "tickets": made}
