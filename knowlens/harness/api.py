# -*- coding: utf-8 -*-
"""HTTP/SSE surface for the harness."""
import json

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..platform import auth, services
from . import events
from .runtime import get_harness

router = APIRouter(prefix="/api/harness", tags=["harness"])


def _sse(obj):
    return "data: " + json.dumps(obj, ensure_ascii=False, default=str) + "\n\n"


def _event_stream(generator):
    def stream():
        for event in generator:
            yield _sse(event)
            if event.get("type") in (events.DONE, events.ERROR,
                                     events.CANCELLED):
                break
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.get("/tools")
def list_tools(request: Request):
    auth.current_user(request)
    return {"items": get_harness().tools()}


@router.post("/sessions")
def create_session(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    session = get_harness().create(
        kind=payload.get("kind") or "agent",
        ref_id=payload.get("ref_id") or "",
        user_id=user["id"], title=payload.get("title") or "",
        profile=payload.get("profile") or "kb",
        model=payload.get("model") or "",
        meta=payload.get("meta") or {})
    services.audit(user["id"], "harness.session.create", session["id"],
                   session.get("title") or "")
    return session


@router.get("/sessions")
def list_sessions(request: Request, kind: str = "", limit: int = 50):
    user = auth.current_user(request)
    return {"items": get_harness().list(user["id"], kind, limit)}


@router.get("/sessions/{session_id}")
def get_session(request: Request, session_id: str):
    auth.current_user(request)
    row = get_harness().get(session_id)
    if not row:
        raise HTTPException(404, "会话不存在")
    return row


@router.get("/sessions/{session_id}/events")
def session_events(request: Request, session_id: str, after_seq: int = 0,
                   limit: int = 2000):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    return {"items": get_harness().events(session_id, after_seq, limit)}


@router.get("/sessions/{session_id}/export")
def export_session(request: Request, session_id: str):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    return {"format": "jsonl", "content": get_harness().export(session_id)}


@router.post("/sessions/{session_id}/fork")
def fork_session(request: Request, session_id: str,
                 payload: dict = Body(default={})):
    user = auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    row = get_harness().fork(session_id, payload.get("title") or "")
    services.audit(user["id"], "harness.session.fork", session_id,
                   row["id"] if row else "")
    return row


@router.post("/sessions/{session_id}/cancel")
def cancel_session(request: Request, session_id: str):
    user = auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    services.audit(user["id"], "harness.session.cancel", session_id, "")
    return get_harness().cancel(session_id)


@router.get("/sessions/{session_id}/artifacts")
def session_artifacts(request: Request, session_id: str):
    auth.current_user(request)
    return {"items": get_harness().artifacts(session_id)}


@router.get("/artifacts/{artifact_id}")
def artifact_content(request: Request, artifact_id: str):
    auth.current_user(request)
    row = events.get_artifact(artifact_id)
    if not row:
        raise HTTPException(404, "产物不存在")
    content = ""
    try:
        with open(row["path"], "r", encoding="utf-8",
                  errors="replace") as fh:
            content = fh.read(500_000)
    except OSError as exc:
        raise HTTPException(410, f"产物不可读：{exc}")
    return {"id": row["id"], "name": row["name"], "kind": row.get("kind"),
            "bytes": row.get("bytes") or 0, "content": content}


@router.post("/sessions/{session_id}/run")
def run_session(request: Request, session_id: str,
                payload: dict = Body(default={})):
    user = auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    text = (payload.get("message") or payload.get("input") or "").strip()
    if not text:
        raise HTTPException(400, "消息不能为空")
    mode = payload.get("approval_mode") or "auto"
    gen = get_harness().run(session_id, text, approval_mode=mode,
                            max_steps=int(payload.get("max_steps") or 12),
                            temperature=float(payload.get("temperature")
                                              if payload.get("temperature")
                                              is not None else 0.2))
    return _event_stream(gen)


@router.post("/sessions/{session_id}/resume")
def resume_session(request: Request, session_id: str,
                   payload: dict = Body(default={})):
    user = auth.current_user(request)
    session = get_harness().get(session_id)
    if not session:
        raise HTTPException(404, "会话不存在")
    if session["status"] not in ("interrupted", "failed", "cancelled"):
        raise HTTPException(400, "当前状态不需要继续")
    gen = get_harness().resume(
        session_id, approval_mode=payload.get("approval_mode") or "auto",
        max_steps=int(payload.get("max_steps") or 12),
        temperature=float(payload.get("temperature")
                          if payload.get("temperature") is not None else 0.2))
    services.audit(user["id"], "harness.session.resume", session_id, "")
    return _event_stream(gen)


@router.post("/questions/{question_id}")
def answer_question(request: Request, question_id: str,
                    payload: dict = Body(default={})):
    user = auth.current_user(request)
    row = events.answer_question(question_id,
                                 payload.get("answer") or "")
    if not row:
        raise HTTPException(404, "问题不存在")
    services.audit(user["id"], "harness.question.answer", question_id,
                   row.get("status") or "")
    return row


@router.post("/approvals/{approval_id}")
def decide_approval(request: Request, approval_id: str,
                    payload: dict = Body(default={})):
    user = auth.current_user(request)
    row = get_harness().approve(approval_id,
                                bool(payload.get("approved")), user["id"])
    if not row:
        raise HTTPException(404, "审批不存在")
    services.audit(user["id"], "harness.approval", approval_id,
                   row.get("status") or "")
    return row