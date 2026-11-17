# -*- coding: utf-8 -*-
"""Enrichment: summary, generated questions, auto tags, table summary."""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-enrich-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.kbstore import enrich, ingest, retrieval, schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402

KB = "kb_enrich"


def fake_complete(messages, **kwargs):
    system = messages[0].get("content", "")
    if "摘要" in system:
        text = "本制度说明差旅住宿标准与超标审批流程，适用于全体出差人员。"
    elif "问题生成" in system:
        text = "住宿标准是多少？\n超标如何审批？\n报销时限是多久？"
    elif "分类助手" in system:
        text = json.dumps({"matches": [{"index": 1, "confidence": 0.92}]})
    elif "数据表说明" in system:
        text = "该表记录月份与销售额，用于趋势分析。"
    else:
        text = "ok"
    return {"text": text, "usage": {"in": 10, "out": 10}}


class EnrichTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        db.x("INSERT OR IGNORE INTO spaces(id,name,created_at) VALUES(?,?,?)",
             ("sp_enrich", "富化空间", db.now()))
        db.x("INSERT OR IGNORE INTO libraries(id,space_id,name,description,"
             "created_at) VALUES(?,?,?,?,?)",
             (KB, "sp_enrich", "富化库", "", db.now()))
        db.x("INSERT OR IGNORE INTO kb_tags(id,kb_id,name,created_at) "
             "VALUES(?,?,?,?)", ("kt_enrich", KB, "制度", db.now()))
        db.x("UPDATE libraries SET config=? WHERE id=?", (json.dumps({
            "enrichment": {"summary": True, "model_id": "",
                           "questions": {"enabled": True, "count": 3},
                           "auto_tag": {"enabled": True, "max_tags": 2}},
            "chunking": {"chunk_size": 200},
        }, ensure_ascii=False), KB))

    def _add(self, name, text):
        row, error = ingest.add_document(KB, name, text.encode("utf-8"),
                                         "u_test", background=False)
        self.assertFalse(error, error)
        ingest.process_document(row["id"])
        return ingest.get_document(row["id"])

    def test_summary_questions_and_tags(self):
        doc = self._add("制度.md",
                        "# 差旅制度\n\n住宿标准为每晚五百元。\n\n"
                        "## 审批\n\n超标部分需总监审批。")
        with patch("knowlens.kbstore.enrich.llm_client.complete",
                   side_effect=fake_complete):
            result = enrich.enrich_document(doc["id"], force=True)
        self.assertEqual(result.get("summary"), "ok", result)
        refreshed = ingest.get_document(doc["id"])
        self.assertIn("差旅住宿标准", refreshed["description"])
        self.assertEqual(refreshed["summary_status"], "completed")
        self.assertGreaterEqual(refreshed["questions_count"], 3)
        self.assertIn("制度", refreshed["tags"])

        summary_chunk = db.one("SELECT * FROM chunks WHERE document_id=? AND "
                               "chunk_type='summary'", (doc["id"],))
        self.assertIsNotNone(summary_chunk)
        self.assertIn("差旅住宿标准", summary_chunk["content"])

        # generated questions are searchable as retrieval aliases
        hits = retrieval.search([KB], "超标如何审批", top_k=5)
        self.assertTrue(hits)

    def test_table_summary_chunk(self):
        doc = self._add("sales.csv", "月份,销售额\n1月,100\n2月,150\n")
        with patch("knowlens.kbstore.enrich.llm_client.complete",
                   side_effect=fake_complete):
            result = enrich.enrich_document(doc["id"], force=True)
        self.assertEqual(result.get("table"), "ok", result)
        chunk = db.one("SELECT * FROM chunks WHERE document_id=? AND "
                       "chunk_type='table_summary'", (doc["id"],))
        self.assertIsNotNone(chunk)
        self.assertIn("销售额", chunk["content"])
        self.assertTrue(retrieval.search([KB], "趋势分析", top_k=5))

    def test_disabled_enrichment_is_noop(self):
        db.x("UPDATE libraries SET config=? WHERE id=?",
             (json.dumps({"enrichment": {}}), KB))
        doc = self._add("关闭.md", "未开启富化的内容。")
        with patch("knowlens.kbstore.enrich.llm_client.complete",
                   side_effect=fake_complete) as mocked:
            result = enrich.enrich_document(doc["id"])
        self.assertEqual(result, {})
        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(ingest.get_document(doc["id"])["questions_count"], 0)
        db.x("UPDATE libraries SET config=? WHERE id=?", (json.dumps({
            "enrichment": {"summary": True, "model_id": "",
                           "questions": {"enabled": True, "count": 3},
                           "auto_tag": {"enabled": True, "max_tags": 2}},
        }), KB))


if __name__ == "__main__":
    unittest.main()