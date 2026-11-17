# -*- coding: utf-8 -*-
"""Metrics endpoint smoke test."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-obs-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.harness import events as harness_events  # noqa: E402
from knowlens.orchestrator import schema as orch_schema  # noqa: E402
from knowlens.gateway import schema as gateway_schema  # noqa: E402
from knowlens.jobs import schema as jobs_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


class ObservabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        orch_schema.init()
        harness_events.init()
        gateway_schema.init()
        jobs_schema.init()
        cls.client = TestClient(app)

    def test_summary_and_metrics(self):
        r = self.client.get("/api/observability/summary")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("tasks", r.json())
        r = self.client.get("/api/observability/metrics")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("knowlens_tasks_total", r.text)

    def test_diagnostics_export_has_no_secrets(self):
        r = self.client.get("/api/observability/diagnostics")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["version"], __import__("knowlens").config.VERSION)
        z = self.client.get("/api/observability/diagnostics/export")
        self.assertEqual(z.status_code, 200, z.text)
        self.assertEqual(z.headers["content-type"], "application/zip")
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
            names = zf.namelist()
            self.assertIn("diagnostics.json", names)
            body = zf.read("diagnostics.json").decode("utf-8")
        for word in ("api_key", "password", "secret"):
            self.assertNotIn(word, body.lower())

    def test_trace_correlation(self):
        from knowlens.platform import services
        now = services.now()
        db.x("DELETE FROM harness_events WHERE session_id='hs_trace'")
        db.x("DELETE FROM harness_sessions WHERE id='hs_trace'")
        db.x("INSERT INTO harness_sessions(id,kind,user_id,title,status,"
             "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
             ("hs_trace", "worker", "u_admin", "trace", "idle", now, now))
        for seq, typ in enumerate(("run_start", "model_request", "tool_call",
                                   "tool_result", "step_end"), start=1):
            db.x("INSERT INTO harness_events(id,session_id,seq,type,payload,"
                 "created_at) VALUES(?,?,?,?,?,?)",
                 (f"he_{seq}", "hs_trace", seq, typ, "{}", now))
        db.x("INSERT INTO llm_usage(id,tenant_id,task_id,model,in_tokens,"
             "out_tokens,cost,created_at) VALUES(?,?,?,?,?,?,?,?)",
             ("usg_trace", "t_default", "hs_trace", "m", 100, 20, 0.1, now))
        r = self.client.get("/api/observability/traces/hs_trace")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["summary"]["events"], 5)
        self.assertEqual(data["summary"]["tool_calls"], 1)
        self.assertEqual(data["summary"]["llm"]["calls"], 1)
        self.assertEqual(data["summary"]["llm"]["in_tokens"], 100)
        self.assertEqual(len(data["usage"]), 1)
        listing = self.client.get("/api/observability/traces").json()["items"]
        self.assertTrue(any(item["session_id"] == "hs_trace"
                            for item in listing))

    def test_otlp_export(self):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from knowlens.observability import otlp
        from knowlens.platform import services
        now = services.now()
        db.x("DELETE FROM harness_events WHERE session_id='hs_otlp'")
        db.x("DELETE FROM harness_sessions WHERE id='hs_otlp'")
        db.x("INSERT INTO harness_sessions(id,kind,user_id,title,status,"
             "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
             ("hs_otlp", "worker", "u_admin", "otlp", "idle", now, now))
        rows = [
            ("step/start", {"at_ms": 0}),
            ("tool/call", {"name": "file_read", "risk": "read"}),
            ("tool/result", {"name": "file_read", "ok": True, "ms": 12}),
            ("step/end", {"ms": 50, "model_ms": 30, "usage": {"in": 5,
                                                              "out": 2}}),
        ]
        for seq, (typ, payload) in enumerate(rows, start=1):
            db.x("INSERT INTO harness_events(id,session_id,seq,turn,step,type,"
                 "payload,created_at) VALUES(?,?,?,?,?,?,?,?)",
                 (f"ho_{seq}", "hs_otlp", seq, 1, 1, typ,
                  json.dumps(payload), now))
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                captured["body"] = json.loads(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        endpoint = "http://127.0.0.1:%d/v1/traces" % server.server_address[1]
        result = otlp.export_session("hs_otlp", endpoint=endpoint)
        thread.join(timeout=5)
        server.server_close()
        self.assertTrue(result["ok"], result)
        spans = captured["body"]["resourceSpans"][0]["scopeSpans"][0]["spans"]
        names = [span["name"] for span in spans]
        self.assertIn("knowlens.session", names)
        self.assertIn("knowlens.step", names)
        self.assertIn("knowlens.tool.file_read", names)
        tool = [span for span in spans
                if span["name"] == "knowlens.tool.file_read"][0]
        self.assertGreater(int(tool["endTimeUnixNano"]),
                           int(tool["startTimeUnixNano"]))
        self.assertEqual(len(spans[0]["traceId"]), 32)

    def test_alerts(self):
        from knowlens.platform import services
        base = self.client.get("/api/observability/alerts")
        self.assertEqual(base.status_code, 200, base.text)
        self.assertIn("alerts", base.json())
        db.x("DELETE FROM jobs WHERE id='job_dead'")
        db.x("INSERT INTO jobs(id,task_id,kind,status,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?)",
             ("job_dead", "tk_dead", "ticket", "dead", services.now(),
              services.now()))
        out = self.client.get("/api/observability/alerts").json()
        self.assertTrue(any(item["code"] == "JOBS_DEAD"
                            for item in out["alerts"]))
        self.assertFalse(out["ok"])

    def test_alert_webhook(self):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from knowlens.observability import api as obs_api
        from knowlens.platform import services
        db.x("DELETE FROM jobs WHERE id='job_dead'")
        db.x("INSERT INTO jobs(id,task_id,kind,status,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?)",
             ("job_dead", "tk_dead", "ticket", "dead", services.now(),
              services.now()))
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                captured["body"] = json.loads(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        os.environ["KNOWLENS_ALERT_WEBHOOK"] = (
            "http://127.0.0.1:%d/hook" % server.server_address[1])
        obs_api._ALERT_SENT.clear()
        try:
            self.client.get("/api/observability/alerts")
            thread.join(timeout=5)
        finally:
            os.environ.pop("KNOWLENS_ALERT_WEBHOOK", None)
            server.server_close()
        self.assertEqual(captured.get("body", {}).get("code"), "JOBS_DEAD")
        self.assertIn("KnowLens", captured["body"]["text"])

    def test_diagnostics_upload(self):
        import threading
        import zipfile
        import io
        from http.server import BaseHTTPRequestHandler, HTTPServer
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                captured["body"] = self.rfile.read(length)
                captured["type"] = self.headers.get("Content-Type")
                captured["auth"] = self.headers.get("Authorization")
                self.send_response(201)
                self.end_headers()
                self.wfile.write(b'{"stored":true}')

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        os.environ["KNOWLENS_DIAGNOSTICS_UPLOAD_URL"] = (
            "http://127.0.0.1:%d/support" % server.server_address[1])
        os.environ["KNOWLENS_DIAGNOSTICS_TOKEN"] = "upload-token"
        try:
            r = self.client.post("/api/observability/diagnostics/upload")
            thread.join(timeout=5)
        finally:
            os.environ.pop("KNOWLENS_DIAGNOSTICS_UPLOAD_URL", None)
            os.environ.pop("KNOWLENS_DIAGNOSTICS_TOKEN", None)
            server.server_close()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["status"], 201)
        self.assertEqual(captured["type"], "application/zip")
        self.assertEqual(captured["auth"], "Bearer upload-token")
        with zipfile.ZipFile(io.BytesIO(captured["body"])) as zf:
            self.assertIn("diagnostics.json", zf.namelist())

    def test_diagnostics_upload_requires_config(self):
        os.environ.pop("KNOWLENS_DIAGNOSTICS_UPLOAD_URL", None)
        r = self.client.post("/api/observability/diagnostics/upload")
        self.assertEqual(r.status_code, 400)

    def test_dashboard(self):
        r = self.client.get("/api/observability/dashboard")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        for key in ("summary", "alerts", "models", "tasks", "traces",
                    "generated_at"):
            self.assertIn(key, data)
        self.assertTrue(isinstance(data["models"], list))
        page = self.client.get("/observability")
        self.assertEqual(page.status_code, 200, page.text)
        self.assertIn("text/html", page.headers["content-type"])

    def test_token_required_when_configured(self):
        os.environ["KNOWLENS_METRICS_TOKEN"] = "secret-token"
        try:
            self.assertEqual(self.client.get("/api/observability/summary").status_code, 403)
            r = self.client.get("/api/observability/summary",
                                headers={"X-Metrics-Token": "secret-token"})
            self.assertEqual(r.status_code, 200)
        finally:
            os.environ.pop("KNOWLENS_METRICS_TOKEN", None)


    def test_alert_silence(self):
        from knowlens.platform import services
        db.x("DELETE FROM jobs WHERE id='job_dead'")
        db.x("INSERT INTO jobs(id,task_id,kind,status,created_at,updated_at) "
             "VALUES(?,?,?,?,?,?)",
             ("job_dead", "tk_dead", "ticket", "dead", services.now(),
              services.now()))
        before = self.client.get("/api/observability/alerts").json()
        self.assertTrue(any(item["code"] == "JOBS_DEAD"
                            for item in before["alerts"]))
        silenced = self.client.post("/api/observability/alerts/silence",
                                    json={"code": "JOBS_DEAD", "hours": 1})
        self.assertEqual(silenced.status_code, 200, silenced.text)
        after = self.client.get("/api/observability/alerts").json()
        self.assertFalse(any(item["code"] == "JOBS_DEAD"
                             for item in after["alerts"]))
        removed = self.client.delete(
            "/api/observability/alerts/silence/JOBS_DEAD")
        self.assertEqual(removed.status_code, 200, removed.text)
        again = self.client.get("/api/observability/alerts").json()
        self.assertTrue(any(item["code"] == "JOBS_DEAD"
                            for item in again["alerts"]))

if __name__ == "__main__":
    unittest.main()
