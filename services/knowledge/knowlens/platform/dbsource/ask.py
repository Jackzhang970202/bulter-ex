# -*- coding: utf-8 -*-
"""Database question answering.

The flow mirrors the existing Excel question path: inspect the source, ask the
model for an executable query, execute it locally, then let the model explain
the *real* result. No result is ever invented by the model.
"""
from __future__ import annotations

import json
import re
import time

from .. import context as pf_context
from .. import llm_client, services
from . import guard, introspect, prompts, registry

RECALL_LIMIT = 12
SCHEMA_BUDGET = 12_000
MAX_REPAIR_ROUNDS = 2
MAX_ROWS = 5000


def _stage(callback, name: str, detail: str = ""):
    if callback:
        try:
            callback(name, detail)
        except Exception:
            pass


def _tokens(text: str) -> set[str]:
    text = (text or "").lower()
    tokens = set(re.findall(r"[a-z0-9_]{2,}", text))
    chinese = re.sub(r"[^一-鿿]", "", text)
    for i in range(len(chinese) - 1):
        tokens.add(chinese[i:i + 2])
    return {token for token in tokens if token not in {
        "多少", "哪些", "哪个", "什么", "怎么", "如何", "是否", "可以",
        "统计", "分析", "数据", "情况", "一下", "这个", "那个",
    }}


def _last_sql_tables(sql: str) -> set[str]:
    return {
        name.lower().split(".")[-1]
        for name in re.findall(
            r"\b(?:from|join)\s+([A-Za-z_][\w.]*)", sql or "", re.I
        )
    }


def recall(question: str, schema: dict, last_sql: str = "",
           limit: int = RECALL_LIMIT) -> list[dict]:
    tables = list(schema.get("tables") or [])
    if len(tables) <= limit:
        return tables
    tokens = _tokens(question)
    pinned = _last_sql_tables(last_sql)
    scored = []
    for table in tables:
        name = str(table.get("name") or "").lower()
        comment = str(table.get("comment") or "").lower()
        columns = table.get("columns") or []
        score = 0
        for token in tokens:
            if token in name:
                score += 5
            if token in comment:
                score += 4
            for column in columns:
                if token in str(column.get("name") or "").lower():
                    score += 2
                if token in str(column.get("comment") or "").lower():
                    score += 1
        if name in pinned:
            score += 100
        scored.append((score, name, table))
    scored.sort(key=lambda item: (-item[0], item[1]))
    picked = [item[2] for item in scored[:limit]]
    # If nothing matched, still give the model the first few tables rather than
    # an empty schema; the model can decide they are irrelevant.
    return picked


def _as_float(value, default: float = 0.5) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _safe_text(value, limit: int = 200) -> str:
    text = str(value or "")
    text = text.replace("<", "‹").replace(">", "›")
    return text[:limit]


def _render_schema(selected: list[dict], schema: dict) -> str:
    blocks = []
    used = set()
    for table in selected:
        lines = []
        title = f"### {_safe_text(table.get('schema'), 80)}.{_safe_text(table.get('name'), 80)}"
        if table.get("comment"):
            title += f"（{_safe_text(table['comment'], 80)}）"
        if table.get("row_estimate"):
            title += f"，约 {table['row_estimate']} 行"
        lines.append(title)
        fk_map = {}
        for fk in table.get("foreign_keys") or []:
            for column in fk.get("columns") or []:
                fk_map[column] = f"{fk.get('ref_schema') or ''}.{fk.get('ref_table')}.{','.join(fk.get('ref_columns') or [])}"
        primary = set(table.get("primary_key") or [])
        for column in table.get("columns") or []:
            bits = [f"- {_safe_text(column.get('name'), 80)} {_safe_text(column.get('type'), 60)}"]
            if column.get("name") in primary:
                bits.append("PK")
            if column.get("name") in fk_map:
                bits.append(f"FK -> {_safe_text(fk_map[column['name']], 120)}")
            if not column.get("nullable"):
                bits.append("NOT NULL")
            if column.get("comment"):
                bits.append(_safe_text(column["comment"], 120))
            lines.append(" ".join(bits))
        samples = table.get("sample_rows") or []
        if samples:
            lines.append("样例：" + _safe_text(
                json.dumps(samples[:2], ensure_ascii=False, default=str), 700
            ))
        block = "\n".join(lines)
        if blocks and sum(len(item) for item in blocks) + len(block) > SCHEMA_BUDGET:
            break
        blocks.append(block)
        used.add(f"{table.get('schema')}.{table.get('name')}")

    rest = [
        f"{_safe_text(table.get('schema'), 80)}.{_safe_text(table.get('name'), 80)}"
        + (f"（{_safe_text(table.get('comment'), 40)}）" if table.get("comment") else "")
        for table in schema.get("tables") or []
        if f"{table.get('schema')}.{table.get('name')}" not in used
    ]
    text = "## 可用表（只能使用以下表和字段）\n\n" + "\n\n".join(blocks)
    if rest:
        text += "\n\n## 其他表（仅名称，未展开）\n" + ", ".join(rest[:300])
    return text


def _parse_sql_object(raw: str) -> dict:
    obj = llm_client.parse_json(raw)
    if isinstance(obj, dict) and str(obj.get("sql") or "").strip():
        obj["sql"] = str(obj["sql"]).strip()
        return obj
    text = (raw or "").strip()
    text = re.sub(r"^```(?:sql|json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"(?is)\b(with\b.+|\bselect\b.+)", text)
    if match:
        return {"sql": match.group(1).strip(), "tables": [], "assumptions": [],
                "confidence": 0.4, "need_clarification": False,
                "clarification": ""}
    raise ValueError("模型没有返回可解析的 SQL")


def _history_text(history) -> str:
    lines = []
    for item in (history or [])[-3:]:
        if not isinstance(item, dict):
            continue
        question = str(item.get("q") or item.get("question") or "").strip()
        answer = str(item.get("a") or item.get("answer") or "").strip()
        if question:
            lines.append(f"问：{question[:300]}")
        if answer:
            lines.append(f"答：{answer[:300]}")
    return "\n".join(lines)


def _classify_db_error(exc: Exception) -> tuple[bool, str, str]:
    text = str(exc) or type(exc).__name__
    text = re.sub(r"(password\s*=\s*)[^\s,;]+", r"\1***", text, flags=re.I)
    known_code = str(getattr(exc, "code", "") or "")
    if known_code in {"DB_DRIVER_MISSING", "DB_UNSUPPORTED", "DB_CONFIG"}:
        return True, known_code, text
    pgcode = str(getattr(exc, "pgcode", "") or "")
    if pgcode in {"28P01", "28000"}:
        return True, "DB_AUTH_FAILED", "用户名或密码错误"
    if pgcode == "42501":
        return True, "DB_PERMISSION_DENIED", "数据库账号没有查询权限"
    if pgcode == "57014":
        return True, "DB_TIMEOUT", "查询超过数据库超时限制，请缩小范围"
    if pgcode in {"08001", "08003", "08006", "08004"}:
        return True, "DB_CONNECT_FAILED", "无法连接数据库，请检查网络、端口和 SSL"
    if pgcode == "42P01":
        return False, "SQL_UNKNOWN_TABLE", f"表不存在: {text[:300]}"
    if pgcode == "42703":
        return False, "SQL_UNKNOWN_COLUMN", f"列不存在: {text[:300]}"
    if pgcode == "42601":
        return False, "SQL_SYNTAX", f"SQL 语法错误: {text[:300]}"
    if pgcode == "3D000":
        return True, "DB_CONNECT_FAILED", "数据库不存在"

    code = None
    try:
        code = int(exc.args[0])  # PyMySQL / MySQLdb
    except Exception:
        pass
    if code == 1045:
        return True, "DB_AUTH_FAILED", "用户名或密码错误"
    if code in {1044, 1142}:
        return True, "DB_PERMISSION_DENIED", "数据库账号没有查询权限"
    if code in {1146, 1051}:
        return False, "SQL_UNKNOWN_TABLE", f"表不存在: {text[:300]}"
    if code == 1054:
        return False, "SQL_UNKNOWN_COLUMN", f"列不存在: {text[:300]}"
    if code == 1064:
        return False, "SQL_SYNTAX", f"SQL 语法错误: {text[:300]}"
    if code in {1205, 1213}:
        return True, "DB_TIMEOUT", "数据库锁等待超时"
    if code == 3024:
        return True, "DB_TIMEOUT", "查询超过数据库超时限制"

    low = text.lower()
    if "timed out" in low or "timeout" in low:
        return True, "DB_TIMEOUT", "查询超时，请缩小范围"
    if "access denied" in low or "authentication" in low:
        return True, "DB_AUTH_FAILED", "用户名或密码错误"
    if "does not exist" in low or "doesn't exist" in low or "unknown table" in low:
        return False, "SQL_UNKNOWN_TABLE", text[:300]
    if "unknown column" in low:
        return False, "SQL_UNKNOWN_COLUMN", text[:300]
    if "syntax" in low:
        return False, "SQL_SYNTAX", text[:300]
    if "connect" in low or "could not connect" in low:
        return True, "DB_CONNECT_FAILED", "无法连接数据库"
    return False, "DB_ERROR", text[:300]


def _audit(source_id: str, user_id: str, question: str, sql: str,
           status: str, row_count: int, ms: int, error: str = ""):
    try:
        from ... import db
        db.x(
            "INSERT INTO pf_db_audit(id,source_id,user_id,question,sql,status,"
            "row_count,ms,error,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (services.uid("dba_"), source_id, user_id or "", question[:1000],
             sql[:20_000] if sql else "", status, int(row_count or 0),
             int(ms or 0), (error or "")[:1000], services.now()),
        )
    except Exception:
        pass


def _fail(source_id: str, user_id: str, question: str, code: str,
          message: str, sql: str = "", started: float = 0,
          trace: dict | None = None, status: str = "error") -> dict:
    ms = int((time.time() - started) * 1000) if started else 0
    _audit(source_id, user_id, question, sql, status, 0, ms, message)
    return {
        "ok": False,
        "mode": "db",
        "error": message,
        "code": code,
        "sql": sql or "",
        "result": None,
        "chart": None,
        "tables": [],
        "citations": [],
        "ms": ms,
        "trace": trace or {},
    }


def _fallback_summary(columns, rows, truncated: bool) -> str:
    count = len(rows or [])
    lines = ["## 1. 结论", f"查询返回 {count} 行数据。"]
    if columns and rows:
        lines.append("\n## 2. 数据依据")
        lines.append("| " + " | ".join(str(c) for c in columns) + " |")
        lines.append("|" + "|".join("---" for _ in columns) + "|")
        for row in rows[:5]:
            lines.append("| " + " | ".join(str(v) for v in row) + " |")
        if truncated:
            lines.append(f"\n仅展示前 {count} 行。")
    lines.append("\n## 3. 口径与注意事项")
    lines.append("结果由本地只读查询执行；模型总结暂不可用，已直接展示原始结果。")
    return "\n".join(lines)


def _complete_text(messages, **kwargs) -> str:
    """Complete with one retry for empty responses.

    Some OpenAI/Anthropic-compatible relays intermittently return an empty
    assistant message; a single short retry makes the report/chart path much
    more stable without changing the SQL execution path.
    """
    last_error = None
    for attempt in range(3):
        try:
            out = llm_client.complete(messages, **kwargs)
            text = (out.get("text") or "").strip()
            if text:
                return text
        except llm_client.LLMError as exc:
            last_error = exc
        if attempt < 2:
            time.sleep(0.8 + attempt * 1.2)
    if last_error:
        raise last_error
    return ""


def _chart(question: str, columns, rows) -> dict | None:
    if not rows or len(columns or []) < 2:
        return None
    try:
        text = _complete_text([
            {"role": "system", "content": prompts.CHART_SYSTEM},
            {"role": "user", "content": prompts.chart_user(question, columns, rows)},
        ], temperature=0.2, max_tokens=4000)
        obj = llm_client.parse_json(text)
        if not isinstance(obj, dict) or obj.get("chart_needed") is False:
            return None
        return obj if obj.get("series") or obj.get("xAxis") else None
    except Exception:
        return None


def ask(source_id: str, question: str, history=None, on_stage=None,
        kb_ids=None, last_sql: str = "", user_id: str = "") -> dict:
    started = time.time()
    previous_sql = str(last_sql or "").strip()
    question = (question or "").strip()
    if not question:
        return _fail(source_id, user_id, question, "BAD_REQUEST", "问题不能为空",
                     started=started)

    source = registry.get_source(source_id)
    if not source:
        return _fail(source_id, user_id, question, "DB_NOT_FOUND", "数据源不存在",
                     started=started)
    schema = introspect.load_schema(source_id)
    if not schema or not schema.get("tables"):
        return _fail(source_id, user_id, question, "SCHEMA_MISSING",
                     "请先抓取表结构（元数据）", started=started)
    if registry.schema_is_stale(source):
        _stage(on_stage, "schema", "元数据可能过期，建议重新抓取")

    _stage(on_stage, "schema", f"已加载 {len(schema.get('tables') or [])} 张表")
    plan = pf_context.plan(question, kb_ids=kb_ids)
    kb_hits, kb_text = [], ""
    if plan.get("use_kb"):
        _stage(on_stage, "knowledge", plan.get("reason") or "检索业务口径")
        try:
            hits = pf_context.retrieve(question, kb_ids=kb_ids)
            kb_hits, kb_text = pf_context.render(hits, budget=3000)
        except Exception:
            kb_hits, kb_text = [], ""

    selected = recall(question, schema, last_sql=previous_sql)
    _stage(on_stage, "recall", f"选择相关表 {len(selected)} 张")
    schema_text = _render_schema(selected, schema)
    history_text = _history_text(history)

    max_rows = int((source.get("options") or {}).get("max_rows") or 200)
    max_rows = max(1, min(max_rows, MAX_ROWS))
    timeout_ms = int((source.get("options") or {}).get("timeout_ms") or 30_000)
    timeout_ms = max(1000, min(timeout_ms, 120_000))

    last_sql = ""
    last_error = ""
    checked = None
    data = None
    confidence = 0.0
    assumptions = []
    attempts = 0

    for attempt in range(1, MAX_REPAIR_ROUNDS + 2):
        attempts = attempt
        # Retry generation when the previous attempt never produced SQL;
        # repair prompts are only useful once we have something to repair.
        if attempt == 1 or not last_sql:
            _stage(on_stage, "sql_generation", "生成 SQL")
            messages = [
                {"role": "system", "content": prompts.sql_system(source["dialect"])},
                {"role": "user", "content": prompts.sql_user(
                    question, schema_text, history_text, kb_text, previous_sql)},
            ]
        else:
            _stage(on_stage, "repair", f"修复 SQL（第 {attempt - 1} 轮）")
            messages = [
                {"role": "system", "content": prompts.REPAIR_SYSTEM},
                {"role": "user", "content": prompts.repair_user(
                    question, last_sql, last_error, schema_text, history_text)},
            ]
        try:
            raw = _complete_text(messages, temperature=0.1, max_tokens=5000)
            obj = _parse_sql_object(raw)
        except llm_client.LLMError as exc:
            return _fail(source_id, user_id, question, "MODEL_FAILED",
                         f"模型服务不可用: {exc.message}", last_sql, started)
        except Exception as exc:
            last_error = str(exc)[:500]
            continue

        if obj.get("need_clarification"):
            clarification = str(obj.get("clarification") or "").strip()
            summary = clarification or "这个问题需要先确认一个口径，请补充时间范围或统计对象。"
            return {
                "ok": True,
                "mode": "clarify",
                "summary": summary,
                "sql": "",
                "result": None,
                "chart": None,
                "tables": [],
                "citations": pf_context.citations(kb_hits),
                "ms": int((time.time() - started) * 1000),
                "trace": {"tables_considered": len(selected),
                          "repair_rounds": attempt - 1,
                          "confidence": _as_float(obj.get("confidence"))},
            }

        last_sql = str(obj.get("sql") or "").strip()
        confidence = _as_float(obj.get("confidence"))
        assumptions = [str(item) for item in (obj.get("assumptions") or []) if str(item).strip()]
        _stage(on_stage, "validation", "校验只读 SQL")
        try:
            checked = guard.validate_sql(
                last_sql, source["dialect"], schema, max_rows=max_rows)
        except guard.SqlRejected as exc:
            last_error = exc.message
            if exc.code == "SQL_REJECTED":
                return _fail(source_id, user_id, question, exc.code,
                             exc.message, last_sql, started,
                             {"tables_considered": len(selected),
                              "repair_rounds": attempt - 1},
                             status="rejected")
            continue

        _stage(on_stage, "execution", "执行只读查询")
        try:
            connector = registry.connector_for(source)
            data = connector.query(checked["sql"], max_rows=max_rows,
                                   timeout_ms=timeout_ms)
            break
        except Exception as exc:
            fatal, code, message = _classify_db_error(exc)
            last_error = message
            if fatal:
                return _fail(source_id, user_id, question, code, message,
                             last_sql, started,
                             {"tables_considered": len(selected),
                              "repair_rounds": attempt - 1})
            continue

    if data is None or checked is None:
        return _fail(source_id, user_id, question, "SQL_SYNTAX",
                     f"无法生成可执行 SQL: {last_error[:300]}", last_sql, started,
                     {"tables_considered": len(selected),
                      "repair_rounds": max(0, attempts - 1)})

    columns = data.get("columns") or []
    rows = data.get("rows") or []
    truncated = bool(data.get("truncated"))
    _audit(source_id, user_id, question, last_sql, "ok", len(rows),
           data.get("ms") or 0)

    _stage(on_stage, "report_generation", "生成结论与依据")
    summary = ""
    try:
        summary = _complete_text([
            {"role": "system", "content": prompts.REPORT_SYSTEM},
            {"role": "user", "content": prompts.report_user(
                question, last_sql, columns, rows, truncated, kb_text,
                row_count=len(rows))},
        ], temperature=0.2, max_tokens=6000)
    except Exception:
        summary = ""
    if len(summary) < 20:
        summary = _fallback_summary(columns, rows, truncated)

    if kb_text:
        try:
            _stage(on_stage, "knowledge_merge", "合并数据库结果与知识库口径")
            text = _complete_text([
                {"role": "system", "content": prompts.SYNTH_SYSTEM},
                {"role": "user", "content": prompts.synth_user(
                    question, last_sql, columns, rows, truncated, summary, kb_text,
                    row_count=len(rows))},
            ], temperature=0.2, max_tokens=6000)
            if len(text) >= 20:
                summary = text
        except Exception:
            pass

    _stage(on_stage, "chart_generation", "判断是否需要图表")
    chart = _chart(question, columns, rows)
    _stage(on_stage, "done", f"完成，返回 {len(rows)} 行")
    return {
        "ok": True,
        "mode": "db",
        "summary": summary,
        "sql": last_sql,
        "result": {
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
        },
        "chart": chart,
        "tables": checked.get("tables") or [],
        "citations": pf_context.citations(kb_hits),
        "ms": int((time.time() - started) * 1000),
        "trace": {
            "tables_considered": len(selected),
            "repair_rounds": max(0, attempts - 1),
            "confidence": confidence,
            "assumptions": assumptions,
        },
    }