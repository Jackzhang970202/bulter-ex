# -*- coding: utf-8 -*-
"""Minimal MCP stdio server exposing KnowLens experience/knowledge/skill tools.

Protocol: newline-delimited JSON-RPC 2.0 (MCP 2024-11-05 legacy shape).
Only protocol frames go to stdout; diagnostics go to stderr.
"""
from __future__ import annotations

import json
import sys

from . import db, experience_api, skills_api
from .kbstore import retrieval

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "knowlens", "version": "0.4.0"}


def _text(value) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2)


def _space(workspace: str | None, scope: str | None) -> str:
    return experience_api.resolve_space_id(workspace, scope)


def tool_experience_search(arguments: dict, _meta: dict) -> str:
    workspace = arguments.get("workspace")
    scope = arguments.get("scope")
    space_id = _space(workspace, scope)
    query = (arguments.get("query") or "").strip().lower()
    limit = max(1, min(int(arguments.get("limit") or 20), 100))
    rows = []
    for row in experience_api._rules(space_id):
        statement = (row.get("statement") or "")
        if not query or query in statement.lower():
            rows.append({"type": "rule", "id": row.get("id"), "statement": statement,
                         "ex_bad": row.get("ex_bad") or "", "ex_good": row.get("ex_good") or ""})
    for row in db.q(
        "SELECT id, kind, statement, status FROM candidates WHERE space_id=? "
        "AND status='pending' ORDER BY updated_at DESC LIMIT ?",
        (space_id, limit),
    ):
        statement = (row.get("statement") or "")
        if not query or query in statement.lower():
            rows.append({"type": "candidate", "id": row.get("id"),
                         "kind": row.get("kind"), "statement": statement})
    return _text({"space_id": space_id, "items": rows[:limit]})


def tool_experience_rules(arguments: dict, _meta: dict) -> str:
    space_id = _space(arguments.get("workspace"), arguments.get("scope"))
    return _text({"space_id": space_id, "items": experience_api._rules(space_id)})


def tool_experience_record(arguments: dict, _meta: dict) -> str:
    statement = (arguments.get("statement") or "").strip()
    if not statement:
        raise ValueError("statement 不能为空")
    payload = {
        "workspace": arguments.get("workspace"),
        "scope": arguments.get("scope"),
        "statement": statement,
        "kind": arguments.get("kind") or "experience",
        "evidence": arguments.get("evidence") or [],
        "source": "mcp",
    }
    return _text(experience_api.add_candidate(payload))


def tool_knowledge_search(arguments: dict, _meta: dict) -> str:
    query = (arguments.get("query") or "").strip()
    if not query:
        raise ValueError("query 不能为空")
    kb_ids = arguments.get("kb_ids") or []
    if not kb_ids:
        kb_ids = [row["id"] for row in db.q("SELECT id FROM libraries ORDER BY created_at DESC")]
    if not kb_ids:
        return _text({"items": [], "note": "知识库为空"})
    items = retrieval.search(
        kb_ids, query, int(arguments.get("limit") or 8),
        use_vector=bool(arguments.get("use_vector", True)),
        use_rerank=bool(arguments.get("use_rerank", True)),
    )
    return _text({"items": items})


def tool_knowledge_read(arguments: dict, _meta: dict) -> str:
    document_id = (arguments.get("document_id") or "").strip()
    if not document_id:
        raise ValueError("document_id 不能为空")
    limit = max(1, min(int(arguments.get("limit") or 8), 30))
    rows = db.q(
        "SELECT chunk_index, heading, page, content FROM chunks "
        "WHERE document_id=? AND enabled=1 ORDER BY chunk_index LIMIT ?",
        (document_id, limit),
    )
    return _text({"document_id": document_id, "chunks": rows})


def tool_skill_search(arguments: dict, _meta: dict) -> str:
    result = skills_api.catalog(
        q=arguments.get("query") or "",
        limit=int(arguments.get("limit") or 20),
        offset=int(arguments.get("offset") or 0),
    )
    return _text(result)


def tool_db_list_sources(arguments: dict, _meta: dict) -> str:
    from .platform.dbsource import registry
    return _text({"items": registry.list_sources()})


def tool_db_describe(arguments: dict, _meta: dict) -> str:
    from .platform.dbsource import introspect, registry
    source_id = str(arguments.get("source_id") or "")
    table_name = str(arguments.get("table") or "").strip()
    source = registry.get_public(source_id)
    if not source:
        raise ValueError("数据源不存在")
    schema = introspect.load_schema(source_id)
    if not schema:
        raise ValueError("该数据源尚未抓取元数据")
    tables = schema.get("tables") or []
    if table_name:
        table = introspect.find_table(schema, table_name)
        if not table:
            raise ValueError("表不存在或不在当前元数据中")
        return _text({
            "source": source,
            "table": {
                "schema": table.get("schema"),
                "name": table.get("name"),
                "comment": table.get("comment"),
                "columns": table.get("columns") or [],
                "primary_key": table.get("primary_key") or [],
                "foreign_keys": table.get("foreign_keys") or [],
                "sample_rows": (table.get("sample_rows") or [])[:2],
            },
        })
    return _text({
        "source": source,
        "tables": [
            {
                "schema": item.get("schema"),
                "name": item.get("name"),
                "comment": item.get("comment"),
                "columns": [column.get("name") for column in item.get("columns") or []],
            }
            for item in tables
        ],
    })


def tool_db_ask(arguments: dict, _meta: dict) -> str:
    from .platform.dbsource import ask as db_ask
    source_id = str(arguments.get("source_id") or "")
    question = str(arguments.get("question") or "").strip()
    if not source_id or not question:
        raise ValueError("source_id 和 question 不能为空")
    result = db_ask.ask(source_id, question, user_id="mcp")
    if not result.get("ok"):
        raise ValueError(result.get("error") or "数据库问数失败")
    payload = result.get("result") or {}
    rows = payload.get("rows") or []
    return _text({
        "mode": result.get("mode"),
        "summary": result.get("summary") or "",
        "sql": result.get("sql") or "",
        "tables": result.get("tables") or [],
        "columns": payload.get("columns") or [],
        "rows": rows[:50],
        "row_count": payload.get("row_count") or len(rows),
        "truncated": bool(payload.get("truncated")),
        "chart": result.get("chart"),
        "citations": result.get("citations") or [],
    })


def tool_db_query(arguments: dict, _meta: dict) -> str:
    from .platform.dbsource import guard, introspect, registry
    source_id = str(arguments.get("source_id") or "")
    sql = str(arguments.get("sql") or "").strip()
    source = registry.get_source(source_id)
    if not source:
        raise ValueError("数据源不存在")
    schema = introspect.load_schema(source_id)
    if not schema:
        raise ValueError("该数据源尚未抓取元数据")
    checked = guard.validate_sql(sql, source.get("dialect"), schema, max_rows=200)
    result = registry.connector_for(source).query(
        checked["sql"], max_rows=200, timeout_ms=30000,
    )
    return _text({
        "columns": result.get("columns") or [],
        "rows": (result.get("rows") or [])[:50],
        "row_count": result.get("row_count") or 0,
        "truncated": bool(result.get("truncated")),
    })


def tool_skill_install(arguments: dict, _meta: dict) -> str:
    return _text(skills_api.install({"id": arguments.get("id")}))


TOOLS = [
    {
        "name": "experience_search",
        "description": "检索已审核经验规则和待审核候选；回答业务问题前可先查这里。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "关键词；为空返回全部"},
                "workspace": {"type": "string", "description": "工作区标识，默认 default"},
                "scope": {"type": "string", "enum": ["workspace", "global"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "experience_rules",
        "description": "列出当前工作区或全局已审核生效的经验规则。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string"},
                "scope": {"type": "string", "enum": ["workspace", "global"]},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "experience_record",
        "description": "记录一条待审核经验/规则候选，不会直接生效。",
        "inputSchema": {
            "type": "object",
            "required": ["statement"],
            "properties": {
                "statement": {"type": "string"},
                "kind": {"type": "string", "enum": ["experience", "rule", "failure", "preference", "fact"]},
                "workspace": {"type": "string"},
                "scope": {"type": "string", "enum": ["workspace", "global"]},
                "evidence": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "knowledge_search",
        "description": "在企业知识库中检索带出处的片段。",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string"},
                "kb_ids": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
                "use_vector": {"type": "boolean"},
                "use_rerank": {"type": "boolean"},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "knowledge_read",
        "description": "读取指定知识库文档的分块正文。",
        "inputSchema": {
            "type": "object",
            "required": ["document_id"],
            "properties": {
                "document_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "skill_search",
        "description": "搜索 KnowLens 技能目录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                "offset": {"type": "integer", "minimum": 0},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "skill_install",
        "description": "安装技能到 ~/.knowlens/skills，供后续会话使用。",
        "inputSchema": {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "string"}},
        },
    },
    {
        "name": "db_list_sources",
        "description": "列出已配置的数据库数据源（id/名称/类型/状态）。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "db_describe",
        "description": "读取指定数据源的表结构；不传 table 时返回表清单。",
        "inputSchema": {
            "type": "object",
            "required": ["source_id"],
            "properties": {
                "source_id": {"type": "string"},
                "table": {"type": "string"},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "db_ask",
        "description": "对指定数据库数据源提问。返回结论、SQL、结果表和图表配置。",
        "inputSchema": {
            "type": "object",
            "required": ["source_id", "question"],
            "properties": {
                "source_id": {"type": "string"},
                "question": {"type": "string"},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "db_query",
        "description": "在指定数据源执行只读 SQL（单条 SELECT/WITH）。",
        "inputSchema": {
            "type": "object",
            "required": ["source_id", "sql"],
            "properties": {
                "source_id": {"type": "string"},
                "sql": {"type": "string"},
            },
        },
        "annotations": {"readOnlyHint": True},
    },
]

HANDLERS = {
    "experience_search": tool_experience_search,
    "experience_rules": tool_experience_rules,
    "experience_record": tool_experience_record,
    "knowledge_search": tool_knowledge_search,
    "knowledge_read": tool_knowledge_read,
    "skill_search": tool_skill_search,
    "skill_install": tool_skill_install,
    "db_list_sources": tool_db_list_sources,
    "db_describe": tool_db_describe,
    "db_ask": tool_db_ask,
    "db_query": tool_db_query,
}


def _send(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error(request_id, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": request_id,
           "error": {"code": code, "message": message}})


def handle(request: dict) -> None:
    method = request.get("method")
    request_id = request.get("id")
    if method == "initialize":
        _send({"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }})
        return
    if method in ("notifications/initialized", "initialized"):
        return
    if method == "ping":
        _send({"jsonrpc": "2.0", "id": request_id, "result": {}})
        return
    if method == "tools/list":
        _send({"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}})
        return
    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handler = HANDLERS.get(name)
        if not handler:
            _error(request_id, -32601, "unknown tool: " + str(name))
            return
        try:
            text = handler(arguments, params.get("_meta") or {})
            _send({"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": text}],
                "isError": False,
            }})
        except Exception as exc:
            _send({"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": "%s: %s" % (type(exc).__name__, exc)}],
                "isError": True,
            }})
        return
    if request_id is not None:
        _error(request_id, -32601, "unknown method: " + str(method))


def main() -> int:
    # The stdio entry does not go through FastAPI startup, so create the
    # SQLite schema before the first tool call.
    db.init()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except Exception:
            _error(None, -32700, "invalid json")
            continue
        handle(request)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())