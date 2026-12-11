# -*- coding: utf-8 -*-
"""Unit tests for the additive database data-source module.

These tests never connect to a real database: they cover the read-only SQL
guard, credential handling, API shape and prompt JSON integrity.
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-db-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.platform.dbsource import guard, prompts  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
SCHEMA = {
    "tables": [
        {
            "schema": "public",
            "name": "sales",
            "comment": "销售",
            "columns": [
                {"name": "id", "type": "bigint", "comment": "主键"},
                {"name": "region", "type": "text", "comment": "区域"},
                {"name": "amount", "type": "numeric", "comment": "金额"},
            ],
            "primary_key": ["id"],
            "foreign_keys": [],
        }
    ]
}


class SqlGuardTest(unittest.TestCase):
    def test_select_is_wrapped_with_limit(self):
        result = guard.validate_sql(
            "select region, sum(amount) from public.sales group by region",
            "postgres", SCHEMA, max_rows=200,
        )
        self.assertIn("LIMIT 201", result["sql"])
        self.assertEqual(result["tables"], ["public.sales"])

    def test_cte_is_allowed(self):
        result = guard.validate_sql(
            "with x as (select * from public.sales) select * from x",
            "postgres", SCHEMA,
        )
        self.assertEqual(result["tables"], ["public.sales"])

    def test_dml_is_rejected(self):
        for sql in (
            "delete from public.sales",
            "update public.sales set amount=0",
            "insert into public.sales(id) values(1)",
            "drop table public.sales",
        ):
            with self.assertRaises(guard.SqlRejected):
                guard.validate_sql(sql, "postgres", SCHEMA)

    def test_comment_and_multi_statement_are_rejected(self):
        for sql in ("select 1 -- hi", "select 1; select 2"):
            with self.assertRaises(guard.SqlRejected):
                guard.validate_sql(sql, "postgres", SCHEMA)

    def test_unknown_table_is_rejected(self):
        with self.assertRaises(guard.SqlRejected) as ctx:
            guard.validate_sql("select * from public.unknown", "postgres", SCHEMA)
        self.assertEqual(ctx.exception.code, "SQL_UNKNOWN_TABLE")

    def test_dangerous_server_functions_are_rejected(self):
        for sql in (
            "select pg_read_file('/etc/passwd')",
            "select dblink('host=x', 'select 1')",
            "select load_file('/etc/passwd')",
        ):
            with self.assertRaises(guard.SqlRejected):
                guard.validate_sql(sql, "postgres", SCHEMA)

    def test_mysql_backticks(self):
        result = guard.validate_sql(
            "select `region` from `public`.`sales`", "mysql", SCHEMA,
        )
        self.assertEqual(result["tables"], ["public.sales"])


class PromptTest(unittest.TestCase):
    def test_report_payload_is_valid_json_when_rows_are_long(self):
        rows = [[i, "区域" + str(i), i * 1.5] for i in range(200)]
        text = prompts.report_user(
            "测试", "select * from public.sales", ["id", "region", "amount"],
            rows, True, row_count=200,
        )
        payload = text.split("# 真实查询结果\n", 1)[1].split("\n\n#", 1)[0]
        parsed = json.loads(payload)
        self.assertEqual(parsed["row_count"], 200)
        self.assertTrue(parsed["truncated"])
        self.assertGreater(parsed["rows_shown"], 0)
        self.assertEqual(len(parsed["rows"]), parsed["rows_shown"])


class DbSourceApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.client = TestClient(app)

    def test_create_and_list_never_returns_password(self):
        payload = {
            "name": "单测数据源",
            "dialect": "postgres",
            "host": "127.0.0.1",
            "port": 5432,
            "database": "demo",
            "schema_name": "public",
            "username": "readonly",
            "password": "secret-value",
        }
        created = self.client.post("/api/platform/db/sources",
                                   headers=ADMIN, json=payload)
        self.assertEqual(created.status_code, 200)
        source = created.json()["source"]
        self.assertTrue(source["has_password"])
        self.assertNotIn("secret_enc", source)
        self.assertNotIn("secret-value", created.text)

        listed = self.client.get("/api/platform/db/sources", headers=ADMIN)
        self.assertEqual(listed.status_code, 200)
        self.assertNotIn("secret-value", listed.text)
        self.assertTrue(any(item["name"] == "单测数据源"
                            for item in listed.json()["items"]))

        deleted = self.client.delete(
            f"/api/platform/db/sources/{source['id']}", headers=ADMIN)
        self.assertEqual(deleted.status_code, 200)

    def test_missing_source_returns_404(self):
        response = self.client.get("/api/platform/db/sources/nope", headers=ADMIN)
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()