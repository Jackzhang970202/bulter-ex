# -*- coding: utf-8 -*-
"""Remove upstream identifiers from the fused app.

Usage:
    python tools/rename_upstream_identifiers.py --dry-run
    python tools/rename_upstream_identifiers.py --apply

Scope: apps/fused only. License/notice files and third-party material are
intentionally excluded: Apache-2.0 requires keeping copyright attribution.

After --apply you must run inside apps/fused:
    pnpm install
    pnpm typecheck
    pnpm bundle:desktop -- --os win --arch x64
"""
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUSED = ROOT / "apps" / "fused"

SKIP_DIRS = {
    "node_modules",
    "dist",
    "dist-release",
    ".git",
    ".electron-builder-cache",
    "prebuilds",
    "third-party",
    "docs",
    "build",
}
SKIP_FILES = {
    "LICENSE",
    "NOTICE.md",
    "THIRD-PARTY-NOTICES.md",
    "UPSTREAM_PROVENANCE.md",
    "pnpm-lock.yaml",
    "package-lock.json",
}
TEXT_EXT = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".md", ".css",
    ".html", ".yaml", ".yml", ".sh", ".ps1", ".nsh", ".toml", ".mmd", ".txt",
    ".sql", ".astro",
}

# Longest first so overlapping names are handled deterministically.
DIR_RENAMES = [
    ("apps/fused/apps/zcode-cli", "apps/fused/apps/agent"),
    ("apps/fused/packages/zcode-cua", "apps/fused/packages/cua"),
    ("apps/fused/packages/zcode-server-cli", "apps/fused/packages/server-cli"),
    ("apps/fused/packages/services/src/zcode-agent", "apps/fused/packages/services/src/agent-bridge"),
    ("apps/fused/packages/services/src/zcode-session", "apps/fused/packages/services/src/session-bridge"),
    ("apps/fused/packages/shared/src/zcode-protocol-v4", "apps/fused/packages/shared/src/protocol-v4"),
    ("apps/fused/packages/shared/src/zcode-protocol", "apps/fused/packages/shared/src/protocol"),
]

URL_REPLACEMENTS = [
    ("https://zcode.z.ai", "https://knowlens.local"),
    ("http://zcode.z.ai", "http://knowlens.local"),
    ("zcode.z.ai", "knowlens.local"),
]

CONTENT_REPLACEMENTS = [
    ("@zcode/", "@knowlens/"),
    ("ZCODE_", "KNOWLENS_"),
    ("ZCode", "KnowLens"),
    ("zcode", "knowlens"),
]


def iter_text_files(base: Path):
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        current = Path(dirpath)
        if any(part in SKIP_DIRS for part in current.relative_to(base).parts):
            continue
        for name in filenames:
            path = current / name
            if name in SKIP_FILES:
                continue
            if path.suffix.lower() not in TEXT_EXT and name not in {
                "Dockerfile", "Makefile", ".npmrc", ".nvmrc",
            }:
                continue
            yield path


def transform(text: str) -> str:
    for old, new in URL_REPLACEMENTS:
        text = text.replace(old, new)
    for old, new in CONTENT_REPLACEMENTS:
        text = text.replace(old, new)
    return text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    changed = 0
    total = 0
    for path in iter_text_files(FUSED):
        total += 1
        try:
            original = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        updated = transform(original)
        if updated == original:
            continue
        changed += 1
        if args.apply:
            path.write_text(updated, encoding="utf-8")

    renamed = 0
    for old_rel, new_rel in DIR_RENAMES:
        old = ROOT / old_rel
        new = ROOT / new_rel
        if not old.exists():
            continue
        renamed += 1
        if args.apply:
            new.parent.mkdir(parents=True, exist_ok=True)
            if new.exists():
                raise SystemExit(f"target already exists: {new}")
            old.rename(new)

    mode = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{mode}] scanned={total} content_changed={changed} dirs_renamed={renamed}")
    if not args.apply:
        print("run with --apply, then pnpm install + typecheck + bundle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())