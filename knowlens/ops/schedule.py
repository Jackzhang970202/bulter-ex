# -*- coding: utf-8 -*-
"""Periodic backups with retention (bounds the real RPO)."""
import glob
import os
import threading
import time

from .. import config
from . import backup as backup_service

_thread = None
_lock = threading.Lock()
MARKER = os.path.join(config.DATA, "backups", ".last_run")


def enabled():
    try:
        return int(os.environ.get("KNOWLENS_BACKUP_HOURS") or 24) > 0
    except ValueError:
        return True


def hours():
    try:
        return max(1, int(os.environ.get("KNOWLENS_BACKUP_HOURS") or 24))
    except ValueError:
        return 24


def keep():
    try:
        return max(1, int(os.environ.get("KNOWLENS_BACKUP_KEEP") or 7))
    except ValueError:
        return 7


def _read_marker():
    try:
        with open(MARKER, "r", encoding="utf-8") as fh:
            return float(fh.read().strip() or 0)
    except Exception:
        return 0.0


def _write_marker():
    os.makedirs(os.path.dirname(MARKER), exist_ok=True)
    with open(MARKER, "w", encoding="utf-8") as fh:
        fh.write(str(time.time()))


def prune(keep_n=None):
    keep_n = keep_n or keep()
    folder = os.path.join(config.DATA, "backups")
    paths = sorted(glob.glob(os.path.join(folder, "knowlens-backup-*.zip")))
    removed = []
    for path in paths[:-keep_n]:
        try:
            os.remove(path)
            removed.append(os.path.basename(path))
        except OSError:
            pass
    return removed


def status():
    last = _read_marker()
    return {"enabled": enabled(), "hours": hours(), "keep": keep(),
            "last_run": time.strftime("%Y-%m-%d %H:%M:%S",
                                      time.localtime(last)) if last else "",
            "due": (not last) or (time.time() - last) >= hours() * 3600}


def run_once():
    created = backup_service.create()
    removed = prune()
    _write_marker()
    return {**status(), "backup": created["name"], "pruned": removed}


def _loop():
    while True:
        try:
            if enabled() and status()["due"]:
                run_once()
        except Exception as exc:
            print("[backup] scheduled run failed:", exc)
        time.sleep(60)


def ensure_thread():
    global _thread
    if not enabled():
        return False
    with _lock:
        if _thread and _thread.is_alive():
            return True
        _thread = threading.Thread(target=_loop, daemon=True,
                                   name="knowlens-backup")
        _thread.start()
    return True