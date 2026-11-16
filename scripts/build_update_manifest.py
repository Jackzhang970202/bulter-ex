# -*- coding: utf-8 -*-
"""Build (or verify) the Ed25519-signed desktop update manifest.

The client reads ``KNOWLENS_UPDATE_URL`` -> this JSON, verifies the signature
with ``KNOWLENS_UPDATE_PUBKEY`` and then downloads ``url`` after checking
``sha256``. Host the JSON and the installer on any static HTTPS server.

Usage:
    # one-time: create a signing key (keep the private key offline)
    python scripts/build_update_manifest.py --keygen dist/update-key.pem

    # publish a release
    python scripts/build_update_manifest.py \
        --installer dist/KnowLens-Setup-0.3.0.exe \
        --url https://downloads.example.com/KnowLens-Setup-0.3.0.exe \
        --key dist/update-key.pem \
        --out dist/update-manifest.json
"""
import argparse
import base64
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _crypto():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey)
    return serialization, Ed25519PrivateKey


def keygen(path):
    serialization, Ed25519PrivateKey = _crypto()
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption())
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(pem)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    pub = base64.b64encode(key.public_key().public_bytes_raw()).decode()
    with open(path + ".pub", "w", encoding="utf-8") as fh:
        fh.write(pub + "\n")
    return pub


def _load_key(path):
    serialization, _ = _crypto()
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        return serialization.load_pem_private_key(data, password=None)
    except Exception:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey)
        return Ed25519PrivateKey.from_private_bytes(data)


def _message(version, url, sha256):
    return ("%s\n%s\n%s" % (version, url, sha256)).encode("utf-8")


def build_manifest(installer, url, version, key=None):
    """Return the signed manifest dict; ``key`` may be a private-key object."""
    if key is None:
        raise ValueError("private key required")
    digest = hashlib.sha256()
    with open(installer, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    sha256 = digest.hexdigest()
    signature = base64.b64encode(
        key.sign(_message(version, url, sha256))).decode()
    return {"version": version, "url": url, "sha256": sha256,
            "signature": signature}


def verify_manifest(manifest, pubkey):
    """Verify a manifest with the same rules the desktop client uses."""
    from knowlens.desktop import service
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey)
    pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(pubkey))
    service.verify(manifest, pub)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--installer", default="")
    parser.add_argument("--url", default="")
    parser.add_argument("--version", default="")
    parser.add_argument("--key", default=os.environ.get("KNOWLENS_UPDATE_PRIVKEY", ""))
    parser.add_argument("--out", default="")
    parser.add_argument("--keygen", default="")
    args = parser.parse_args()

    if args.keygen:
        pub = keygen(args.keygen)
        print("private key:", args.keygen)
        print("public key (KNOWLENS_UPDATE_PUBKEY):", pub)
        print("keep the private key offline; only the public key ships.")
        return 0

    if not args.installer or not args.url or not args.key:
        parser.error("--installer, --url and --key are required")
    from knowlens import config
    version = args.version or config.VERSION
    key = _load_key(args.key)
    manifest = build_manifest(args.installer, args.url, version, key)
    pub = base64.b64encode(key.public_key().public_bytes_raw()).decode()
    verify_manifest(manifest, pub)
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(
        args.installer)), "update-manifest.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("manifest:", out)
    print("version:", manifest["version"])
    print("sha256:", manifest["sha256"])
    print("size:", os.path.getsize(args.installer))
    print("KNOWLENS_UPDATE_PUBKEY:", pub)
    return 0


if __name__ == "__main__":
    sys.exit(main())