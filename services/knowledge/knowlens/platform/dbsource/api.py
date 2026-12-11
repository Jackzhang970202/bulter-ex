# -*- coding: utf-8 -*-
"""HTTP API for database sources and database question answering."""
from __future__ import annotations

import json
import os
import queue
import re
import threading

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from ... import db
from .. import auth, services
from . import ask as db_ask, guard, introspect, registry

router = APIRouter(prefix="/api/platform/db", tags=["platform-db"])


def _is_desktop(request: Request) -> bool:
    return (
        os.environ.get("KNOWLENS_DESKTOP") == "1"
        or request.headers.get("x-knowlens-desktop") == "1"
    )


def _current_user(request: Request) -> dict:
    if _is_desktop(request):
        return {"id": "desktop", "role": "admin", "tenant_id": "t_default"}
    return auth.current_user(request)


def _require(request: Request, role: str = "editor") -> dict:
    if _is_desktop(request):
        return {"id": "desktop", "role": "admin", "tenant_id": "t_default"}
    return auth.require(request, role)


def _source_or_404(source_id: str) -> dict:
    source = registry.get_source(source_id)
    if not source:
        raise HTTPException(404, "数据源不存在")
    return source


def _detail(exc: Exception) -> str:
    text = str(exc)
    text = re.sub(r"(password\s*=\s*)[^\s,;]+", r"\1***", text, flags=re.I)
    return text[:500] or type(exc).__name__


def _events(events: queue.Queue):
    yield "data: " + json.dumps({"type": "start"}, ensure_ascii=False) + "\n\n"
    while True:
        item = events.get()
        yield "data: " + json.dumps(item, ensure_ascii=False, default=str) + "\n\n"
        if item.get("type") == "done":
            break


@router.get("/health")
def health():
    return {"enabled": True}


@router.get("/sources")
def list_sources(request: Request):
    _current_user(request)
    return {"items": registry.list_sources()}


@router.post("/sources")
def create_source(request: Request, payload: dict = Body(default={})):
    user = _require(request, "editor")
    try:
        source = registry.create_source(payload, owner_id=user.get("id") or "")
    except Exception as exc:
        raise HTTPException(400, _detail(exc))
    return {"ok": True, "source": source}


@router.get("/sources/{source_id}")
def get_source(source_id: str, request: Request):
    _current_user(request)
    source = registry.get_public(source_id)
    if not source:
        raise HTTPException(404, "数据源不存在")
    return {"source": source}


@router.put("/sources/{source_id}")
def update_source(source_id: str, request: Request,
                  payload: dict = Body(default={})):
    _require(request, "editor")
    try:
        source = registry.update_source(source_id, payload)
    except Exception as exc:
        raise HTTPException(400, _detail(exc))
    return {"ok": True, "source": source}


@router.delete("/sources/{source_id}")
def delete_source(source_id: str, request: Request):
    _require(request, "editor")
    if not registry.delete_source(source_id):
        raise HTTPException(404, "数据源不存在")
    return {"ok": True}


@router.post("/test")
def test_config(request: Request, payload: dict = Body(default={})):
    _require(request, "editor")
    try:
        result = registry.test_config(payload)
    except Exception as exc:
        raise HTTPException(400, _detail(exc))
    return {"ok": True, **result}


@router.post("/sources/{source_id}/test")
def test_source(source_id: str, request: Request):
    _require(request, "editor")
    _source_or_404(source_id)
    try:
        result = registry.test_source(source_id)
    except Exception as exc:
        raise HTTPException(400, _detail(exc))
    return {"ok": True, **result}


@router.post("/sources/{source_id}/introspect")
def introspect_source(source_id: str, request: Request):
    _require(request, "editor")
    _source_or_404(source_id)
    events = queue.Queue()

    def worker():
        try:
            result = introspect.introspect_source(
                source_id,
                lambda name, detail="": events.put(
                    {"type": "stage", "name": name, "detail": detail}),
            )
            events.put({"type": "result", **result})
        except Exception as exc:
            events.put({"type": "error", "message": _detail(exc),
                        "code": getattr(exc, "code", "INTROSPECT_FAILED")})
        finally:
            events.put({"type": "done"})

    threading.Thread(target=worker, daemon=True).start()
    return StreamingResponse(
        _events(events), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sources/{source_id}/schema")
def get_schema(source_id: str, request: Request, summary: int = 0):
    _current_user(request)
    _source_or_404(source_id)
    data = introspect.load_schema(source_id)
    if not data:
        raise HTTPException(404, "尚未抓取元数据")
    if summary:
        return {
            "source_id": source_id,
            "captured_at": data.get("captured_at"),
            "tables": [
                {
                    "schema": table.get("schema"),
                    "name": table.get("name"),
                    "comment": table.get("comment"),
                    "kind": table.get("kind"),
                    "columns": [c.get("name") for c in table.get("columns") or []],
                }
                for table in data.get("tables") or []
            ],
        }
    return data


@router.get("/sources/{source_id}/tables/{table}/preview")
def preview_table(source_id: str, table: str, request: Request, limit: int = 20):
    _current_user(request)
    _source_or_404(source_id)
    try:
        return {"ok": True, **introspect.preview(source_id, table, limit)}
    except Exception as exc:
        raise HTTPException(400, _detail(exc))


@router.post("/sources/{source_id}/query")
def run_query(source_id: str, request: Request, payload: dict = Body(default={})):
    user = _require(request, "editor")
    source = _source_or_404(source_id)
    schema = introspect.load_schema(source_id)
    if not schema or not schema.get("tables"):
        raise HTTPException(400, "请先抓取表结构（元数据）")
    sql = str(payload.get("sql") or "").strip()
    if not sql:
        raise HTTPException(400, "sql 不能为空")
    max_rows = int((source.get("options") or {}).get("max_rows") or 200)
    try:
        checked = guard.validate_sql(sql, source["dialect"], schema,
                                     max_rows=max_rows)
        connector = registry.connector_for(source)
        result = connector.query(checked["sql"], max_rows=max_rows,
                                 timeout_ms=int((source.get("options") or {}).get("timeout_ms") or 30_000))
    except guard.SqlRejected as exc:
        _audit(source_id, user.get("id") or "", "", sql, "rejected", 0, 0, exc.message)
        raise HTTPException(400, exc.message)
    except Exception as exc:
        _audit(source_id, user.get("id") or "", "", sql, "error", 0, 0, _detail(exc))
        raise HTTPException(400, _detail(exc))
    _audit(source_id, user.get("id") or "", "", sql, "ok",
           result.get("row_count") or 0, result.get("ms") or 0)
    return {"ok": True, "sql": sql, "result": result,
            "tables": checked.get("tables") or []}


@router.post("/sources/{source_id}/ask")
def ask_source(source_id: str, request: Request, payload: dict = Body(default={})):
    user = _current_user(request)
    _source_or_404(source_id)
    question = str(payload.get("question") or "").strip()
    if not question:
        raise HTTPException(400, "question 不能为空")
    history = payload.get("history") or []
    kb_ids = payload.get("kb_ids") or []
    last_sql = str(payload.get("last_sql") or "")
    events = queue.Queue()

    def stage(name, detail=""):
        events.put({"type": "stage", "name": name, "detail": detail})

    def worker():
        try:
            result = db_ask.ask(
                source_id, question, history=history, on_stage=stage,
                kb_ids=kb_ids, last_sql=last_sql,
                user_id=user.get("id") or "",
            )
            if result.get("ok"):
                events.put({"type": "result", **result})
            else:
                events.put({
                    "type": "error",
                    "message": result.get("error") or "数据库问数失败",
                    "code": result.get("code") or "DB_ASK_FAILED",
                    "sql": result.get("sql") or "",
                })
        except Exception as exc:
            events.put({"type": "error", "message": _detail(exc),
                        "code": "DB_ASK_FAILED"})
        finally:
            events.put({"type": "done"})

    threading.Thread(target=worker, daemon=True).start()
    return StreamingResponse(
        _events(events), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sources/{source_id}/audit")
def list_audit(source_id: str, request: Request, limit: int = 50):
    _current_user(request)
    _source_or_404(source_id)
    limit = max(1, min(int(limit or 50), 200))
    rows = db.q(
        "SELECT id,source_id,user_id,question,sql,status,row_count,ms,error,"
        "created_at FROM pf_db_audit WHERE source_id=? "
        "ORDER BY created_at DESC LIMIT ?",
        (source_id, limit),
    )
    return {"items": rows}


def _audit(source_id: str, user_id: str, question: str, sql: str,
           status: str, row_count: int, ms: int, error: str = ""):
    try:
        db.x(
            "INSERT INTO pf_db_audit(id,source_id,user_id,question,sql,status,"
            "row_count,ms,error,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (services.uid("dba_"), source_id, user_id or "", question[:1000],
             sql[:20_000] if sql else "", status, int(row_count or 0),
             int(ms or 0), (error or "")[:1000], services.now()),
        )
    except Exception:
        pass