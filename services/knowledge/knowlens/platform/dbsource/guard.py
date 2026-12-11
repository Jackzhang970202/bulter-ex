# -*- coding: utf-8 -*-
"""Read-only SQL validation.

This module is deliberately independent from the model output: even if a
prompt injection convinces the model to emit a write statement, it cannot pass
the AST checks and the database session is read-only as well.
"""
from __future__ import annotations

import re

FORBIDDEN_NODES = (
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter",
    "TruncateTable", "Command", "Transaction", "Copy", "Into", "Lock",
    "Grant", "Set", "Use", "Analyze", "Vacuum",
)

# Read-only SELECT is not enough to stop server-side file/OS access through
# functions. These names are blocked for both PostgreSQL and MySQL.
DANGEROUS_FUNCTIONS = {
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "pg_file_write", "pg_file_rename", "pg_file_unlink", "pg_logdir_ls",
    "pg_execute_server_program", "pg_terminate_backend", "pg_cancel_backend",
    "lo_import", "lo_export", "dblink", "dblink_exec", "dblink_connect",
    "set_config", "load_file", "sys_exec", "sys_eval",
}


class SqlRejected(Exception):
    def __init__(self, message: str, code: str = "SQL_REJECTED"):
        super().__init__(message)
        self.code = code
        self.message = message


def _forbidden_types():
    try:
        from sqlglot import exp
    except ImportError as exc:  # pragma: no cover - packaging guard
        raise SqlRejected("当前安装包未包含 SQL 校验组件（sqlglot）",
                          "DB_DRIVER_MISSING") from exc
    return tuple(getattr(exp, name) for name in FORBIDDEN_NODES
                 if hasattr(exp, name))


def _allowed_tables(schema: dict) -> tuple[set[str], set[str]]:
    full, bare = set(), set()
    counts: dict[str, int] = {}
    for table in schema.get("tables") or []:
        name = str(table.get("name") or "").strip().lower()
        schema_name = str(table.get("schema") or "").strip().lower()
        if not name:
            continue
        full.add(f"{schema_name}.{name}" if schema_name else name)
        bare.add(name)
        counts[name] = counts.get(name, 0) + 1
    # Bare names are only safe when they are unique across schemas.
    unique_bare = {name for name, count in counts.items() if count == 1}
    return full, unique_bare


def validate_sql(sql: str, dialect: str, schema: dict,
                 max_rows: int = 200) -> dict:
    try:
        import sqlglot
        from sqlglot import exp
    except ImportError as exc:  # pragma: no cover - packaging guard
        raise SqlRejected("当前安装包未包含 SQL 校验组件（sqlglot）",
                          "DB_DRIVER_MISSING") from exc

    text = str(sql or "").strip()
    if not text:
        raise SqlRejected("没有生成 SQL", "SQL_SYNTAX")
    if len(text) > 20_000:
        raise SqlRejected("SQL 过长", "SQL_REJECTED")

    # Strip exactly one trailing semicolon; any other semicolon is a second
    # statement attempt.
    if text.endswith(";"):
        text = text[:-1].rstrip()
    if ";" in text:
        raise SqlRejected("不允许多语句", "SQL_REJECTED")
    if re.search(r"--|/\*|#", text):
        raise SqlRejected("SQL 中不允许注释", "SQL_REJECTED")

    read = "mysql" if str(dialect).lower() == "mysql" else "postgres"
    try:
        statements = sqlglot.parse(text, read=read)
    except Exception as exc:
        raise SqlRejected(f"SQL 语法错误: {str(exc)[:300]}", "SQL_SYNTAX") from exc

    statements = [item for item in statements if item is not None]
    if len(statements) != 1:
        raise SqlRejected("只允许单条 SQL", "SQL_REJECTED")
    root = statements[0]
    if not isinstance(root, (exp.Select, exp.Union)):
        raise SqlRejected(
            f"只允许 SELECT / WITH 查询，当前为 {type(root).__name__}",
            "SQL_REJECTED",
        )

    forbidden = _forbidden_types()
    for node in root.walk():
        if isinstance(node, forbidden):
            raise SqlRejected(
                f"检测到非只读语句片段: {type(node).__name__}",
                "SQL_REJECTED",
            )

    for func in root.find_all(exp.Func):
        name = str(getattr(func, "name", "") or "").lower()
        if name in DANGEROUS_FUNCTIONS:
            raise SqlRejected(
                f"不允许调用数据库函数: {name}", "SQL_REJECTED",
            )

    full_allowed, bare_allowed = _allowed_tables(schema)
    cte_names = {
        str(cte.alias_or_name or "").lower()
        for cte in root.find_all(exp.CTE)
    }
    tables = []
    for table in root.find_all(exp.Table):
        name = str(table.name or "").strip()
        if not name:
            continue
        schema_name = str(table.db or "").strip()
        full = f"{schema_name}.{name}".lower() if schema_name else name.lower()
        bare = name.lower()
        if bare in cte_names:
            continue
        if full in full_allowed:
            tables.append(full)
            continue
        if not schema_name and bare in bare_allowed:
            tables.append(bare)
            continue
        raise SqlRejected(
            f"SQL 使用了元数据中不存在的表: {full}",
            "SQL_UNKNOWN_TABLE",
        )

    limit = max(1, min(int(max_rows or 200), 5000))
    # Wrap instead of mutating the AST: this also caps queries that already
    # carry a larger LIMIT, and works for UNION / WITH on both dialects.
    checked = f"SELECT * FROM ({text}) AS _kl_sub LIMIT {limit + 1}"
    return {"sql": checked, "tables": sorted(set(tables)), "limit": limit}