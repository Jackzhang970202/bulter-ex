# -*- coding: utf-8 -*-
"""Unified knowledge store: schema + additive migration (P1)."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-kbstore-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import config, db, kb2  # noqa: E402
from knowlens.kb2 import engine as kb2_engine  # noqa: E402
from knowlens.kbstore import migrate, schema  # noqa: E402


class SchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        kb2.init()
        schema.init()

    def test_columns_added(self):
        lib_cols = {r[1] for r in db.conn().execute(
            "PRAGMA table_info(libraries)")}
        for name in ("type", "config", "default_validity_days",
                     "duplicate_scope", "status"):
            self.assertIn(name, lib_cols)
        doc_cols = {r[1] for r in db.conn().execute(
            "PRAGMA table_info(documents)")}
        for name in ("parse_mode", "parse_config", "file_hash", "chars",
                     "chunks_count", "version_no", "validity_mode",
                     "expires_at", "enabled", "deleted_at"):
            self.assertIn(name, doc_cols)

    def test_tables_created(self):
        names = {r["name"] for r in db.q(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        for name in ("chunks", "chunks_fts", "document_versions",
                     "chunk_revisions", "kb_tags", "document_tags",
                     "kb_folders", "recycle_entries",
                     "document_fingerprints", "duplicate_relations",
                     "sensitive_findings"):
            self.assertIn(name, names)

    def test_schema_init_is_idempotent(self):
        schema.init()
        schema.init()
        cols = [r[1] for r in db.conn().execute(
            "PRAGMA table_info(documents)")]
        self.assertEqual(cols.count("parse_mode"), 1)


class MigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        kb2.init()
        schema.init()

        cls.base = kb2_engine.create_base("迁移库", "unit", 200, 30)
        text = "差旅报销制度\n\n住宿标准为每晚五百元。\n\n超标需总监审批。"
        row, err = kb2_engine.add_file(cls.base["id"], "制度.md",
                                       text.encode("utf-8"), "u_test")
        assert err == "", err
        cls.kb2_doc = row["id"]
        import time
        for _ in range(200):
            state = kb2_engine.db.one(
                "SELECT status FROM kb2_knowledges WHERE id=?", (cls.kb2_doc,))
            if state["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        kb2_engine.update_doc(cls.kb2_doc, tags=["制度", "财务"],
                              valid_from="2026-01-01", valid_to="2026-12-31")

        # classic document + PageIndex files
        db.x("INSERT OR IGNORE INTO spaces(id,name,created_at) VALUES(?,?,?)",
             ("sp_test", "测试空间", db.now()))
        db.x("INSERT OR IGNORE INTO libraries(id,space_id,name,description,"
             "created_at) VALUES(?,?,?,?,?)",
             ("lb_test", "sp_test", "经典库", "", db.now()))
        cls.pi_doc = "pi-unit-0001"
        db.x("INSERT INTO documents(id,space_id,library_id,name,kind,doc_id,"
             "status,pages,description,summary,source_path,error,image_count,"
             "vision,ocr_status,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             ("dc_test", "sp_test", "lb_test", "手册.md", "md", cls.pi_doc,
              "ready", 2, "", "", "", "", 0, 1, "", db.now(), db.now()))
        folder = os.path.join(config.SPACES, "sp_test", "pi", "docs",
                              cls.pi_doc)
        os.makedirs(folder, exist_ok=True)
        pages = [{"page_index": 1, "markdown": "第一页内容。"},
                 {"page_index": 2, "markdown": "第二页内容。"}]
        tree = [{"title": "手册", "start_index": 1, "end_index": 2,
                 "summary": "手册摘要", "node_id": "0001",
                 "nodes": [{"title": "安装", "start_index": 1,
                            "end_index": 1, "summary": "安装说明",
                            "node_id": "0002", "nodes": []}]}]
        for name, data in (("pages.json", pages), ("tree.json", tree)):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)

        cls.stats = migrate.run()

    def test_kb2_migrated(self):
        lib = db.one("SELECT * FROM libraries WHERE id=?", (self.base["id"],))
        self.assertIsNotNone(lib)
        self.assertEqual(lib["type"], "document")
        doc = db.one("SELECT * FROM documents WHERE id=?", (self.kb2_doc,))
        self.assertEqual(doc["parse_mode"], "chunk")
        self.assertEqual(doc["library_id"], self.base["id"])
        self.assertEqual(doc["file_hash"],
                         db.one("SELECT sha FROM kb2_knowledges WHERE id=?",
                                (self.kb2_doc,))["sha"])
        tags = db.q("SELECT t.name FROM document_tags d JOIN kb_tags t "
                    "ON t.id=d.tag_id WHERE d.document_id=?", (self.kb2_doc,))
        self.assertEqual({t["name"] for t in tags}, {"制度", "财务"})
        chunks = db.q("SELECT * FROM chunks WHERE document_id=?",
                      (self.kb2_doc,))
        self.assertGreaterEqual(len(chunks), 1)
        self.assertTrue(all(c["chunk_type"] == "text" for c in chunks))
        self.assertIn("住宿标准", "".join(c["content"] for c in chunks))

    def test_pageindex_migrated(self):
        doc = db.one("SELECT * FROM documents WHERE id=?", ("dc_test",))
        self.assertEqual(doc["parse_mode"], "tree")
        pages = db.q("SELECT * FROM chunks WHERE document_id=? AND "
                     "chunk_type='page' ORDER BY chunk_index", ("dc_test",))
        self.assertEqual([p["page"] for p in pages], [1, 2])
        self.assertEqual(pages[0]["content"], "第一页内容。")
        self.assertEqual(pages[1]["start_at"], len("第一页内容。"))
        sections = db.q("SELECT * FROM chunks WHERE document_id=? AND "
                        "chunk_type='section'", ("dc_test",))
        self.assertEqual(len(sections), 2)
        parent = next(s for s in sections if s["heading"] == "手册")
        child = next(s for s in sections if s["heading"] == "安装")
        self.assertEqual(child["parent_chunk_id"], parent["id"])
        self.assertEqual((child["page"], child["page_end"]), (1, 1))
        self.assertEqual(parent["page_end"], 2)
        self.assertEqual(doc["chunks_count"], 4)

    def test_fts_rebuilt(self):
        rows = db.q("SELECT c.id FROM chunks_fts f JOIN chunks c "
                    "ON c.rid=f.rowid WHERE chunks_fts MATCH ?",
                    ('"住宿标准"',))
        self.assertTrue(rows)
        self.assertIn(self.kb2_doc, [
            db.one("SELECT document_id FROM chunks WHERE id=?", (r["id"],))
            ["document_id"] for r in rows])

    def test_migration_is_idempotent(self):
        before = (db.one("SELECT COUNT(*) c FROM chunks")["c"],
                  db.one("SELECT COUNT(*) c FROM documents")["c"],
                  db.one("SELECT COUNT(*) c FROM libraries")["c"])
        stats = migrate.run()
        after = (db.one("SELECT COUNT(*) c FROM chunks")["c"],
                 db.one("SELECT COUNT(*) c FROM documents")["c"],
                 db.one("SELECT COUNT(*) c FROM libraries")["c"])
        self.assertEqual(before, after)
        self.assertEqual(stats["kb2"]["chunks"], 0)
        self.assertEqual(stats["pageindex"]["pages"], 0)


if __name__ == "__main__":
    unittest.main()