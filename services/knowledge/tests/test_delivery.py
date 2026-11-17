# -*- coding: utf-8 -*-
"""Delivery SOP: stages, gates, approvals, rework and packaging."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-del-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens.delivery import artifacts, engine, graph, schema  # noqa: E402
from knowlens.localfiles import schema as lf_schema  # noqa: E402
from knowlens.localfiles import service as localfiles  # noqa: E402
from knowlens.orchestrator import schema as orch_schema  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


def fake_runner(agent_id, prompt, run, node):
    return {"text": "output from %s" % agent_id,
            "usage": {"in": 11, "out": 5}}


FLOW = [
    {"id": "start", "type": "start", "next": "plan"},
    {"id": "plan", "type": "agent", "label": "方案",
     "agent_id": "ag_plan", "prompt": "plan it", "next": "confirm"},
    {"id": "confirm", "type": "approval", "label": "确认方案",
     "next": "implement"},
    {"id": "implement", "type": "agent", "label": "实现",
     "agent_id": "ag_impl", "prompt": "implement it", "next": "test"},
    {"id": "test", "type": "script", "label": "测试",
     "command": 'python -c "print(1)"', "next": "deliver"},
    {"id": "deliver", "type": "deliver", "label": "交付", "next": "end"},
    {"id": "end", "type": "end"},
]


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        lf_schema.init()
        orch_schema.init()
        schema.init()
        cls.folder = tempfile.mkdtemp(prefix="knowlens-del-ws-")
        cls.grant = localfiles.create_grant(
            "u_admin", cls.folder, "delivery", "read,write")["id"]
        cls.flow = "wf_test_delivery"
        db.x("DELETE FROM pf_workflows WHERE id=?", (cls.flow,))
        db.x("INSERT INTO pf_workflows(id,name,description,nodes,status,"
             "created_at,updated_at,mode) VALUES(?,?,?,?,?,?,?,?)",
             (cls.flow, "测试交付", "", json.dumps(FLOW), "published",
              "2026-01-01 00:00:00", "2026-01-01 00:00:00", "delivery"))

    def test_01_graph_validation(self):
        graph.validate(FLOW)
        with self.assertRaises(graph.GraphError):
            graph.validate([{"id": "start", "type": "start", "next": "x"}])
        with self.assertRaises(graph.GraphError):
            graph.validate([
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent", "next": "a"},
                {"id": "end", "type": "end"}])

    def test_02_full_run_with_approval(self):
        run = engine.start(self.flow, "修复问题", "u_admin",
                           workspace={"kind": "grant", "grant_id": self.grant},
                           background=False)
        run = engine.advance(run["id"], fake_runner)
        self.assertEqual(run["status"], "waiting_human", run)
        self.assertEqual(run["current_node"], "confirm")
        run = engine.decide(run["id"], "approve", runner=fake_runner)
        self.assertEqual(run["status"], "succeeded", run)
        steps = db.q("SELECT * FROM pf_run_steps WHERE run_id=? ORDER BY seq",
                     (run["id"],))
        names = [step["node_id"] for step in steps]
        self.assertIn("plan", names)
        self.assertIn("implement", names)
        self.assertIn("deliver", names)
        artifacts_list = artifacts.list_artifacts(run["id"])
        names = [item["name"] for item in artifacts_list]
        self.assertIn("delivery.zip", names)
        package = next(item for item in artifacts_list
                       if item["name"] == "delivery.zip")
        self.assertTrue(os.path.isfile(package["path"]))
        self.assertEqual(len(package["sha256"]), 64)

    def test_03_reject_to_resets_downstream(self):
        run = engine.start(self.flow, "需要退回", "u_admin",
                           workspace={"kind": "grant", "grant_id": self.grant},
                           background=False)
        run = engine.advance(run["id"], fake_runner)
        self.assertEqual(run["status"], "waiting_human")
        # approve the plan, run to the second approval? Flow only has one
        # approval, so reject_to is tested from that approval.
        run = engine.decide(run["id"], "reject_to", node_id="plan",
                            message="补充影响范围",
                            runner=fake_runner)
        self.assertEqual(run["status"], "waiting_human", run)
        self.assertEqual(run["current_node"], "confirm")
        plan_steps = db.q("SELECT * FROM pf_run_steps WHERE run_id=? AND "
                          "node_id='plan'", (run["id"],))
        self.assertGreaterEqual(len(plan_steps), 2)

    def test_04_script_failure_to_human(self):
        flow_id = "wf_test_fail"
        nodes = [
            {"id": "start", "type": "start", "next": "impl"},
            {"id": "impl", "type": "agent", "agent_id": "ag_impl",
             "prompt": "x", "next": "test"},
            {"id": "test", "type": "script",
             "command": 'python -c "raise SystemExit(1)"',
             "on_failure": "human", "max_attempts": 1, "next": "end"},
            {"id": "end", "type": "end"},
        ]
        db.x("DELETE FROM pf_workflows WHERE id=?", (flow_id,))
        db.x("INSERT INTO pf_workflows(id,name,nodes,status,created_at,"
             "updated_at,mode) VALUES(?,?,?,?,?,?,?)",
             (flow_id, "失败流程", json.dumps(nodes), "published",
              "2026-01-01 00:00:00", "2026-01-01 00:00:00", "delivery"))
        run = engine.start(flow_id, "失败", "u_admin",
                           workspace={"kind": "grant", "grant_id": self.grant},
                           background=False)
        run = engine.advance(run["id"], fake_runner)
        self.assertEqual(run["status"], "waiting_human", run)
        failed = db.q("SELECT * FROM pf_run_steps WHERE run_id=? AND "
                      "gate_result='fail'", (run["id"],))
        self.assertTrue(failed)
        self.assertTrue(failed[0]["feedback"])


    def test_05_templates_and_api(self):
        client = TestClient(app)
        flows = client.get("/api/delivery/flows",
                           headers={"X-User-Id": "u_admin"})
        self.assertEqual(flows.status_code, 200, flows.text)
        items = flows.json()["items"]
        self.assertGreaterEqual(len(items), 2)
        validated = client.post(
            "/api/delivery/flows/%s/validate" % items[0]["id"],
            headers={"X-User-Id": "u_admin"})
        self.assertEqual(validated.status_code, 200, validated.text)

if __name__ == "__main__":
    unittest.main()