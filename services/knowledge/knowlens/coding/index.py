# -*- coding: utf-8 -*-
"""Lightweight workspace symbol index (regex-based, no external services)."""
import os
import re

from .. import db
from ..localfiles import service as localfiles
from ..platform import services

SKIP_DIRS = {".git", "node_modules", "dist", "build", ".venv", "venv",
             "__pycache__", ".idea", ".vscode", ".pytest_cache"}
EXTS = {".py": "python", ".js": "javascript", ".jsx": "javascript",
        ".ts": "typescript", ".tsx": "typescript", ".go": "go",
        ".java": "java", ".rs": "rust"}
MAX_FILES = 4000
MAX_BYTES = 1024 * 1024

PY = re.compile(r"^(?:async\s+)?(class|def)\s+([A-Za-z_]\w*)", re.M)
JS = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?"
                r"(class|function|const|let|var)\s+([A-Za-z_$][\w$]*)", re.M)
GO = re.compile(r"^(?:func|type)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)", re.M)


def _symbols(path, text):
    ext = os.path.splitext(path)[1].lower()
    found = []
    if ext == ".py":
        for match in PY.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.append((match.group(2), match.group(1), line))
    elif ext in (".js", ".jsx", ".ts", ".tsx"):
        for match in JS.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.append((match.group(2), match.group(1), line))
    elif ext == ".go":
        for match in GO.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.append((match.group(1), "go", line))
    return found


def build(grant_id, user_id):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "read")
    root = os.path.realpath(grant["root"])
    db.x("DELETE FROM code_index WHERE grant_id=?", (grant_id,))
    files = symbols = 0
    now = services.now()
    for directory, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for filename in filenames:
            if files >= MAX_FILES:
                break
            if os.path.splitext(filename)[1].lower() not in EXTS:
                continue
            full = os.path.realpath(os.path.join(directory, filename))
            if not full.startswith(root + os.sep):
                continue
            if localfiles._sensitive(full):
                continue
            try:
                if os.path.getsize(full) > MAX_BYTES:
                    continue
                with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                continue
            rel = os.path.relpath(full, root).replace("\\", "/")
            found = _symbols(rel, text)
            files += 1
            for symbol, kind, line in found:
                db.x("INSERT INTO code_index(id,grant_id,path,symbol,kind,"
                     "line,updated_at) VALUES(?,?,?,?,?,?,?)",
                     (services.uid("ci_"), grant_id, rel, symbol, kind,
                      line, now))
                symbols += 1
        if files >= MAX_FILES:
            break
    return {"ok": True, "files": files, "symbols": symbols}


def search(grant_id, user_id, query, limit=50):
    localfiles.get_grant(grant_id, user_id)
    q = str(query or "").strip()
    if not q:
        return {"items": [], "query": q}
    rows = db.q("SELECT path,symbol,kind,line FROM code_index WHERE "
                "grant_id=? AND (symbol LIKE ? OR path LIKE ?) "
                "ORDER BY symbol, path LIMIT ?",
                (grant_id, "%" + q + "%", "%" + q + "%",
                 max(1, min(int(limit or 50), 200))))
    return {"items": rows, "query": q, "count": len(rows)}


def stats(grant_id, user_id):
    localfiles.get_grant(grant_id, user_id)
    row = db.one("SELECT COUNT(*) files, COUNT(DISTINCT path) paths "
                 "FROM code_index WHERE grant_id=?", (grant_id,))
    return row or {"files": 0, "paths": 0}