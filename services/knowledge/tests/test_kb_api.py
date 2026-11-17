# -*- coding: utf-8 -*-
"""Unified KB HTTP API: create, upload, search, update, delete."""
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-kbapi-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.kbstore import schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
VIEWER = {"X-User-Id": "u_viewer"}


class KBApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        cls.client = TestClient(app)
        cls.kb = cls.client.post("/api/kbs", headers=ADMIN, json={
            "name": "接口知识库",
            "config": {"chunking": {"chunk_size": 200, "strategy": "auto"}},
        }).json()["id"]

    def _upload(self, name, content, **form):
        data = {"parse_mode": "chunk", "tags": "[]"}
        data.update(form)
        r = self.client.post(f"/api/kbs/{self.kb}/documents", headers=ADMIN,
                             files={"files": (name, content.encode("utf-8"),
                                              "text/plain")}, data=data)
        self.assertEqual(r.status_code, 200, r.text)
        item = r.json()["items"][0]
        self.assertFalse(item.get("error"), item)
        for _ in range(100):
            doc = self.client.get(f"/api/kbs/documents/{item['id']}",
                                  headers=ADMIN).json()
            if doc["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        return doc

    def test_upload_search_and_update(self):
        doc = self._upload("制度.md", "# 制度\n\n## 住宿\n\n住宿标准为每晚五百元。")
        self.assertEqual(doc["status"], "ready", doc.get("error"))
        hits = self.client.post(f"/api/kbs/{self.kb}/search", headers=ADMIN,
                                json={"query": "住宿标准", "top_k": 5}).json()
        self.assertTrue(hits["items"])
        self.assertIn("五百元", hits["items"][0]["content"])

        patched = self.client.patch(
            f"/api/kbs/documents/{doc['id']}", headers=ADMIN,
            json={"expires_at": "2000-01-01"}).json()
        self.assertEqual(patched["expires_at"], "2000-01-01")
        hits = self.client.post(f"/api/kbs/{self.kb}/search", headers=ADMIN,
                                json={"query": "住宿标准"}).json()
        self.assertEqual(hits["items"], [])

    def test_list_and_stats(self):
        data = self.client.get(f"/api/kbs/{self.kb}", headers=ADMIN).json()
        self.assertIn("base", data)
        self.assertIsInstance(data["base"]["config"], dict)
        self.assertGreaterEqual(data["documents"], 1)
        items = self.client.get("/api/kbs", headers=ADMIN).json()["items"]
        self.assertTrue(any(item["id"] == self.kb for item in items))

    def test_permissions(self):
        r = self.client.post("/api/kbs", headers=VIEWER, json={"name": "x"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/kbs", headers=ADMIN, json={"name": " "})
        self.assertEqual(r.status_code, 400)

    def test_duplicate_upload_reports_error(self):
        content = "重复内容接口测试。"
        self._upload("dup.txt", content)
        r = self.client.post(
            f"/api/kbs/{self.kb}/documents", headers=ADMIN,
            files={"files": ("dup.txt", content.encode("utf-8"),
                             "text/plain")},
            data={"parse_mode": "chunk", "tags": "[]"})
        self.assertIn("已存在", r.json()["items"][0]["error"])

    def test_duplicate_precheck_and_folder_upload(self):
        import hashlib
        content = "预检与目录测试内容。"
        self._upload("precheck.txt", content)
        sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        check = self.client.post("/api/kbs/documents/precheck", headers=ADMIN,
                                 json={"kb_id": self.kb, "items": [
                                     {"name": "precheck.txt", "sha": sha}]}
                                 ).json()["items"][0]
        self.assertTrue(check["exists"])
        self.assertEqual(check["existing"]["name"], "precheck.txt")

        r = self.client.post(
            f"/api/kbs/{self.kb}/documents", headers=ADMIN,
            files={"files": ("nested.md", "# 目录\n\n目录内容。".encode("utf-8"),
                             "text/markdown")},
            data={"parse_mode": "chunk", "tags": "[]",
                  "relative_paths": json.dumps(["docs/spec/nested.md"])})
        item = r.json()["items"][0]
        self.assertFalse(item.get("error"), item)
        for _ in range(100):
            doc = self.client.get(f"/api/kbs/documents/{item['id']}",
                                  headers=ADMIN).json()
            if doc["status"] in ("ready", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(doc["folder_path"], "docs/spec")
        folders = self.client.get(f"/api/kbs/{self.kb}/folders",
                                  headers=ADMIN).json()["items"]
        self.assertIn("docs/spec", [f["path"] for f in folders])

    def test_chunks_and_versions(self):
        doc = self._upload("分块.md", "# 标题\n\n内容段落。\n\n## 小节\n\n更多内容。")
        chunks = self.client.get(f"/api/kbs/documents/{doc['id']}/chunks",
                                 headers=ADMIN).json()["items"]
        self.assertTrue(chunks)
        versions = self.client.get(
            f"/api/kbs/documents/{doc['id']}/versions",
            headers=ADMIN).json()["items"]
        self.assertTrue(versions)
        r = self.client.post(f"/api/kbs/documents/{doc['id']}/reparse",
                             headers=ADMIN, json={})
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == "__main__":
    unittest.main()