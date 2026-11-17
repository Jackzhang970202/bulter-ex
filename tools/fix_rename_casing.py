# -*- coding: utf-8 -*-
"""Restore camelCase file names after the bulk rename.

The first rename pass lowercased whole path components. This script rebuilds
the intended case from the git baseline and renames current paths to match.

Usage: python tools/fix_rename_casing.py [--apply]
"""
from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUSED = ROOT / "apps" / "fused"


def expected_component(name: str) -> str:
    return (
        name.replace("ZCode", "KnowLens")
        .replace("ZCODE", "KNOWLENS")
        .replace("Zcode", "KnowLens")
        .replace("zcode", "knowlens")
    )


def list_head_paths() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "HEAD", "apps/fused"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def case_rename(source: Path, target: Path) -> None:
    if str(source) == str(target) or not source.exists():
        return
    if target.exists():
        try:
            if not os.path.samefile(source, target):
                return
        except OSError:
            return
    temp = source.with_name(source.name + ".__case_tmp__")
    source.rename(temp)
    temp.rename(target)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    pairs: list[tuple[Path, Path]] = []
    for rel in list_head_paths():
        parts = rel.split("/")
        if not any("zcode" in part.lower() for part in parts):
            continue
        expected_parts = [expected_component(part) for part in parts]
        expected_rel = "/".join(expected_parts)
        current_rel = expected_rel.lower()
        current = ROOT / current_rel
        expected = ROOT / expected_rel
        if current.exists() and str(current) != str(expected):
            pairs.append((current, expected))

    # Deepest first so parent directory renames do not invalidate child paths.
    pairs.sort(key=lambda pair: len(pair[0].parts), reverse=True)
    changed = 0
    for current, expected in pairs:
        if args.apply:
            expected.parent.mkdir(parents=True, exist_ok=True)
            case_rename(current, expected)
        changed += 1

    mode = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{mode}] case_renames={changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())