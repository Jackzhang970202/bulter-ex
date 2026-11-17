# -*- coding: utf-8 -*-
"""HTTP API for Office document transactions."""
import os

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse

from ..platform import auth
from . import service, templates

router = APIRouter(prefix="/api/office", tags=["office"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (service.OfficeError, templates.TemplateError) as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.post("/open")
def open_document(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    if not payload.get("grant_id") or not payload.get("path"):
        raise HTTPException(400, "grant_id 与 path 不能为空")
    return _run(service.open_document, user["id"],
                payload["grant_id"], payload["path"])


@router.get("/templates")
def list_templates(request: Request):
    auth.current_user(request)
    return {"items": templates.list_templates()}


@router.post("/templates")
def import_template(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(templates.import_template, user["id"],
                payload.get("grant_id") or "", payload.get("path") or "",
                payload.get("name") or "", payload.get("description") or "")


@router.get("/templates/{template_id}")
def get_template(request: Request, template_id: str):
    auth.current_user(request)
    return _run(templates.get_template, template_id)


@router.delete("/templates/{template_id}")
def delete_template(request: Request, template_id: str):
    user = auth.current_user(request)
    return _run(templates.delete_template, template_id, user["id"])


@router.post("/templates/{template_id}/instantiate")
def instantiate_template(request: Request, template_id: str,
                         payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(templates.instantiate, user["id"], template_id,
                payload.get("grant_id") or "", payload.get("path") or "",
                payload.get("values") or {})


@router.get("/{doc_id}")
def get_document(request: Request, doc_id: str):
    user = auth.current_user(request)
    row = _run(service._document, doc_id, user["id"])
    return {"document": row}


@router.get("/{doc_id}/text")
def document_text(request: Request, doc_id: str):
    user = auth.current_user(request)
    return _run(service.document_text, doc_id, user["id"])


@router.post("/{doc_id}/changesets")
def create_changeset(request: Request, doc_id: str,
                     payload: dict = Body(default={})):
    user = auth.current_user(request)
    ops = payload.get("ops") or []
    return _run(service.create_changeset, doc_id, user["id"], ops,
                bool(payload.get("preview", True)))


@router.get("/{doc_id}/changesets/{changeset_id}")
def get_changeset(request: Request, doc_id: str, changeset_id: str):
    user = auth.current_user(request)
    _run(service._document, doc_id, user["id"])
    return {"changeset": _run(service._changeset, changeset_id, user["id"])}


@router.post("/{doc_id}/changesets/{changeset_id}/commit")
def commit_changeset(request: Request, doc_id: str, changeset_id: str,
                     payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.commit_changeset, doc_id, user["id"], changeset_id,
                payload.get("expected_hash") or "", payload.get("ops"),
                bool(payload.get("track")))


@router.post("/batch")
def batch_changesets(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    items = payload.get("items") or []
    if not isinstance(items, list) or not items:
        raise HTTPException(400, "批量操作不能为空")
    if len(items) > 50:
        raise HTTPException(400, "单次最多 50 个文档")
    results = []
    for item in items:
        doc_id = (item or {}).get("doc_id") or ""
        ops = (item or {}).get("ops") or []
        try:
            change = service.create_changeset(doc_id, user["id"], ops, True)
            if (item or {}).get("commit"):
                change = service.commit_changeset(
                    doc_id, user["id"], change["changeset"]["id"],
                    (item or {}).get("expected_hash") or "",
                    (item or {}).get("select"),
                    bool((item or {}).get("track")))
            results.append({"ok": True, "doc_id": doc_id,
                            "changeset": change.get("changeset")})
        except service.OfficeError as exc:
            results.append({"ok": False, "doc_id": doc_id,
                            "error": f"{exc.code}: {exc.message}"})
    return {"items": results, "ok": all(row["ok"] for row in results),
            "succeeded": sum(1 for row in results if row["ok"]),
            "failed": sum(1 for row in results if not row["ok"])}


@router.get("/{doc_id}/structure")
def document_structure(request: Request, doc_id: str):
    user = auth.current_user(request)
    return _run(service.structure, doc_id, user["id"])


@router.get("/{doc_id}/revisions")
def list_revisions(request: Request, doc_id: str):
    user = auth.current_user(request)
    return _run(service.list_revisions, doc_id, user["id"])


@router.post("/{doc_id}/revisions/resolve")
def resolve_revisions(request: Request, doc_id: str,
                      payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.resolve_revisions, doc_id, user["id"],
                payload.get("action") or "accept")


@router.get("/{doc_id}/versions")
def list_versions(request: Request, doc_id: str):
    user = auth.current_user(request)
    return _run(service.list_versions, doc_id, user["id"])


@router.post("/{doc_id}/versions/{version_id}/rollback")
def rollback(request: Request, doc_id: str, version_id: str):
    user = auth.current_user(request)
    return _run(service.rollback, doc_id, user["id"], version_id)


@router.post("/{doc_id}/pdf")
def export_pdf(request: Request, doc_id: str):
    user = auth.current_user(request)
    return _run(service.export_pdf, doc_id, user["id"])


@router.get("/{doc_id}/preview.pdf")
def preview_pdf(request: Request, doc_id: str):
    user = auth.current_user(request)
    row = _run(service._document, doc_id, user["id"])
    path = os.path.join(service.PREVIEW_ROOT, f"{doc_id}.pdf")
    if not os.path.isfile(path):
        _run(service.export_pdf, doc_id, user["id"])
    if not os.path.isfile(path):
        raise HTTPException(404, "PDF 预览不可用")
    return FileResponse(path, media_type="application/pdf",
                        filename=(row["path"].split("/")[-1] + ".pdf"))


@router.get("/{doc_id}/download")
def download(request: Request, doc_id: str):
    user = auth.current_user(request)
    row, full = _run(service._doc_paths, doc_id, user["id"])
    return FileResponse(full, filename=os.path.basename(full))