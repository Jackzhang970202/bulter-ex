# -*- coding: utf-8 -*-
"""Coding command API confined to a granted folder."""
from fastapi import APIRouter, Body, HTTPException, Request

from ..localfiles import service as localfiles_service
from ..platform import auth
from . import (benchmark, dap as dap_service, engine as engine_service,
               index, lsp as lsp_service, patch, pty as pty_service,
               review as review_service, service)

router = APIRouter(prefix="/api/coding", tags=["coding"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.CodingError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/run")
def run_command(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.run, payload.get("grant_id") or "",
                user["id"], payload.get("command") or "",
                payload.get("cwd") or "", payload.get("timeout") or 120)


@router.post("/dap/start")
def dap_start(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return dap_service.start(user["id"], payload.get("grant_id") or "",
                                 payload.get("program") or "",
                                 bool(payload.get("stop_on_entry")))
    except dap_service.DapError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/dap/{session_id}/request")
def dap_request(request: Request, session_id: str,
                payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return dap_service.request(session_id, user["id"],
                                   payload.get("command") or "",
                                   payload.get("arguments") or {})
    except dap_service.DapError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/dap/{session_id}/events")
def dap_events(request: Request, session_id: str, since: int = 0):
    user = auth.current_user(request)
    try:
        return dap_service.events(session_id, user["id"], since)
    except dap_service.DapError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/dap/{session_id}/close")
def dap_close(request: Request, session_id: str):
    user = auth.current_user(request)
    try:
        return dap_service.close(session_id, user["id"])
    except dap_service.DapError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/lsp/start")
def lsp_start(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return lsp_service.start(user["id"], payload.get("grant_id") or "",
                                 payload.get("language") or "",
                                 payload.get("command") or "",
                                 payload.get("args") or [])
    except lsp_service.LspError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/lsp/{session_id}/hover")
def lsp_hover(request: Request, session_id: str,
              payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return lsp_service.hover(session_id, user["id"],
                                 payload.get("path") or "",
                                 payload.get("line") or 0,
                                 payload.get("character") or 0)
    except lsp_service.LspError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/lsp/{session_id}/definition")
def lsp_definition(request: Request, session_id: str,
                   payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return lsp_service.definition(session_id, user["id"],
                                      payload.get("path") or "",
                                      payload.get("line") or 0,
                                      payload.get("character") or 0)
    except lsp_service.LspError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/lsp/{session_id}/close")
def lsp_close(request: Request, session_id: str):
    user = auth.current_user(request)
    try:
        return lsp_service.close(session_id, user["id"])
    except lsp_service.LspError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/pty/start")
def pty_start(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return pty_service.start(user["id"], payload.get("grant_id") or "",
                                 payload.get("cwd") or "",
                                 payload.get("shell") or "")
    except pty_service.PtyError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/pty/{session_id}/read")
def pty_read(request: Request, session_id: str, since: int = 0):
    user = auth.current_user(request)
    try:
        return pty_service.read(session_id, user["id"], since)
    except pty_service.PtyError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/pty/{session_id}/write")
def pty_write(request: Request, session_id: str,
              payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return pty_service.write(session_id, user["id"],
                                 payload.get("data") or "")
    except pty_service.PtyError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/pty/{session_id}/resize")
def pty_resize(request: Request, session_id: str,
               payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return pty_service.resize(session_id, user["id"],
                                  payload.get("cols") or 100,
                                  payload.get("rows") or 30)
    except pty_service.PtyError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/pty/{session_id}/close")
def pty_close(request: Request, session_id: str):
    user = auth.current_user(request)
    try:
        return pty_service.close(session_id, user["id"])
    except pty_service.PtyError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/test")
def run_tests(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.run_tests, payload.get("grant_id") or "", user["id"],
                payload.get("command") or "", payload.get("cwd") or "",
                payload.get("timeout") or 600)


@router.post("/index/build")
def build_index(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return index.build(payload.get("grant_id") or "", user["id"])
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/index/search")
def search_index(request: Request, grant_id: str, q: str, limit: int = 50):
    user = auth.current_user(request)
    try:
        return index.search(grant_id, user["id"], q, limit)
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/index/stats")
def index_stats(request: Request, grant_id: str):
    user = auth.current_user(request)
    try:
        return index.stats(grant_id, user["id"])
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/benchmark")
def run_benchmark(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(benchmark.run_suite, payload.get("grant_id") or "",
                user["id"], payload.get("path") or "benchmarks",
                payload.get("timeout") or 300, bool(payload.get("solve")))


@router.post("/engine/run")
def run_external_engine(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return engine_service.run(
            payload.get("grant_id") or "", user["id"],
            payload.get("engine") or "", payload.get("prompt") or "",
            payload.get("cwd") or "", payload.get("timeout") or 300,
            payload.get("path") or "", payload.get("args") or [])
    except engine_service.EngineError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")
    except localfiles_service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/review")
def review_changes(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(review_service.review, payload.get("grant_id") or "",
                user["id"], payload.get("cwd") or "")


@router.post("/patch")
def apply_patch(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    try:
        return patch.apply_diff(payload.get("grant_id") or "",
                                user["id"], payload.get("diff") or "",
                                bool(payload.get("dry_run")))
    except patch.PatchError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/git")
def git_command(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.git, payload.get("grant_id") or "",
                user["id"], payload.get("args") or ["status"],
                payload.get("cwd") or "", payload.get("timeout") or 60)
