# -*- coding: utf-8 -*-
"""Generate a CycloneDX-style SBOM for the current environment.

Usage:
    python scripts/build_sbom.py [output.json]
Default output: dist/sbom-<version>.json
"""
import importlib.metadata as metadata
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from knowlens import config  # noqa: E402

PURL_NAME = re.compile(r"[^a-z0-9.+-]+")


def purl(name, version):
    return "pkg:pypi/%s@%s" % (PURL_NAME.sub("-", name.lower()), version)


def components():
    items = []
    for dist in metadata.distributions():
        meta = dist.metadata
        name = (meta.get("Name") or "").strip()
        version = dist.version
        if not name or not version:
            continue
        items.append({
            "type": "library", "name": name, "version": version,
            "purl": purl(name, version),
            "properties": [{"name": "license",
                            "value": meta.get("License") or "NOASSERTION"}],
        })
    return sorted(items, key=lambda item: item["name"].lower())


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "dist", "sbom-%s.json" % config.VERSION)
    data = {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "metadata": {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "component": {"type": "application", "name": config.APP_NAME,
                          "version": config.VERSION},
            "tools": [{"vendor": "KnowLens", "name": "build_sbom.py"}],
        },
        "components": components(),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    print("SBOM:", out, len(data["components"]), "components")


if __name__ == "__main__":
    main()