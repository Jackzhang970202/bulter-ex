# -*- coding: utf-8 -*-
"""Governance: recycle bin, chunk editing/revisions, batch ops, tags, folders."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-gov-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.kbstore import ingest, retrieval, schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


def add(kb_id, name, text, **kwargs):
    row, error = ingest.add_document(kb_id, name, text.encode("utf-8"),
                                     "u_test", background=False, **kwargs)
    assert not error, error
    ingest.process_document(row["id"])
    return ingest.get_document(row["id"])


class GovernanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        cls.client = TestClient(app)
        cls.kb = cls.client.post("/api/kbs", headers=ADMIN,
                                 json={"name": "治理库"}).json()["id"]

    def test_recycle_restore_and_purge(self):
        doc = add(self.kb, "回收.md", "回收站测试内容。")
        self.assertTrue(ingest.soft_delete_document(doc["id"]))
        self.assertEqual(retrieval.search([self.kb], "回收站测试", top_k=5), [])
        entries = ingest.list_recycle(self.kb)
        entry = next(e for e in entries if e["ref_id"] == doc["id"])
        restored, error = ingest.restore_document(entry["id"])
        self.assertEqual(error, "")
        self.assertEqual(restored["id"], doc["id"])
        self.assertTrue(retrieval.search([self.kb], "回收站测试", top_k=5))
        # purge
        self.assertTrue(ingest.soft_delete_document(doc["id"]))
        entry = next(e for e in ingest.list_recycle(self.kb)
                     if e["ref_id"] == doc["id"])
        self.assertTrue(ingest.purge_recycle(entry["id"]))
        self.assertIsNone(ingest.get_document(doc["id"]))

    def test_chunk_edit_revision_and_revert(self):
        doc = add(self.kb, "编辑.md", "原始分块内容：旧口径。")
        chunk = next(c for c in ingest.chunks(doc["id"])
                     if c["chunk_type"] == "text")
        updated, error = ingest.update_chunk(
            chunk["id"], content="新的分块内容：新口径。", expected_revision=0,
            editor_id="u_admin")
        self.assertEqual(error, "")
        self.assertEqual(updated["content_revision"], 1)
        hits = retrieval.search([self.kb], "新口径", top_k=5)
        self.assertTrue(any(h["chunk_id"] == chunk["id"] for h in hits))
        self.assertEqual(retrieval.search([self.kb], "旧口径", top_k=5), [])
        stale, error = ingest.update_chunk(chunk["id"], content="过期写入",
                                           expected_revision=0)
        self.assertIsNone(stale)
        self.assertIn("刷新", error)
        revisions = ingest.chunk_revisions(chunk["id"])
        self.assertTrue(revisions)
        reverted, error = ingest.revert_chunk(chunk["id"], revisions[0]["revision"],
                                              "u_admin")
        self.assertEqual(error, "")
        self.assertIn("旧口径", reverted["content"])

    def test_chunk_disable_removes_from_search(self):
        doc = add(self.kb, "停用.md", "停用分块测试内容。")
        chunk = next(c for c in ingest.chunks(doc["id"])
                     if c["chunk_type"] == "text")
        _, error = ingest.update_chunk(chunk["id"], enabled=False,
                                       expected_revision=0)
        self.assertEqual(error, "")
        self.assertEqual(retrieval.search([self.kb], "停用分块", top_k=5), [])
        _, error = ingest.update_chunk(chunk["id"], enabled=True,
                                       expected_revision=1)
        self.assertEqual(error, "")
        self.assertTrue(retrieval.search([self.kb], "停用分块", top_k=5))

    def test_batch_validity_and_move(self):
        first = add(self.kb, "批量一.md", "批量一内容。")
        second = add(self.kb, "批量二.md", "批量二内容。")
        result = ingest.batch_documents(
            self.kb, [first["id"], second["id"]], "validity",
            {"expires_at": "2000-01-01"})
        self.assertEqual(result["ok"], 2)
        self.assertEqual(retrieval.search([self.kb], "批量一", top_k=5), [])
        ingest.batch_documents(self.kb, [first["id"]], "move",
                               {"folder_path": "制度/财务"})
        paths = [f["path"] for f in ingest.folders(self.kb)]
        self.assertIn("制度/财务", paths)

    def test_tag_crud_and_force_delete(self):
        tag = self.client.post(f"/api/kbs/{self.kb}/tags", headers=ADMIN,
                               json={"name": "治理标签"}).json()
        doc = add(self.kb, "标签.md", "标签测试内容。")
        self.client.patch(f"/api/kbs/documents/{doc['id']}", headers=ADMIN,
                          json={"tags": ["治理标签"]})
        tags = self.client.get(f"/api/kbs/{self.kb}/tags",
                               headers=ADMIN).json()["items"]
        self.assertTrue(any(t["id"] == tag["id"] and t["documents"] >= 1
                            for t in tags))
        r = self.client.delete(f"/api/kbs/{self.kb}/tags/{tag['id']}",
                               headers=ADMIN)
        self.assertEqual(r.status_code, 400)
        r = self.client.delete(f"/api/kbs/{self.kb}/tags/{tag['id']}",
                               headers=ADMIN, params={"force": "true"})
        self.assertEqual(r.status_code, 200)

    def test_api_recycle_flow(self):
        doc = add(self.kb, "接口回收.md", "接口回收测试。")
        r = self.client.delete(f"/api/kbs/documents/{doc['id']}",
                               headers=ADMIN)
        self.assertEqual(r.status_code, 200)
        entries = self.client.get(f"/api/kbs/{self.kb}/recycle",
                                  headers=ADMIN).json()["items"]
        entry = next(e for e in entries if e["ref_id"] == doc["id"])
        r = self.client.post(f"/api/kbs/recycle/{entry['id']}/restore",
                             headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == "__main__":
    unittest.main()