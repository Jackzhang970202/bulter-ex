# -*- coding: utf-8 -*-
"""HTTP API for locally granted folders."""
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse

import os

from ..platform import auth
from . import service

router = APIRouter(prefix="/api/localfiles", tags=["localfiles"])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.LocalFileError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


def _shell_pick_folder(title):
    """Windows shell folder dialog; works in the frozen desktop build."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        shell = win32com.client.Dispatch("Shell.Application")
        folder = shell.BrowseForFolder(0, title, 0x00000001 | 0x00000040, 0)
        return folder.Self.Path if folder is not None else ""
    finally:
        pythoncom.CoUninitialize()


def _tk_pick_folder(title):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(title=title)
    root.destroy()
    return path or ""


@router.post("/pick-folder")
def pick_folder(request: Request):
    """Open the native folder picker in the desktop client only."""
    auth.current_user(request)
    if os.environ.get("KNOWLENS_DESKTOP") != "1":
        raise HTTPException(403, "文件夹选择器仅在桌面客户端可用")
    title = "选择要授权给 KnowLens 的文件夹"
    try:
        path = _shell_pick_folder(title) if os.name == "nt" else ""
    except Exception:
        path = None
    if path is None:
        try:
            path = _tk_pick_folder(title)
        except Exception as exc:
            raise HTTPException(500, f"无法打开文件夹选择器: {exc}")
    return {"path": path or ""}


@router.get("/grants")
def list_grants(request: Request):
    user = auth.current_user(request)
    return {"items": service.list_grants(user["id"])}


@router.post("/grants")
def create_grant(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    row = _run(service.create_grant, user["id"],
               payload.get("root") or "", payload.get("label") or "",
               payload.get("mode") or "read,write,delete,watch",
               payload.get("expires_at") or "")
    return row


@router.delete("/grants/{grant_id}")
def revoke_grant(request: Request, grant_id: str):
    user = auth.current_user(request)
    return _run(service.revoke_grant, grant_id, user["id"])


@router.get("/grants/{grant_id}/list")
def list_files(request: Request, grant_id: str, path: str = "", depth: int = 1):
    user = auth.current_user(request)
    return _run(service.list_dir, grant_id, user["id"], path, depth)


@router.get("/grants/{grant_id}/stat")
def stat_file(request: Request, grant_id: str, path: str):
    user = auth.current_user(request)
    return _run(service.stat_file, grant_id, user["id"], path)


@router.get("/grants/{grant_id}/read")
def read_file(request: Request, grant_id: str, path: str,
              limit: int = 10 * 1024 * 1024):
    user = auth.current_user(request)
    return _run(service.read_file, grant_id, user["id"], path, limit)


@router.post("/grants/{grant_id}/write")
def write_file(request: Request, grant_id: str, payload: dict = Body(default={})):
    user = auth.current_user(request)
    path = payload.get("path") or ""
    if not path:
        raise HTTPException(400, "path 不能为空")
    return _run(service.write_file, grant_id, user["id"], path,
                payload.get("content") or "",
                payload.get("encoding") or "text",
                payload.get("expected_hash") or "",
                payload.get("reason") or "")


@router.post("/grants/{grant_id}/delete")
def delete_file(request: Request, grant_id: str, payload: dict = Body(default={})):
    user = auth.current_user(request)
    if not payload.get("path"):
        raise HTTPException(400, "path 不能为空")
    return _run(service.delete_file, grant_id, user["id"],
                payload.get("path"), bool(payload.get("permanent")))


@router.post("/grants/{grant_id}/mkdir")
def make_dir(request: Request, grant_id: str, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.make_dir, grant_id, user["id"],
                payload.get("path") or "")


@router.post("/grants/{grant_id}/rmdir")
def remove_dir(request: Request, grant_id: str, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.remove_dir, grant_id, user["id"],
                payload.get("path") or "")


@router.post("/grants/{grant_id}/rename")
def rename_entry(request: Request, grant_id: str,
                 payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.rename_entry, grant_id, user["id"],
                payload.get("path") or "", payload.get("new_path") or "")


@router.get("/grants/{grant_id}/search")
def search_files(request: Request, grant_id: str, q: str, limit: int = 100):
    user = auth.current_user(request)
    return _run(service.search_files, grant_id, user["id"], q, limit)


@router.get("/grants/{grant_id}/download")
def download_file(request: Request, grant_id: str, path: str,
                  inline: bool = False):
    user = auth.current_user(request)
    grant, full, rel = _run(service.resolve_for_user, grant_id, user["id"],
                            path, "read", True)
    if not os.path.isfile(full):
        raise HTTPException(404, "文件不存在")
    return FileResponse(full,
                        filename=None if inline else os.path.basename(full))


@router.get("/grants/{grant_id}/recycle")
def list_recycle(request: Request, grant_id: str):
    user = auth.current_user(request)
    return _run(service.list_recycle, grant_id, user["id"])


@router.post("/grants/{grant_id}/recycle/{recycle_id}/restore")
def restore_recycle(request: Request, grant_id: str, recycle_id: str):
    user = auth.current_user(request)
    return _run(service.restore_recycle, grant_id, user["id"], recycle_id)


@router.get("/grants/{grant_id}/versions")
def list_versions(request: Request, grant_id: str, path: str = ""):
    user = auth.current_user(request)
    result = _run(service.list_versions, grant_id, user["id"], path)
    for item in result["items"]:
        item.pop("backup_path", None)
    return result


@router.post("/grants/{grant_id}/versions/{version_id}/restore")
def restore_version(request: Request, grant_id: str, version_id: str):
    user = auth.current_user(request)
    return _run(service.restore_version, grant_id, user["id"], version_id)


@router.get("/grants/{grant_id}/versions/{version_id}/download")
def download_version(request: Request, grant_id: str, version_id: str):
    user = auth.current_user(request)
    row = _run(service.version_download, grant_id, user["id"], version_id)
    return FileResponse(row["backup_path"], filename=row["path"].split("/")[-1])