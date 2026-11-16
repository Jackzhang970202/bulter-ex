# -*- coding: utf-8 -*-
"""Apply unified diffs inside a granted folder with strict context checks."""
import os
import re

from ..localfiles import service as localfiles

HUNK = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")


class PatchError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _strip(value):
    value = value.split("\t")[0].strip()
    if value in ("/dev/null", ""):
        return ""
    for prefix in ("a/", "b/"):
        if value.startswith(prefix):
            return value[len(prefix):]
    return value


def parse(text):
    files = []
    current = None
    for raw in str(text or "").splitlines():
        if raw.startswith("--- "):
            current = {"old": _strip(raw[4:]), "new": "", "hunks": []}
            files.append(current)
            continue
        if raw.startswith("+++ ") and current is not None:
            current["new"] = _strip(raw[4:])
            continue
        if raw.startswith("@@ ") and current is not None:
            match = HUNK.match(raw)
            if not match:
                raise PatchError("PATCH_INVALID", "无法解析 hunk 头: " + raw[:60])
            current["hunks"].append({
                "old_start": int(match.group(1)),
                "old_len": int(match.group(2) or 1),
                "new_start": int(match.group(3)),
                "new_len": int(match.group(4) or 1),
                "lines": []})
            continue
        if current is not None and current["hunks"]:
            hunk = current["hunks"][-1]
            if raw.startswith(("+", "-", " ")) or raw == "":
                hunk["lines"].append(raw if raw else " ")
    if not files:
        raise PatchError("PATCH_INVALID", "没有可应用的 diff")
    return files


def _apply_hunks(original, hunks, path):
    lines = original.splitlines(keepends=True)
    out = []
    cursor = 0
    for hunk in hunks:
        start = max(0, hunk["old_start"] - 1)
        if start < cursor or start > len(lines):
            raise PatchError("PATCH_CONFLICT", f"{path}: hunk 位置冲突")
        out.extend(lines[cursor:start])
        index = start
        for line in hunk["lines"]:
            tag, body = line[:1], line[1:]
            if tag == " ":
                if index >= len(lines) or lines[index].rstrip("\r\n") != body:
                    raise PatchError("PATCH_CONFLICT",
                                     f"{path}:{index + 1} 上下文不匹配")
                out.append(lines[index])
                index += 1
            elif tag == "-":
                if index >= len(lines) or lines[index].rstrip("\r\n") != body:
                    raise PatchError("PATCH_CONFLICT",
                                     f"{path}:{index + 1} 删除行不匹配")
                index += 1
            elif tag == "+":
                ending = "\n"
                out.append(body + ending)
        cursor = index
    out.extend(lines[cursor:])
    return "".join(out)


def apply_diff(grant_id, user_id, diff, dry_run=False):
    files = parse(diff)
    results = []
    for item in files:
        old_path, new_path = item["old"], item["new"]
        target = new_path or old_path
        if not target:
            raise PatchError("PATCH_INVALID", "diff 缺少目标路径")
        try:
            grant, full, rel = localfiles.resolve_for_user(
                grant_id, user_id, target, "write",
                must_exist=bool(old_path))
        except localfiles.LocalFileError as exc:
            raise PatchError(exc.code, exc.message, getattr(exc, "status", 400))
        exists = os.path.isfile(full)
        if old_path and not exists:
            raise PatchError("PATCH_CONFLICT", f"{target}: 文件不存在")
        original = ""
        if exists:
            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                original = fh.read()
        updated = _apply_hunks(original, item["hunks"], target)
        if not dry_run:
            localfiles.write_file(grant_id, user_id, target, updated)
        results.append({"path": rel, "applied": not dry_run,
                        "created": not exists,
                        "hunks": len(item["hunks"]),
                        "bytes": len(updated.encode("utf-8"))})
    return {"ok": True, "dry_run": bool(dry_run), "items": results}