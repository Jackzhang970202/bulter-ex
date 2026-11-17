# -*- coding: utf-8 -*-
"""Feishu/DingTalk connector payloads and signing."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-conn-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from unittest.mock import patch  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.orchestrator import connectors, schema as orch_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class Collecting(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        self.seen.append({"path": self.path, "body": body})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class ConnectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        orch_schema.init()
        cls.client = TestClient(app)
        cls.server = HTTPServer(("127.0.0.1", 0), Collecting)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Collecting.seen = []

    def test_01_feishu_payload(self):
        connector = {"kind": "feishu",
                     "config": {"url": self.base + "/hook", "secret": "s"}}
        with patch("knowlens.orchestrator.connectors.pf_tools.safe_url",
                   return_value=True):
            ok = connectors._post_simple(connector, {"text": "hello"},
                                         "feishu")
        self.assertTrue(ok)
        body = Collecting.seen[-1]["body"]
        self.assertEqual(body["msg_type"], "text")
        self.assertIn("hello", body["content"]["text"])
        self.assertIn("sign", body)
        self.assertIn("timestamp", body)

    def test_02_dingtalk_signature(self):
        connector = {"kind": "dingtalk",
                     "config": {"url": self.base + "/hook", "secret": "s"}}
        with patch("knowlens.orchestrator.connectors.pf_tools.safe_url",
                   return_value=True):
            ok = connectors._post_simple(connector, {"text": "hi"},
                                         "dingtalk")
        self.assertTrue(ok)
        seen = Collecting.seen[-1]
        self.assertEqual(seen["body"]["msgtype"], "text")
        self.assertIn("timestamp=", seen["path"])
        self.assertIn("sign=", seen["path"])

    def test_03_api_accepts_kinds(self):
        for kind in ("feishu", "dingtalk"):
            created = self.client.post(
                "/api/orchestrator/connectors", headers=ADMIN,
                json={"kind": kind, "name": kind + "-test",
                      "config": {"url": self.base + "/hook"}})
            self.assertEqual(created.status_code, 200, created.text)
            self.assertEqual(created.json()["kind"], kind)
            db.x("DELETE FROM orch_connectors WHERE id=?",
                 (created.json()["id"],))


if __name__ == "__main__":
    unittest.main()