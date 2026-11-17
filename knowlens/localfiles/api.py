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


def _guid(text):
    import ctypes
    import uuid

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    value = uuid.UUID(text)
    return GUID(value.time_low, value.time_mid, value.time_hi_version,
                (ctypes.c_ubyte * 8)(*value.bytes[8:]))


def _com_method(pointer, index, restype, *argtypes):
    import ctypes
    table = ctypes.cast(
        pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return prototype(table[index])


def _main_hwnd():
    """Best-effort parent handle so the dialog opens in front of the app."""
    import ctypes
    user32 = ctypes.windll.user32
    user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                      ctypes.c_int]
    found = ctypes.c_void_p()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if "KnowLens" in buffer.value:
                found.value = hwnd
                return False
        return True

    user32.EnumWindows(callback, 0)
    return found.value or 0


def _modern_pick_folder(title):
    """Windows 11 Common Item Dialog in folder-picking mode."""
    import ctypes
    import pythoncom

    pythoncom.CoInitialize()
    try:
        ole32 = ctypes.windll.ole32
        ole32.CoCreateInstance.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoTaskMemFree.restype = None
        clsid = _guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")
        iid = _guid("D57C7288-D4AD-4768-BE02-9D969532D960")
        dialog = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid), None, 1, ctypes.byref(iid),
            ctypes.byref(dialog))
        if hr < 0 or not dialog.value:
            raise OSError("CoCreateInstance(FileOpenDialog) failed: 0x%08x"
                          % (hr & 0xFFFFFFFF))
        try:
            get_options = _com_method(dialog, 10, ctypes.c_long,
                                      ctypes.POINTER(ctypes.c_uint32))
            set_options = _com_method(dialog, 9, ctypes.c_long, ctypes.c_uint32)
            set_title = _com_method(dialog, 17, ctypes.c_long, ctypes.c_wchar_p)
            show = _com_method(dialog, 3, ctypes.c_long, ctypes.c_void_p)
            get_result = _com_method(dialog, 20, ctypes.c_long,
                                     ctypes.POINTER(ctypes.c_void_p))
            options = ctypes.c_uint32()
            if get_options(dialog, ctypes.byref(options)) < 0:
                raise OSError("IFileDialog.GetOptions failed")
            # PICKFOLDERS | FORCEFILESYSTEM | PATHMUSTEXIST | NOCHANGEDIR
            options.value |= 0x00000020 | 0x00000040 | 0x00000800 | 0x00000008
            if set_options(dialog, options.value) < 0:
                raise OSError("IFileDialog.SetOptions failed")
            set_title(dialog, title)
            hr = show(dialog, _main_hwnd())
            if (hr & 0xFFFFFFFF) == 0x800704C7:   # ERROR_CANCELLED
                return ""
            if hr < 0:
                raise OSError("IFileDialog.Show failed: 0x%08x"
                              % (hr & 0xFFFFFFFF))
            item = ctypes.c_void_p()
            if get_result(dialog, ctypes.byref(item)) < 0 or not item.value:
                return ""
            try:
                get_display = _com_method(
                    item, 5, ctypes.c_long, ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_wchar_p))
                name = ctypes.c_wchar_p()
                # SIGDN_FILESYSPATH
                if get_display(item, 0x80058000, ctypes.byref(name)) < 0:
                    return ""
                try:
                    return name.value or ""
                finally:
                    if name.value:
                        ole32.CoTaskMemFree(ctypes.cast(name, ctypes.c_void_p))
            finally:
                release = _com_method(item, 2, ctypes.c_ulong)
                release(item)
        finally:
            release = _com_method(dialog, 2, ctypes.c_ulong)
            release(dialog)
    finally:
        pythoncom.CoUninitialize()


def _shell_pick_folder(title):
    """Legacy fallback for older Windows or if the modern dialog fails."""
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
    path = None
    if os.name == "nt":
        try:
            path = _modern_pick_folder(title)
        except Exception:
            path = None
    if path is None:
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