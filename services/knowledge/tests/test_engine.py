# -*- coding: utf-8 -*-
"""Controlled external coding engine access."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-eng-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from knowlens import db  # noqa: E402
from knowlens.coding import engine  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.localfiles import service as localfiles  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        cls.folder = tempfile.mkdtemp(prefix="knowlens-engine-")
        cls.grant = localfiles.create_grant(
            "u_admin", cls.folder, "engine", "read,write")["id"]
        cls.fake = os.path.join(cls.folder, "claude.exe")
        with open(cls.fake, "w", encoding="utf-8") as fh:
            fh.write("fake")

    def test_01_injected_runner(self):
        captured = {}

        def runner(exe, args, cwd, prompt, env):
            captured.update({"exe": exe, "cwd": cwd, "prompt": prompt})
            return {"exit_code": 0, "stdout": "engine-ok", "stderr": ""}

        result = engine.run(self.grant, "u_admin", "claude", "do work",
                            path=self.fake, runner=runner)
        self.assertEqual(result["engine"], "claude")
        self.assertEqual(result["stdout"], "engine-ok")
        self.assertEqual(captured["exe"], self.fake)
        self.assertEqual(captured["prompt"], "do work")
        self.assertEqual(os.path.realpath(captured["cwd"]),
                         os.path.realpath(self.folder))

    def test_02_denied(self):
        with self.assertRaises(engine.EngineError) as ctx:
            engine.run(self.grant, "u_admin", "powershell", "x",
                       path=self.fake)
        self.assertEqual(ctx.exception.code, "ENGINE_DENIED")

    def test_03_not_installed(self):
        missing = os.path.join(self.folder, "codex.exe")
        with self.assertRaises(engine.EngineError) as ctx:
            engine.run(self.grant, "u_admin", "codex", "x", path=missing)
        self.assertEqual(ctx.exception.code, "ENGINE_NOT_INSTALLED")


if __name__ == "__main__":
    unittest.main()