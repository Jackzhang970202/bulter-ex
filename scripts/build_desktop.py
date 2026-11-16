# -*- coding: utf-8 -*-
"""Build the KnowLens Windows desktop app with PyInstaller.

Usage:
    python scripts/build_desktop.py
Output:
    dist/KnowLens/KnowLens.exe
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)


def main():
    import PyInstaller.__main__
    args = [
        str(ROOT / "run_desktop.py"),
        "--name", "KnowLens",
        "--onedir",
        "--noconsole",
        "--clean",
        "--noconfirm",
        "--icon", str(ROOT / "apps" / "desktop" / "src-tauri" / "icons" / "icon.ico"),
        "--add-data", "web;web",
        "--add-data", "vendor;vendor",
        "--add-data", "catalog;catalog",
        "--collect-submodules", "knowlens",
        "--collect-submodules", "uvicorn",
        "--collect-all", "webview",
        "--collect-all", "winpty",
        "--collect-data", "litellm",
        "--hidden-import", "win32com",
        "--hidden-import", "win32com.client",
        "--hidden-import", "pythoncom",
        "--hidden-import", "pywintypes",
        "--hidden-import", "docx",
        "--hidden-import", "openpyxl",
        "--hidden-import", "pptx",
        "--hidden-import", "psycopg2",
        "--hidden-import", "pystray",
        "--hidden-import", "pystray._win32",
        "--hidden-import", "PIL.ImageDraw",
        "--collect-submodules", "pystray",
        "--collect-submodules", "psycopg2",
        "--hidden-import", "litellm",
        "--hidden-import", "openai",
        "--hidden-import", "fastapi",
        "--hidden-import", "starlette",
        "--hidden-import", "anyio",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--exclude-module", "pytest",
        "--exclude-module", "tests",
        "--exclude-module", "matplotlib",
        "--exclude-module", "scipy",
        "--exclude-module", "sklearn",
        "--exclude-module", "pyarrow",
        "--exclude-module", "torch",
        "--exclude-module", "faster_whisper",
        "--exclude-module", "ctranslate2",
        "--exclude-module", "av",
        "--exclude-module", "boto3",
        "--exclude-module", "botocore",
        "--exclude-module", "IPython",
        "--exclude-module", "jupyter",
        "--exclude-module", "notebook",
        "--exclude-module", "sqlalchemy",
        "--exclude-module", "tensorflow",
        "--exclude-module", "keras",
        "--exclude-module", "zmq",
        "--exclude-module", "sentry_sdk",
        "--exclude-module", "transformers",
        "--exclude-module", "tokenizers",
        "--exclude-module", "onnxruntime",
        "--exclude-module", "gradio",
        "--exclude-module", "streamlit",
        "--exclude-module", "plotly",
        "--exclude-module", "chromadb",
        "--exclude-module", "faiss",
        "--exclude-module", "numba",
        "--exclude-module", "llvmlite",
        "--exclude-module", "triton",
        "--exclude-module", "accelerate",
        "--exclude-module", "diffusers",
        "--exclude-module", "datasets",
        "--exclude-module", "pandas",
        "--exclude-module", "numpy",
        "--exclude-module", "pytz",
        "--exclude-module", "polars",
        "--exclude-module", "_polars_runtime_32",
        "--exclude-module", "imageio_ffmpeg",
        "--exclude-module", "speech_recognition",
        "--exclude-module", "tkinter",
        "--exclude-module", "_tkinter",
        "--exclude-module", "Pythonwin",
        "--exclude-module", "babel",
    ]
    lib_bin = Path(sys.prefix) / "Library" / "bin"
    for name in ("libssl-3-x64.dll", "libcrypto-3-x64.dll",
                 "sqlite3.dll", "liblzma.dll"):
        path = lib_bin / name
        if path.is_file():
            args.extend(["--add-binary", f"{path};."])
    PyInstaller.__main__.run(args)
    print("Built:", ROOT / "dist" / "KnowLens" / "KnowLens.exe")


if __name__ == "__main__":
    main()