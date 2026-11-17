# -*- coding: utf-8 -*-
"""Delivery API: runs, decisions, artifacts and inbox."""
import os

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse

from .. import db
from ..platform import auth, services
from . import engine, graph

router = APIRouter(prefix="/api/delivery", tags=["delivery"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except engine.DeliveryError as exc:
        raise HTTPException(exc.status, exc.message)


def _public_run(row):
    row = dict(row)
    for key in ("flow_snapshot", "workspace", "input"):
        row[key] = services.jload(row.get(key), {})
    return row


@router.get("/flows")
def list_flows(request: Request):
    auth.current_user(request)
    rows = db.q("SELECT * FROM pf_workflows WHERE mode='delivery' "
                "ORDER BY created_at DESC")
    return {"items": rows}


@router.post("/flows/{flow_id}/validate")
def validate_flow(request: Request, flow_id: str):
    auth.current_user(request)
    row = db.one("SELECT * FROM pf_workflows WHERE id=?", (flow_id,))
    if not row:
        raise HTTPException(404, "流程不存在")
    try:
        graph.validate(services.jload(row.get("nodes"), []))
    except graph.GraphError as exc:
        raise HTTPException(400, exc.message)
    return {"ok": True}


@router.post("/runs")
def start_run(request: Request, payload: dict = Body(default={})):
    user = auth.require(request, "editor")
    run = _run(engine.start, payload.get("flow_id") or "",
               payload.get("input") or "", user["id"],
               payload.get("ticket_id") or "", payload.get("workspace") or {},
               payload.get("title") or "", True)
    return _public_run(run)


@router.get("/runs")
def list_runs(request: Request, limit: int = 50):
    auth.current_user(request)
    rows = db.q("SELECT * FROM pf_runs WHERE kind='delivery' ORDER BY "
                "created_at DESC LIMIT ?", (max(1, min(limit, 200)),))
    return {"items": [_public_run(row) for row in rows]}


@router.get("/runs/{run_id}")
def get_run(request: Request, run_id: str):
    auth.current_user(request)
    try:
        run = engine._run(run_id)
    except engine.DeliveryError as exc:
        raise HTTPException(exc.status, exc.message)
    steps = db.q("SELECT * FROM pf_run_steps WHERE run_id=? ORDER BY seq",
                 (run_id,))
    for step in steps:
        step["artifact_ids"] = services.jload(step.get("artifact_ids"), [])
    artifacts = db.q("SELECT * FROM pf_artifacts WHERE run_id=? "
                     "ORDER BY created_at", (run_id,))
    return {"run": _public_run(run), "steps": steps, "artifacts": artifacts}


@router.post("/runs/{run_id}/decision")
def decide(request: Request, run_id: str, payload: dict = Body(default={})):
    auth.require(request, "editor")
    return _public_run(_run(engine.decide, run_id,
                            payload.get("action") or "approve",
                            payload.get("node_id") or "",
                            payload.get("message") or ""))


@router.post("/runs/{run_id}/retry")
def retry(request: Request, run_id: str):
    auth.require(request, "editor")
    return _public_run(_run(engine.retry, run_id))


@router.post("/runs/{run_id}/cancel")
def cancel(request: Request, run_id: str):
    auth.require(request, "editor")
    return _public_run(_run(engine.cancel, run_id))


@router.get("/inbox")
def inbox(request: Request):
    auth.current_user(request)
    runs = db.q("SELECT * FROM pf_runs WHERE kind='delivery' AND "
                "status='waiting_human' ORDER BY created_at DESC LIMIT 100")
    return {"items": [_public_run(row) for row in runs]}


@router.get("/artifacts/{artifact_id}")
def download(request: Request, artifact_id: str):
    auth.current_user(request)
    row = db.one("SELECT * FROM pf_artifacts WHERE id=?", (artifact_id,))
    if not row or not os.path.isfile(row.get("path") or ""):
        raise HTTPException(404, "产物不存在")
    return FileResponse(row["path"], filename=row.get("name") or "artifact")