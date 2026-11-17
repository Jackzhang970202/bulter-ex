# -*- coding: utf-8 -*-
"""30-task benchmark suite solved through the patch engine."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-bench30-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402

ADMIN = {"X-User-Id": "u_admin"}
TASKS = 30


class Benchmark30Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        cls.client = TestClient(app)
        cls.folder = tempfile.mkdtemp(prefix="knowlens-bench30-dir-")
        base = os.path.join(cls.folder, "benchmarks30")
        for index in range(1, TASKS + 1):
            task = "task_%02d" % index
            folder = os.path.join(base, task)
            os.makedirs(folder)
            with open(os.path.join(folder, "task.md"), "w",
                      encoding="utf-8") as fh:
                fh.write("# 任务 %d\n\n让 get_value() 返回 %d。\n" %
                         (index, index))
            module = "value_%s" % task
            with open(os.path.join(folder, module + ".py"), "w",
                      encoding="utf-8") as fh:
                fh.write("def get_value():\n    return 0\n")
            with open(os.path.join(folder, "test_%s.py" % task), "w",
                      encoding="utf-8") as fh:
                content = ["import os, sys",
                           "sys.path.insert(0, os.path.dirname(__file__))",
                           "from %s import get_value" % module,
                           "", "def test_value():",
                           "    assert get_value() == %d" % index]
                fh.write(chr(10).join(content) + chr(10))
            patch = (
                "--- a/benchmarks30/%s/%s.py\n"
                "+++ b/benchmarks30/%s/%s.py\n"
                "@@ -1,2 +1,2 @@\n"
                " def get_value():\n"
                "-    return 0\n"
                "+    return %d\n" % (task, module, task, module, index))
            with open(os.path.join(folder, "solution.patch"), "w",
                      encoding="utf-8") as fh:
                fh.write(patch)
        cls.grant = cls.client.post(
            "/api/localfiles/grants", headers=ADMIN,
            json={"root": cls.folder, "label": "bench30"}).json()["id"]

    def test_01_baseline_and_solved(self):
        baseline = self.client.post(
            "/api/coding/benchmark", headers=ADMIN,
            json={"grant_id": self.grant, "path": "benchmarks30"})
        self.assertEqual(baseline.status_code, 200, baseline.text)
        self.assertEqual(baseline.json()["total"], TASKS)
        self.assertEqual(baseline.json()["passed"], 0)

        solved = self.client.post(
            "/api/coding/benchmark", headers=ADMIN,
            json={"grant_id": self.grant, "path": "benchmarks30",
                  "solve": True})
        self.assertEqual(solved.status_code, 200, solved.text)
        data = solved.json()
        self.assertEqual(data["total"], TASKS)
        self.assertEqual(data["passed"], TASKS, data["items"][:3])
        self.assertEqual(data["pass_rate"], 1.0)
        self.assertTrue(all(item["solved"] for item in data["items"]))


if __name__ == "__main__":
    unittest.main()
