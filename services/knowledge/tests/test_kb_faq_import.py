# -*- coding: utf-8 -*-
"""FAQ type and manual/URL imports."""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-faq-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.kbstore import schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


def wait_doc(client, doc_id):
    for _ in range(100):
        doc = client.get(f"/api/kbs/documents/{doc_id}", headers=ADMIN).json()
        if doc["status"] in ("ready", "failed"):
            return doc
        time.sleep(0.05)
    return doc


class FAQTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        cls.client = TestClient(app)
        cls.kb = cls.client.post("/api/kbs", headers=ADMIN, json={
            "name": "FAQ 库", "type": "faq"}).json()["id"]

    def test_crud_search_negative(self):
        created = self.client.post(f"/api/kbs/{self.kb}/faq/entries",
                                   headers=ADMIN, json={
            "standard_question": "住宿标准是多少",
            "similar_questions": ["出差住宿多少钱", "酒店报销上限"],
            "answers": ["一线城市每晚五百元，其他城市三百元。"],
            "negative_questions": ["食堂几点开门"],
        }).json()
        self.assertTrue(created["id"])
        items = self.client.get(f"/api/kbs/{self.kb}/faq/entries",
                                headers=ADMIN).json()["items"]
        self.assertEqual(len(items), 1)
        hits = self.client.post(f"/api/kbs/{self.kb}/faq/search",
                                headers=ADMIN, json={
            "query": "住宿标准是多少", "threshold": 0.7}).json()["items"]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["standard_question"], "住宿标准是多少")
        negative = self.client.post(f"/api/kbs/{self.kb}/faq/search",
                                    headers=ADMIN, json={
            "query": "食堂几点开门", "threshold": 0.7}).json()["items"]
        self.assertEqual(negative, [])
        updated = self.client.put(f"/api/kbs/faq/entries/{created['id']}",
                                  headers=ADMIN, json={
            "answers": ["更新后的答案。"]}).json()
        self.assertEqual(updated["answers"], ["更新后的答案。"])

    def test_import_export_modes(self):
        entries = [
            {"standard_question": "报销时限是多久",
             "answers": ["十日内提交。"], "similar_questions": ["多久报销"]},
            {"standard_question": "发票丢失怎么办",
             "answers": ["提供遗失说明。"]},
        ]
        dry = self.client.post(f"/api/kbs/{self.kb}/faq/import",
                               headers=ADMIN, json={
            "entries": entries, "dry_run": True}).json()
        self.assertEqual(dry["created"], 2)
        self.assertEqual(dry["dry_run"], True)
        result = self.client.post(f"/api/kbs/{self.kb}/faq/import",
                                  headers=ADMIN, json={
            "entries": entries, "mode": "append"}).json()
        self.assertEqual(result["created"], 2)
        merged = self.client.post(f"/api/kbs/{self.kb}/faq/import",
                                  headers=ADMIN, json={
            "entries": [{"standard_question": "报销时限是多久",
                         "answers": ["新答案"],
                         "similar_questions": ["几天内"]}],
            "mode": "append"}).json()
        self.assertEqual(merged["merged"], 1)
        exported = self.client.get(f"/api/kbs/{self.kb}/faq/export",
                                   headers=ADMIN, params={"fmt": "csv"}).json()
        self.assertEqual(exported["format"], "csv")
        self.assertIn("报销时限是多久", exported["content"])
        replaced = self.client.post(f"/api/kbs/{self.kb}/faq/import",
                                    headers=ADMIN, json={
            "entries": [entries[0]], "mode": "replace"}).json()
        self.assertGreaterEqual(replaced["removed"], 1)

    def test_manual_and_url_import(self):
        manual = self.client.post(f"/api/kbs/{self.kb}/documents/manual",
                                  headers=ADMIN, json={
            "title": "手工制度", "content": "# 手工\n\n手工录入的制度内容。"}
                                  ).json()
        doc = wait_doc(self.client, manual["id"])
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        self.assertEqual(doc["channel"], "manual")
        hits = self.client.post(f"/api/kbs/{self.kb}/search", headers=ADMIN,
                                json={"query": "手工录入"}).json()["items"]
        self.assertTrue(hits)

        with patch("knowlens.platform.webingest.fetch_page",
                   return_value={"url": "https://example.com/a",
                                 "title": "网页制度",
                                 "markdown": "# 网页\n\n来自网页的制度内容。"}):
            url_doc = self.client.post(f"/api/kbs/{self.kb}/documents/url",
                                       headers=ADMIN,
                                       json={"url": "https://example.com/a"}
                                       ).json()
        doc = wait_doc(self.client, url_doc["id"])
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        self.assertEqual(doc["channel"], "url")
        hits = self.client.post(f"/api/kbs/{self.kb}/search", headers=ADMIN,
                                json={"query": "来自网页"}).json()["items"]
        self.assertTrue(hits)


if __name__ == "__main__":
    unittest.main()