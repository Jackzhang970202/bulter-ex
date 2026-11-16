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
    "file_read": "read",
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
    {"name": "office_write",
     "description": ("生成 Office 文件并登记为产物。name 以 .docx / .xlsx / .pptx "
                     "结尾；content 为 Markdown 文本、CSV/TSV 或 JSON 数组。"),
     "parameters": {"type": "object", "properties": {
         "name": {"type": "string"},
         "content": {"type": "string"}},
         "required": ["name", "content"], "additionalProperties": False},
     "risk": "write"},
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
    {"name": "local_grants",
     "description": "列出用户已授权的本地文件夹（grant_id 与路径）。",
     "parameters": {"type": "object", "properties": {},
                    "additionalProperties": False},
     "risk": "read"},
    {"name": "local_list",
     "description": "列出本地授权目录中的文件。",
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "path": {"type": "string"},
         "depth": {"type": "integer"}},
         "required": ["grant_id"], "additionalProperties": False},
     "risk": "read"},
    {"name": "local_read",
     "description": "读取本地授权目录中的文件（文本或 base64）。",
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "path": {"type": "string"}},
         "required": ["grant_id", "path"], "additionalProperties": False},
     "risk": "read"},
    {"name": "local_write",
     "description": "写入本地授权目录中的文件；expected_hash 用于冲突检测。",
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "path": {"type": "string"},
         "content": {"type": "string"},
         "encoding": {"type": "string"},
         "expected_hash": {"type": "string"}},
         "required": ["grant_id", "path", "content"],
         "additionalProperties": False},
     "risk": "write"},
    {"name": "office_open",
     "description": "打开本地授权目录中的 Office 文档（docx/xlsx/pptx），返回 doc_id 和预览。",
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "path": {"type": "string"}},
         "required": ["grant_id", "path"], "additionalProperties": False},
     "risk": "read"},
    {"name": "office_edit",
     "description": ("为 Office 文档创建变更集并预览，不直接写文件；"
                     "支持 replace_text/set_paragraph/append_paragraph/"
                     "set_cell/set_shape_text。确认后必须调用 office_commit。"),
     "parameters": {"type": "object", "properties": {
         "doc_id": {"type": "string"},
         "ops": {"type": "array", "items": {"type": "object"}}},
         "required": ["doc_id", "ops"], "additionalProperties": False},
     "risk": "write"},
    {"name": "office_commit",
     "description": ("提交 Office 变更集并保存到磁盘；成功后不要重复编辑，"
                     "直接汇报结果。expected_hash 用于冲突检测。"),
     "parameters": {"type": "object", "properties": {
         "doc_id": {"type": "string"},
         "changeset_id": {"type": "string"},
         "expected_hash": {"type": "string"},
         "ops": {"type": "array", "items": {"type": "integer"},
                 "description": "只接受这些变更序号（从 0 开始）；省略则全部接受"}},
         "required": ["doc_id", "changeset_id"],
         "additionalProperties": False},
     "risk": "write"},
    {"name": "code_run",
     "description": ("在用户授权的代码目录中运行白名单命令（测试/构建/解释器/"
                     "git），默认需要人工批准；不会启动 shell。"),
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "command": {"type": "string"},
         "cwd": {"type": "string"},
         "timeout": {"type": "integer"}},
         "required": ["grant_id", "command"], "additionalProperties": False},
     "risk": "danger"},
    {"name": "code_git",
     "description": "在授权代码目录执行 Git 只读/常规操作（status/diff/log/add/commit）。",
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "args": {"type": "array", "items": {"type": "string"}},
         "cwd": {"type": "string"}},
         "required": ["grant_id", "args"], "additionalProperties": False},
     "risk": "danger"},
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
    {"name": "code_engine",
     "description": ("在授权目录调用本机已安装的外部编码引擎"
                     "（claude/codex/aider/cursor-agent/omp），提示词走 stdin；"
                     "需要人工批准。"),
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "engine": {"type": "string"},
         "prompt": {"type": "string"},
         "cwd": {"type": "string"},
         "timeout": {"type": "integer"}},
         "required": ["grant_id", "engine", "prompt"],
         "additionalProperties": False},
     "risk": "danger"},
    {"name": "parallel_agents",
     "description": ("并行调用多个已发布智能体，返回每个子任务的结果；"
                     "失败逐项隔离，总 token 预算默认 20 万。"),
     "parameters": {"type": "object", "properties": {
         "tasks": {"type": "array", "items": {"type": "object"}},
         "budget_tokens": {"type": "integer"},
         "max_workers": {"type": "integer"}},
         "required": ["tasks"], "additionalProperties": False},
     "risk": "danger"},
    {"name": "code_review",
     "description": ("审查授权目录中未提交的 Git 变更：新增/删除行、"
                     "疑似密钥、eval/exec、shell=True、SQL 拼接、TODO。"),
     "parameters": {"type": "object", "properties": {
         "grant_id": {"type": "string"},
         "cwd": {"type": "string"}},
         "required": ["grant_id"], "additionalProperties": False},
     "risk": "read"},
    {"name": "pdf_ops",
     "description": ("PDF 页面操作：info 查看页数；merge 合并；split 按页拆分；"
                     "rotate 旋转；delete 删页。路径必须在授权目录内。"),
     "parameters": {"type": "object", "properties": {
         "op": {"type": "string",
                "enum": ["info", "merge", "split", "rotate", "delete", "ocr"]},
         "grant_id": {"type": "string"},
         "path": {"type": "string"},
         "paths": {"type": "array", "items": {"type": "string"}},
         "pages": {"type": "string", "description": "如 1-3,5"},
         "degrees": {"type": "integer"},
         "output": {"type": "string"}},
         "required": ["op", "grant_id"], "additionalProperties": False},
     "risk": "write"},
    {"name": "skill_run",
     "description": ("执行已安装的可执行技能（http/mcp/script）。"
                     "prompt 类型请先用 skill 读取说明。需要人工批准。"),
     "parameters": {"type": "object", "properties": {
         "name": {"type": "string"},
         "input": {"type": "string"},
         "context": {"type": "string"}},
         "required": ["name"], "additionalProperties": False},
     "risk": "danger"},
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
    SPECS[schema["name"]] = {
        "schema": schema, "handler": None,
        "risk": schema.get("risk") or
                ("write" if schema["name"] == "plan_write" else "read")}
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
    try:
        from .. import db
        from ..platform import services
        row = db.one("SELECT meta FROM harness_sessions WHERE id=?",
                     (session_id,))
        meta = services.jload(row.get("meta"), {}) if row else {}
        selected = str(meta.get("workspace") or "").strip()
        if selected:
            candidate = os.path.abspath(
                os.path.join(WORKSPACE_DIR, selected))
            if candidate.startswith(os.path.abspath(WORKSPACE_DIR) + os.sep):
                root = candidate
    except Exception:
        pass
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


OFFICE_KINDS = {".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx"}


def _md_clean(text):
    import re
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")
    text = re.sub(r"`(.+?)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.strip()


def _write_docx(path, content):
    from docx import Document
    doc = Document()
    lines = (content or "").splitlines()
    index = 0
    while index < len(lines):
        raw = lines[index]
        line = raw.strip()
        index += 1
        if not line:
            doc.add_paragraph("")
            continue
        if line.startswith("|"):
            rows = []
            while index <= len(lines):
                candidate = (lines[index - 1] if index - 1 < len(lines)
                             else "").strip()
                if not candidate.startswith("|"):
                    break
                cells = [c.strip() for c in candidate.strip("|").split("|")]
                if not all(set(c) <= set("-: ") for c in cells):
                    rows.append([_md_clean(c) for c in cells])
                index += 1
            if rows:
                table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                table.style = "Table Grid"
                for r, values in enumerate(rows):
                    for c, value in enumerate(values[:len(rows[0])]):
                        table.cell(r, c).text = value
            continue
        if line.startswith("#"):
            level = min(3, len(line) - len(line.lstrip("#")))
            doc.add_heading(_md_clean(line[level:]), level=level)
        elif line.startswith(("- ", "* ")):
            doc.add_paragraph(_md_clean(line[2:]), style="List Bullet")
        elif line[:1].isdigit() and ("." in line[:4] or ")" in line[:4]):
            body = line.split(" ", 1)[1] if " " in line else line
            doc.add_paragraph(_md_clean(body), style="List Number")
        elif line.startswith(">"):
            doc.add_paragraph(_md_clean(line[1:]))
        else:
            doc.add_paragraph(_md_clean(line))
    doc.save(path)


def _write_xlsx(path, content):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    import csv
    import io
    import json
    wb = Workbook()
    ws = wb.active
    ws.title = "数据"
    text = (content or "").strip()
    rows = []
    if text.startswith("[") or text.startswith("{"):
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                data = [data]
            if isinstance(data, list) and data and isinstance(data[0], dict):
                headers = []
                for item in data:
                    for key in item:
                        if key not in headers:
                            headers.append(key)
                rows = [headers] + [[item.get(h, "") for h in headers]
                                    for item in data]
        except Exception:
            rows = []
    if not rows:
        delim = "\t" if "\t" in text else ("," if "," in text else None)
        parsed = list(csv.reader(io.StringIO(text),
                                 delimiter=delim or " ")) if text else []
        rows = [[_md_clean(c) for c in row if c != ""] for row in parsed]
    for row in rows:
        ws.append(row)
    for idx in range(1, (max((len(r) for r in rows), default=1) + 1)):
        ws.column_dimensions[get_column_letter(idx)].width = 18
    wb.save(path)


def _write_pptx(path, content):
    from pptx import Presentation
    from pptx.util import Pt
    prs = Presentation()
    text = content or ""
    if "\n---" in text:
        blocks = [b.strip() for b in text.split("\n---") if b.strip()]
    else:
        blocks = []
        current = []
        for line in text.splitlines():
            if line.startswith("# ") and current:
                blocks.append("\n".join(current))
                current = [line]
            else:
                current.append(line)
        if current:
            blocks.append("\n".join(current))
    for block in blocks[:20]:
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        title = _md_clean(lines[0].lstrip("#").strip()) or "幻灯片"
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        body = slide.placeholders[1].text_frame
        body.clear()
        first = True
        for line in lines[1:]:
            clean = _md_clean(line.lstrip("-* ").strip())
            if not clean:
                continue
            paragraph = body.paragraphs[0] if first else body.add_paragraph()
            first = False
            paragraph.text = clean
            paragraph.font.size = Pt(18)
    prs.save(path)


def _office_write(session_id, args):
    name = str(args.get("name") or "").strip()
    ext = os.path.splitext(name)[1].lower()
    if ext not in OFFICE_KINDS:
        return {"error": "只支持 .docx / .xlsx / .pptx"}
    path = _safe_path(session_id, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    content = str(args.get("content") or "")
    if ext == ".docx":
        _write_docx(path, content)
    elif ext == ".xlsx":
        _write_xlsx(path, content)
    else:
        _write_pptx(path, content)
    row = events.add_artifact(session_id, os.path.basename(name),
                              OFFICE_KINDS[ext], path, os.path.getsize(path))
    events.add_file_revision(session_id, name, "generate", "", content)
    return {"name": row["name"], "kind": row["kind"],
            "artifact_id": row["id"], "path": name,
            "bytes": row["bytes"]}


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
    if name == "skill_run":
        key = str(args.get("name") or "").strip()
        row = db.one("SELECT * FROM pf_skills WHERE id=? OR "
                     "lower(name)=lower(?)", (key, key))
        if not row or not row.get("enabled"):
            return {"error": "技能不存在或未启用"}, None
        if (row.get("kind") or "prompt") == "prompt":
            return {"error": "prompt 技能请用 skill 工具加载说明"}, None
        result = pf_skills.execute(row, str(args.get("input") or ""),
                                   str(args.get("context") or "")[:4000])
        output = result.get("output")
        if isinstance(output, str) and len(output) > MAX_INLINE_OUTPUT:
            result["output"] = output[:MAX_INLINE_OUTPUT] + "\n…(已截断)"
        result["name"] = row.get("name")
        result["skill_id"] = row.get("id")
        return result, None
    if name == "code_engine":
        from ..coding import engine as engine_service
        try:
            return engine_service.run(
                str(args.get("grant_id") or ""),
                (ctx or {}).get("user_id") or "",
                str(args.get("engine") or ""),
                str(args.get("prompt") or ""),
                str(args.get("cwd") or ""),
                int(args.get("timeout") or 300)), None
        except engine_service.EngineError as exc:
            return {"error": f"{exc.code}: {exc.message}"}, None
    if name == "parallel_agents":
        from ..platform import parallel
        try:
            return parallel.run_tasks(
                args.get("tasks") or [], (ctx or {}).get("user_id") or "",
                int(args.get("max_workers") or 4),
                int(args.get("budget_tokens") or 200000)), None
        except ValueError as exc:
            return {"error": str(exc)}, None
    if name == "code_review":
        from ..coding import review as review_service
        from ..coding import service as coding_service
        try:
            return review_service.review(
                str(args.get("grant_id") or ""),
                (ctx or {}).get("user_id") or "",
                str(args.get("cwd") or "")), None
        except coding_service.CodingError as exc:
            return {"error": f"{exc.code}: {exc.message}"}, None
    if name == "pdf_ops":
        from ..pdf import service as pdf_service
        grant_id = str(args.get("grant_id") or "")
        user_id = (ctx or {}).get("user_id") or ""
        op = str(args.get("op") or "")
        try:
            if op == "info":
                return pdf_service.info(grant_id, user_id,
                                        str(args.get("path") or "")), None
            if op == "merge":
                return pdf_service.merge(grant_id, user_id,
                                         args.get("paths") or [],
                                         str(args.get("output") or "")), None
            if op == "split":
                return pdf_service.split(grant_id, user_id,
                                         str(args.get("path") or ""),
                                         str(args.get("pages") or "1"),
                                         str(args.get("output") or "")), None
            if op == "rotate":
                return pdf_service.rotate(grant_id, user_id,
                                          str(args.get("path") or ""),
                                          str(args.get("pages") or "1"),
                                          int(args.get("degrees") or 90),
                                          str(args.get("output") or "")), None
            if op == "ocr":
                return pdf_service.ocr(grant_id, user_id,
                                       str(args.get("path") or ""),
                                       str(args.get("pages") or "")), None
            if op == "delete":
                return pdf_service.delete_pages(
                    grant_id, user_id, str(args.get("path") or ""),
                    str(args.get("pages") or ""),
                    str(args.get("output") or "")), None
            return {"error": "未知 PDF 操作"}, None
        except pdf_service.PdfError as exc:
            return {"error": f"{exc.code}: {exc.message}"}, None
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
    if name in ("code_run", "code_git"):
        from ..coding import service as coding_service
        user_id = (ctx or {}).get("user_id") or ""
        try:
            if name == "code_run":
                return coding_service.run(
                    str(args.get("grant_id") or ""), user_id,
                    str(args.get("command") or ""),
                    str(args.get("cwd") or ""),
                    int(args.get("timeout") or 120)), None
            return coding_service.git(
                str(args.get("grant_id") or ""), user_id,
                args.get("args") or ["status"],
                str(args.get("cwd") or "")), None
        except coding_service.CodingError as exc:
            return {"error": f"{exc.code}: {exc.message}"}, None
    if name in ("local_grants", "local_list", "local_read", "local_write",
                "office_open", "office_edit", "office_commit"):
        from ..localfiles import service as local_service
        from ..office import service as office_service
        user_id = (ctx or {}).get("user_id") or ""
        try:
            if name == "local_grants":
                return local_service.list_grants(user_id), None
            if name == "local_list":
                return local_service.list_dir(
                    str(args.get("grant_id") or ""), user_id,
                    str(args.get("path") or ""),
                    int(args.get("depth") or 1)), None
            if name == "local_read":
                return local_service.read_file(
                    str(args.get("grant_id") or ""), user_id,
                    str(args.get("path") or "")), None
            if name == "local_write":
                return local_service.write_file(
                    str(args.get("grant_id") or ""), user_id,
                    str(args.get("path") or ""),
                    args.get("content") or "",
                    str(args.get("encoding") or "text"),
                    str(args.get("expected_hash") or ""),
                    "agent"), None
            if name == "office_open":
                return office_service.open_document(
                    user_id, str(args.get("grant_id") or ""),
                    str(args.get("path") or "")), None
            if name == "office_edit":
                result = office_service.create_changeset(
                    str(args.get("doc_id") or ""), user_id,
                    args.get("ops") or [], True)
                if result.get("preview"):
                    result["preview"] = result["preview"][:6000]
                return result, None
            if name == "office_commit":
                return office_service.commit_changeset(
                    str(args.get("doc_id") or ""), user_id,
                    str(args.get("changeset_id") or ""),
                    str(args.get("expected_hash") or ""),
                    args.get("ops")), None
        except (local_service.LocalFileError,
                office_service.OfficeError) as exc:
            return {"error": f"{exc.code}: {exc.message}"}, None
    if name == "office_write":
        try:
            result = _office_write(session_id, args)
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"}, None
        artifact = (events.get_artifact(result["artifact_id"])
                    if result.get("artifact_id") else None)
        return result, artifact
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
        before = ""
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8",
                          errors="replace") as fh:
                    before = fh.read()
            except OSError:
                before = ""
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        events.add_file_revision(session_id, str(args.get("path") or ""),
                                 "write", before, content)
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
        events.add_file_revision(session_id, str(args.get("path") or ""),
                                 "edit", text, updated)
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
    if name == "file_read":
        try:
            path = _safe_path(session_id, args.get("path"))
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8",
                          errors="replace") as fh:
                    return {"content": fh.read(MAX_INLINE_OUTPUT)}, None
        except (ValueError, OSError):
            pass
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