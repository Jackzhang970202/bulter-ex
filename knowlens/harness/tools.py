# -*- coding: utf-8 -*-
"""Harness tool registry: curated tools, risk levels, approvals, artifact spill."""
import glob as globlib
import json
import os

from .. import config, db
from ..platform import services, skills as pf_skills, tools as pf_tools
from . import events

MAX_INLINE_OUTPUT = 8000
ARTIFACT_DIR = os.path.join(config.DATA, "harness_artifacts")
WORKSPACE_DIR = os.path.join(config.DATA, "workspaces")

# Existing platform tools exposed to the harness, with harness risk levels.
CURATED = {
    "knowledge_search": "read",
    "calculator": "read",
    "json_query": "read",
    "current_time": "read",
    "web_search": "external",
    "http_request": "external",
    "file_read": "danger",
    "call_agent": "danger",
}

# Harness-native knowledge and diagnostics tools.
NATIVE_EXTRA_TOOLS = [
    {"name": "knowledge_read",
     "description": "读取 knowledge_search 返回的某篇文档的指定页原文（page 从 0 开始）。",
     "parameters": {"type": "object", "properties": {
         "doc_id": {"type": "string"},
         "page": {"type": "integer"}},
         "required": ["doc_id", "page"], "additionalProperties": False},
     "risk": "read"},
    {"name": "model_probe",
     "description": "查看当前可用的模型通道与配置状态。",
     "parameters": {"type": "object", "properties": {},
                    "additionalProperties": False},
     "risk": "read"},
    {"name": "ask_user",
     "description": "向用户提出一个澄清问题并等待回答；可选 options 提供候选项。",
     "parameters": {"type": "object", "properties": {
         "question": {"type": "string"},
         "options": {"type": "array", "items": {"type": "string"}}},
         "required": ["question"], "additionalProperties": False},
     "risk": "read"},
    {"name": "agents_list",
     "description": "列出当前可用的已发布智能体，便于委派任务。",
     "parameters": {"type": "object", "properties": {},
                    "additionalProperties": False},
     "risk": "read"},
    {"name": "schedules_list",
     "description": "列出已配置的定时任务及其下次运行时间。",
     "parameters": {"type": "object", "properties": {},
                    "additionalProperties": False},
     "risk": "read"},
    {"name": "schedule_create",
     "description": "创建一个定时任务；cron 使用五段表达式（分 时 日 月 周）。",
     "parameters": {"type": "object", "properties": {
         "name": {"type": "string"},
         "kind": {"type": "string", "enum": ["agent", "team", "workflow"]},
         "ref_id": {"type": "string"},
         "cron": {"type": "string"},
         "enabled": {"type": "boolean"}},
         "required": ["name", "kind", "ref_id", "cron"],
         "additionalProperties": False},
     "risk": "write"},
    {"name": "workflow_run",
     "description": "运行一个已发布的工作流并返回最终输出（需要 workflow_id）。",
     "parameters": {"type": "object", "properties": {
         "workflow_id": {"type": "string"},
         "input": {"type": "string"}},
         "required": ["workflow_id", "input"], "additionalProperties": False},
     "risk": "external"},
]

# Workspace-confined file tools implemented natively by the harness.
NATIVE_FILE_TOOLS = [
    {"name": "file_write",
     "description": "在工作区中写入文本文件（相对路径，自动创建父目录）。",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string"},
         "content": {"type": "string"}},
         "required": ["path", "content"], "additionalProperties": False},
     "risk": "write"},
    {"name": "file_edit",
     "description": "在工作区文本文件中把 old 替换为 new（必须唯一匹配）。",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string"},
         "old": {"type": "string"},
         "new": {"type": "string"}},
         "required": ["path", "old", "new"], "additionalProperties": False},
     "risk": "write"},
    {"name": "glob",
     "description": "按 glob 模式列出工作区内的文件，例如 **/*.md。",
     "parameters": {"type": "object", "properties": {
         "pattern": {"type": "string"}},
         "required": ["pattern"], "additionalProperties": False},
     "risk": "read"},
    {"name": "grep",
     "description": "在工作区文本文件中按正则搜索，返回文件、行号与内容。",
     "parameters": {"type": "object", "properties": {
         "pattern": {"type": "string"},
         "glob": {"type": "string", "description": "可选文件过滤，如 *.md"}},
         "required": ["pattern"], "additionalProperties": False},
     "risk": "read"},
    {"name": "artifact_write",
     "description": "把较长内容保存为会话产物，返回 artifact_id 供用户查看。",
     "parameters": {"type": "object", "properties": {
         "name": {"type": "string"},
         "content": {"type": "string"},
         "kind": {"type": "string", "enum": ["text", "markdown", "json", "csv"]}},
         "required": ["name", "content"], "additionalProperties": False},
     "risk": "write"},
    {"name": "excel_ask",
     "description": "对已上传到平台的 Excel / CSV 附件提问，返回分析结论与依据。",
     "parameters": {"type": "object", "properties": {
         "file_id": {"type": "string"},
         "question": {"type": "string"}},
         "required": ["file_id", "question"], "additionalProperties": False},
     "risk": "external"},
]

NATIVE_SCHEMAS = [
    {"name": "todo_write",
     "description": "维护本次任务的待办清单。每次传入完整清单（content + status）。",
     "parameters": {"type": "object", "properties": {"todos": {
         "type": "array", "items": {"type": "object", "properties": {
             "content": {"type": "string"},
             "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]}},
             "required": ["content", "status"]}}}, "required": ["todos"]}},
    {"name": "plan_write",
     "description": "提交执行计划供用户确认；plan 为分步 Markdown。",
     "parameters": {"type": "object", "properties": {
         "plan": {"type": "string"}}, "required": ["plan"]}},
    {"name": "skill",
     "description": "按名称加载技能的完整说明，再按说明执行。",
     "parameters": {"type": "object", "properties": {
         "name": {"type": "string"}}, "required": ["name"]}},
    {"name": "session_events",
     "description": "读取当前会话最近的事件（排障/回看用）。",
     "parameters": {"type": "object", "properties": {
         "after_seq": {"type": "integer"},
         "limit": {"type": "integer"}}, "additionalProperties": False}},
]

SPECS = {}
for name, risk in CURATED.items():
    entry = pf_tools.TOOLS.get(name)
    if entry:
        SPECS[name] = {
            "schema": {"name": name,
                       "description": entry.get("description", ""),
                       "parameters": entry.get("parameters")
                       or {"type": "object", "properties": {}}},
            "risk": risk, "handler": entry.get("handler")}
for schema in NATIVE_SCHEMAS:
    SPECS[schema["name"]] = {"schema": schema, "handler": None,
                             "risk": "read" if schema["name"] != "plan_write"
                             else "write"}
for entry in NATIVE_FILE_TOOLS + NATIVE_EXTRA_TOOLS:
    SPECS[entry["name"]] = {"schema": {
        "name": entry["name"], "description": entry["description"],
        "parameters": entry["parameters"]}, "handler": None,
        "risk": entry["risk"]}


def specs(names=None):
    if names is None:
        names = list(SPECS)
    return [SPECS[name]["schema"] for name in names if name in SPECS]


def risk_of(name):
    return (SPECS.get(name) or {}).get("risk", "danger")


def names():
    return list(SPECS)


def workspace(session_id):
    root = os.path.abspath(os.path.join(WORKSPACE_DIR, session_id or "anon"))
    os.makedirs(root, exist_ok=True)
    return root


def _safe_path(session_id, relative):
    root = workspace(session_id)
    path = os.path.abspath(os.path.join(root, str(relative or "")))
    if path != root and not path.startswith(root + os.sep):
        raise ValueError("路径越界：只能访问会话工作区")
    return path


def _list_files(root, pattern, limit=200):
    out = []
    for path in globlib.iglob(os.path.join(root, pattern), recursive=True):
        if os.path.isfile(path):
            out.append(os.path.relpath(path, root).replace(os.sep, "/"))
            if len(out) >= limit:
                break
    return sorted(out)


def _spill(session_id, name, text, kind="text"):
    os.makedirs(ARTIFACT_DIR, exist_ok=True)
    artifact_id = services.uid("hx_ar_")
    safe = "".join(c for c in os.path.basename(str(name or ""))
                   if c.isalnum() or c in "-_. ").strip()[:60] or "artifact"
    if not os.path.splitext(safe)[1]:
        safe += ".txt"
    path = os.path.join(ARTIFACT_DIR, f"{artifact_id}-{safe}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    row = events.add_artifact(session_id, safe, kind, path,
                              len(text.encode("utf-8")))
    return row


def execute(session_id, name, args, ctx=None):
    """Run one tool; returns (result, artifact_row_or_None)."""
    args = args or {}
    if name == "todo_write":
        todos = args.get("todos") or []
        return {"todos": todos}, None
    if name == "plan_write":
        return {"plan": args.get("plan") or ""}, None
    if name == "skill":
        rows = pf_skills.instructions([args.get("name") or ""],
                                      args.get("name") or "", limit=4)
        if not rows:
            return {"error": "技能不存在或未安装"}, None
        return {"name": rows[0]["name"], "content": rows[0]["content"]}, None
    if name == "session_events":
        rows = events.list_events(session_id,
                                  int(args.get("after_seq") or 0),
                                  int(args.get("limit") or 20))
        return {"items": [{"seq": r["seq"], "type": r["type"]}
                          for r in rows]}, None
    if name == "knowledge_read":
        from .. import kb
        space_id = (ctx or {}).get("space_id") or ""
        if not space_id:
            return {"error": "当前会话未绑定知识空间"}, None
        pages = kb.get_pages(space_id, str(args.get("doc_id") or ""),
                             [int(args.get("page") or 0)])
        if not pages:
            return {"error": "页面不存在"}, None
        return {"doc_id": args.get("doc_id"), "page": args.get("page"),
                "content": (pages[0].get("markdown") or "")[:12000]}, None
    if name == "model_probe":
        from ..platform import llm_client
        return llm_client.health(), None
    if name == "ask_user":
        return {"error": "ask_user 需要在运行循环中执行"}, None
    if name == "agents_list":
        return {"items": db.q(
            "SELECT id,name,description FROM pf_agents "
            "WHERE status='published' ORDER BY updated_at DESC LIMIT 20")}, None
    if name == "schedules_list":
        return {"items": db.q(
            "SELECT id,name,kind,ref_id,cron,enabled,last_run,next_run "
            "FROM pf_schedules ORDER BY created_at DESC LIMIT 20")}, None
    if name == "schedule_create":
        from ..platform import scheduler
        try:
            row = scheduler.create(
                str(args.get("name") or ""), str(args.get("kind") or ""),
                str(args.get("ref_id") or ""), str(args.get("cron") or ""),
                enabled=bool(args.get("enabled", True)))
        except ValueError as exc:
            return {"error": f"cron 无效: {exc}"}, None
        return {"id": row["id"], "name": row["name"],
                "next_run": row.get("next_run") or ""}, None
    if name == "workflow_run":
        from ..platform import workflows as pf_workflows
        workflow = db.one("SELECT * FROM pf_workflows WHERE id=?",
                          (str(args.get("workflow_id") or ""),))
        if not workflow:
            return {"error": "工作流不存在"}, None
        output, error, run_id = "", "", ""
        for event in pf_workflows.stream_workflow(
                workflow, str(args.get("input") or ""),
                user_id=(ctx or {}).get("user_id") or ""):
            typ = event.get("type")
            if typ == "run_start":
                run_id = event.get("run_id") or ""
            elif typ == "result":
                output = event.get("output") or ""
            elif typ == "error":
                error = event.get("message") or ""
        return {"run_id": run_id, "output": output,
                "error": error}, None
    if name == "file_write":
        try:
            path = _safe_path(session_id, args.get("path"))
        except ValueError as exc:
            return {"error": str(exc)}, None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        content = str(args.get("content") or "")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return {"path": args.get("path"), "chars": len(content)}, None
    if name == "file_edit":
        try:
            path = _safe_path(session_id, args.get("path"))
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except (ValueError, OSError) as exc:
            return {"error": str(exc)}, None
        old = str(args.get("old") or "")
        if not old or text.count(old) != 1:
            return {"error": "old 必须非空且在文件中唯一匹配"}, None
        updated = text.replace(old, str(args.get("new") or ""), 1)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(updated)
        return {"path": args.get("path"), "changed": True}, None
    if name == "glob":
        root = workspace(session_id)
        return {"files": _list_files(root, str(args.get("pattern") or "*"))}, None
    if name == "grep":
        import fnmatch
        import re
        pattern = str(args.get("pattern") or "")
        file_glob = str(args.get("glob") or "*")
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            return {"error": f"正则无效: {exc}"}, None
        root = workspace(session_id)
        hits = []
        for rel in _list_files(root, "**/*", limit=300):
            if not fnmatch.fnmatch(os.path.basename(rel), file_glob):
                continue
            try:
                with open(os.path.join(root, rel), "r", encoding="utf-8") as fh:
                    for lineno, line in enumerate(fh, 1):
                        if regex.search(line):
                            hits.append({"file": rel, "line": lineno,
                                         "text": line.rstrip()[:300]})
                            if len(hits) >= 200:
                                break
            except (UnicodeDecodeError, OSError):
                continue
            if len(hits) >= 200:
                break
        return {"matches": hits}, None
    if name == "artifact_write":
        content = str(args.get("content") or "")
        row = _spill(session_id,
                     str(args.get("name") or "artifact.txt"),
                     content, args.get("kind") or "text")
        return {"artifact_id": row["id"], "name": row["name"],
                "chars": len(content)}, row
    if name == "excel_ask":
        from ..platform import excel as pf_excel, files as pf_files
        file_id = str(args.get("file_id") or "")
        row = pf_files.get(file_id, (ctx or {}).get("user_id") or "")
        if not row:
            return {"error": "附件不存在或不属于当前用户"}, None
        return pf_excel.ask(file_id, str(args.get("question") or ""),
                            [], None), None
    if name not in CURATED:
        return {"error": f"未知工具: {name}"}, None
    try:
        result = pf_tools.execute(name, args, ctx or {})
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}, None
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > MAX_INLINE_OUTPUT:
        artifact = _spill(session_id, name, text)
        return {"truncated": True, "chars": len(text),
                "preview": text[:MAX_INLINE_OUTPUT],
                "artifact_id": artifact["id"]}, artifact
    return result, None