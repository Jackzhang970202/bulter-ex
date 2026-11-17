# -*- coding: utf-8 -*-
"""Outbound DLP detection, redaction and blocking."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-dlp-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.security import dlp  # noqa: E402
from knowlens.security import schema as security_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
SAMPLE = "身份证 11010519491231002X，电话 13812345678，卡号 6222021234567890123"


class DlpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        security_schema.init()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        db.x("DELETE FROM dlp_policies")

    def tearDown(self):
        os.environ.pop("KNOWLENS_DLP", None)
        os.environ.pop("KNOWLENS_DLP_MODE", None)

    def test_01_scan_and_scrub(self):
        findings = dlp.scan(SAMPLE)
        self.assertEqual([item["type"] for item in findings],
                         ["id_card", "phone", "bank_card"])
        self.assertNotIn("11010519491231002X", str(findings))
        text = dlp.scrub(SAMPLE)
        for raw in ("11010519491231002X", "13812345678",
                    "6222021234567890123"):
            self.assertNotIn(raw, text)
        self.assertIn("身份证已脱敏", text)

    def test_02_endpoint(self):
        r = self.client.post("/api/security/dlp/scan", headers=ADMIN,
                             json={"text": SAMPLE})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["count"], 3)
        self.assertNotIn("13812345678", body["preview"])

    def test_03_outbound_policy(self):
        messages = [{"role": "user", "content": SAMPLE}]
        self.assertEqual(dlp.outbound_messages(messages), messages)
        os.environ["KNOWLENS_DLP"] = "on"
        cleaned = dlp.outbound_messages(messages)
        self.assertNotIn("13812345678", cleaned[0]["content"])
        os.environ["KNOWLENS_DLP_MODE"] = "block"
        with self.assertRaises(dlp.DLPError):
            dlp.outbound_messages(messages)

    def test_04_local_channel_exempt(self):
        from knowlens.platform import llm_client
        os.environ["KNOWLENS_DLP"] = "on"
        local = {"name": "primary", "base_url": "http://127.0.0.1:11434"}
        messages = [{"role": "user", "content": SAMPLE}]
        self.assertEqual(llm_client._guarded(local, messages), messages)
        remote = {"name": "primary", "base_url": "https://api.example.com"}
        self.assertNotIn("13812345678",
                         llm_client._guarded(remote, messages)[0]["content"])


    def test_05_policy_api(self):
        base = self.client.get("/api/security/dlp/policy", headers=ADMIN)
        self.assertEqual(base.status_code, 200, base.text)
        self.assertFalse(base.json()["enabled"])
        saved = self.client.put("/api/security/dlp/policy", headers=ADMIN,
                                json={"enabled": True, "mode": "block",
                                      "types": ["phone"]})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(saved.json()["enabled"])
        self.assertEqual(saved.json()["types"], ["phone"])
        with self.assertRaises(dlp.DLPError):
            dlp.outbound_messages([{"role": "user",
                                    "content": "电话 13812345678"}])
        untouched = dlp.outbound_messages([{
            "role": "user", "content": "身份证 11010519491231002X"}])
        self.assertIn("11010519491231002X", untouched[0]["content"])
        off = self.client.put("/api/security/dlp/policy", headers=ADMIN,
                              json={"enabled": False, "mode": "redact"})
        self.assertFalse(off.json()["enabled"])
        plain = [{"role": "user", "content": "电话 13812345678"}]
        self.assertEqual(dlp.outbound_messages(plain), plain)
        db.x("DELETE FROM dlp_policies")


if __name__ == "__main__":
    unittest.main()
