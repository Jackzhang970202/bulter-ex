# -*- coding: utf-8 -*-
"""Signed update manifest builder."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_update_manifest as manifest_builder  # noqa: E402


class UpdateManifestTests(unittest.TestCase):
    def test_keygen_build_and_verify(self):
        folder = tempfile.mkdtemp(prefix="kl-manifest-")
        key_path = os.path.join(folder, "update-key.pem")
        pub = manifest_builder.keygen(key_path)
        self.assertTrue(os.path.isfile(key_path))
        installer = os.path.join(folder, "KnowLens-Setup.exe")
        with open(installer, "wb") as fh:
            fh.write(b"signed installer payload")
        key = manifest_builder._load_key(key_path)
        manifest = manifest_builder.build_manifest(
            installer, "https://example.com/KnowLens-Setup.exe", "9.9.9",
            key)
        self.assertEqual(manifest["version"], "9.9.9")
        self.assertEqual(len(manifest["sha256"]), 64)
        self.assertTrue(manifest_builder.verify_manifest(manifest, pub))
        manifest["url"] = "https://evil.example.com/KnowLens-Setup.exe"
        with self.assertRaises(Exception):
            manifest_builder.verify_manifest(manifest, pub)


if __name__ == "__main__":
    unittest.main()