# -*- coding: utf-8 -*-
"""Projects: task grouping with members, roles and an activity feed."""
from .. import db
from ..platform import services

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}


def create(name, description="", owner_id="u_admin", tenant_id="t_default"):
    project_id = services.uid("pj_")
    db.x("INSERT INTO orch_projects(id,name,description,tenant_id,created_at) "
         "VALUES(?,?,?,?,?)",
         (project_id, (name or "未命名项目")[:120], description or "",
          tenant_id or "t_default", services.now()))
    add_member(project_id, owner_id or "u_admin", "owner")
    log(project_id, owner_id or "u_admin", "project/created",
        {"name": name})
    return get(project_id)


def get(project_id, tenant_id=""):
    if tenant_id:
        return db.one("SELECT * FROM orch_projects WHERE id=? AND tenant_id=?",
                      (project_id, tenant_id))
    return db.one("SELECT * FROM orch_projects WHERE id=?", (project_id,))


def list_projects(user_id="", tenant_id=""):
    if user_id:
        sql = ("SELECT p.*, m.role AS my_role FROM orch_projects p "
               "JOIN orch_project_members m ON m.project_id=p.id "
               "WHERE m.user_id=?")
        args = [user_id]
        if tenant_id:
            sql += " AND p.tenant_id=?"
            args.append(tenant_id)
        sql += " ORDER BY p.created_at DESC"
        rows = db.q(sql, tuple(args))
    else:
        rows = db.q("SELECT p.* FROM orch_projects p "
                    + ("WHERE p.tenant_id=? " if tenant_id else "")
                    + "ORDER BY p.created_at DESC",
                    (tenant_id,) if tenant_id else ())
    for row in rows:
        row["ticket_count"] = db.one(
            "SELECT COUNT(*) c FROM orch_tickets WHERE project_id=?",
            (row["id"],))["c"]
        row["open_count"] = db.one(
            "SELECT COUNT(*) c FROM orch_tickets WHERE project_id=? AND "
            "status IN ('queued','working','waiting','review')",
            (row["id"],))["c"]
        row["member_count"] = db.one(
            "SELECT COUNT(*) c FROM orch_project_members WHERE project_id=?",
            (row["id"],))["c"]
    return rows


def delete(project_id):
    db.x("UPDATE orch_tickets SET project_id='' WHERE project_id=?",
         (project_id,))
    db.x("DELETE FROM orch_project_members WHERE project_id=?", (project_id,))
    db.x("DELETE FROM orch_project_activity WHERE project_id=?", (project_id,))
    db.x("DELETE FROM orch_projects WHERE id=?", (project_id,))


# ────────────────────────── members ──────────────────────────

def members(project_id):
    rows = db.q(
        "SELECT m.*, u.name, u.role AS user_role FROM orch_project_members m "
        "LEFT JOIN pf_users u ON u.id=m.user_id WHERE m.project_id=? "
        "ORDER BY CASE m.role WHEN 'owner' THEN 1 WHEN 'editor' THEN 2 "
        "ELSE 3 END, m.created_at", (project_id,))
    return rows


def add_member(project_id, user_id, role="editor", actor_id=""):
    if role not in ROLE_RANK:
        raise ValueError("角色必须是 owner/editor/viewer")
    if not db.one("SELECT id FROM pf_users WHERE id=?", (user_id,)):
        raise ValueError("用户不存在")
    project = get(project_id)
    tenant = (project or {}).get("tenant_id") or "t_default"
    member = db.one("SELECT id FROM auth_memberships WHERE user_id=? AND "
                    "tenant_id=? AND status='active'", (user_id, tenant))
    if not member:
        raise ValueError("用户不属于该项目所在空间")
    existing = db.one("SELECT * FROM orch_project_members WHERE project_id=? "
                      "AND user_id=?", (project_id, user_id))
    if existing:
        db.x("UPDATE orch_project_members SET role=? WHERE project_id=? "
             "AND user_id=?", (role, project_id, user_id))
    else:
        db.x("INSERT INTO orch_project_members(project_id,user_id,role,"
             "created_at) VALUES(?,?,?,?)",
             (project_id, user_id, role, services.now()))
    log(project_id, actor_id or user_id, "member/added",
        {"role": role, "member": user_id})
    return members(project_id)


def update_member(project_id, user_id, role, actor_id=""):
    if role not in ROLE_RANK:
        raise ValueError("角色必须是 owner/editor/viewer")
    db.x("UPDATE orch_project_members SET role=? WHERE project_id=? "
         "AND user_id=?", (role, project_id, user_id))
    log(project_id, actor_id or user_id, "member/updated",
        {"role": role, "member": user_id})
    return members(project_id)


def remove_member(project_id, user_id, actor_id=""):
    row = db.one("SELECT * FROM orch_project_members WHERE project_id=? "
                 "AND user_id=?", (project_id, user_id))
    if not row:
        return members(project_id)
    if row["role"] == "owner":
        owners = db.one("SELECT COUNT(*) c FROM orch_project_members WHERE "
                        "project_id=? AND role='owner'", (project_id,))["c"]
        if owners <= 1:
            raise ValueError("不能移除最后一个 owner")
    db.x("DELETE FROM orch_project_members WHERE project_id=? AND user_id=?",
         (project_id, user_id))
    log(project_id, actor_id or user_id, "member/removed",
        {"member": user_id})
    return members(project_id)


def role_of(project_id, user_id):
    row = db.one("SELECT role FROM orch_project_members WHERE project_id=? "
                 "AND user_id=?", (project_id, user_id))
    return row["role"] if row else ""


def can(project_id, user_id, minimum="viewer"):
    return ROLE_RANK.get(role_of(project_id, user_id), 0) >= \
        ROLE_RANK.get(minimum, 1)


# ────────────────────────── activity ──────────────────────────

def log(project_id, user_id, type_, payload=None):
    if not project_id:
        return
    db.x("INSERT INTO orch_project_activity(id,project_id,user_id,type,"
         "payload,created_at) VALUES(?,?,?,?,?,?)",
         (services.uid("pa_"), project_id, user_id or "", type_,
          services.jdump(payload or {}), services.now()))


def activity(project_id, limit=100):
    rows = db.q(
        "SELECT a.*, u.name FROM orch_project_activity a LEFT JOIN pf_users u "
        "ON u.id=a.user_id WHERE a.project_id=? ORDER BY a.created_at DESC "
        "LIMIT ?", (project_id, max(1, min(int(limit), 300))))
    for row in rows:
        row["payload"] = services.jload(row.get("payload"), {})
    return rows