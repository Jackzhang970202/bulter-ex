# -*- coding: utf-8 -*-
"""Consistent SQLite backup and offline restore.

A backup is a zip containing a `sqlite3.Connection.backup` snapshot plus a
manifest with the snapshot's SHA-256, so a corrupted or tampered archive is
rejected before it can replace the live database.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile

from .. import config


class BackupError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create(target_dir=""):
    target = target_dir or os.path.join(config.DATA, "backups")
    os.makedirs(target, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    archive = os.path.join(target, "knowlens-backup-%s.zip" % stamp)
    work = tempfile.mkdtemp(prefix="kl_backup_")
    snapshot = os.path.join(work, "kb.db")
    try:
        with sqlite3.connect(config.DB_PATH) as src:
            with sqlite3.connect(snapshot) as dst:
                src.backup(dst)
        manifest = {
            "app": config.APP_NAME, "version": config.VERSION,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "sha256": _sha256(snapshot), "bytes": os.path.getsize(snapshot),
            "files": ["kb.db"],
        }
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, "kb.db")
            zf.writestr("manifest.json",
                        json.dumps(manifest, ensure_ascii=False, indent=2))
        return {"path": archive, "name": os.path.basename(archive),
                "bytes": os.path.getsize(archive), "manifest": manifest}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def restore(archive, target_dir=""):
    """Replace kb.db with a verified snapshot. Stop the server first."""
    target = target_dir or config.DATA
    if not os.path.isfile(archive):
        raise BackupError("BACKUP_NOT_FOUND", "备份文件不存在", 404)
    try:
        with zipfile.ZipFile(archive) as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            data = zf.read("kb.db")
    except Exception:
        raise BackupError("BACKUP_INVALID", "备份格式无效")
    if hashlib.sha256(data).hexdigest() != manifest.get("sha256"):
        raise BackupError("BACKUP_CHECKSUM_MISMATCH", "备份校验失败")
    os.makedirs(target, exist_ok=True)
    db_path = os.path.join(target, "kb.db")
    if os.path.isfile(db_path):
        shutil.copy2(db_path, db_path + ".pre-restore")
    for suffix in ("-wal", "-shm"):
        try:
            os.remove(db_path + suffix)
        except OSError:
            pass
    with open(db_path, "wb") as fh:
        fh.write(data)
    return {"ok": True, "db": db_path, "version": manifest.get("version"),
            "created_at": manifest.get("created_at")}


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "restore":
        print(restore(sys.argv[2]))
    else:
        print(create())