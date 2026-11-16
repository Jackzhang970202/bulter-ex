# -*- coding: utf-8 -*-
"""PDF page operation endpoints."""
from fastapi import APIRouter, Body, HTTPException, Request

from ..platform import auth
from . import service

router = APIRouter(prefix="/api/pdf", tags=["pdf"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.PdfError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/info")
def pdf_info(request: Request, grant_id: str, path: str):
    user = auth.current_user(request)
    return _run(service.info, grant_id, user["id"], path)


@router.post("/ocr")
def pdf_ocr(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.ocr, payload.get("grant_id") or "", user["id"],
                payload.get("path") or "", payload.get("pages") or "")


@router.post("/merge")
def pdf_merge(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.merge, payload.get("grant_id") or "", user["id"],
                payload.get("paths") or [], payload.get("output") or "")


@router.post("/split")
def pdf_split(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.split, payload.get("grant_id") or "", user["id"],
                payload.get("path") or "", payload.get("pages") or "1",
                payload.get("output") or "")


@router.post("/rotate")
def pdf_rotate(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.rotate, payload.get("grant_id") or "", user["id"],
                payload.get("path") or "", payload.get("pages") or "1",
                payload.get("degrees") or 90, payload.get("output") or "")


@router.post("/delete-pages")
def pdf_delete(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.delete_pages, payload.get("grant_id") or "",
                user["id"], payload.get("path") or "",
                payload.get("pages") or "", payload.get("output") or "")