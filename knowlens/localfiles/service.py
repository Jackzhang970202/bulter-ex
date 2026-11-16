# -*- coding: utf-8 -*-
"""Local folder grants with atomic writes, snapshots, recycle bin and audit."""
import base64
import hashlib
import os
import shutil
import time
import uuid
from datetime import datetime

from .. import config, db, tenantctx
from ..platform import services

BACKUP_ROOT = os.path.join(config.DATA, "local_backups")
RECYCLE_ROOT = os.path.join(config.DATA, "local_recycle")
MAX_READ = 10 * 1024 * 1024
MAX_WRITE = 100 * 1024 * 1024

SENSITIVE_DIRS = {".ssh", ".aws", ".gnupg", ".kube", ".docker", ".azure",
                  ".config/gcloud", "credentials", "secrets"}
DENY_ROOT_PREFIXES = ("c:\\windows", "c:\\program files", "c:\\program files (x86)",
                      "c:\\programdata", "c:\\$recycle.bin",
                      "c:\\system volume information",
                      "/etc", "/usr", "/bin", "/sbin", "/var", "/system",
                      "/library", "/private/etc")


class LocalFileError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def init():
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    os.makedirs(RECYCLE_ROOT, exist_ok=True)


def _now():
    return services.now()


def _uid(prefix):
    return prefix + uuid.uuid4().hex[:16]


def _audit(user_id, action, target, detail=""):
    try:
        services.audit(user_id, action, target, detail)
    except Exception:
        pass


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _deny_root(root):
    low = os.path.normcase(os.path.realpath(root))
    windows = os.name == "nt"
    if windows:
        low = low.replace("/", "\\")
    for prefix in DENY_ROOT_PREFIXES:
        candidate = prefix.replace("/", "\\") if windows else prefix
        if low == candidate or low.startswith(candidate + os.sep):
            raise LocalFileError("FS_SENSITIVE_PATH", "不允许授权系统目录")


def _sensitive(path):
    low = path.replace("\\", "/").lower()
    parts = set(p for p in low.split("/") if p)
    if parts & SENSITIVE_DIRS:
        return True
    markers = ("/appdata/local/google/chrome/user data",
               "/appdata/roaming/mozilla", "/appdata/local/microsoft/credentials",
               "/appdata/roaming/microsoft/credentials", "/.ssh/", "/.aws/")
    return any(marker in low for marker in markers)


def _parse_mode(mode):
    if isinstance(mode, (list, set, tuple)):
        values = list(mode)
    else:
        values = str(mode or "read,write,delete,watch").split(",")
    clean = {str(v).strip() for v in values if str(v).strip()}
    allowed = {"read", "write", "delete", "watch"}
    if not clean or not clean.issubset(allowed):
        raise LocalFileError("FS_PERMISSION", "mode 只能是 read/write/delete/watch")
    return ",".join(sorted(clean))


def _expired(row):
    value = (row or {}).get("expires_at") or ""
    if not value:
        return False
    try:
        return datetime.fromisoformat(value) < datetime.now()
    except ValueError:
        return False


def create_grant(user_id, root, label="", mode="read,write,delete,watch",
                 expires_at=""):
    raw = str(root or "").strip().strip('"')
    if not raw:
        raise LocalFileError("FS_GRANT_REQUIRED", "目录不能为空")
    full = os.path.realpath(os.path.expanduser(raw))
    if not os.path.isdir(full):
        raise LocalFileError("FS_GRANT_REQUIRED", "目录不存在")
    _deny_root(full)
    if _sensitive(full):
        raise LocalFileError("FS_SENSITIVE_PATH", "不允许授权敏感目录")
    tenant = tenantctx.current()
    existing = db.one(
        "SELECT * FROM local_grants WHERE user_id=? AND root=? AND "
        "status='active' AND COALESCE(tenant_id,'t_default')=?",
        (user_id, full, tenant))
    if existing:
        return decorate(existing)
    grant_id = _uid("fg_")
    now = _now()
    db.x("INSERT INTO local_grants(id,user_id,tenant_id,root,label,mode,"
         "status,expires_at,created_at,updated_at) "
         "VALUES(?,?,?,?,?,?,?,?,?,?)",
         (grant_id, user_id, tenant, full,
          label or os.path.basename(full) or full, _parse_mode(mode),
          "active", expires_at or "", now, now))
    _audit(user_id, "local.grant", full, grant_id)
    return decorate(get_grant(grant_id, user_id))


def decorate(row):
    if not row:
        return row
    data = dict(row)
    data["mode"] = [m for m in (row.get("mode") or "").split(",") if m]
    return data


def get_grant(grant_id, user_id):
    row = db.one("SELECT * FROM local_grants WHERE id=? AND user_id=? AND "
                 "COALESCE(tenant_id,'t_default')=?",
                 (grant_id, user_id, tenantctx.current()))
    if not row:
        raise LocalFileError("FS_GRANT_REQUIRED", "目录未授权", 403)
    if row.get("status") != "active":
        raise LocalFileError("FS_GRANT_REQUIRED", "授权已失效", 403)
    if _expired(row):
        raise LocalFileError("FS_GRANT_EXPIRED", "授权已过期", 403)
    return row


def list_grants(user_id):
    rows = db.q("SELECT * FROM local_grants WHERE user_id=? AND "
                "status='active' AND COALESCE(tenant_id,'t_default')=? "
                "ORDER BY created_at DESC",
                (user_id, tenantctx.current()))
    return [decorate(row) for row in rows if not _expired(row)]


def revoke_grant(grant_id, user_id):
    get_grant(grant_id, user_id)
    db.x("UPDATE local_grants SET status='revoked',updated_at=? WHERE id=?",
         (_now(), grant_id))
    _audit(user_id, "local.revoke", grant_id, "")
    return {"ok": True}


def _resolve(grant, path, must_exist=False):
    rel = str(path or "").strip().replace("\\", "/")
    if not rel or rel in (".", "/"):
        raise LocalFileError("FS_OUTSIDE_GRANT", "必须指定文件路径")
    if rel.startswith("/") or rel.startswith("\\") or ":" in rel.split("/")[0]:
        raise LocalFileError("FS_OUTSIDE_GRANT", "只允许授权目录内的相对路径")
    if "\x00" in rel or any(part == ".." for part in rel.split("/")):
        raise LocalFileError("FS_OUTSIDE_GRANT", "路径越界")
    root = os.path.realpath(grant["root"])
    target = os.path.realpath(os.path.join(root, rel))
    if target != root and not target.startswith(root + os.sep):
        raise LocalFileError("FS_OUTSIDE_GRANT", "路径越界")
    if _sensitive(target):
        raise LocalFileError("FS_SENSITIVE_PATH", "不允许访问敏感路径")
    if must_exist and not os.path.exists(target):
        raise LocalFileError("FS_NOT_FOUND", "文件不存在", 404)
    return target, rel


def _require(grant, permission):
    modes = set((grant.get("mode") or "").split(","))
    if permission not in modes:
        raise LocalFileError("FS_PERMISSION", f"授权缺少 {permission} 权限", 403)


EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


def _reject_malware(data):
    if EICAR in (data or b""):
        raise LocalFileError("FS_VIRUS", "检测到病毒测试样本，已拒绝", 400)


def _text_or_b64(data):
    try:
        text = data.decode("utf-8")
        if "\x00" not in text:
            return "text", text
    except UnicodeDecodeError:
        pass
    return "base64", base64.b64encode(data).decode("ascii")


def read_file(grant_id, user_id, path, limit=MAX_READ):
    grant = get_grant(grant_id, user_id)
    _require(grant, "read")
    full, rel = _resolve(grant, path, must_exist=True)
    if not os.path.isfile(full):
        raise LocalFileError("FS_NOT_FOUND", "不是文件", 404)
    size = os.path.getsize(full)
    if size > max(1, int(limit or MAX_READ)):
        raise LocalFileError("FS_TOO_LARGE", "文件过大，请使用分块读取", 413)
    with open(full, "rb") as fh:
        data = fh.read(limit + 1)
    _reject_malware(data)
    encoding, content = _text_or_b64(data)
    _audit(user_id, "local.read", rel, grant_id)
    return {
        "grant_id": grant_id, "path": rel, "encoding": encoding,
        "content": content, "bytes": len(data), "hash": _sha256(data),
        "mtime": int(os.path.getmtime(full)),
        "version": latest_version_id(grant_id, rel),
    }


def _backup(grant, user_id, full, rel, action, reason=""):
    if not os.path.isfile(full):
        return ""
    backup_dir = os.path.join(BACKUP_ROOT, grant["id"])
    os.makedirs(backup_dir, exist_ok=True)
    digest = _file_hash(full)
    stamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
    backup = os.path.join(backup_dir,
                          f"{stamp}_{digest[:12]}_{os.path.basename(full)}")
    if not os.path.exists(backup):
        shutil.copy2(full, backup)
    version_id = _uid("fv_")
    db.x("INSERT INTO local_file_versions(id,grant_id,user_id,path,hash,bytes,"
         "backup_path,action,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
         (version_id, grant["id"], user_id, rel, digest, os.path.getsize(full),
          backup, action, reason or "", _now()))
    return version_id


def write_file(grant_id, user_id, path, content, encoding="text",
               expected_hash="", reason=""):
    grant = get_grant(grant_id, user_id)
    _require(grant, "write")
    full, rel = _resolve(grant, path)
    if encoding == "base64":
        try:
            data = base64.b64decode(content or "")
        except Exception as exc:
            raise LocalFileError("FS_PERMISSION", f"base64 解码失败: {exc}")
    else:
        data = str(content or "").encode("utf-8")
    if len(data) > MAX_WRITE:
        raise LocalFileError("FS_TOO_LARGE", "文件过大（>100MB）", 413)
    _reject_malware(data)
    if rel.endswith(".py") and encoding != "base64":
        try:
            compile(str(content), rel, "exec")
        except SyntaxError as exc:
            raise LocalFileError(
                "FS_INVALID_SYNTAX",
                f"Python 语法错误：{exc.msg}（第 {exc.lineno} 行）", 400)
    current_hash = ""
    if os.path.isfile(full):
        current_hash = _file_hash(full)
    if expected_hash and current_hash != expected_hash:
        raise LocalFileError("FS_CONFLICT", "文件已被外部修改，请重新读取后再写", 409)
    if not os.path.isdir(os.path.dirname(full)):
        os.makedirs(os.path.dirname(full), exist_ok=True)
    _backup(grant, user_id, full, rel, "write", reason)
    temp = os.path.join(os.path.dirname(full),
                        f".knowlens_tmp_{uuid.uuid4().hex[:10]}")
    try:
        with open(temp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if os.path.isfile(full):
            try:
                shutil.copystat(full, temp)
            except OSError:
                pass
        os.replace(temp, full)
    finally:
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except OSError:
                pass
    new_hash = _sha256(data)
    if not current_hash:
        # Record creation so task diffs can show newly added files.
        db.x("INSERT INTO local_file_versions(id,grant_id,user_id,path,hash,"
             "bytes,backup_path,action,reason,created_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?)",
             (_uid("fv_"), grant_id, user_id, rel, new_hash, len(data), "",
              "create", reason or "", _now()))
    _audit(user_id, "local.write", rel, grant_id)
    return {"grant_id": grant_id, "path": rel, "bytes": len(data),
            "hash": new_hash, "previous_hash": current_hash,
            "version": latest_version_id(grant_id, rel)}


def delete_file(grant_id, user_id, path, permanent=False):
    grant = get_grant(grant_id, user_id)
    _require(grant, "delete")
    full, rel = _resolve(grant, path, must_exist=True)
    if os.path.isdir(full):
        raise LocalFileError("FS_PERMISSION", "目录删除请逐个文件处理")
    _backup(grant, user_id, full, rel, "delete", "permanent" if permanent else "")
    recycle_id = _uid("rc_")
    recycle_dir = os.path.join(RECYCLE_ROOT, grant["id"], recycle_id)
    os.makedirs(recycle_dir, exist_ok=True)
    target = os.path.join(recycle_dir, os.path.basename(full))
    shutil.move(full, target)
    db.x("INSERT INTO local_recycle(id,grant_id,user_id,path,recycle_path,bytes,"
         "created_at,restored_at) VALUES(?,?,?,?,?,?,?,?)",
         (recycle_id, grant["id"], user_id, rel, target,
          os.path.getsize(target) if os.path.exists(target) else 0, _now(), ""))
    if permanent:
        try:
            os.remove(target)
        except OSError:
            pass
    _audit(user_id, "local.delete", rel, f"{grant_id}:{recycle_id}")
    return {"ok": True, "recycle_id": recycle_id, "path": rel,
            "permanent": bool(permanent)}


def make_dir(grant_id, user_id, path):
    grant = get_grant(grant_id, user_id)
    _require(grant, "write")
    full, rel = _resolve(grant, path)
    if os.path.exists(full):
        raise LocalFileError("FS_CONFLICT", "目标已存在", 409)
    os.makedirs(full)
    _audit(user_id, "local.mkdir", rel, grant_id)
    return {"ok": True, "path": rel, "is_dir": True}


def remove_dir(grant_id, user_id, path):
    grant = get_grant(grant_id, user_id)
    _require(grant, "delete")
    full, rel = _resolve(grant, path, must_exist=True)
    if not os.path.isdir(full):
        raise LocalFileError("FS_PERMISSION", "不是文件夹")
    if os.path.realpath(full) == os.path.realpath(grant["root"]):
        raise LocalFileError("FS_OUTSIDE_GRANT", "不能删除授权根目录")
    if os.listdir(full):
        raise LocalFileError("FS_CONFLICT", "文件夹不是空的", 409)
    os.rmdir(full)
    _audit(user_id, "local.rmdir", rel, grant_id)
    return {"ok": True, "path": rel, "is_dir": True}


def rename_entry(grant_id, user_id, path, new_path):
    grant = get_grant(grant_id, user_id)
    _require(grant, "write")
    src, old_rel = _resolve(grant, path, must_exist=True)
    dst, rel = _resolve(grant, new_path)
    if os.path.realpath(src) == os.path.realpath(grant["root"]):
        raise LocalFileError("FS_OUTSIDE_GRANT", "不能重命名授权根目录")
    if os.path.exists(dst):
        raise LocalFileError("FS_CONFLICT", "目标已存在", 409)
    parent = os.path.dirname(dst)
    if not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    is_dir = os.path.isdir(src)
    if not is_dir:
        _backup(grant, user_id, src, old_rel, "rename", rel)
    os.rename(src, dst)
    _audit(user_id, "local.rename", old_rel, rel)
    return {"ok": True, "path": rel, "old_path": old_rel, "is_dir": is_dir}


def list_dir(grant_id, user_id, path="", depth=1):
    grant = get_grant(grant_id, user_id)
    _require(grant, "read")
    root = os.path.realpath(grant["root"])
    rel_base = str(path or "").strip().replace("\\", "/")
    if rel_base in ("", "."):
        full, rel = root, ""
    else:
        full, rel = _resolve(grant, rel_base)
    if not os.path.isdir(full):
        raise LocalFileError("FS_NOT_FOUND", "目录不存在", 404)
    items = []
    max_items = 1000
    depth = max(1, min(int(depth or 1), 3))

    def walk(directory, level):
        if len(items) >= max_items:
            return
        try:
            entries = list(os.scandir(directory))
        except OSError:
            return
        for entry in sorted(entries, key=lambda e: e.name.lower()):
            real = os.path.realpath(entry.path)
            if not (real == root or real.startswith(root + os.sep)):
                continue
            if _sensitive(real):
                continue
            is_dir = entry.is_dir(follow_symlinks=False)
            try:
                stat = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            items.append({"name": entry.name,
                          "path": os.path.relpath(real, root).replace("\\", "/"),
                          "is_dir": is_dir, "bytes": 0 if is_dir else stat.st_size,
                          "mtime": int(stat.st_mtime)})
            if len(items) >= max_items:
                return
            if is_dir and level + 1 < depth:
                walk(real, level + 1)

    walk(full, 0)
    items = items[:max_items]
    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return {"grant_id": grant_id, "path": rel,
            "root": root, "items": items}


def stat_file(grant_id, user_id, path):
    grant = get_grant(grant_id, user_id)
    _require(grant, "read")
    full, rel = _resolve(grant, path, must_exist=True)
    st = os.stat(full)
    data = {"grant_id": grant_id, "path": rel, "is_dir": os.path.isdir(full),
            "bytes": st.st_size, "mtime": int(st.st_mtime)}
    if os.path.isfile(full) and st.st_size <= MAX_READ:
        data["hash"] = _file_hash(full)
    return data


def latest_version_id(grant_id, path):
    row = db.one("SELECT id FROM local_file_versions WHERE grant_id=? AND path=? "
                 "AND backup_path<>'' ORDER BY created_at DESC LIMIT 1",
                 (grant_id, path))
    return row["id"] if row else ""


def list_versions(grant_id, user_id, path=""):
    grant = get_grant(grant_id, user_id)
    _require(grant, "read")
    args = [grant_id]
    sql = ("SELECT * FROM local_file_versions WHERE grant_id=? "
           "AND backup_path<>''")
    if path:
        sql += " AND path=?"
        args.append(str(path))
    sql += " ORDER BY created_at DESC LIMIT 100"
    rows = db.q(sql, tuple(args))
    for row in rows:
        row["download"] = f"/api/localfiles/grants/{grant_id}/versions/{row['id']}/download"
    return {"items": rows}


def restore_version(grant_id, user_id, version_id):
    grant = get_grant(grant_id, user_id)
    _require(grant, "write")
    row = db.one("SELECT * FROM local_file_versions WHERE id=? AND grant_id=?",
                 (version_id, grant_id))
    if not row:
        raise LocalFileError("FS_NOT_FOUND", "版本不存在", 404)
    if not row.get("backup_path") or not os.path.isfile(row["backup_path"]):
        raise LocalFileError("FS_NOT_FOUND", "备份文件不存在", 404)
    full, rel = _resolve(grant, row["path"])
    _backup(grant, user_id, full, rel, "restore", version_id)
    if not os.path.isdir(os.path.dirname(full)):
        os.makedirs(os.path.dirname(full), exist_ok=True)
    shutil.copy2(row["backup_path"], full)
    _audit(user_id, "local.restore", rel, version_id)
    return {"ok": True, "path": rel, "version_id": version_id,
            "hash": _file_hash(full)}


def version_download(grant_id, user_id, version_id):
    get_grant(grant_id, user_id)
    row = db.one("SELECT * FROM local_file_versions WHERE id=? AND grant_id=?",
                 (version_id, grant_id))
    if not row or not row.get("backup_path") or not os.path.isfile(row["backup_path"]):
        raise LocalFileError("FS_NOT_FOUND", "备份文件不存在", 404)
    return row

def resolve_for_user(grant_id, user_id, path, permission="read", must_exist=True):
    """Resolve a path for another service (Office/Agent) with the same guards."""
    grant = get_grant(grant_id, user_id)
    _require(grant, permission)
    full, rel = _resolve(grant, path, must_exist=must_exist)
    return grant, full, rel


def list_recycle(grant_id, user_id):
    get_grant(grant_id, user_id)
    rows = db.q("SELECT id,grant_id,path,bytes,created_at,restored_at "
                "FROM local_recycle WHERE grant_id=? AND restored_at='' "
                "ORDER BY created_at DESC LIMIT 200", (grant_id,))
    return {"items": rows}


def restore_recycle(grant_id, user_id, recycle_id):
    grant = get_grant(grant_id, user_id)
    _require(grant, "write")
    row = db.one("SELECT * FROM local_recycle WHERE id=? AND grant_id=?",
                 (recycle_id, grant_id))
    if not row or row.get("restored_at"):
        raise LocalFileError("FS_NOT_FOUND", "回收站记录不存在", 404)
    if not os.path.isfile(row.get("recycle_path") or ""):
        raise LocalFileError("FS_NOT_FOUND", "回收站文件不存在", 404)
    full, rel = _resolve(grant, row["path"])
    if os.path.exists(full):
        raise LocalFileError("FS_CONFLICT", "目标位置已有同名文件", 409)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    shutil.move(row["recycle_path"], full)
    db.x("UPDATE local_recycle SET restored_at=? WHERE id=?",
         (_now(), recycle_id))
    _audit(user_id, "local.restore_recycle", rel, recycle_id)
    return {"ok": True, "path": rel, "recycle_id": recycle_id}


TEXT_EXTS = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".yaml",
             ".yml", ".xml", ".html", ".css", ".js", ".ts", ".py", ".java",
             ".go", ".rs", ".sql", ".log", ".ini", ".toml"}


def search_files(grant_id, user_id, query, limit=100):
    grant = get_grant(grant_id, user_id)
    _require(grant, "read")
    q = str(query or "").strip().lower()
    if not q:
        return list_dir(grant_id, user_id, "", 1)
    root = os.path.realpath(grant["root"])
    skip = {".git", "node_modules", "dist", "build", ".venv", "venv",
            "__pycache__", ".idea", ".vscode"}
    out = []
    limit = max(1, min(int(limit or 100), 200))

    def walk(directory):
        if len(out) >= limit:
            return
        try:
            entries = list(os.scandir(directory))
        except OSError:
            return
        for entry in sorted(entries, key=lambda e: e.name.lower()):
            if len(out) >= limit:
                return
            if entry.name in skip:
                continue
            real = os.path.realpath(entry.path)
            if not (real == root or real.startswith(root + os.sep)):
                continue
            if _sensitive(real):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    walk(real)
                    continue
                size = entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
            rel = os.path.relpath(real, root).replace("\\", "/")
            snippet = ""
            if q in entry.name.lower():
                snippet = entry.name
            elif os.path.splitext(entry.name)[1].lower() in TEXT_EXTS and size <= 2 * 1024 * 1024:
                try:
                    with open(real, "r", encoding="utf-8", errors="ignore") as fh:
                        for line in fh:
                            if q in line.lower():
                                snippet = line.strip()[:240]
                                break
                except OSError:
                    snippet = ""
            if snippet:
                out.append({"name": entry.name, "path": rel, "is_dir": False,
                            "bytes": size,
                            "mtime": int(entry.stat(follow_symlinks=False).st_mtime),
                            "snippet": snippet})
    walk(root)
    return {"grant_id": grant_id, "query": query, "items": out}
