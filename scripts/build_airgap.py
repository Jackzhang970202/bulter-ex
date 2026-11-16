# -*- coding: utf-8 -*-
"""Build an offline (air-gapped) delivery bundle.

Contents:
    KnowLens-Setup-<version>.exe
    sbom-<version>.json
    README-AIRGAP.txt
    env.example
    checksums.txt

Usage: python scripts/build_airgap.py
"""
import hashlib
import json
import os
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from knowlens import config  # noqa: E402


def _sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    version = config.VERSION
    dist = os.path.join(ROOT, "dist")
    installer = os.path.join(dist, f"KnowLens-Setup-{version}.exe")
    if not os.path.isfile(installer):
        raise SystemExit("installer not found: " + installer)
    sbom = os.path.join(dist, f"sbom-{version}.json")
    if not os.path.isfile(sbom):
        os.system(f'"{sys.executable}" scripts/build_sbom.py')
    out = os.path.join(dist, f"KnowLens-Airgap-{version}.zip")
    readme = (
        "KnowLens 离线交付包\n"
        "====================\n\n"
        "1. 将本包解压到目标机器（无需联网）。\n"
        "2. 运行 KnowLens-Setup-%s.exe 完成安装。\n"
        "3. 如需调用本地模型，请在设置页配置本地 OpenAI 兼容端点；\n"
        "   云端模型在气隙环境中不可用。\n"
        "4. 校验：checksums.txt 为每个文件的 SHA-256。\n"
        "5. 调试功能需要本机 Python + debugpy；未安装时 DAP 会明确提示。\n"
        "6. 模型权重、许可证与更新包请由交付方单独提供。\n"
    ) % version
    env_example = (
        "# KnowLens air-gap configuration\n"
        "KNOWLENS_HOME=%LOCALAPPDATA%\\KnowLens\n"
        "# Local OpenAI-compatible endpoint (optional)\n"
        "OPENAI_BASE_URL=http://127.0.0.1:11434/v1\n"
        "OPENAI_API_KEY=local\n"
        "# Observability (optional)\n"
        "KNOWLENS_METRICS_TOKEN=\n"
        "KNOWLENS_ALERT_WEBHOOK=\n"
        "# Identity (optional)\n"
        "KNOWLENS_OIDC_ISSUER=\n"
        "KNOWLENS_SCIM_TOKEN=\n"
    )
    files = [installer]
    if os.path.isfile(sbom):
        files.append(sbom)
    checksums = "\n".join("%s  %s" % (_sha(path), os.path.basename(path))
                          for path in files) + "\n"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(installer, os.path.basename(installer))
        if os.path.isfile(sbom):
            zf.write(sbom, os.path.basename(sbom))
        zf.writestr("README-AIRGAP.txt", readme)
        zf.writestr("env.example", env_example)
        zf.writestr("checksums.txt", checksums)
        zf.writestr("manifest.json", json.dumps({
            "app": config.APP_NAME, "version": version,
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "files": [os.path.basename(path) for path in files]},
            ensure_ascii=False, indent=2))
    print("Airgap bundle:", out, os.path.getsize(out))


if __name__ == "__main__":
    main()