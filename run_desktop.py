# -*- coding: utf-8 -*-
"""Desktop shell: start the KnowLens server and open the workbench as an app.

Uses the installed Chrome/Edge in app mode (no browser chrome). Falls back to
the default browser. The server runs as a child process and is stopped when
the window closes.
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "vendor"))

WINDOWS_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def browser():
    for path in WINDOWS_BROWSERS:
        if os.path.isfile(path):
            return path
    return ""


def wait_ready(url, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/status", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8633)
    parser.add_argument("--no-server", action="store_true",
                        help="use an already running server")
    parser.add_argument("--page", default="/tasks")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}{args.page}"

    server = None
    if not args.no_server:
        env = dict(os.environ)
        env.setdefault("KNOWLENS_PORT", str(args.port))
        server = subprocess.Popen([sys.executable, os.path.join(ROOT, "run.py")],
                                  cwd=ROOT, env=env)
        if not wait_ready(f"http://127.0.0.1:{args.port}", 90):
            print("服务启动失败，请检查端口或日志。")
            server.terminate()
            return 1

    exe = browser()
    try:
        if exe:
            profile = os.path.join(ROOT, "data", "desktop-profile")
            os.makedirs(profile, exist_ok=True)
            process = subprocess.Popen([
                exe, f"--app={url}", "--window-size=1440,960",
                f"--user-data-dir={profile}", "--no-first-run",
                "--no-default-browser-check",
            ])
            process.wait()
        else:
            webbrowser.open(url)
            print("已在默认浏览器打开：", url)
            if server:
                print("按 Ctrl+C 退出服务。")
                while server.poll() is None:
                    time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())