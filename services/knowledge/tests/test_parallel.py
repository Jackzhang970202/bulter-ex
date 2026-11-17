# -*- coding: utf-8 -*-
"""Parallel agent fan-out with failure isolation."""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-par-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


def _fake_agent(agent_id):
    if not agent_id:
        return None
    return {"id": agent_id, "name": "Agent " + agent_id,
            "status": "published"}


def _fake_answer(agent, prompt, user_id="", **kwargs):
    if agent["id"] == "bad":
        raise RuntimeError("boom")
    time.sleep(0.4)
    return {"text": "done " + prompt, "usage": {"in": 10, "out": 5}}


class ParallelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.client = TestClient(app)

    def test_01_parallel_with_failure_isolation(self):
        with patch("knowlens.platform.runtime.get_agent",
                   side_effect=_fake_agent), \
                patch("knowlens.platform.runtime.agent_answer",
                      side_effect=_fake_answer):
            started = time.time()
            response = self.client.post(
                "/api/platform/agents/parallel", headers=ADMIN,
                json={"tasks": [
                    {"agent_id": "a1", "message": "one"},
                    {"agent_id": "bad", "message": "two"},
                    {"agent_id": "a2", "message": "three"}]})
            elapsed = time.time() - started
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["succeeded"], 2)
        self.assertEqual(data["failed"], 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["tokens"], 30)
        self.assertLess(elapsed, 1.0)
        errors = [item for item in data["items"] if not item["ok"]]
        self.assertIn("boom", errors[0]["error"])

    def test_02_task_limit(self):
        response = self.client.post(
            "/api/platform/agents/parallel", headers=ADMIN,
            json={"tasks": [{"agent_id": "a"}] * 9})
        self.assertEqual(response.status_code, 400, response.text)


if __name__ == "__main__":
    unittest.main()