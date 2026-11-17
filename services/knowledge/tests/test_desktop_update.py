# -*- coding: utf-8 -*-
"""Signed update manifest verification."""
import base64
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KNOWLENS_HOME", tempfile.mkdtemp(prefix="knowlens-upd-"))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor"))

from fastapi.testclient import TestClient  # noqa: E402

from knowlens import db  # noqa: E402
from knowlens import config  # noqa: E402
from knowlens.desktop import service  # noqa: E402
from knowlens.platform import schema as pf_schema  # noqa: E402
from knowlens.server import app  # noqa: E402


def _keypair():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey)
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw()
    return key, base64.b64encode(pub).decode()


def _manifest(key, version="9.9.9"):
    body = {"version": version, "url": "https://example.com/KnowLens.exe",
            "sha256": "a" * 64}
    msg = ("%s\n%s\n%s" % (body["version"], body["url"],
                           body["sha256"])).encode()
    body["signature"] = base64.b64encode(key.sign(msg)).decode()
    return body


class DesktopUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        pf_schema.init()
        cls.client = TestClient(app)
        cls.key, cls.pub = _keypair()

    def test_01_verified_update(self):
        os.environ["KNOWLENS_UPDATE_PUBKEY"] = self.pub
        os.environ["KNOWLENS_UPDATE_URL"] = "https://example.com/manifest.json"
        try:
            data = service.check(loader=lambda url: _manifest(self.key))
            self.assertTrue(data["configured"])
            self.assertTrue(data["verified"])
            self.assertTrue(data["update_available"])
            self.assertEqual(data["version"], "9.9.9")
        finally:
            os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
            os.environ.pop("KNOWLENS_UPDATE_URL", None)

    def test_02_tampered_manifest_rejected(self):
        os.environ["KNOWLENS_UPDATE_PUBKEY"] = self.pub
        os.environ["KNOWLENS_UPDATE_URL"] = "https://example.com/manifest.json"
        try:
            bad = _manifest(self.key)
            bad["url"] = "https://evil.example.com/KnowLens.exe"
            with self.assertRaises(service.UpdateError) as ctx:
                service.check(loader=lambda url: bad)
            self.assertEqual(ctx.exception.code, "UPDATE_SIGNATURE_INVALID")
        finally:
            os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
            os.environ.pop("KNOWLENS_UPDATE_URL", None)

    def test_03_not_configured(self):
        os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
        data = self.client.get("/api/desktop/update/check").json()
        self.assertFalse(data["configured"])

    def _serve(self, binary, sha=None):
        import hashlib
        import json as jsonlib
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        digest = sha or hashlib.sha256(binary).hexdigest()
        holder = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/manifest.json"):
                    manifest = _manifest(self.server.key, "9.9.9")
                    manifest["url"] = ("http://127.0.0.1:%d/setup.exe"
                                       % self.server.server_address[1])
                    manifest["sha256"] = digest
                    msg = ("%s\n%s\n%s" % (manifest["version"], manifest["url"],
                                           manifest["sha256"])).encode()
                    manifest["signature"] = base64.b64encode(
                        self.server.key.sign(msg)).decode()
                    body = jsonlib.dumps(manifest).encode()
                    self.send_response(200)
                else:
                    body = binary
                    self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.key = self.key
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:%d" % server.server_address[1]
        return server, base + "/manifest.json", base

    def test_05_download_verified(self):
        server, manifest_url, _ = self._serve(b"INSTALLER-BYTES")
        os.environ["KNOWLENS_UPDATE_PUBKEY"] = self.pub
        os.environ["KNOWLENS_UPDATE_URL"] = manifest_url
        try:
            result = service.download()
            self.assertTrue(result["ok"], result)
            self.assertTrue(os.path.isfile(result["path"]))
            with open(result["path"], "rb") as fh:
                self.assertEqual(fh.read(), b"INSTALLER-BYTES")
            self.assertEqual(result["version"], "9.9.9")
        finally:
            os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
            os.environ.pop("KNOWLENS_UPDATE_URL", None)
            server.shutdown()
            server.server_close()

    def test_06_download_tampered_rejected(self):
        server, manifest_url, _ = self._serve(b"INSTALLER-BYTES", sha="0" * 64)
        os.environ["KNOWLENS_UPDATE_PUBKEY"] = self.pub
        os.environ["KNOWLENS_UPDATE_URL"] = manifest_url
        try:
            with self.assertRaises(service.UpdateError) as ctx:
                service.download()
            self.assertEqual(ctx.exception.code, "UPDATE_CHECKSUM_MISMATCH")
        finally:
            os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
            os.environ.pop("KNOWLENS_UPDATE_URL", None)
            server.shutdown()
            server.server_close()

    def _stage(self, version, payload):
        import hashlib
        import json as jsonlib
        folder = os.path.join(config.DATA, "updates", version)
        os.makedirs(folder, exist_ok=True)
        exe = os.path.join(folder, "KnowLens-Setup.exe")
        with open(exe, "wb") as fh:
            fh.write(payload)
        with open(os.path.join(folder, "manifest.json"), "w",
                  encoding="utf-8") as fh:
            fh.write(jsonlib.dumps({
                "version": version,
                "sha256": hashlib.sha256(payload).hexdigest()}))
        return exe

    def test_07_apply_and_rollback(self):
        old = self._stage("9.9.7", b"OLD-INSTALLER")
        new = self._stage("9.9.8", b"NEW-INSTALLER")
        service._write_marker({"version": "9.9.7"})
        launched = []
        result = service.apply_update("9.9.8", runner=launched.append)
        self.assertTrue(result["ok"], result)
        self.assertEqual(launched, [new])
        marker = service._read_marker()
        self.assertEqual(marker["version"], "9.9.8")
        rolled = service.rollback_update(runner=launched.append)
        self.assertTrue(rolled["ok"], rolled)
        self.assertEqual(launched[-1], old)
        self.assertEqual(service._read_marker()["version"], "9.9.7")

    def test_08_apply_rejects_tampered_staging(self):
        exe = self._stage("9.9.9", b"GOOD")
        with open(exe, "wb") as fh:
            fh.write(b"TAMPERED")
        with self.assertRaises(service.UpdateError) as ctx:
            service.apply_update("9.9.9", runner=lambda path: None)
        self.assertEqual(ctx.exception.code, "UPDATE_CHECKSUM_MISMATCH")

    def test_04_stale_version(self):
        os.environ["KNOWLENS_UPDATE_PUBKEY"] = self.pub
        os.environ["KNOWLENS_UPDATE_URL"] = "https://example.com/manifest.json"
        try:
            data = service.check(loader=lambda url: _manifest(self.key, "0.0.1"),
                                 current="0.3.0")
            self.assertFalse(data["update_available"])
        finally:
            os.environ.pop("KNOWLENS_UPDATE_PUBKEY", None)
            os.environ.pop("KNOWLENS_UPDATE_URL", None)


if __name__ == "__main__":
    unittest.main()