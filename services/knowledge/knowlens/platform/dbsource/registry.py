# -*- coding: utf-8 -*-
"""Data source registry: CRUD, credential encryption, connection factory."""
from __future__ import annotations

import json
import os
import re
import shutil

from ... import config, db
from .. import services

SUPPORTED_DIALECTS = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "pgsql": "PostgreSQL",
    "mysql": "MySQL",
}
DIALECT_ALIASES = {
    "postgres": "postgres",
    "postgresql": "postgres",
    "pgsql": "postgres",
    "mysql": "mysql",
}
DEFAULT_PORTS = {"postgres": 5432, "mysql": 3306}
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def normalize_dialect(value: str) -> str:
    raw = str(value or "").strip().lower()
    if raw not in DIALECT_ALIASES:
        raise ValueError(f"不支持的数据库类型: {value}")
    return DIALECT_ALIASES[raw]


def _encrypt(password: str) -> str:
    if not password:
        return ""
    from ...gateway.service import encrypt_secret
    return encrypt_secret(password)


def _decrypt(value: str) -> str:
    if not value:
        return ""
    from ...gateway.service import decrypt_secret
    return decrypt_secret(value)


def _options(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _row(row) -> dict | None:
    if not row:
        return None
    data = dict(row)
    data["options"] = _options(data.get("options"))
    return data


def public_source(row) -> dict | None:
    data = _row(row)
    if not data:
        return None
    secret = data.pop("secret_enc", "") or ""
    data["has_password"] = bool(secret)
    data["dialect_label"] = SUPPORTED_DIALECTS.get(
        data.get("dialect") or "", data.get("dialect") or "")
    return data


def list_sources() -> list[dict]:
    rows = db.q("SELECT * FROM pf_db_sources ORDER BY updated_at DESC, created_at DESC")
    return [public_source(row) for row in rows]


def get_source(source_id: str) -> dict | None:
    return _row(db.one("SELECT * FROM pf_db_sources WHERE id=?", (source_id,)))


def get_public(source_id: str) -> dict | None:
    return public_source(db.one("SELECT * FROM pf_db_sources WHERE id=?", (source_id,)))


def _validate(payload: dict, existing: dict | None = None) -> dict:
    current = existing or {}
    name = str(payload.get("name", current.get("name") or "")).strip()
    if not name:
        raise ValueError("数据源名称不能为空")
    if len(name) > 50:
        raise ValueError("数据源名称不能超过 50 个字符")

    dialect = normalize_dialect(payload.get("dialect", current.get("dialect") or ""))
    host = str(payload.get("host", current.get("host") or "")).strip()
    if not host:
        raise ValueError("host 不能为空")
    if len(host) > 200:
        raise ValueError("host 过长")
    try:
        port = int(payload.get("port", current.get("port") or DEFAULT_PORTS[dialect]))
    except Exception:
        raise ValueError("port 必须是整数")
    if not (1 <= port <= 65535):
        raise ValueError("port 必须在 1-65535 之间")

    database = str(payload.get("database", current.get("database") or "")).strip()
    if not database:
        raise ValueError("database 不能为空")
    schema_name = str(payload.get("schema_name", current.get("schema_name") or "")).strip()
    username = str(payload.get("username", current.get("username") or "")).strip()
    if not username:
        raise ValueError("用户名不能为空")

    options = _options(payload.get("options", current.get("options") or {}))
    allowed = {"sslmode", "ssl", "charset", "connect_timeout", "timeout_ms", "max_rows"}
    options = {k: v for k, v in options.items() if k in allowed}
    if "connect_timeout" in options:
        try:
            options["connect_timeout"] = max(1, min(60, int(options["connect_timeout"])))
        except Exception:
            options.pop("connect_timeout", None)
    if "timeout_ms" in options:
        try:
            options["timeout_ms"] = max(1000, min(120000, int(options["timeout_ms"])))
        except Exception:
            options.pop("timeout_ms", None)
    if "max_rows" in options:
        try:
            options["max_rows"] = max(1, min(5000, int(options["max_rows"])))
        except Exception:
            options.pop("max_rows", None)

    return {
        "name": name,
        "dialect": dialect,
        "host": host,
        "port": port,
        "database": database,
        "schema_name": schema_name,
        "username": username,
        "options": options,
    }


def create_source(payload: dict, owner_id: str = "") -> dict:
    values = _validate(payload)
    password = str(payload.get("password") or "")
    if not password:
        raise ValueError("密码不能为空")
    source_id = services.uid("dbs_")
    now = services.now()
    db.x(
        "INSERT INTO pf_db_sources(id,name,dialect,host,port,database,schema_name,"
        "username,secret_enc,options,read_only,status,owner_id,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,1,'untested',?,?,?)",
        (
            source_id, values["name"], values["dialect"], values["host"],
            values["port"], values["database"], values["schema_name"],
            values["username"], _encrypt(password),
            json.dumps(values["options"], ensure_ascii=False),
            owner_id or "", now, now,
        ),
    )
    return get_public(source_id)


def update_source(source_id: str, payload: dict) -> dict:
    existing = get_source(source_id)
    if not existing:
        raise ValueError("数据源不存在")
    values = _validate(payload, existing)
    secret = existing.get("secret_enc") or ""
    if "password" in payload and str(payload.get("password") or ""):
        secret = _encrypt(str(payload["password"]))
    connection_changed = any(
        values[key] != existing.get(key)
        for key in ("dialect", "host", "port", "database", "schema_name", "username")
    ) or values.get("options") != existing.get("options")
    now = services.now()
    db.x(
        "UPDATE pf_db_sources SET name=?,dialect=?,host=?,port=?,database=?,"
        "schema_name=?,username=?,secret_enc=?,options=?,updated_at=?,"
        "status=?,last_error='' WHERE id=?",
        (
            values["name"], values["dialect"], values["host"], values["port"],
            values["database"], values["schema_name"], values["username"],
            secret, json.dumps(values["options"], ensure_ascii=False), now,
            "untested" if connection_changed else (existing.get("status") or "untested"),
            source_id,
        ),
    )
    return get_public(source_id)


def delete_source(source_id: str) -> bool:
    row = get_source(source_id)
    if not row:
        return False
    db.x("DELETE FROM pf_db_audit WHERE source_id=?", (source_id,))
    db.x("DELETE FROM pf_db_sources WHERE id=?", (source_id,))
    try:
        folder = source_dir(source_id)
        if os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        pass
    return True


def connector_for(source: dict, timeout_ms: int | None = None):
    from .connectors import create_connector
    config_data = {
        "dialect": source.get("dialect"),
        "host": source.get("host"),
        "port": source.get("port"),
        "database": source.get("database"),
        "schema_name": source.get("schema_name"),
        "username": source.get("username"),
        "password": _decrypt(source.get("secret_enc") or ""),
        "options": source.get("options") or {},
    }
    if timeout_ms:
        config_data["options"] = dict(config_data["options"], timeout_ms=timeout_ms)
    return create_connector(config_data)


def test_config(payload: dict) -> dict:
    """Test a form payload without persisting it.

    When editing an existing source and the password field is blank, reuse the
    stored secret but still test the host/port/database values from the form.
    """
    source_id = str(payload.get("id") or "").strip()
    password = str(payload.get("password") or "")
    if not password and source_id:
        existing = get_source(source_id)
        if not existing:
            raise ValueError("数据源不存在")
        password = _decrypt(existing.get("secret_enc") or "")
    values = _validate(payload)
    from .connectors import create_connector
    connector = create_connector({
        "dialect": values["dialect"],
        "host": values["host"],
        "port": values["port"],
        "database": values["database"],
        "schema_name": values["schema_name"],
        "username": values["username"],
        "password": password,
        "options": values["options"],
    })
    return connector.test()


def test_source(source_id: str) -> dict:
    source = get_source(source_id)
    if not source:
        raise ValueError("数据源不存在")
    connector = connector_for(source)
    try:
        result = connector.test()
    except Exception as exc:
        message = _safe_error(exc)
        db.x("UPDATE pf_db_sources SET status='error',last_error=?,last_tested_at=? "
             "WHERE id=?", (message[:500], services.now(), source_id))
        raise
    db.x("UPDATE pf_db_sources SET status='ok',last_error='',last_tested_at=? "
         "WHERE id=?", (services.now(), source_id))
    return result


def _safe_error(exc: Exception) -> str:
    text = str(exc)
    # Never echo credentials even if a driver includes them in its message.
    text = re.sub(r"(password\s*=\s*)[^\s,;]+", r"\1***", text, flags=re.I)
    return text[:500]


def source_dir(source_id: str) -> str:
    if not SAFE_ID.match(source_id or ""):
        raise ValueError("非法数据源 ID")
    return os.path.join(config.DATA, "db_sources", source_id)


def schema_path(source_id: str) -> str:
    return os.path.join(source_dir(source_id), "schema.json")


def meta_path(source_id: str) -> str:
    return os.path.join(source_dir(source_id), "meta.json")


def update_schema_state(source_id: str, table_count: int, schema_hash: str):
    db.x(
        "UPDATE pf_db_sources SET table_count=?,schema_hash=?,schema_updated_at=?,"
        "status='ok',last_error='' WHERE id=?",
        (table_count, schema_hash, services.now(), source_id),
    )


def mark_schema_error(source_id: str, message: str):
    db.x("UPDATE pf_db_sources SET status='error',last_error=? WHERE id=?",
         (message[:500], source_id))


def schema_is_stale(source: dict) -> bool:
    updated = source.get("schema_updated_at") or ""
    changed = source.get("updated_at") or ""
    if not updated:
        return True
    return bool(changed and changed > updated)