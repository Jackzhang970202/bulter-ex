# -*- coding: utf-8 -*-
"""Workspace-confined coding commands."""
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-code-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.coding import schema as coding_schema  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}


class CodingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        coding_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-code-dir-")
        with open(os.path.join(cls.folder, "hello.py"), "w",
                  encoding="utf-8") as fh:
            fh.write("print('hello-code')\n")
        with open(os.path.join(cls.folder, "sleep.py"), "w",
                  encoding="utf-8") as fh:
            fh.write("import time\ntime.sleep(3)\n")
        grant = cls.client.post("/api/localfiles/grants", headers=ADMIN,
                                json={"root": cls.folder}).json()
        cls.grant = grant["id"]

    def test_01_run_python(self):
        r = self.client.post("/api/coding/run", headers=ADMIN, json={
            "grant_id": self.grant, "command": "python hello.py"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["exit_code"], 0, data)
        self.assertIn("hello-code", data["stdout"])

    def test_02_command_policy(self):
        for command in ("rm -rf /", "powershell -enc abc", "python -c \"a;b\""):
            r = self.client.post("/api/coding/run", headers=ADMIN, json={
                "grant_id": self.grant, "command": command})
            self.assertEqual(r.status_code, 400, command)

    def test_03_quoted_argument(self):
        r = self.client.post("/api/coding/run", headers=ADMIN, json={
            "grant_id": self.grant, "command": "python -c \"print(6*7)\""})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["stdout"].strip(), "42", r.text)

    def test_04_timeout(self):
        r = self.client.post("/api/coding/run", headers=ADMIN, json={
            "grant_id": self.grant, "command": "python sleep.py",
            "timeout": 1})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["timed_out"])

    def test_05_git(self):
        r = self.client.post("/api/coding/git", headers=ADMIN, json={
            "grant_id": self.grant, "args": ["init"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["exit_code"], 0, r.text)
        r = self.client.post("/api/coding/git", headers=ADMIN, json={
            "grant_id": self.grant, "args": ["status", "--short"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["exit_code"], 0, r.text)

    def test_06_tools_exposed(self):
        from knowlens.harness import profiles, tools
        self.assertIn("code_run", tools.names())
        self.assertIn("code_run", profiles.tools_for("worker"))


    def test_07_sandbox_containment(self):
        r = self.client.post("/api/coding/run", headers=ADMIN, json={
            "grant_id": self.grant,
            "command": "python -c \"print('sandboxed')\""})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["stdout"].strip(), "sandboxed")
        if os.name == "nt":
            self.assertEqual(data["sandbox"], "job")
        else:
            self.assertEqual(data["sandbox"], "none")

    def test_08_patch_engine(self):
        diff = ("--- a/hello.py\n+++ b/hello.py\n@@ -1 +1 @@\n"
                "-print('hello-code')\n+print('patched')\n")
        preview = self.client.post("/api/coding/patch", headers=ADMIN,
                                   json={"grant_id": self.grant, "diff": diff,
                                         "dry_run": True})
        self.assertEqual(preview.status_code, 200, preview.text)
        with open(os.path.join(self.folder, "hello.py"),
                  encoding="utf-8") as fh:
            self.assertIn("hello-code", fh.read())
        applied = self.client.post("/api/coding/patch", headers=ADMIN,
                                   json={"grant_id": self.grant, "diff": diff})
        self.assertEqual(applied.status_code, 200, applied.text)
        with open(os.path.join(self.folder, "hello.py"),
                  encoding="utf-8") as fh:
            self.assertIn("patched", fh.read())
        bad = self.client.post("/api/coding/patch", headers=ADMIN, json={
            "grant_id": self.grant,
            "diff": ("--- a/hello.py\n+++ b/hello.py\n@@ -1 +1 @@\n"
                     "-not-there\n+x\n")})
        self.assertEqual(bad.status_code, 400, bad.text)
        self.assertIn("不匹配", bad.json()["detail"])
        escape = self.client.post("/api/coding/patch", headers=ADMIN, json={
            "grant_id": self.grant,
            "diff": ("--- /dev/null\n+++ b/../evil.py\n@@ -0,0 +1 @@\n"
                     "+x\n")})
        self.assertEqual(escape.status_code, 400, escape.text)


    def test_09_code_index(self):
        os.makedirs(os.path.join(self.folder, "node_modules"), exist_ok=True)
        with open(os.path.join(self.folder, "node_modules", "x.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("function ignored() {}\n")
        with open(os.path.join(self.folder, "symbols.py"), "w",
                  encoding="utf-8") as fh:
            fh.write("def hello_symbol(): return 1\n")
        built = self.client.post("/api/coding/index/build", headers=ADMIN,
                                 json={"grant_id": self.grant})
        self.assertEqual(built.status_code, 200, built.text)
        self.assertGreaterEqual(built.json()["symbols"], 1)
        found = self.client.get(
            "/api/coding/index/search", headers=ADMIN,
            params={"grant_id": self.grant, "q": "hello_symbol"})
        self.assertEqual(found.status_code, 200, found.text)
        items = found.json()["items"]
        self.assertTrue(any(item["path"] == "symbols.py" for item in items))
        self.assertFalse(any("node_modules" in item["path"] for item in items))
        stats = self.client.get("/api/coding/index/stats", headers=ADMIN,
                                params={"grant_id": self.grant})
        self.assertEqual(stats.status_code, 200, stats.text)
        self.assertGreaterEqual(stats.json()["files"], 1)

    def test_10_test_parsing(self):
        path = os.path.join(self.folder, "test_sample_code.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("def test_ok():\n    assert True\n\n"
                     "def test_bad():\n    assert False\n")
        r = self.client.post("/api/coding/test", headers=ADMIN, json={
            "grant_id": self.grant,
            "command": "pytest -q test_sample_code.py"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        if data["exit_code"] is None:
            self.skipTest("pytest unavailable")
        self.assertEqual(data["summary"]["passed"], 1)
        self.assertEqual(data["summary"]["failed"], 1)
        self.assertTrue(data["failures"])
        self.assertNotEqual(data["exit_code"], 0)

    def test_11_pty(self):
        try:
            import winpty  # noqa: F401
        except Exception:
            self.skipTest("pywinpty not installed")
        started = self.client.post("/api/coding/pty/start", headers=ADMIN,
                                   json={"grant_id": self.grant})
        self.assertEqual(started.status_code, 200, started.text)
        session_id = started.json()["session_id"]
        try:
            wrote = self.client.post(
                f"/api/coding/pty/{session_id}/write", headers=ADMIN,
                json={"data": "echo pty-ok" + chr(13) + chr(10)})
            self.assertEqual(wrote.status_code, 200, wrote.text)
            text = ""
            for _ in range(50):
                read = self.client.get(
                    f"/api/coding/pty/{session_id}/read", headers=ADMIN)
                self.assertEqual(read.status_code, 200, read.text)
                text = read.json()["data"]
                if "pty-ok" in text:
                    break
                time.sleep(0.2)
            self.assertIn("pty-ok", text)
            resized = self.client.post(
                f"/api/coding/pty/{session_id}/resize", headers=ADMIN,
                json={"cols": 120, "rows": 40})
            self.assertEqual(resized.status_code, 200, resized.text)
        finally:
            self.client.post(f"/api/coding/pty/{session_id}/close",
                             headers=ADMIN)

    def test_12_lsp(self):
        import shutil
        source = os.path.join(ROOT, "tests", "fixtures", "fake_lsp.py")
        shutil.copy2(source, os.path.join(self.folder, "fake_lsp.py"))
        started = self.client.post("/api/coding/lsp/start", headers=ADMIN,
                                   json={"grant_id": self.grant,
                                         "command": "python",
                                         "args": ["fake_lsp.py"],
                                         "language": "python"})
        self.assertEqual(started.status_code, 200, started.text)
        session_id = started.json()["session_id"]
        try:
            hover = self.client.post(
                f"/api/coding/lsp/{session_id}/hover", headers=ADMIN,
                json={"path": "hello.py", "line": 0, "character": 1})
            self.assertEqual(hover.status_code, 200, hover.text)
            self.assertIn("HOVER-OK", hover.text)
            definition = self.client.post(
                f"/api/coding/lsp/{session_id}/definition", headers=ADMIN,
                json={"path": "hello.py", "line": 0, "character": 1})
            self.assertEqual(definition.status_code, 200, definition.text)
            self.assertTrue(definition.json()["result"])
        finally:
            self.client.post(f"/api/coding/lsp/{session_id}/close",
                             headers=ADMIN)

    def test_13_dap(self):
        try:
            import debugpy  # noqa: F401
        except Exception:
            self.skipTest("debugpy not installed")
        target = os.path.join(self.folder, "debug_target.py")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("value = 1\nprint(value)\n")
        started = self.client.post("/api/coding/dap/start", headers=ADMIN,
                                   json={"grant_id": self.grant,
                                         "program": "debug_target.py",
                                         "stop_on_entry": True})
        self.assertEqual(started.status_code, 200, started.text)
        session_id = started.json()["session_id"]
        try:
            threads = self.client.post(
                f"/api/coding/dap/{session_id}/request", headers=ADMIN,
                json={"command": "threads", "arguments": {}})
            self.assertEqual(threads.status_code, 200, threads.text)
            result = threads.json()["response"]["body"]
            self.assertIn("threads", result)
            events = self.client.get(
                f"/api/coding/dap/{session_id}/events", headers=ADMIN)
            self.assertEqual(events.status_code, 200, events.text)
            self.assertIn("events", events.json())
        finally:
            self.client.post(f"/api/coding/dap/{session_id}/close",
                             headers=ADMIN)

    def test_14_review(self):
        for args in (["init"], ["config", "user.email", "t@example.com"],
                     ["config", "user.name", "Tester"],
                     ["add", "hello.py"],
                     ["commit", "-m", "base"]):
            r = self.client.post("/api/coding/git", headers=ADMIN,
                                 json={"grant_id": self.grant, "args": args})
            self.assertEqual(r.status_code, 200, r.text)
        with open(os.path.join(self.folder, "review_me.py"), "w",
                  encoding="utf-8") as fh:
            fh.write('API_KEY = "abcdef1234567890"' + chr(10) + 'eval("1+1")' + chr(10))
        review = self.client.post("/api/coding/review", headers=ADMIN,
                                  json={"grant_id": self.grant})
        self.assertEqual(review.status_code, 200, review.text)
        data = review.json()
        types = [risk["type"] for item in data["files"]
                 for risk in item["risks"]]
        self.assertIn("possible-secret", types)
        self.assertIn("dynamic-exec", types)
        self.assertTrue(data["blocking"])
        self.assertGreaterEqual(data["summary"]["high"], 2)

    def test_15_benchmark(self):
        base = os.path.join(self.folder, "benchmarks")
        for name, ok in (("task_pass", True), ("task_fail", False)):
            folder = os.path.join(base, name)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "task.md"), "w",
                      encoding="utf-8") as fh:
                fh.write("# 任务 " + name)
            with open(os.path.join(folder, "test_case.py"), "w",
                      encoding="utf-8") as fh:
                fh.write("def test_case():" + chr(10) + "    assert " + ("True" if ok else "False") + chr(10))
        r = self.client.post("/api/coding/benchmark", headers=ADMIN,
                             json={"grant_id": self.grant})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual(data["passed"], 1)
        self.assertAlmostEqual(data["pass_rate"], 0.5)
        failed = [item for item in data["items"] if not item["passed"]]
        self.assertEqual(len(failed), 1)
        self.assertTrue(failed[0]["failures"])
        self.assertTrue(all(item["has_prompt"] for item in data["items"]))

if __name__ == "__main__":
    unittest.main()
