# -*- coding: utf-8 -*-
"""Schema introspection.

The canonical schema snapshot is written to DATA/db_sources/<id>/schema.json.
It intentionally includes primary keys, foreign keys, indexes and a few sample
rows, because those are what make joins and column semantics reliable.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from decimal import Decimal

from . import registry
from .connectors import DbError

MAX_TABLES = 500
MAX_COLUMNS = 200
SAMPLE_ROWS = 3
SAMPLE_COLUMNS = 50
MAX_STRING = 120


def _stage(callback, name: str, detail: str = ""):
    if callback:
        try:
            callback(name, detail)
        except Exception:
            pass


def _q_pg(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _q_mysql(name: str) -> str:
    return "`" + str(name).replace("`", "``") + "`"


def _sample_value(value):
    if value is None or isinstance(value, (int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(value)} bytes>"
    text = str(value)
    return text[:MAX_STRING] + ("…" if len(text) > MAX_STRING else "")


def _split_names(raw: str):
    names = []
    for part in (raw or "").split(","):
        name = part.strip().strip('"').strip("`").strip()
        if name:
            names.append(name)
    return names


def _parse_pg_constraint(kind: str, definition: str) -> dict:
    text = definition or ""
    if kind == "p":
        match = re.search(r"PRIMARY KEY\s*\(([^)]+)\)", text, re.I)
        return {"primary_key": _split_names(match.group(1)) if match else []}
    if kind == "u":
        match = re.search(r"UNIQUE\s*\(([^)]+)\)", text, re.I)
        return {"unique": _split_names(match.group(1)) if match else []}
    if kind == "f":
        match = re.search(
            r"FOREIGN KEY\s*\(([^)]+)\)\s*REFERENCES\s+([^\s(]+)\s*\(([^)]+)\)",
            text, re.I,
        )
        if not match:
            return {}
        ref = match.group(2).strip().strip('"')
        ref_schema, _, ref_table = ref.rpartition(".")
        return {
            "foreign_key": {
                "columns": _split_names(match.group(1)),
                "ref_schema": ref_schema.strip('"'),
                "ref_table": ref_table.strip('"') or ref,
                "ref_columns": _split_names(match.group(3)),
            }
        }
    return {}


def _postgres_schema(connector, schema_name: str) -> list[dict]:
    with connector.connection(60_000) as conn:
        cur = conn.cursor()
        if schema_name:
            schemas = [schema_name]
        else:
            cur.execute(
                "SELECT nspname FROM pg_namespace "
                "WHERE nspname NOT LIKE 'pg\\_%' ESCAPE '\\' "
                "AND nspname <> 'information_schema' ORDER BY 1"
            )
            schemas = [row[0] for row in cur.fetchall()]
        if not schemas:
            return []

        cur.execute(
            "SELECT n.nspname, c.relname, c.relkind, "
            "       obj_description(c.oid, 'pg_class') AS comment, "
            "       c.reltuples::bigint AS row_estimate "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind IN ('r','v','m','p') AND n.nspname = ANY(%s) "
            "ORDER BY n.nspname, c.relname LIMIT %s",
            (schemas, MAX_TABLES),
        )
        table_rows = cur.fetchall()

        tables: dict[str, dict] = {}
        for nspname, relname, relkind, comment, row_estimate in table_rows:
            key = f"{nspname}.{relname}"
            kind = {"r": "table", "v": "view", "m": "materialized_view",
                    "p": "table"}.get(relkind, "table")
            tables[key] = {
                "schema": nspname,
                "name": relname,
                "kind": kind,
                "comment": comment or "",
                "row_estimate": int(row_estimate) if row_estimate and row_estimate > 0 else None,
                "columns": [],
                "primary_key": [],
                "foreign_keys": [],
                "uniques": [],
                "indexes": [],
                "sample_rows": [],
            }

        cur.execute(
            "SELECT n.nspname, c.relname, a.attname, "
            "       format_type(a.atttypid, a.atttypmod) AS data_type, "
            "       a.attnotnull, pg_get_expr(d.adbin, d.adrelid) AS column_default, "
            "       col_description(c.oid, a.attnum) AS comment "
            "FROM pg_attribute a "
            "JOIN pg_class c ON c.oid = a.attrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
            "WHERE a.attnum > 0 AND NOT a.attisdropped "
            "  AND c.relkind IN ('r','v','m','p') AND n.nspname = ANY(%s) "
            "ORDER BY n.nspname, c.relname, a.attnum",
            (schemas,),
        )
        for nspname, relname, name, data_type, notnull, default, comment in cur.fetchall():
            table = tables.get(f"{nspname}.{relname}")
            if not table or len(table["columns"]) >= MAX_COLUMNS:
                continue
            table["columns"].append({
                "name": name,
                "type": data_type,
                "nullable": not bool(notnull),
                "default": default,
                "comment": comment or "",
            })

        cur.execute(
            "SELECT n.nspname, c.relname, con.conname, con.contype, "
            "       pg_get_constraintdef(con.oid) AS definition "
            "FROM pg_constraint con "
            "JOIN pg_class c ON c.oid = con.conrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE con.contype IN ('p','f','u') AND n.nspname = ANY(%s) "
            "ORDER BY n.nspname, c.relname, con.conname",
            (schemas,),
        )
        for nspname, relname, conname, contype, definition in cur.fetchall():
            table = tables.get(f"{nspname}.{relname}")
            if not table:
                continue
            parsed = _parse_pg_constraint(contype, definition)
            if parsed.get("primary_key"):
                table["primary_key"] = parsed["primary_key"]
            if parsed.get("unique"):
                table["uniques"].append({
                    "name": conname, "columns": parsed["unique"],
                })
            if parsed.get("foreign_key"):
                fk = parsed["foreign_key"]
                fk["name"] = conname
                table["foreign_keys"].append(fk)

        cur.execute(
            "SELECT schemaname, tablename, indexname, indexdef "
            "FROM pg_indexes WHERE schemaname = ANY(%s) "
            "ORDER BY schemaname, tablename, indexname",
            (schemas,),
        )
        for nspname, relname, indexname, indexdef in cur.fetchall():
            table = tables.get(f"{nspname}.{relname}")
            if table:
                table["indexes"].append({"name": indexname, "definition": indexdef})

    _attach_samples(connector, list(tables.values()), "postgres")
    return list(tables.values())


def _attach_samples(connector, tables: list[dict], dialect: str):
    quote = _q_pg if dialect == "postgres" else _q_mysql
    try:
        with connector.connection(30_000) as conn:
            for table in tables:
                columns = table.get("columns") or []
                if not columns:
                    continue
                selected = [c["name"] for c in columns[:SAMPLE_COLUMNS]]
                sql = (
                    "SELECT " + ", ".join(quote(name) for name in selected) +
                    f" FROM {quote(table['schema'])}.{quote(table['name'])} "
                    f"LIMIT {SAMPLE_ROWS}"
                )
                try:
                    cur = conn.cursor()
                    cur.execute(sql)
                    names = [desc[0] for desc in cur.description]
                    rows = cur.fetchall()
                    table["sample_rows"] = [
                        {str(name): _sample_value(value)
                         for name, value in zip(names, row)}
                        for row in rows
                    ]
                except Exception:
                    table["sample_rows"] = []
                    try:
                        conn.rollback()
                    except Exception:
                        pass
    except Exception:
        for table in tables:
            table.setdefault("sample_rows", [])


def _mysql_schema(connector, schema_name: str) -> list[dict]:
    database = schema_name or connector.database
    if not database:
        raise DbError("DB_CONFIG", "MySQL 需要 database")
    with connector.connection(60_000) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT table_schema, table_name, table_type, table_comment, table_rows "
            "FROM information_schema.tables WHERE table_schema=%s "
            "ORDER BY table_name LIMIT %s",
            (database, MAX_TABLES),
        )
        tables: dict[str, dict] = {}
        for schema, name, table_type, comment, row_estimate in cur.fetchall():
            key = f"{schema}.{name}"
            tables[key] = {
                "schema": schema,
                "name": name,
                "kind": "view" if str(table_type).upper() == "VIEW" else "table",
                "comment": comment or "",
                "row_estimate": int(row_estimate) if row_estimate else None,
                "columns": [],
                "primary_key": [],
                "foreign_keys": [],
                "uniques": [],
                "indexes": [],
                "sample_rows": [],
            }

        cur.execute(
            "SELECT table_schema, table_name, column_name, column_type, "
            "       is_nullable, column_default, column_comment, ordinal_position "
            "FROM information_schema.columns WHERE table_schema=%s "
            "ORDER BY table_name, ordinal_position",
            (database,),
        )
        for schema, relname, name, data_type, nullable, default, comment, _pos in cur.fetchall():
            table = tables.get(f"{schema}.{relname}")
            if not table or len(table["columns"]) >= MAX_COLUMNS:
                continue
            table["columns"].append({
                "name": name,
                "type": data_type,
                "nullable": str(nullable).upper() == "YES",
                "default": default,
                "comment": comment or "",
            })

        cur.execute(
            "SELECT k.table_schema, k.table_name, k.constraint_name, k.column_name, "
            "       k.ordinal_position, k.referenced_table_schema, "
            "       k.referenced_table_name, k.referenced_column_name, "
            "       tc.constraint_type "
            "FROM information_schema.key_column_usage k "
            "JOIN information_schema.table_constraints tc "
            "  ON tc.constraint_schema=k.constraint_schema "
            " AND tc.constraint_name=k.constraint_name "
            " AND tc.table_name=k.table_name "
            "WHERE k.table_schema=%s "
            "ORDER BY k.table_name, k.constraint_name, k.ordinal_position",
            (database,),
        )
        grouped: dict[tuple, dict] = {}
        for (schema, relname, conname, column, _pos, ref_schema,
             ref_table, ref_column, constraint_type) in cur.fetchall():
            key = (schema, relname, conname, constraint_type)
            item = grouped.setdefault(key, {
                "columns": [], "ref_columns": [],
                "ref_schema": ref_schema or "", "ref_table": ref_table or "",
            })
            item["columns"].append(column)
            if ref_column:
                item["ref_columns"].append(ref_column)
        for (schema, relname, conname, constraint_type), item in grouped.items():
            table = tables.get(f"{schema}.{relname}")
            if not table:
                continue
            if constraint_type == "PRIMARY KEY":
                table["primary_key"] = item["columns"]
            elif constraint_type == "UNIQUE":
                table["uniques"].append({"name": conname, "columns": item["columns"]})
            elif constraint_type == "FOREIGN KEY":
                table["foreign_keys"].append({
                    "name": conname,
                    "columns": item["columns"],
                    "ref_schema": item["ref_schema"],
                    "ref_table": item["ref_table"],
                    "ref_columns": item["ref_columns"],
                })

        cur.execute(
            "SELECT table_schema, table_name, index_name, column_name, non_unique "
            "FROM information_schema.statistics WHERE table_schema=%s "
            "ORDER BY table_name, index_name, seq_in_index",
            (database,),
        )
        index_groups: dict[tuple, dict] = {}
        for schema, relname, index_name, column, non_unique in cur.fetchall():
            item = index_groups.setdefault((schema, relname, index_name), {
                "name": index_name, "columns": [], "unique": not bool(non_unique),
            })
            item["columns"].append(column)
        for (schema, relname, _index), item in index_groups.items():
            table = tables.get(f"{schema}.{relname}")
            if table:
                table["indexes"].append(item)

    _attach_samples(connector, list(tables.values()), "mysql")
    return list(tables.values())


def introspect_source(source_id: str, on_stage=None) -> dict:
    source = registry.get_source(source_id)
    if not source:
        raise ValueError("数据源不存在")
    dialect = source.get("dialect")
    _stage(on_stage, "connect", f"连接 {source.get('host')}:{source.get('port')}")
    try:
        connector = registry.connector_for(source, timeout_ms=60_000)
    except Exception as exc:
        registry.mark_schema_error(source_id, _safe_error(exc))
        raise
    try:
        if dialect == "postgres":
            _stage(on_stage, "tables", "读取表与视图")
            tables = _postgres_schema(connector, source.get("schema_name") or "")
        elif dialect == "mysql":
            _stage(on_stage, "tables", "读取表与视图")
            tables = _mysql_schema(connector, source.get("schema_name") or "")
        else:
            raise DbError("DB_UNSUPPORTED", f"暂不支持的类型: {dialect}")
    except Exception as exc:
        registry.mark_schema_error(source_id, _safe_error(exc))
        raise

    _stage(on_stage, "samples", f"已读取 {len(tables)} 张表")
    captured_at = dt.datetime.now().isoformat(timespec="seconds")
    fingerprint = hashlib.sha256(
        json.dumps(tables, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    schema = {
        "version": 1,
        "source_id": source_id,
        "dialect": dialect,
        "database": source.get("database") or "",
        "schema": source.get("schema_name") or "",
        "captured_at": captured_at,
        "fingerprint": fingerprint,
        "truncated": len(tables) >= MAX_TABLES,
        "tables": tables,
    }

    folder = registry.source_dir(source_id)
    os.makedirs(folder, exist_ok=True)
    path = registry.schema_path(source_id)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(schema, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    with open(registry.meta_path(source_id), "w", encoding="utf-8") as fh:
        json.dump({
            "captured_at": captured_at,
            "table_count": len(tables),
            "truncated": len(tables) >= MAX_TABLES,
        }, fh, ensure_ascii=False, indent=1)
    registry.update_schema_state(source_id, len(tables), fingerprint)
    _stage(on_stage, "done", f"元数据已保存（{len(tables)} 张表）")
    return {
        "ok": True,
        "tables": len(tables),
        "truncated": len(tables) >= MAX_TABLES,
        "captured_at": captured_at,
        "fingerprint": fingerprint,
    }


def _safe_error(exc: Exception) -> str:
    text = str(exc)
    text = re.sub(r"(password\s*=\s*)[^\s,;]+", r"\1***", text, flags=re.I)
    return text[:500]


def load_schema(source_id: str) -> dict | None:
    path = registry.schema_path(source_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or not isinstance(data.get("tables"), list):
            return None
        return data
    except Exception:
        return None


def find_table(schema: dict, name: str) -> dict | None:
    wanted = (name or "").strip().lower()
    if not wanted:
        return None
    for table in schema.get("tables") or []:
        full = f"{table.get('schema')}.{table.get('name')}".lower()
        if wanted in (full, str(table.get("name") or "").lower()):
            return table
    return None


def preview(source_id: str, table_name: str, limit: int = 20) -> dict:
    source = registry.get_source(source_id)
    if not source:
        raise ValueError("数据源不存在")
    schema = load_schema(source_id)
    if not schema:
        raise ValueError("请先抓取元数据")
    table = find_table(schema, table_name)
    if not table:
        raise ValueError("表不存在或不在当前元数据中")
    limit = max(1, min(int(limit or 20), 200))
    quote = _q_pg if source.get("dialect") == "postgres" else _q_mysql
    columns = [c["name"] for c in table.get("columns") or []][:SAMPLE_COLUMNS]
    if not columns:
        raise ValueError("表中没有可读列")
    sql = (
        "SELECT " + ", ".join(quote(name) for name in columns) +
        f" FROM {quote(table['schema'])}.{quote(table['name'])} LIMIT {limit}"
    )
    connector = registry.connector_for(source)
    return connector.query(sql, max_rows=limit, timeout_ms=30_000)