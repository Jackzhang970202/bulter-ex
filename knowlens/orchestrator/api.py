# -*- coding: utf-8 -*-
"""HTTP surface for the task center."""
from fastapi import APIRouter, Body, HTTPException, Request

from ..platform import auth, services
from . import (connectors, documents, engine, projects, remote, tickets,
               triggers)

router = APIRouter(prefix="/api/orchestrator", tags=["orchestrator"])


def _require_project(user, project_id, role="viewer"):
    if project_id and not projects.can(project_id, user["id"], role):
        raise HTTPException(403, "没有该项目权限")


@router.get("/tickets")
def list_tickets(request: Request, status: str = "", limit: int = 100,
                 project_id: str = ""):
    user = auth.current_user(request)
    if project_id:
        _require_project(user, project_id, "viewer")
        rows = tickets.list_tickets(status, limit, project_id)
    else:
        member_ids = {p["id"] for p in projects.list_projects(user["id"])}
        rows = [t for t in tickets.list_tickets(status, 200)
                if not t.get("user_id") or t["user_id"] == user["id"] or
                t.get("project_id") in member_ids][:max(1, min(limit, 200))]
    return {"items": rows, "counts": tickets.counts(project_id)}


@router.post("/tickets")
def create_ticket(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    goal = (payload.get("goal") or "").strip()
    if not goal:
        raise HTTPException(400, "任务目标不能为空")
    project_id = payload.get("project_id") or ""
    _require_project(user, project_id, "editor")
    ticket = tickets.create(
        title=payload.get("title") or goal[:60], goal=goal,
        user_id=user["id"], profile=payload.get("profile") or "worker",
        agent_id=payload.get("agent_id") or "",
        skill_ids=payload.get("skill_ids") or [],
        space_id=payload.get("space_id") or "",
        kb_ids=payload.get("kb_ids") or [],
        connector_id=payload.get("connector_id") or "",
        approval_mode=payload.get("approval_mode") or "auto",
        mode=payload.get("mode") or "craft",
        model=payload.get("model") or "",
        file_ids=payload.get("file_ids") or [],
        project_id=project_id,
        workspace=payload.get("workspace") or "",
        origin="manual")
    services.audit(user["id"], "orchestrator.ticket.create", ticket["id"],
                   ticket["title"])
    if payload.get("start", True):
        engine.start_async(ticket["id"])
    return ticket


@router.get("/tickets/{ticket_id}")
def ticket_detail(request: Request, ticket_id: str):
    user = auth.current_user(request)
    _require_ticket(user, ticket_id, "viewer")
    detail = engine.detail(ticket_id)
    if not detail:
        raise HTTPException(404, "任务不存在")
    return detail


def _require_ticket(user, ticket_id, role="editor"):
    ticket = tickets.get(ticket_id)
    if not ticket:
        raise HTTPException(404, "任务不存在")
    if ticket.get("project_id"):
        _require_project(user, ticket["project_id"], role)
    return ticket


@router.post("/tickets/{ticket_id}/accept")
def accept_ticket(request: Request, ticket_id: str):
    user = auth.current_user(request)
    if not _require_ticket(user, ticket_id):
        raise HTTPException(404, "任务不存在")
    services.audit(user["id"], "orchestrator.ticket.accept", ticket_id, "")
    return engine.accept(ticket_id)


@router.post("/tickets/{ticket_id}/retry")
def retry_ticket(request: Request, ticket_id: str):
    user = auth.current_user(request)
    if not _require_ticket(user, ticket_id):
        raise HTTPException(404, "任务不存在")
    services.audit(user["id"], "orchestrator.ticket.retry", ticket_id, "")
    return engine.retry(ticket_id)


@router.post("/tickets/{ticket_id}/stop")
def stop_ticket(request: Request, ticket_id: str):
    user = auth.current_user(request)
    if not _require_ticket(user, ticket_id):
        raise HTTPException(404, "任务不存在")
    services.audit(user["id"], "orchestrator.ticket.stop", ticket_id, "")
    return engine.stop(ticket_id)


@router.post("/tickets/{ticket_id}/reply")
def reply_ticket(request: Request, ticket_id: str,
                 payload: dict = Body(default={})):
    user = auth.current_user(request)
    message = (payload.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "回复内容不能为空")
    if not _require_ticket(user, ticket_id):
        raise HTTPException(404, "任务不存在")
    services.audit(user["id"], "orchestrator.ticket.reply", ticket_id,
                   message[:200])
    return engine.reply(ticket_id, message)


@router.get("/projects")
def list_projects(request: Request):
    user = auth.current_user(request)
    return {"items": projects.list_projects(user["id"])}


@router.post("/projects")
def create_project(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "项目名称不能为空")
    row = projects.create(name, payload.get("description") or "", user["id"])
    services.audit(user["id"], "orchestrator.project.create", row["id"], name)
    return row


@router.get("/projects/{project_id}")
def project_detail(request: Request, project_id: str):
    user = auth.current_user(request)
    _require_project(user, project_id, "viewer")
    row = projects.get(project_id)
    if not row:
        raise HTTPException(404, "项目不存在")
    return {"project": row, "members": projects.members(project_id),
            "activity": projects.activity(project_id),
            "my_role": projects.role_of(project_id, user["id"])}


@router.delete("/projects/{project_id}")
def delete_project(request: Request, project_id: str):
    user = auth.current_user(request)
    if not projects.get(project_id):
        raise HTTPException(404, "项目不存在")
    _require_project(user, project_id, "owner")
    projects.delete(project_id)
    services.audit(user["id"], "orchestrator.project.delete", project_id, "")
    return {"ok": True}


@router.post("/projects/{project_id}/members")
def add_project_member(request: Request, project_id: str,
                       payload: dict = Body(default={})):
    user = auth.current_user(request)
    _require_project(user, project_id, "owner")
    try:
        rows = projects.add_member(project_id, payload.get("user_id") or "",
                                   payload.get("role") or "editor",
                                   user["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    services.audit(user["id"], "orchestrator.project.member.add", project_id,
                   payload.get("user_id") or "")
    return {"items": rows}


@router.patch("/projects/{project_id}/members/{member_id}")
def update_project_member(request: Request, project_id: str, member_id: str,
                          payload: dict = Body(default={})):
    user = auth.current_user(request)
    _require_project(user, project_id, "owner")
    try:
        rows = projects.update_member(project_id, member_id,
                                      payload.get("role") or "editor",
                                      user["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"items": rows}


@router.delete("/projects/{project_id}/members/{member_id}")
def remove_project_member(request: Request, project_id: str, member_id: str):
    user = auth.current_user(request)
    _require_project(user, project_id, "owner")
    try:
        rows = projects.remove_member(project_id, member_id, user["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    services.audit(user["id"], "orchestrator.project.member.remove",
                   project_id, member_id)
    return {"items": rows}


@router.get("/projects/{project_id}/activity")
def project_activity(request: Request, project_id: str, limit: int = 100):
    user = auth.current_user(request)
    _require_project(user, project_id, "viewer")
    return {"items": projects.activity(project_id, limit)}


@router.get("/triggers")
def list_triggers(request: Request):
    auth.current_user(request)
    return {"items": triggers.list_triggers()}


@router.post("/triggers")
def create_trigger(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    kind = payload.get("kind") or "schedule"
    run_at = (payload.get("run_at") or "").strip()
    cron = (payload.get("cron") or "").strip()
    if kind == "schedule" and not cron:
        raise HTTPException(400, "cron 不能为空")
    if kind == "once" and not run_at:
        raise HTTPException(400, "单次任务需要 run_at")
    try:
        row = triggers.create(
            name=payload.get("name") or "定时任务",
            cron=cron, title=payload.get("title") or "",
            goal=payload.get("goal") or "", profile=payload.get("profile") or
            "worker", agent_id=payload.get("agent_id") or "",
            skill_ids=payload.get("skill_ids") or [],
            space_id=payload.get("space_id") or "",
            kb_ids=payload.get("kb_ids") or [],
            connector_id=payload.get("connector_id") or "",
            approval_mode=payload.get("approval_mode") or "auto",
            enabled=payload.get("enabled", True),
            mode=payload.get("mode") or "craft",
            model=payload.get("model") or "",
            kind=kind, run_at=run_at)
    except ValueError as exc:
        raise HTTPException(400, f"cron 无效: {exc}")
    services.audit(user["id"], "orchestrator.trigger.create", row["id"],
                   row["name"])
    return row


@router.patch("/triggers/{trigger_id}")
def update_trigger(request: Request, trigger_id: str,
                   payload: dict = Body(default={})):
    auth.current_user(request)
    row = triggers.update(trigger_id, **payload)
    if not row:
        raise HTTPException(404, "触发器不存在")
    return row


@router.delete("/triggers/{trigger_id}")
def delete_trigger(request: Request, trigger_id: str):
    user = auth.current_user(request)
    triggers.delete(trigger_id)
    services.audit(user["id"], "orchestrator.trigger.delete", trigger_id, "")
    return {"ok": True}


@router.get("/triggers/{trigger_id}/runs")
def trigger_runs(request: Request, trigger_id: str, limit: int = 50):
    auth.current_user(request)
    if not triggers.get(trigger_id):
        raise HTTPException(404, "触发器不存在")
    rows = [t for t in tickets.list_tickets(limit=200)
            if t.get("trigger_id") == trigger_id][:max(1, min(limit, 100))]
    return {"items": rows}


@router.post("/triggers/{trigger_id}/run")
def run_trigger(request: Request, trigger_id: str):
    user = auth.current_user(request)
    ticket = triggers.run_now(trigger_id)
    if not ticket:
        raise HTTPException(404, "触发器不存在")
    services.audit(user["id"], "orchestrator.trigger.run", trigger_id,
                   ticket["id"])
    return ticket


@router.get("/connectors")
def list_connectors(request: Request):
    auth.current_user(request)
    return {"items": connectors.list_connectors()}


@router.post("/connectors")
def create_connector(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    kind = payload.get("kind") or "webhook"
    doc_kinds = ("tencent_docs", "ima", "lexiang")
    if kind not in ("webhook", "inapp", "wecom", "slack") + doc_kinds:
        raise HTTPException(400, "不支持的连接器类型")
    config = payload.get("config") or {}
    if kind in doc_kinds and not (config.get("list_url") or
                                  config.get("base_url")):
        raise HTTPException(400, "文档源需要 list_url 或 base_url")
    if kind not in ("inapp",) + doc_kinds and not config.get("url"):
        raise HTTPException(400, "webhook 需要 url")
    row = connectors.create(payload.get("name") or kind, kind,
                            payload.get("config") or {},
                            payload.get("enabled", True))
    services.audit(user["id"], "orchestrator.connector.create", row["id"],
                   row["name"])
    return row


@router.delete("/connectors/{connector_id}")
def delete_connector(request: Request, connector_id: str):
    user = auth.current_user(request)
    connectors.delete(connector_id)
    services.audit(user["id"], "orchestrator.connector.delete", connector_id,
                   "")
    return {"ok": True}


@router.post("/connectors/{connector_id}/test")
def test_connector(request: Request, connector_id: str):
    user = auth.current_user(request)
    connector = connectors.get(connector_id)
    if not connector:
        raise HTTPException(404, "连接器不存在")
    try:
        result = connectors.test_connector(connector)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    services.audit(user["id"], "orchestrator.connector.test", connector_id, "")
    return result


@router.post("/connectors/{connector_id}/sync")
def sync_connector(request: Request, connector_id: str,
                   payload: dict = Body(default={})):
    user = auth.current_user(request)
    connector = connectors.get(connector_id)
    if not connector:
        raise HTTPException(404, "连接器不存在")
    try:
        result = documents.sync(connector,
                                int(payload.get("limit") or 20),
                                user["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    services.audit(user["id"], "orchestrator.connector.sync", connector_id,
                   str(result.get("total") or 0))
    return result


@router.get("/outbox")
def list_outbox(request: Request, ticket_id: str = "", limit: int = 50):
    auth.current_user(request)
    return {"items": connectors.list_outbox(ticket_id, limit)}


@router.post("/hooks/{token}")
async def webhook(token: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        raise HTTPException(400, "payload 必须是 JSON 对象")
    ticket = triggers.webhook_fire(token, payload)
    if not ticket:
        raise HTTPException(404, "触发器不存在或已停用")
    return {"ticket_id": ticket["id"], "status": ticket["status"]}


@router.get("/remote/channels")
def list_remote_channels(request: Request):
    user = auth.current_user(request)
    return {"items": remote.list_channels(user["id"])}


@router.post("/remote/channels")
def create_remote_channel(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    kind = payload.get("kind") or "generic"
    if kind not in ("wecom", "qq", "generic"):
        raise HTTPException(400, "只支持 wecom / qq / generic")
    row = remote.create_channel(
        payload.get("name") or kind, kind,
        payload.get("reply_url") or "", payload.get("secret") or "",
        user["id"], payload.get("enabled", True))
    services.audit(user["id"], "orchestrator.remote.create", row["id"],
                   row["name"])
    return row


@router.delete("/remote/channels/{channel_id}")
def delete_remote_channel(request: Request, channel_id: str):
    user = auth.current_user(request)
    row = remote.get_channel(channel_id)
    if not row or (row["owner_id"] != user["id"] and user["role"] != "admin"):
        raise HTTPException(404, "通道不存在")
    remote.delete_channel(channel_id)
    return {"ok": True}


@router.get("/remote/messages")
def remote_messages(request: Request, channel_id: str = "", limit: int = 100):
    auth.current_user(request)
    return {"items": remote.messages(channel_id, limit)}


@router.post("/remote/hooks/{token}")
async def remote_hook(token: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    signature = request.headers.get("X-KnowLens-Signature", "")
    result = remote.handle(token, payload, signature)
    if result is None:
        raise HTTPException(404, "通道不存在、已停用或签名无效")
    return result


@router.get("/health")
def health(request: Request):
    auth.current_user(request)
    counts = tickets.counts()
    return {
        "tickets": counts,
        "running": len(engine._running),
        "triggers": len(triggers.list_triggers()),
        "connectors": len(connectors.list_connectors()),
        "outbox_failed": len([r for r in connectors.list_outbox(limit=200)
                              if r["status"] == "failed"]),
    }