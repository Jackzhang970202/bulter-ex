# -*- coding: utf-8 -*-
"""Sensitive gate and deterministic duplicate detection."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-sens-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.kbstore import dedup, ingest, schema, sensitive  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402

KB = "kb_sens"


class SensitiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        db.x("INSERT OR IGNORE INTO spaces(id,name,created_at) VALUES(?,?,?)",
             ("sp_sens", "敏感空间", db.now()))
        db.x("INSERT OR IGNORE INTO libraries(id,space_id,name,description,"
             "created_at) VALUES(?,?,?,?,?)",
             (KB, "sp_sens", "敏感库", "", db.now()))

    def _config(self, sensitive_cfg):
        db.x("UPDATE libraries SET config=? WHERE id=?",
             (json.dumps({"chunking": {"chunk_size": 200},
                          "sensitive": sensitive_cfg}), KB))

    def _add(self, name, text):
        row, error = ingest.add_document(KB, name, text.encode("utf-8"),
                                         "u_test", background=False)
        self.assertFalse(error, error)
        ingest.process_document(row["id"])
        return ingest.get_document(row["id"])

    def test_redact_masks_and_indexes(self):
        self._config({"enabled": True, "auto_redact": True})
        doc = self._add("联系.md", "联系人手机号 13812345678，请勿外传。")
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        content = "".join(c["content"] for c in ingest.chunks(doc["id"]))
        self.assertIn("138****5678", content)
        self.assertNotIn("13812345678", content)
        rows = db.q("SELECT * FROM sensitive_findings WHERE document_id=?",
                    (doc["id"],))
        self.assertTrue(rows)
        self.assertEqual(rows[0]["decision"], "redact")

    def test_block_prevents_indexing(self):
        self._config({"enabled": True, "auto_redact": True})
        doc = self._add("密钥.md",
                        "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n"
                        "-----END RSA PRIVATE KEY-----")
        self.assertEqual(doc["status"], "failed")
        self.assertFalse(doc["enabled"])
        self.assertEqual(ingest.chunks(doc["id"]), [])
        rows = db.q("SELECT * FROM sensitive_findings WHERE document_id=?",
                    (doc["id"],))
        self.assertTrue(rows)
        self.assertEqual(rows[0]["decision"], "block")

    def test_disabled_leaves_content(self):
        self._config({"enabled": False})
        doc = self._add("普通.md", "手机号 13812345678 保留。")
        content = "".join(c["content"] for c in ingest.chunks(doc["id"]))
        self.assertIn("13812345678", content)

    def test_scan_rules(self):
        result = sensitive.scan("身份证 11010519491231002X 与 test@example.com")
        self.assertIn(result.decision, ("redact", "review"))
        rules = {f.rule_id for f in result.findings}
        self.assertTrue({"cn_id_card", "email"} & rules)


class DedupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        db.x("INSERT OR IGNORE INTO spaces(id,name,created_at) VALUES(?,?,?)",
             ("sp_dedup", "去重空间", db.now()))
        db.x("INSERT OR IGNORE INTO libraries(id,space_id,name,description,"
             "created_at) VALUES(?,?,?,?,?)",
             ("kb_dedup", "sp_dedup", "去重库", "", db.now()))

    def _add(self, name, text, policy="reject"):
        row, error = ingest.add_document("kb_dedup", name,
                                         text.encode("utf-8"), "u_test",
                                         background=False,
                                         duplicate_policy=policy)
        self.assertFalse(error, error)
        ingest.process_document(row["id"])
        return ingest.get_document(row["id"])

    def test_identical_and_excerpt(self):
        base = "".join(
            f"第{i}条 员工出差住宿标准为每晚上限{i * 10}元，"
            f"超标部分需部门总监审批，报销时限为{i}个工作日。"
            for i in range(1, 31))
        first = self._add("制度一.md", base)
        second = self._add("制度二.md", base, policy="allow")
        third = self._add("摘录.md", base[:len(base) // 2])
        result = dedup.scan_kb("kb_dedup")
        self.assertGreaterEqual(result["relations"], 2)
        relations = dedup.list_relations("kb_dedup")
        kinds = {r["kind"] for r in relations}
        self.assertIn("content_duplicate", kinds)
        self.assertTrue({"new_is_excerpt", "new_version"} & kinds, kinds)
        pair = next(r for r in relations if r["kind"] == "content_duplicate")
        self.assertIn(pair["document_id"], (first["id"], second["id"]))
        self.assertTrue(json.loads(pair["evidence"]))

    def test_unrelated_documents(self):
        self._add("无关一.md", "今天天气晴朗，适合外出散步。" * 10)
        self._add("无关二.md", "数据库索引可以显著提升查询性能。" * 10)
        dedup.scan_kb("kb_dedup")
        rows = dedup.list_relations("kb_dedup")
        names = {(r["source_name"], r["target_name"]) for r in rows}
        self.assertNotIn(("无关一.md", "无关二.md"), names)
        self.assertNotIn(("无关二.md", "无关一.md"), names)

    def test_resolve_relation(self):
        rows = dedup.list_relations("kb_dedup")
        if not rows:
            self.skipTest("no relation")
        row = dedup.resolve(rows[0]["id"], "ignored")
        self.assertEqual(row["status"], "ignored")


if __name__ == "__main__":
    unittest.main()