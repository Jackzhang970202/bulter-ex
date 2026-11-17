# -*- coding: utf-8 -*-
"""Lightweight metrics endpoint (Prometheus text + JSON summary)."""
import io
import json
import os
import platform
import sys
import time
import zipfile

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response

from .. import config, db

router = APIRouter(prefix="/api/observability", tags=["observability"])


def _query(sql, args=()):
    try:
        return db.q(sql, args)
    except Exception:
        return []


def _one(sql, args=()):
    rows = _query(sql, args)
    return rows[0] if rows else {}


def _authorized(request: Request):
    token = os.environ.get("KNOWLENS_METRICS_TOKEN")
    if token:
        supplied = request.headers.get("X-Metrics-Token") or request.query_params.get("token")
        return supplied == token
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost", "testclient")


def summary():
    tasks = {r["status"]: r["c"] for r in _query(
        "SELECT status,COUNT(*) c FROM orch_tickets GROUP BY status")}
    jobs = {r["status"]: r["c"] for r in _query(
        "SELECT status,COUNT(*) c FROM jobs GROUP BY status")}
    approvals = {r["status"]: r["c"] for r in _query(
        "SELECT status,COUNT(*) c FROM harness_approvals GROUP BY status")}
    usage = _one("SELECT COUNT(*) calls,COALESCE(SUM(in_tokens),0) in_tokens,"
                 "COALESCE(SUM(out_tokens),0) out_tokens,"
                 "COALESCE(SUM(cost),0) cost FROM llm_usage")
    tickets = _one("SELECT COUNT(*) c,COALESCE(AVG(ms),0) avg_ms,"
                   "COALESCE(MAX(ms),0) max_ms FROM orch_tickets WHERE ms>0")
    return {
        "tasks": tasks, "jobs": jobs, "approvals": approvals,
        "llm": usage, "latency": tickets,
        "local_grants": _one("SELECT COUNT(*) c FROM local_grants") or {"c": 0},
        "office_documents": _one("SELECT COUNT(*) c FROM office_documents") or {"c": 0},
    }


def prometheus(data):
    lines = [
        "# HELP knowlens_tasks_total Tasks by status",
        "# TYPE knowlens_tasks_total gauge",
    ]
    for status, count in sorted((data.get("tasks") or {}).items()):
        lines.append(f'knowlens_tasks_total{{status="{status}"}} {count}')
    lines += ["# HELP knowlens_jobs_total Jobs by status",
              "# TYPE knowlens_jobs_total gauge"]
    for status, count in sorted((data.get("jobs") or {}).items()):
        lines.append(f'knowlens_jobs_total{{status="{status}"}} {count}')
    lines += ["# HELP knowlens_approvals_total Approvals by status",
              "# TYPE knowlens_approvals_total gauge"]
    for status, count in sorted((data.get("approvals") or {}).items()):
        lines.append(f'knowlens_approvals_total{{status="{status}"}} {count}')
    llm = data.get("llm") or {}
    lines += [
        "# HELP knowlens_llm_tokens_total LLM tokens",
        "# TYPE knowlens_llm_tokens_total counter",
        f'knowlens_llm_tokens_total{{direction="in"}} {llm.get("in_tokens") or 0}',
        f'knowlens_llm_tokens_total{{direction="out"}} {llm.get("out_tokens") or 0}',
        "# HELP knowlens_llm_cost_total LLM cost (USD)",
        "# TYPE knowlens_llm_cost_total counter",
        f'knowlens_llm_cost_total {llm.get("cost") or 0}',
        "# HELP knowlens_office_documents Office documents tracked",
        "# TYPE knowlens_office_documents gauge",
        f'knowlens_office_documents {(data.get("office_documents") or {}).get("c", 0)}',
        "# HELP knowlens_local_grants Local folder grants",
        "# TYPE knowlens_local_grants gauge",
        f'knowlens_local_grants {(data.get("local_grants") or {}).get("c", 0)}',
    ]
    latency = data.get("latency") or {}
    lines += ["# HELP knowlens_task_duration_ms Task duration",
              "# TYPE knowlens_task_duration_ms gauge",
              f'knowlens_task_duration_ms{{stat="avg"}} {latency.get("avg_ms") or 0}',
              f'knowlens_task_duration_ms{{stat="max"}} {latency.get("max_ms") or 0}']
    return "\n".join(lines) + "\n"


@router.get("/summary")
def get_summary(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    return summary()


@router.get("/metrics")
def get_metrics(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    return PlainTextResponse(prometheus(summary()),
                             media_type="text/plain; version=0.0.4")


def _trace_summary(row):
    usage = _one("SELECT COUNT(*) calls,COALESCE(SUM(in_tokens),0) in_tokens,"
                 "COALESCE(SUM(out_tokens),0) out_tokens,"
                 "COALESCE(SUM(cost),0) cost FROM llm_usage WHERE task_id=?",
                 (row["id"],))
    events = _one("SELECT COUNT(*) c,COALESCE(MAX(seq),0) last_seq "
                  "FROM harness_events WHERE session_id=?", (row["id"],))
    tools = _one("SELECT COUNT(*) c FROM harness_events WHERE session_id=? "
                 "AND type='tool_call'", (row["id"],))
    return {"session_id": row["id"], "kind": row.get("kind"),
            "title": row.get("title"), "status": row.get("status"),
            "user_id": row.get("user_id"), "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"), "events": events.get("c", 0),
            "last_seq": events.get("last_seq", 0),
            "tool_calls": tools.get("c", 0), "llm": usage}


@router.get("/traces")
def list_traces(request: Request, limit: int = 50):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    rows = _query("SELECT * FROM harness_sessions "
                  "ORDER BY updated_at DESC LIMIT ?", (max(1, min(limit, 200)),))
    return {"items": [_trace_summary(row) for row in rows]}


@router.get("/traces/{session_id}")
def get_trace(request: Request, session_id: str):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    session = _one("SELECT * FROM harness_sessions WHERE id=?", (session_id,))
    if not session:
        raise HTTPException(404, "trace 不存在")
    rows = _query("SELECT seq,turn,step,type,payload,created_at "
                  "FROM harness_events WHERE session_id=? "
                  "ORDER BY seq LIMIT 2000", (session_id,))
    events = []
    for row in rows:
        item = dict(row)
        item["payload"] = str(item.get("payload") or "")[:800]
        events.append(item)
    approvals = _query("SELECT id,step,turn,tool,risk,status,created_at,"
                       "decided_at FROM harness_approvals WHERE session_id=? "
                       "ORDER BY created_at", (session_id,))
    usage = _query("SELECT model,in_tokens,out_tokens,cost,created_at "
                   "FROM llm_usage WHERE task_id=? ORDER BY created_at",
                   (session_id,))
    return {"summary": _trace_summary(session), "events": events,
            "approvals": approvals, "usage": usage}


_ALERT_SENT = {}


def _push_alert(url, alert):
    import urllib.request
    body = json.dumps({"text": "[KnowLens] " + alert["message"],
                       **alert}, ensure_ascii=False).encode("utf-8")
    try:
        request = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"},
            method="POST")
        urllib.request.urlopen(request, timeout=5).read()
    except Exception:
        pass


def _maybe_push(items):
    url = os.environ.get("KNOWLENS_ALERT_WEBHOOK") or ""
    if not url:
        return
    import threading
    now = time.time()
    for alert in items:
        if alert.get("level") not in ("warning", "critical"):
            continue
        key = alert.get("code") or ""
        if now - _ALERT_SENT.get(key, 0) < 600:
            continue
        _ALERT_SENT[key] = now
        threading.Thread(target=_push_alert, args=(url, alert),
                         daemon=True).start()


def _ensure_silences():
    try:
        db.conn().execute(
            "CREATE TABLE IF NOT EXISTS alert_silences(code TEXT PRIMARY KEY,"
            " until TEXT DEFAULT '', note TEXT DEFAULT '',"
            " created_at TEXT DEFAULT '')")
        db.conn().commit()
    except Exception:
        pass


def _active_silences():
    _ensure_silences()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    rows = _query("SELECT code,until,note FROM alert_silences WHERE until>?",
                  (now,))
    return {row["code"]: row for row in rows}


def alerts():
    items = []
    dead = _one("SELECT COUNT(*) c FROM jobs WHERE status='dead'")
    if int(dead.get("c") or 0):
        items.append({"level": "warning", "code": "JOBS_DEAD",
                      "count": dead["c"], "message": "存在进入死信的任务"})
    stuck = _one("SELECT COUNT(*) c FROM jobs WHERE status='running' AND "
                 "COALESCE(lease_until,'')<>'' AND "
                 "datetime(lease_until) < datetime('now','localtime')")
    if int(stuck.get("c") or 0):
        items.append({"level": "warning", "code": "JOBS_STUCK",
                      "count": stuck["c"], "message": "任务租约心跳超过 5 分钟"})
    pending = _one("SELECT COUNT(*) c FROM harness_approvals WHERE "
                   "status='pending' AND datetime(created_at) < "
                   "datetime('now','localtime','-10 minutes')")
    if int(pending.get("c") or 0):
        items.append({"level": "info", "code": "APPROVAL_WAITING",
                      "count": pending["c"], "message": "审批等待超过 10 分钟"})
    failed = _one("SELECT COUNT(*) c FROM orch_tickets WHERE status='failed' "
                  "AND datetime(updated_at) > datetime('now','localtime','-1 hour')")
    if int(failed.get("c") or 0):
        items.append({"level": "warning", "code": "TASKS_FAILED",
                      "count": failed["c"], "message": "最近 1 小时有失败任务"})
    try:
        from ..gateway import service as gateway_service
        budget = gateway_service.budget_status("t_default")
        if budget.get("exceeded"):
            items.append({"level": "critical", "code": "BUDGET_EXCEEDED",
                          "count": 1,
                          "message": "今日 token 预算已用尽"})
    except Exception:
        pass
    silenced = _active_silences()
    items = [item for item in items if item["code"] not in silenced]
    _maybe_push(items)
    return {"alerts": items, "ok": not any(
        item["level"] in ("warning", "critical") for item in items)}


@router.get("/dashboard")
def dashboard(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    models = _query(
        "SELECT model,COUNT(*) calls,COALESCE(SUM(in_tokens+out_tokens),0) "
        "tokens,COALESCE(SUM(cost),0) cost FROM llm_usage "
        "GROUP BY model ORDER BY cost DESC, tokens DESC LIMIT 10")
    tasks = _query(
        "SELECT task_id,COUNT(*) calls,COALESCE(SUM(in_tokens+out_tokens),0) "
        "tokens,COALESCE(SUM(cost),0) cost FROM llm_usage "
        "WHERE COALESCE(task_id,'')<>'' GROUP BY task_id "
        "ORDER BY cost DESC, tokens DESC LIMIT 10")
    traces = _query("SELECT id,title,status,updated_at FROM harness_sessions "
                    "ORDER BY updated_at DESC LIMIT 8")
    return {"summary": summary(), "alerts": alerts()["alerts"],
            "models": models, "tasks": tasks,
            "traces": traces,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}


@router.post("/alerts/silence")
def silence_alert(request: Request, payload: dict = Body(default={})):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    _ensure_silences()
    code = str(payload.get("code") or "").strip()
    if not code:
        raise HTTPException(400, "请提供告警 code")
    try:
        hours = max(1, min(int(payload.get("hours") or 1), 168))
    except ValueError:
        hours = 1
    until = time.strftime("%Y-%m-%d %H:%M:%S",
                          time.localtime(time.time() + hours * 3600))
    db.x("INSERT INTO alert_silences(code,until,note,created_at) "
         "VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET "
         "until=excluded.until,note=excluded.note,created_at=excluded.created_at",
         (code, until, str(payload.get("note") or "")[:200],
          time.strftime("%Y-%m-%d %H:%M:%S")))
    return {"ok": True, "code": code, "until": until}


@router.delete("/alerts/silence/{code}")
def unsilence_alert(request: Request, code: str):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    db.x("DELETE FROM alert_silences WHERE code=?", (code,))
    return {"ok": True}


@router.get("/alerts")
def get_alerts(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    return alerts()


def _log_tail(path, limit=200):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-limit:])
    except Exception:
        return ""


def diagnostics():
    """Bundle build/runtime facts for support; never includes secrets or file content."""
    log_path = os.path.join(config.DATA, "desktop.log")
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "app": config.APP_NAME, "version": config.VERSION,
        "python": sys.version.split()[0], "platform": platform.platform(),
        "desktop": os.environ.get("KNOWLENS_DESKTOP") == "1",
        "frozen": bool(getattr(sys, "frozen", False)),
        "data_dir": config.DATA,
        "metrics": summary(),
        "recent_log": _log_tail(log_path),
        "notes": "不包含密钥、模型凭据、文档原文或数据库内容。",
    }


@router.get("/diagnostics")
def get_diagnostics(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    return diagnostics()


def _diagnostics_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("diagnostics.json",
                    json.dumps(diagnostics(), ensure_ascii=False, indent=2))
        zf.writestr("README.txt",
                    "KnowLens 诊断包：仅含版本、状态计数与桌面日志，不含密钥/原文。\n")
    return buf.getvalue()


@router.get("/diagnostics/export")
def export_diagnostics(request: Request):
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    name = "knowlens-diagnostics-%s.zip" % time.strftime("%Y%m%d-%H%M%S")
    return Response(_diagnostics_zip(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/diagnostics/upload")
def upload_diagnostics(request: Request):
    """POST the same bundle to the support endpoint configured by the admin."""
    if not _authorized(request):
        raise HTTPException(403, "metrics token required")
    target = (os.environ.get("KNOWLENS_DIAGNOSTICS_UPLOAD_URL") or "").strip()
    if not target:
        raise HTTPException(400, "未配置 KNOWLENS_DIAGNOSTICS_UPLOAD_URL")
    from urllib.parse import urlsplit
    import urllib.request
    parsed = urlsplit(target)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(400, "诊断上传地址必须是 http(s)")
    if parsed.username or parsed.password:
        raise HTTPException(400, "诊断上传地址不能包含用户名或密码")
    headers = {"Content-Type": "application/zip",
               "User-Agent": "KnowLens/" + config.VERSION}
    token = (os.environ.get("KNOWLENS_DIAGNOSTICS_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    payload = _diagnostics_zip()
    req = urllib.request.Request(target, data=payload, headers=headers,
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
            detail = resp.read(2048).decode("utf-8", "replace")
    except Exception as exc:
        raise HTTPException(502, f"诊断上传失败: {exc}")
    return {"ok": True, "status": status, "bytes": len(payload),
            "response": detail[:2000]}
