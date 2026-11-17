# -*- coding: utf-8 -*-
"""Import user-authored skill packages (zip with SKILL.md)."""
import io
import os
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-skill-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.platform import skills  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
SKILL_MD = """---
name: contract-review
title: 合同审阅
description: 按公司红线审阅合同并输出风险清单
version: 1.2.0
category: legal
license: MIT
kind: prompt
---

# 合同审阅

1. 读取合同全文
2. 对照红线清单标记风险
3. 输出风险表
"""


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


class SkillImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.client = TestClient(app)

    def test_01_import_package(self):
        data = make_zip({
            "contract-review/SKILL.md": SKILL_MD,
            "contract-review/references/checklist.md": "# 红线\n- 付款周期",
        })
        r = self.client.post(
            "/api/platform/skills/import-package", headers=ADMIN,
            files={"file": ("contract-review.zip", data, "application/zip")})
        self.assertEqual(r.status_code, 200, r.text)
        row = r.json()
        self.assertEqual(row["name"], "contract-review")
        self.assertEqual(row["version"], "1.2.0")
        self.assertEqual(row["category"], "legal")
        self.assertEqual(row["file_count"], 2)
        self.assertIn("红线", row["description"] + row["title"])
        package = row["package_dir"]
        self.assertTrue(package.startswith(skills.SKILLS_ROOT))
        self.assertTrue(os.path.isfile(os.path.join(
            package, "references", "checklist.md")))
        self.assertEqual(len(row["config"]["sha256"]), 64)

    def test_02_missing_skill_md(self):
        data = make_zip({"notes.txt": "hi"})
        r = self.client.post(
            "/api/platform/skills/import-package", headers=ADMIN,
            files={"file": ("bad.zip", data, "application/zip")})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("SKILL.md", r.json()["detail"])

    def test_03_path_traversal_rejected(self):
        data = make_zip({"pkg/SKILL.md": SKILL_MD, "../evil.txt": "x"})
        r = self.client.post(
            "/api/platform/skills/import-package", headers=ADMIN,
            files={"file": ("evil.zip", data, "application/zip")})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("非法路径", r.json()["detail"])

    def test_04_skill_run_tool(self):
        from unittest.mock import patch
        from knowlens.harness import tools as htools
        prompt_row, error = skills.create_custom({
            "name": "prompt-only", "kind": "prompt", "content": "说明"})
        self.assertFalse(error, error)
        result, _ = htools.execute("sess", "skill_run",
                                   {"name": prompt_row["name"]})
        self.assertIn("prompt", result["error"])
        script_row, error = skills.create_custom({
            "name": "tpl-run", "kind": "script", "content": "Hi {{input}}",
            "config": {"op": "template"}})
        self.assertFalse(error, error)
        with patch("knowlens.harness.tools.pf_skills.execute",
                   return_value={"ok": True, "kind": "script",
                                 "output": "RESULT"}) as fake:
            result, _ = htools.execute("sess", "skill_run",
                                       {"name": "tpl-run", "input": "x"})
        self.assertEqual(result["output"], "RESULT")
        self.assertEqual(result["name"], "tpl-run")
        self.assertEqual(fake.call_args[0][1], "x")
        self.assertEqual(htools.risk_of("skill_run"), "danger")

    def test_05_not_a_zip(self):
        r = self.client.post(
            "/api/platform/skills/import-package", headers=ADMIN,
            files={"file": ("x.zip", b"not a zip", "application/zip")})
        self.assertEqual(r.status_code, 400, r.text)


if __name__ == "__main__":
    unittest.main()