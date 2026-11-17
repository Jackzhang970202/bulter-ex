# -*- coding: utf-8 -*-
"""Model gateway: providers, credentials, models, usage and routing."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-gw-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.gateway import schema, service  # noqa: E402


class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        schema.init()

    def setUp(self):
        for table in ("llm_usage", "llm_models", "llm_credentials",
                      "llm_providers", "llm_budgets"):
            db.x(f"DELETE FROM {table}")

    def test_01_provider_crud_and_secret(self):
        row = service.create_provider("t_default", "Test", "openai",
                                      "https://api.example.com", secret="sk-1")
        self.assertTrue(row["has_secret"])
        self.assertNotIn("secret", row)
        self.assertEqual(row["base_url"], "https://api.example.com")
        again = service.get_provider(row["id"])
        self.assertTrue(again["has_secret"])
        updated = service.update_provider(row["id"], "t_default",
                                          {"name": "Renamed", "secret": "sk-2"})
        self.assertEqual(updated["name"], "Renamed")
        self.assertEqual(service.decrypt_secret(
            db.one("SELECT secret_enc FROM llm_credentials WHERE provider_id=?",
                   (row["id"],))["secret_enc"]), "sk-2")

    def test_02_models_and_channels(self):
        row = service.create_provider("t_default", "Test", "openai",
                                      "https://api.example.com", secret="sk-1")
        model = service.add_model("t_default", row["id"], "test-model",
                                  "Test Model", ["chat", "tools"], 128000,
                                  8192, 1.0, 2.0)
        models = service.list_models("t_default")
        self.assertTrue(any(m["id"] == model["id"] for m in models))
        channels = service.channels_for_tenant("t_default", "test-model")
        self.assertTrue(channels)
        self.assertEqual(channels[0]["model"], "test-model")
        self.assertEqual(channels[0]["api_key"], "sk-1")

    def test_03_stream_records_usage(self):
        row = service.create_provider("t_default", "Test", "openai",
                                      "https://api.example.com", secret="sk-1")
        service.add_model("t_default", row["id"], "test-model", "Test",
                          ["chat"], 0, 0, 1.0, 2.0)

        def fake(messages, tools=None, model=None, temperature=0.2,
                 max_tokens=4000, channels=None):
            yield {"type": "delta", "text": "hi"}
            yield {"type": "usage", "in": 1000, "out": 500}
            yield {"type": "done"}

        with patch("knowlens.platform.llm_client.stream", side_effect=fake):
            events = list(service.stream("t_default", "u_admin",
                                         [{"role": "user", "content": "hi"}],
                                         model="test-model"))
        self.assertTrue(any(e["type"] == "delta" for e in events))
        usage = service.usage_summary("t_default")
        self.assertEqual(usage["items"][0]["in_tokens"], 1000)
        self.assertGreater(usage["items"][0]["cost"], 0)

    def test_04_tenant_isolation(self):
        row = service.create_provider("t_other", "Other", "openai",
                                      "https://api.example.com", secret="sk-2")
        self.assertFalse(any(p["id"] == row["id"]
                             for p in service.list_providers("t_default")))
        with self.assertRaises(service.GatewayError):
            service.get_provider(row["id"], "t_default")

    def test_05_daily_budget(self):
        from knowlens.platform import services
        service.set_budget("t_default", 1000)
        db.x("INSERT INTO llm_usage(id,tenant_id,in_tokens,out_tokens,"
             "created_at) VALUES(?,?,?,?,?)",
             ("usg_1", "t_default", 400, 200, services.now()))
        status = service.budget_status("t_default")
        self.assertEqual(status["used_today"], 600)
        self.assertFalse(status["exceeded"])
        service.check_budget("t_default")
        db.x("INSERT INTO llm_usage(id,tenant_id,in_tokens,out_tokens,"
             "created_at) VALUES(?,?,?,?,?)",
             ("usg_2", "t_default", 500, 0, services.now()))
        self.assertTrue(service.budget_status("t_default")["exceeded"])
        with self.assertRaises(service.GatewayError) as ctx:
            service.check_budget("t_default")
        self.assertEqual(ctx.exception.code, "BUDGET_EXCEEDED")
        # An administrator can raise or disable the budget.
        service.set_budget("t_default", 5000)
        self.assertEqual(service.check_budget("t_default")["remaining"], 3900)
        service.set_budget("t_default", 0)
        self.assertFalse(service.budget_status("t_default")["exceeded"])


if __name__ == "__main__":
    unittest.main()