# -*- coding: utf-8 -*-
"""Deployment manifests: single-replica K8s, probes and compose healthcheck."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import yaml  # noqa: E402


class DeployManifestTests(unittest.TestCase):
    def _load(self, name):
        with open(os.path.join(ROOT, "deploy", "k8s", name),
                  encoding="utf-8") as fh:
            return yaml.safe_load(fh)

    def test_01_deployment(self):
        doc = self._load("deployment.yaml")
        self.assertEqual(doc["kind"], "Deployment")
        spec = doc["spec"]
        self.assertEqual(spec["replicas"], 1)
        self.assertEqual(spec["strategy"]["type"], "Recreate")
        container = spec["template"]["spec"]["containers"][0]
        self.assertEqual(container["ports"][0]["containerPort"], 8633)
        self.assertEqual(container["readinessProbe"]["httpGet"]["path"],
                         "/readyz")
        self.assertEqual(container["livenessProbe"]["httpGet"]["path"],
                         "/healthz")
        mounts = container["volumeMounts"][0]
        self.assertEqual(mounts["mountPath"], "/data")
        volume = spec["template"]["spec"]["volumes"][0]
        self.assertEqual(volume["persistentVolumeClaim"]["claimName"],
                         "knowlens-data")

    def test_02_pvc_and_service(self):
        pvc = self._load("pvc.yaml")
        self.assertEqual(pvc["spec"]["accessModes"], ["ReadWriteOnce"])
        service = self._load("service.yaml")
        self.assertEqual(service["spec"]["ports"][0]["port"], 8633)
        self.assertEqual(service["spec"]["type"], "ClusterIP")

    def test_03_compose_healthcheck(self):
        with open(os.path.join(ROOT, "docker-compose.yml"),
                  encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
        health = doc["services"]["knowlens"]["healthcheck"]
        self.assertIn("/readyz", " ".join(health["test"]))

    def test_04_dockerfile_healthcheck(self):
        with open(os.path.join(ROOT, "Dockerfile"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("/readyz", text)


if __name__ == "__main__":
    unittest.main()