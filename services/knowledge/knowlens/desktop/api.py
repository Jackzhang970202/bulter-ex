# -*- coding: utf-8 -*-
"""Desktop update endpoints."""
from fastapi import APIRouter, Body, HTTPException

from . import service

router = APIRouter(prefix="/api/desktop", tags=["desktop"])


@router.get("/update/check")
def update_check():
    try:
        return service.check()
    except service.UpdateError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/update/download")
def update_download(payload: dict = Body(default={})):
    try:
        return service.download(payload.get("manifest") or None)
    except service.UpdateError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/update/apply")
def update_apply(payload: dict = Body(default={})):
    try:
        return service.apply_update(payload.get("version") or "")
    except service.UpdateError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/update/rollback")
def update_rollback(payload: dict = Body(default={})):
    try:
        return service.rollback_update(payload.get("version") or "")
    except service.UpdateError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")