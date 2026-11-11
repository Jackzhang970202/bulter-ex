# -*- coding: utf-8 -*-
"""HTTP/SSE surface for the harness."""
import json
import mimetypes
import os

from fastapi import (APIRouter, Body, File, Form, HTTPException, Request,
                     UploadFile)
from fastapi.responses import FileResponse, StreamingResponse

from ..platform import auth, services
from . import events
from . import tools as htools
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


def _preview_file(path, kind="", limit=20000):
    ext = os.path.splitext(path)[1].lower()
    text = ""
    try:
        if ext in (".docx",):
            from docx import Document
            doc = Document(path)
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables[:5]:
                for row in table.rows[:20]:
                    parts.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(parts)
        elif ext in (".xlsx", ".xlsm"):
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            parts = []
            for sheet in wb.worksheets[:3]:
                parts.append(f"[{sheet.title}]")
                for row in sheet.iter_rows(max_row=30, values_only=True):
                    parts.append(" | ".join("" if v is None else str(v)
                                            for v in row))
            text = "\n".join(parts)
        elif ext in (".pptx",):
            from pptx import Presentation
            prs = Presentation(path)
            parts = []
            for idx, slide in enumerate(prs.slides[:20], 1):
                parts.append(f"[第 {idx} 页]")
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        parts.append(shape.text)
            text = "\n".join(parts)
        elif ext in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".zip"):
            text = "（二进制文件，请下载后查看）"
        else:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read(limit + 1)
    except Exception as exc:
        text = f"（无法预览：{type(exc).__name__}: {exc}）"
    truncated = len(text) > limit
    return {"preview": text[:limit], "truncated": truncated,
            "bytes": os.path.getsize(path) if os.path.isfile(path) else 0}


@router.get("/artifacts")
def all_artifacts(request: Request, limit: int = 200):
    auth.current_user(request)
    return {"items": events.list_all_artifacts(limit)}


@router.get("/artifacts/{artifact_id}/preview")
def preview_artifact(request: Request, artifact_id: str):
    auth.current_user(request)
    row = events.get_artifact(artifact_id)
    if not row:
        raise HTTPException(404, "产物不存在")
    path = row.get("path") or ""
    if not path or not os.path.isfile(path):
        raise HTTPException(410, "产物文件不存在")
    data = _preview_file(path, row.get("kind"))
    return {"id": row["id"], "name": row["name"], "kind": row.get("kind"),
            "download": f"/api/harness/artifacts/{row['id']}/download",
            **data}


@router.get("/sessions/{session_id}/workspace/preview")
def preview_workspace_file(request: Request, session_id: str,
                           path: str = ""):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    try:
        full = htools._safe_path(session_id, path)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not os.path.isfile(full):
        raise HTTPException(404, "文件不存在")
    data = _preview_file(full)
    return {"path": path, "name": os.path.basename(full),
            "kind": os.path.splitext(full)[1].lstrip("."),
            "download": f"/api/harness/sessions/{session_id}/workspace/file"
                        f"?path={path}",
            **data}


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(request: Request, artifact_id: str, inline: bool = False):
    auth.current_user(request)
    row = events.get_artifact(artifact_id)
    if not row:
        raise HTTPException(404, "产物不存在")
    path = row.get("path") or ""
    if not path or not os.path.isfile(path):
        raise HTTPException(410, "产物文件不存在")
    media, _ = mimetypes.guess_type(path)
    return FileResponse(path, media_type=media or "application/octet-stream",
                        filename=None if inline else (row.get("name")
                                                      or os.path.basename(path)))


def _workspace_dir(name):
    safe = "".join(c for c in str(name or "")
                   if c.isalnum() or c in "-_ ").strip()
    if not safe:
        raise HTTPException(400, "工作区名称无效")
    root = os.path.abspath(os.path.join(htools.WORKSPACE_DIR, safe))
    if not root.startswith(os.path.abspath(htools.WORKSPACE_DIR) + os.sep):
        raise HTTPException(400, "工作区名称无效")
    return safe, root


@router.get("/workspaces")
def list_workspaces(request: Request):
    auth.current_user(request)
    base = htools.WORKSPACE_DIR
    os.makedirs(base, exist_ok=True)
    items = []
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if not os.path.isdir(path):
            continue
        files = htools._list_files(path, "**/*", limit=500)
        size = 0
        for rel in files:
            try:
                size += os.path.getsize(os.path.join(path, rel))
            except OSError:
                pass
        items.append({"name": name, "files": len(files), "bytes": size})
    return {"items": items}


@router.post("/workspaces")
def create_workspace(request: Request, payload: dict = Body(default={})):
    auth.current_user(request)
    name, path = _workspace_dir(payload.get("name") or "")
    os.makedirs(path, exist_ok=True)
    return {"name": name, "path": path}


@router.get("/workspaces/{name}/files")
def workspace_files(request: Request, name: str):
    auth.current_user(request)
    safe, path = _workspace_dir(name)
    files = []
    for rel in htools._list_files(path, "**/*", limit=500):
        try:
            size = os.path.getsize(os.path.join(path, rel))
        except OSError:
            size = 0
        files.append({"path": rel, "bytes": size})
    return {"name": safe, "items": files}


@router.post("/workspaces/{name}/upload")
async def upload_workspace_files(request: Request, name: str,
                                 files: list[UploadFile] = File(...),
                                 paths: list[str] = Form(default=[])):
    auth.current_user(request)
    safe, root = _workspace_dir(name)
    saved = []
    for index, upload in enumerate(files[:50]):
        relative = paths[index] if index < len(paths) and paths[index] else \
            upload.filename or f"file-{index}"
        relative = relative.replace("\\", "/").lstrip("/")
        target = os.path.abspath(os.path.join(root, relative))
        if not target.startswith(root + os.sep):
            saved.append({"name": upload.filename, "error": "路径越界"})
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        data = await upload.read(20 * 1024 * 1024)
        with open(target, "wb") as fh:
            fh.write(data)
        saved.append({"name": relative, "bytes": len(data)})
    return {"name": safe, "items": saved}


@router.get("/sessions/{session_id}/changes")
def session_changes(request: Request, session_id: str, limit: int = 100):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    return {"items": events.change_list(session_id, limit)}


@router.get("/sessions/{session_id}/workspace")
def session_workspace(request: Request, session_id: str):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    root = htools.workspace(session_id)
    files = []
    for path in htools._list_files(root, "**/*", limit=300):
        full = os.path.join(root, path)
        try:
            size = os.path.getsize(full)
        except OSError:
            size = 0
        files.append({"path": path, "bytes": size})
    return {"items": files}


@router.get("/sessions/{session_id}/workspace/file")
def workspace_file(request: Request, session_id: str, path: str = "",
                   inline: bool = False):
    auth.current_user(request)
    if not get_harness().get(session_id):
        raise HTTPException(404, "会话不存在")
    try:
        full = htools._safe_path(session_id, path)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not os.path.isfile(full):
        raise HTTPException(404, "文件不存在")
    media, _ = mimetypes.guess_type(full)
    return FileResponse(full, media_type=media or "application/octet-stream",
                        filename=None if inline else os.path.basename(full))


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