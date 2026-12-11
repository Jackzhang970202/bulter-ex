# -*- coding: utf-8 -*-
"""Build the Python knowledge/experience service as a PyInstaller onedir bundle.

Output: build/knowledge-service/knowlens-service/knowlens-service.exe
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KN = ROOT / "services" / "knowledge"
OUT = ROOT / "apps" / "fused" / "build" / "knowledge-service"
WORK = ROOT / "apps" / "fused" / "build" / "pyinstaller-work"
SPEC = ROOT / "apps" / "fused" / "build"


def main() -> int:
    if not (KN / "run.py").exists():
        raise SystemExit("services/knowledge/run.py not found")
    if OUT.exists():
        shutil.rmtree(OUT)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir", "--console",
        "--name", "knowlens-service",
        "--distpath", str(OUT),
        "--workpath", str(WORK),
        "--specpath", str(SPEC),
        "--paths", str(KN / "vendor"),
        "--add-data", f"{KN / 'web'};web",
        "--add-data", f"{KN / 'catalog'};catalog",
        "--add-data", f"{KN / 'vendor'};vendor",
        "--collect-submodules", "knowlens",
        "--collect-all", "fastapi",
        "--collect-all", "starlette",
        "--collect-all", "uvicorn",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--hidden-import", "multipart",
        "--hidden-import", "psycopg2",
        "--hidden-import", "pymysql",
        "--hidden-import", "sqlglot",
        "--collect-submodules", "pymysql",
        "--collect-submodules", "sqlglot",
        "--collect-binaries", "psycopg2",
        "--exclude-module", "torch",
        "--exclude-module", "transformers",
        str(KN / "run.py"),
    ]
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=str(KN))
    if result.returncode != 0:
        return result.returncode
    exe = OUT / "knowlens-service" / "knowlens-service.exe"
    if not exe.exists():
        print("missing output:", exe)
        return 1
    internal = exe.parent / "_internal"
    # PyInstaller may pick OpenSSL DLLs from cryptography instead of the ones
    # this conda Python was built against; use the interpreter's own copies.
    env_root = Path(sys.executable).parent
    for name in ("libcrypto-3-x64.dll", "libssl-3-x64.dll"):
        source = env_root / "Library" / "bin" / name
        if source.exists():
            shutil.copy2(source, internal / name)
    for page in ("experience.html", "skills.html"):
        source = KN / "web" / page
        target = internal / "web" / page
        if source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    print("built:", exe, f"{exe.stat().st_size / (1024 * 1024):.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())