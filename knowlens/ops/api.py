# -*- coding: utf-8 -*-
"""Backup endpoints."""
import glob
import os

from fastapi import APIRouter, Body, HTTPException, Request

from .. import config
from ..platform import auth
from . import backup, drill, ha, schedule

router = APIRouter(prefix="/api/ops", tags=["ops"])


@router.post("/backup")
def create_backup(request: Request):
    auth.require(request, "admin")
    try:
        return backup.create()
    except backup.BackupError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/jobs")
def list_jobs(request: Request, status: str = "", limit: int = 100):
    auth.require(request, "admin")
    from ..jobs import queue
    return {"items": queue.list_jobs(status, limit), "stats": queue.stats()}


@router.post("/jobs/{job_id}/retry")
def retry_job(request: Request, job_id: str):
    auth.require(request, "admin")
    from ..jobs import queue
    from ..orchestrator import engine
    row = queue.retry_dead(job_id)
    if not row:
        raise HTTPException(404, "死信任务不存在")
    engine.start_workers()
    return row


@router.post("/ha/push")
def ha_push(request: Request):
    auth.require(request, "admin")
    try:
        return ha.push()
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/ha/restore")
def ha_restore(request: Request, payload: dict = Body(default={})):
    auth.require(request, "admin")
    try:
        return ha.restore(payload.get("version") or "")
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/ha/promote")
def ha_promote(request: Request):
    auth.require(request, "admin")
    try:
        return ha.promote()
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/ha/demote")
def ha_demote(request: Request):
    auth.require(request, "admin")
    return ha.demote()


@router.get("/ha/status")
def ha_status(request: Request):
    auth.require(request, "admin")
    return ha.status()


@router.get("/backup/schedule")
def backup_schedule(request: Request):
    auth.require(request, "admin")
    return schedule.status()


@router.post("/backup/run")
def backup_run_now(request: Request):
    auth.require(request, "admin")
    return schedule.run_once()


@router.post("/drill")
def run_drill(request: Request):
    auth.require(request, "admin")
    return drill.run()


@router.get("/backups")
def list_backups(request: Request):
    auth.require(request, "admin")
    target = os.path.join(config.DATA, "backups")
    items = []
    for path in sorted(glob.glob(os.path.join(target, "*.zip")), reverse=True):
        items.append({"name": os.path.basename(path),
                      "bytes": os.path.getsize(path),
                      "mtime": int(os.path.getmtime(path))})
    return {"items": items[:50]}