# -*- coding: utf-8 -*-
"""Remove upstream identifiers from the fused app.

Usage:
    python tools/rename_upstream_identifiers.py --dry-run
    python tools/rename_upstream_identifiers.py --apply

Scope: apps/fused only. License/notice files and third-party material are
intentionally excluded: Apache-2.0 requires keeping copyright attribution.

The rename is mechanical and consistent:
  @zcode/  -> @knowlens/
  ZCODE_   -> KNOWLENS_
  ZCode    -> KnowLens
  zcode    -> knowlens
including file and directory names.

After --apply run inside apps/fused:
    pnpm install
    pnpm typecheck
    pnpm bundle:desktop -- --os win --arch x64
"""
from __future__ import annotations

import argparse
import os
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
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts",
    ".json", ".md", ".css", ".html", ".yaml", ".yml", ".sh", ".ps1",
    ".nsh", ".toml", ".mmd", ".txt", ".sql", ".astro", ".patch",
}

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


def is_skipped(path: Path) -> bool:
    try:
        parts = path.relative_to(FUSED).parts
    except ValueError:
        return True
    return any(part in SKIP_DIRS for part in parts)


def iter_text_files(base: Path):
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        current = Path(dirpath)
        if is_skipped(current):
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


def rename_paths() -> int:
    """Rename files and directories containing zcode, deepest first."""
    candidates: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(FUSED, topdown=False):
        current = Path(dirpath)
        if is_skipped(current):
            continue
        for name in filenames:
            if "zcode" in name.lower() and name not in SKIP_FILES:
                candidates.append(current / name)
        for name in dirnames:
            if "zcode" in name.lower() and name not in SKIP_DIRS:
                candidates.append(current / name)

    count = 0
    for path in candidates:
        lower = path.name.lower()
        new_name = lower.replace("zcode", "knowlens")
        target = path.with_name(new_name)
        if target == path or target.exists():
            continue
        count += 1
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
    return count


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

    renamed = rename_paths() if args.apply else 0
    mode = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{mode}] scanned={total} content_changed={changed} paths_renamed={renamed}")
    if not args.apply:
        print("run with --apply, then pnpm install + typecheck + bundle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())