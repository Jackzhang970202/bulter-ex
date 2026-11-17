# -*- coding: utf-8 -*-
"""Replica nodes forward write requests to the elected leader."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-fwd-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.ops import ha  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


class Leader(BaseHTTPRequestHandler):
    seen = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        Leader.seen = {"path": self.path, "body": body.decode("utf-8")}
        payload = json.dumps({"forwarded": True}).encode()
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


class ForwardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.server = HTTPServer(("127.0.0.1", 0), Leader)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.leader = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Leader.seen = {}
        ha._state["role"] = "replica"
        os.environ["KNOWLENS_HA_LEADER_URL"] = self.leader

    def tearDown(self):
        ha._state["role"] = "disabled"
        os.environ.pop("KNOWLENS_HA_LEADER_URL", None)

    def test_write_is_forwarded(self):
        response = self.client.post("/api/orchestrator/tickets",
                                    json={"goal": "forward me",
                                          "start": False})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(Leader.seen["path"], "/api/orchestrator/tickets")
        self.assertIn("forward me", Leader.seen["body"])
        self.assertIn("x-knowlens-leader", response.headers)

    def test_ha_control_stays_local(self):
        response = self.client.post("/api/ops/ha/demote")
        self.assertNotEqual(response.status_code, 201)
        self.assertNotIn("x-knowlens-leader", response.headers)


if __name__ == "__main__":
    unittest.main()