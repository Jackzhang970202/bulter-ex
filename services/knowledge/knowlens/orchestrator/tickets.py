# -*- coding: utf-8 -*-
"""Ticket state used by the task board and the worker engine."""
from .. import db
from ..platform import services

OPEN = ("queued", "working", "waiting", "review")
TERMINAL = ("done", "failed", "cancelled")
BOARD = {
    "todo": ("waiting", "review"),
    "active": ("queued", "working"),
    "done": ("done",),
    "failed": ("failed", "cancelled"),
}


def _decode(row):
    if not row:
        return None
    row["skill_ids"] = services.jload(row.get("skill_ids"), [])
    row["kb_ids"] = services.jload(row.get("kb_ids"), [])
    row["file_ids"] = services.jload(row.get("file_ids"), [])
    return row


def create(title, goal, user_id="", profile="worker", agent_id="",
           skill_ids=None, space_id="", kb_ids=None, connector_id="",
           trigger_id="", approval_mode="auto", origin="manual",
           origin_ref="", mode="craft", model="", file_ids=None,
           project_id="", workspace="", tenant_id="t_default"):
    ticket_id = services.uid("tk_")
    now = services.now()
    db.x("INSERT INTO orch_tickets(id,title,goal,tenant_id,user_id,status,profile,"
         "agent_id,skill_ids,space_id,kb_ids,file_ids,project_id,workspace,"
         "connector_id,trigger_id,approval_mode,mode,model,origin,origin_ref,"
         "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
         (ticket_id, (title or goal or "未命名任务")[:160], goal or "",
          tenant_id or "t_default", user_id or "", "queued", profile or "worker", agent_id or "",
          services.jdump(skill_ids or []), space_id or "",
          services.jdump(kb_ids or []), services.jdump(file_ids or []),
          project_id or "", workspace or "", connector_id or "",
          trigger_id or "", approval_mode or "auto", mode or "craft",
          model or "", origin or "manual", origin_ref or "", now, now))
    event(ticket_id, "ticket/created",
          {"title": title, "profile": profile, "origin": origin})
    return get(ticket_id)


def get(ticket_id, tenant_id=""):
    if tenant_id:
        return _decode(db.one("SELECT * FROM orch_tickets WHERE id=? AND "
                              "tenant_id=?", (ticket_id, tenant_id)))
    return _decode(db.one("SELECT * FROM orch_tickets WHERE id=?",
                          (ticket_id,)))


def list_tickets(status="", limit=50, project_id="", tenant_id=""):
    sql = "SELECT * FROM orch_tickets WHERE 1=1 "
    args = []
    if tenant_id:
        sql += "AND tenant_id=? "
        args.append(tenant_id)
    if project_id:
        sql += "AND project_id=? "
        args.append(project_id)
    if status in BOARD:
        states = BOARD[status]
        sql += "AND status IN (%s) " % ",".join("?" * len(states))
        args.extend(states)
    elif status:
        sql += "AND status=? "
        args.append(status)
    sql += "ORDER BY updated_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    return [_decode(r) for r in db.q(sql, tuple(args))]


def update(ticket_id, **fields):
    allowed = {"status", "progress", "output", "error", "session_id", "user_id",
               "mode", "model", "file_ids", "project_id", "pending_reply", "workspace",
               "tokens_in", "tokens_out", "ms", "attempts", "started_at",
               "finished_at", "title", "approval_mode", "skill_ids",
               "agent_id", "connector_id", "profile", "space_id", "kb_ids"}
    sets, args = [], []
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key in ("skill_ids", "kb_ids", "file_ids"):
            value = services.jdump(value or [])
        sets.append(f"{key}=?")
        args.append(value)
    if not sets:
        return get(ticket_id)
    sets.append("updated_at=?")
    args.append(services.now())
    args.append(ticket_id)
    db.x(f"UPDATE orch_tickets SET {', '.join(sets)} WHERE id=?", tuple(args))
    return get(ticket_id)


def set_status(ticket_id, status, **fields):
    row = update(ticket_id, status=status, **fields)
    event(ticket_id, "ticket/" + status, {"status": status})
    return row


def event(ticket_id, type_, payload=None):
    db.x("INSERT INTO orch_events(id,ticket_id,type,payload,created_at) "
         "VALUES(?,?,?,?,?)",
         (services.uid("oe_"), ticket_id, type_,
          services.jdump(payload or {}), services.now()))
    row = db.one("SELECT project_id,user_id,title FROM orch_tickets "
                 "WHERE id=?", (ticket_id,))
    if row and row.get("project_id"):
        from . import projects
        projects.log(row["project_id"], row.get("user_id") or "",
                     "ticket/" + type_, {"ticket_id": ticket_id,
                                         "title": row.get("title") or "",
                                         **(payload or {})})


def events(ticket_id, limit=200):
    rows = db.q("SELECT * FROM orch_events WHERE ticket_id=? "
                "ORDER BY created_at DESC LIMIT ?", (ticket_id, int(limit)))
    for row in rows:
        row["payload"] = services.jload(row.get("payload"), {})
    return list(reversed(rows))


def create_project(name, description=""):
    project_id = services.uid("pj_")
    db.x("INSERT INTO orch_projects(id,name,description,created_at) "
         "VALUES(?,?,?,?)",
         (project_id, (name or "未命名项目")[:120], description or "",
          services.now()))
    return get_project(project_id)


def get_project(project_id):
    return db.one("SELECT * FROM orch_projects WHERE id=?", (project_id,))


def list_projects():
    rows = db.q("SELECT * FROM orch_projects ORDER BY created_at DESC")
    for row in rows:
        row["ticket_count"] = db.one(
            "SELECT COUNT(*) c FROM orch_tickets WHERE project_id=?",
            (row["id"],))["c"]
        row["open_count"] = db.one(
            "SELECT COUNT(*) c FROM orch_tickets WHERE project_id=? AND "
            "status IN ('queued','working','waiting','review')",
            (row["id"],))["c"]
    return rows


def delete_project(project_id):
    db.x("UPDATE orch_tickets SET project_id='' WHERE project_id=?",
         (project_id,))
    db.x("DELETE FROM orch_projects WHERE id=?", (project_id,))


def counts(project_id=""):
    sql = "SELECT status, COUNT(*) c FROM orch_tickets"
    args = ()
    if project_id:
        sql += " WHERE project_id=?"
        args = (project_id,)
    rows = db.q(sql + " GROUP BY status", args)
    out = {r["status"]: r["c"] for r in rows}
    out["total"] = sum(out.values())
    return out