# -*- coding: utf-8 -*-
"""Configurable model sources: CRUD, masking, effective resolution."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-model-"))
os.environ["KNOWLENS_LLM_STUB"] = "1"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.kbstore import models, schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
VIEWER = {"X-User-Id": "u_viewer"}


class ModelConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        schema.init()
        cls.client = TestClient(app)

    def test_kinds_defined(self):
        self.assertEqual(set(models.KINDS),
                         {"chat", "embedding", "rerank", "vllm", "asr"})

    def test_legacy_kind_alias(self):
        row = self.client.post("/api/platform/models", headers=ADMIN, json={
            "kind": "llm", "name": "旧类型", "model_name": "x"}).json()
        self.assertEqual(row["kind"], "chat")
        self.client.delete(f"/api/platform/models/{row['id']}", headers=ADMIN)

    def test_create_list_mask_and_delete(self):
        created = self.client.post("/api/platform/models", headers=ADMIN, json={
            "kind": "embedding", "name": "测试嵌入", "provider": "openai",
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-secret-1234567890", "model_name": "bge-m3",
            "is_default": True}).json()
        self.assertTrue(created["id"])
        self.assertNotIn("secret", created["api_key"])
        self.assertTrue(created["has_key"])
        self.assertEqual(created["kind_label"], "嵌入模型")

        items = self.client.get("/api/platform/models?kind=embedding",
                                headers=ADMIN).json()["items"]
        self.assertTrue(any(item["id"] == created["id"] for item in items))
        self.assertTrue(all("secret" not in item["api_key"] for item in items))

        effective = self.client.get(
            "/api/platform/models/effective?kind=embedding",
            headers=ADMIN).json()
        self.assertEqual(effective["model_name"], "bge-m3")
        self.assertTrue(effective["configured"])

        patched = self.client.patch(
            f"/api/platform/models/{created['id']}", headers=ADMIN,
            json={"model_name": "bge-large"}).json()
        self.assertEqual(patched["model_name"], "bge-large")

        self.assertEqual(self.client.delete(
            f"/api/platform/models/{created['id']}", headers=ADMIN
        ).status_code, 200)

    def test_validation_and_permissions(self):
        r = self.client.post("/api/platform/models", headers=ADMIN,
                             json={"kind": "nope", "name": "x"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/platform/models", headers=ADMIN,
                             json={"kind": "chat", "name": " "})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/platform/models", headers=VIEWER,
                             json={"kind": "chat", "name": "x"})
        self.assertEqual(r.status_code, 403)

    def test_env_fallback_is_effective(self):
        row = models.resolve("llm")
        self.assertIn("model_name", row)
        self.assertTrue(row.get("name"))

    def test_unknown_model_update_404(self):
        r = self.client.patch("/api/platform/models/md_missing", headers=ADMIN,
                              json={"name": "x"})
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()