# -*- coding: utf-8 -*-
"""Lightweight review of uncommitted changes inside a granted Git repo."""
import os
import re

from ..localfiles import service as localfiles
from . import service as coding

RISKS = [
    ("possible-secret", "high",
     re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*"
                r"[\"'][^\"']{8,}[\"']")),
    ("dynamic-exec", "high", re.compile(r"\b(eval|exec)\s*\(")),
    ("shell-true", "medium", re.compile(r"shell\s*=\s*True")),
    ("sql-concat", "medium",
     re.compile(r"(?i)(execute|query)\s*\(\s*[\"'].*\+")),
    ("todo", "low", re.compile(r"\b(TODO|FIXME|XXX)\b")),
    ("debug-print", "low", re.compile(r"^\s*print\(")),
]
MAX_DIFF = 400_000


def _git(grant_id, user_id, args, cwd=""):
    return coding.git(grant_id, user_id, args, cwd, timeout=60)


def review(grant_id, user_id, cwd=""):
    grant = localfiles.get_grant(grant_id, user_id)
    localfiles._require(grant, "read")
    workdir = coding._cwd(grant, user_id, cwd)
    status = _git(grant_id, user_id, ["status", "--porcelain"], cwd)
    if status["exit_code"] != 0:
        raise coding.CodingError("CODE_REVIEW_FAILED",
                                 "需要 Git 仓库才能审查变更")
    changed = []
    for line in (status["stdout"] or "").splitlines():
        line = line.rstrip()
        if len(line) > 3:
            changed.append({"status": line[:2].strip(), "path": line[3:]})
    diff = _git(grant_id, user_id, ["diff", "--unified=0"], cwd)
    text = (diff["stdout"] or "")[:MAX_DIFF]
    files = {}
    current = ""
    for line in text.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            files.setdefault(current, {"path": current, "added": 0,
                                       "removed": 0, "risks": []})
            continue
        if not current:
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            files[current]["added"] += 1
            body = line[1:]
            for name, level, pattern in RISKS:
                if pattern.search(body):
                    files[current]["risks"].append({
                        "type": name, "level": level,
                        "line": body.strip()[:200]})
        elif line.startswith("-"):
            files[current]["removed"] += 1
    for entry in changed:
        if entry["status"] != "??":
            continue
        path = entry["path"].strip()
        try:
            _, full, rel = localfiles.resolve_for_user(
                grant_id, user_id, path, "read", True)
            if os.path.getsize(full) > 1024 * 1024:
                continue
            with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                lines = fh.read().splitlines()
        except Exception:
            continue
        item = files.setdefault(rel, {"path": rel, "added": 0,
                                      "removed": 0, "risks": []})
        item["added"] = len(lines)
        for body in lines:
            for name, level, pattern in RISKS:
                if pattern.search(body):
                    item["risks"].append({"type": name, "level": level,
                                          "line": body.strip()[:200]})
    items = list(files.values())
    high = sum(1 for item in items for risk in item["risks"]
               if risk["level"] == "high")
    medium = sum(1 for item in items for risk in item["risks"]
                 if risk["level"] == "medium")
    return {
        "ok": True, "cwd": os.path.relpath(workdir, grant["root"]),
        "changed": changed, "files": items,
        "summary": {"files": len(items), "added": sum(
            item["added"] for item in items), "removed": sum(
            item["removed"] for item in items),
            "high": high, "medium": medium},
        "blocking": high > 0,
    }