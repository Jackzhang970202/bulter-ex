# -*- coding: utf-8 -*-
"""Unified ingestion + retrieval: chunk/tree modes, parent-child, validity."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-ingest-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.kbstore import ingest, retrieval, schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402

KB = "kb_unit"


def setUpModule():
    db.init()
    pf_schema.init()
    schema.init()
    db.x("INSERT OR IGNORE INTO spaces(id,name,created_at) VALUES(?,?,?)",
         ("sp_unit", "单测空间", db.now()))
    db.x("INSERT OR IGNORE INTO libraries(id,space_id,name,description,"
         "created_at) VALUES(?,?,?,?,?)",
         (KB, "sp_unit", "单测库", "", db.now()))


def set_config(config):
    db.x("UPDATE libraries SET config=? WHERE id=?",
         (json.dumps(config, ensure_ascii=False), KB))


def add(name, data, mode="chunk", config=None, tags=None):
    set_config(config or {})
    row, error = ingest.add_document(KB, name, data, "u_test",
                                     parse_mode=mode, background=False,
                                     tags=tags)
    if error:
        raise AssertionError(error)
    ingest.process_document(row["id"])
    return ingest.get_document(row["id"])


class ChunkModeTests(unittest.TestCase):
    def test_markdown_chunks_and_search(self):
        text = ("# 差旅报销制度\n\n"
                "## 住宿\n\n" + "住宿标准为一线城市每晚五百元。" * 6 + "\n\n"
                "## 审批\n\n" + "超标部分需总监审批。" * 8 + "\n\n"
                "## 报销\n\n" + "报销需在十日内提交单据。" * 8)
        doc = add("制度.md", text.encode("utf-8"), tags=["制度", "财务"])
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        self.assertGreater(doc["chunks_count"], 0)
        groups = ingest.chunks(doc["id"])
        self.assertTrue(any(c["context_header"] for c in groups))
        self.assertEqual(doc["tags"], ["制度", "财务"])

        hits = retrieval.search([KB], "住宿标准", top_k=5)
        self.assertTrue(hits)
        self.assertIn("五百元", hits[0]["content"])
        self.assertEqual(hits[0]["doc"], "制度.md")

    def test_two_char_query_uses_like(self):
        doc = add("短词.md", "报销流程说明。".encode("utf-8"))
        hits = retrieval.search([KB], "报销", top_k=5)
        self.assertTrue(any(h["document_id"] == doc["id"] for h in hits))

    def test_parent_child(self):
        text = "。".join(["这是一段较长的测试句子"] * 120)
        doc = add("父子.md", text.encode("utf-8"), config={"chunking": {
            "chunk_size": 200, "chunk_overlap": 20,
            "parent_child": {"enabled": True, "parent_size": 300,
                             "child_size": 80}}})
        rows = ingest.chunks(doc["id"])
        parents = [r for r in rows if r["chunk_type"] == "parent_text"]
        children = [r for r in rows if r["chunk_type"] == "text"]
        self.assertTrue(parents)
        self.assertTrue(children)
        self.assertTrue(all(c["parent_chunk_id"] for c in children))
        hits = retrieval.search([KB], "测试句子", top_k=3)
        self.assertTrue(hits)

    def test_duplicate_rejected_and_allowed(self):
        data = "重复内容测试。".encode("utf-8")
        add("dup.txt", data)
        row, error = ingest.add_document(KB, "dup.txt", data, "u_test",
                                         background=False)
        self.assertIsNone(row)
        self.assertIn("已存在", error)
        row, error = ingest.add_document(KB, "dup.txt", data, "u_test",
                                         background=False,
                                         duplicate_policy="allow")
        self.assertEqual(error, "")
        self.assertTrue(row)

    def test_validity_and_disable_filter(self):
        doc = add("时效.md", "门禁规则说明。".encode("utf-8"))
        ingest.update_document(doc["id"], expires_at="2000-01-01")
        self.assertEqual(retrieval.search([KB], "门禁规则", top_k=5), [])
        ingest.update_document(doc["id"], expires_at="2099-01-01")
        self.assertTrue(retrieval.search([KB], "门禁规则", top_k=5))
        ingest.update_document(doc["id"], enabled=False)
        self.assertEqual(retrieval.search([KB], "门禁规则", top_k=5), [])
        ingest.update_document(doc["id"], enabled=True)

    def test_delete_cascades(self):
        doc = add("删除.md", "待删除的内容。".encode("utf-8"))
        self.assertTrue(ingest.delete_document(doc["id"], purge=True))
        self.assertIsNone(ingest.get_document(doc["id"]))
        self.assertEqual(db.q("SELECT 1 FROM chunks WHERE document_id=?",
                              (doc["id"],)), [])


class TreeModeTests(unittest.TestCase):
    def _pdf(self, pages):
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "a.pdf")
        c = canvas.Canvas(path, pagesize=A4)
        for index, lines in enumerate(pages):
            for offset, line in enumerate(lines):
                c.drawString(60, 760 - offset * 30, line)
            c.showPage()
        c.save()
        with open(path, "rb") as fh:
            return fh.read()

    def test_pdf_page_chunks(self):
        data = self._pdf([["Travel Policy", "Hotel limit is 500 CNY."],
                          ["Approval", "Over limit needs director approval."]])
        doc = add("policy.pdf", data, mode="tree")
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        self.assertEqual(doc["pages"], 2)
        rows = ingest.chunks(doc["id"])
        self.assertTrue(rows)
        self.assertTrue(all(r["chunk_type"] == "page" for r in rows))
        self.assertEqual([r["page"] for r in rows], [1, 2])
        hits = retrieval.search([KB], "approval", top_k=5)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["page"], 2)

    def test_markdown_tree_sections(self):
        text = ("# 手册\n\n总览内容。\n\n"
                "## 安装\n\n安装步骤说明。\n\n"
                "## 配置\n\n配置项说明。")
        doc = add("tree.md", text.encode("utf-8"), mode="tree")
        rows = ingest.chunks(doc["id"])
        sections = [r for r in rows if r["chunk_type"] == "section"]
        self.assertEqual(len(sections), 3)
        parent = next(r for r in sections if r["heading"] == "手册")
        child = next(r for r in sections if r["heading"] == "安装")
        self.assertEqual(child["parent_chunk_id"], parent["id"])
        self.assertEqual(child["page"], 1)
        hits = retrieval.search([KB], "安装步骤", top_k=5)
        self.assertTrue(hits)

    def test_pdf_chunk_mode_keeps_pages(self):
        data = self._pdf([["Chapter One", "Some content here."],
                          ["Chapter Two", "More content here."]])
        doc = add("book.pdf", data, mode="chunk",
                  config={"chunking": {"chunk_size": 60}})
        rows = ingest.chunks(doc["id"])
        self.assertTrue(rows)
        self.assertTrue(any(r["page"] >= 1 for r in rows))


if __name__ == "__main__":
    unittest.main()