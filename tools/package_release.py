# -*- coding: utf-8 -*-
"""Assemble KnowLens release artifacts: installer, portable zip, hashes, SBOM.

Run after `pnpm bundle:desktop -- --os win --arch x64`:

    python tools/package_release.py

Outputs to release/<version>/ with no upstream brand in file names.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUSED = ROOT / "apps" / "fused"
DESKTOP = FUSED / "packages" / "desktop"
DIST = DESKTOP / "dist"
UNPACKED = DIST / "win-unpacked"


def read_version() -> str:
    for path in (DESKTOP / "package.json", FUSED / "package.json"):
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            version = str(data.get("version") or "").strip()
            if version:
                return version
    raise SystemExit("cannot determine product version")


def ensure_not_running() -> None:
    if os.name != "nt":
        return
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq KnowLens.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            timeout=20,
        ).stdout
    except Exception:
        return
    if b"KnowLens.exe" in out:
        raise SystemExit("KnowLens.exe is running; close it before packaging")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def zip_dir(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(source.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(source)
            zf.write(path, arcname=str(Path("KnowLens") / rel))


def write_sbom(version: str, destination: Path, artifacts: list[Path]) -> None:
    payload = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "component": {
                "type": "application",
                "name": "KnowLens",
                "version": version,
            },
            "licenses": [
                {"license": {"name": "Apache-2.0 (derived components)"}},
                {"license": {"name": "MIT (Python service)"}},
            ],
        },
        "components": [
            {
                "type": "file",
                "name": path.name,
                "hashes": [{"alg": "SHA-256", "content": sha256(path)}],
            }
            for path in artifacts
        ],
        "properties": [
            {
                "name": "knowlens:notes",
                "value": "Upstream notices: apps/fused/NOTICE.md and apps/fused/THIRD-PARTY-NOTICES.md",
            }
        ],
    }
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ensure_not_running()
    version = read_version()
    installer = DIST / f"KnowLens-{version}-win-x64.exe"
    if not installer.exists():
        candidates = sorted(DIST.glob("KnowLens-*-win-x64.exe"))
        if not candidates:
            raise SystemExit(f"installer not found in {DIST}; run pnpm bundle:desktop first")
        installer = candidates[-1]
    if not UNPACKED.exists():
        raise SystemExit(f"portable directory not found: {UNPACKED}")

    out_dir = ROOT / "release" / version
    out_dir.mkdir(parents=True, exist_ok=True)

    setup_name = f"KnowLens-Setup-{version}-win-x64.exe"
    setup_path = out_dir / setup_name
    shutil.copy2(installer, setup_path)

    portable_name = f"KnowLens-Portable-{version}-win-x64.zip"
    portable_path = out_dir / portable_name
    if portable_path.exists():
        portable_path.unlink()
    print(f"zipping {UNPACKED} -> {portable_path}")
    zip_dir(UNPACKED, portable_path)

    artifacts = [setup_path, portable_path]
    sha_lines = [f"{sha256(path)}  {path.name}" for path in artifacts]
    (out_dir / "sha256.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    write_sbom(version, out_dir / "sbom.json", artifacts)
    print("release ready:", out_dir)
    for path in artifacts:
        print(f"  {path.name}  {path.stat().st_size / (1024 * 1024):.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())