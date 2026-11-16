# -*- coding: utf-8 -*-
"""KnowLens desktop launcher.

Default: native window via pywebview (WebView2) with the server running
in-process. Fallback: Chrome/Edge app window, then the default browser.

The window appears immediately with a splash page; the server boots in the
background and the workbench replaces the splash once it answers. Closing the
window hides it to the system tray; use the tray menu to quit.

The desktop client sets KNOWLENS_DESKTOP=1 so the server can expose the
native folder picker. No Python/Chrome is required in a packaged build.
"""
import argparse
import json
import os
import traceback
from urllib.parse import quote, urlparse

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
os.environ.setdefault("LITELLM_DONT_SHOW_FEEDBACK", "True")
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "vendor"))

APP_TITLE = "KnowLens 数字员工"

WINDOWS_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

# Pages a knowlens:// link may open. Keep the allowlist tight: the link is
# only ever turned into a local URL, never fetched from elsewhere.
DEEP_LINK_PAGES = ("/tasks", "/dashboard", "/observability", "/welcome",
                   "/login")

SPLASH_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KnowLens 数字员工</title>
<style>
html,body{height:100%;margin:0}
body{display:grid;place-items:center;background:#fbf9f5;color:#1f1e1b;
 font-family:"Segoe UI","Microsoft YaHei",sans-serif;-webkit-user-select:none;
 user-select:none}
.box{text-align:center;transform:translateY(-18px)}
.tile{width:68px;height:68px;margin:0 auto 18px;border-radius:19px;
 background:#262521;display:grid;place-items:center;box-shadow:0 8px 24px rgba(31,30,27,.14)}
.tile span{font-family:"STKaiti","KaiTi","Songti SC",serif;font-size:34px;
 color:#d97757;line-height:1}
b{display:block;font-size:18px;font-weight:600;letter-spacing:.01em}
p{margin:8px 0 20px;color:#918d83;font-size:12px}
.bar{width:156px;height:3px;margin:0 auto;border-radius:99px;background:#ece8e0;
 overflow:hidden}
.bar i{display:block;width:42%;height:100%;border-radius:99px;background:#d97757;
 animation:slide 1.15s ease-in-out infinite}
@keyframes slide{0%{transform:translateX(-110%)}100%{transform:translateX(360%)}}
small{display:block;margin-top:15px;color:#b1aca1;font-size:10px}
.err{max-width:420px;margin:14px auto 0;color:#a33d26;font-size:12px;
 line-height:1.6;white-space:pre-wrap;text-align:left}
</style></head><body><div class="box">
<div class="tile"><span>鉴</span></div><b>KnowLens 数字员工</b>
<p>正在启动本地工作台…</p>
<div class="bar"><i></i></div>
<small>首次启动需要十几秒，之后就快了</small>
</div></body></html>"""


def _escape(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def _error_html(message):
    return SPLASH_HTML.replace(
        '<p>正在启动本地工作台…</p>', '<p>启动失败</p>').replace(
        '<div class="bar"><i></i></div>',
        '<div class="err">%s</div>' % _escape(message)).replace(
        "首次启动需要十几秒，之后就快了",
        "请查看数据目录下的 desktop.log，或从托盘菜单退出后重试")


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
            time.sleep(0.4)
    return False


def _configure_home(data_dir):
    if data_dir:
        os.environ["KNOWLENS_HOME"] = os.path.abspath(data_dir)
    elif getattr(sys, "frozen", False) and not os.environ.get("KNOWLENS_HOME"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        os.environ["KNOWLENS_HOME"] = os.path.join(base, "KnowLens")
    os.makedirs(os.environ.get("KNOWLENS_HOME", os.path.join(ROOT, "data")),
                exist_ok=True)


def start_server(port):
    """Run uvicorn in a daemon thread; returns (server, thread)."""
    os.environ["KNOWLENS_PORT"] = str(port)
    os.environ.setdefault("KNOWLENS_HOST", "127.0.0.1")
    os.environ["KNOWLENS_DESKTOP"] = "1"
    from knowlens.server import app, prepare
    import uvicorn
    prepare()
    config = uvicorn.Config(app, host=os.environ["KNOWLENS_HOST"],
                            port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True,
                              name="knowlens-server")
    thread.start()
    return server, thread


def stop_server(server, thread):
    if server:
        server.should_exit = True
    if thread:
        thread.join(timeout=8)


def open_chrome(url, port, data_dir):
    exe = browser()
    if not exe:
        webbrowser.open(url)
        print("已在默认浏览器打开：", url)
        return None
    profile = os.path.join(data_dir, "desktop-profile")
    os.makedirs(profile, exist_ok=True)
    return subprocess.Popen([
        exe, f"--app={url}", "--window-size=1440,960",
        f"--user-data-dir={profile}", "--no-first-run",
        "--no-default-browser-check",
    ])


def log_desktop(message):
    """Append a line to the desktop log (no console in packaged builds)."""
    try:
        path = os.path.join(os.environ.get("KNOWLENS_HOME") or ROOT,
                            "desktop.log")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")
    except Exception:
        pass


def parse_deep_link(value):
    """Turn knowlens://tasks/42 into /tasks/42; ignore anything else."""
    if not value:
        return ""
    try:
        parsed = urlparse(value)
    except ValueError:
        return ""
    if parsed.scheme != "knowlens":
        return ""
    if parsed.netloc:
        path = "/" + parsed.netloc + parsed.path
    else:
        path = parsed.path or "/tasks"
    if parsed.query and not path.endswith("?"):
        path += "?" + parsed.query
    if any(ch in path for ch in "\\%\r\n\t "):
        return ""
    segments = path.split("?", 1)[0].split("/")
    if any(part in (".", "..") for part in segments):
        return ""
    if not any(path == page or path.startswith(page + "/") or
               path.startswith(page + "?") for page in DEEP_LINK_PAGES):
        return ""
    return path


def focus_existing_window():
    """Bring the already-running first instance to the foreground."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _lparam):
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value == APP_TITLE:
                user32.ShowWindow(hwnd, 9)          # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return False
            return True

        user32.EnumWindows(callback, 0)
    except Exception:
        pass


def acquire_single_instance(port):
    """Return a handle that must stay alive, or None if another copy runs."""
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(
            None, False, "Local\\KnowLensDesktop-%s" % port)
        if not handle:
            return True
        if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return True


class DesktopTray:
    """System tray icon: show the window, quit the app, show notifications."""

    def __init__(self, title):
        self.title = title
        self.icon = None
        self._thread = None

    def start(self, show, quit_app):
        try:
            import pystray
        except Exception:
            log_desktop("tray unavailable:\n" + traceback.format_exc())
            return False
        try:
            self.icon = pystray.Icon(
                "knowlens", self._image(), self.title,
                pystray.Menu(
                    pystray.MenuItem("显示主窗口", lambda *_: show(),
                                     default=True),
                    pystray.MenuItem("退出 KnowLens", lambda *_: quit_app()),
                ))
            self._thread = threading.Thread(
                target=self.icon.run, name="knowlens-tray", daemon=True)
            self._thread.start()
            return True
        except Exception:
            log_desktop("tray failed:\n" + traceback.format_exc())
            self.icon = None
            return False

    @staticmethod
    def _image():
        from PIL import Image, ImageDraw
        path = os.path.join(ROOT, "web", "icons", "icon-192.png")
        try:
            return Image.open(path).convert("RGBA").resize((64, 64))
        except Exception:
            pass
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((2, 2, 61, 61), radius=15,
                               fill=(38, 37, 33, 255))
        draw.ellipse((18, 18, 46, 46), outline=(217, 119, 87, 255), width=5)
        draw.ellipse((29, 29, 35, 35), fill=(251, 249, 245, 255))
        return image

    def notify(self, title, message):
        if self.icon:
            try:
                self.icon.notify(message or "", title or self.title)
            except Exception:
                pass

    def stop(self):
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass
            self.icon = None


class DesktopBridge:
    """Small JS API so the page can raise native notifications."""

    def __init__(self, tray):
        self.tray = tray

    def notify(self, title="", message=""):
        self.tray.notify(str(title)[:80], str(message)[:400])
        return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8633)
    parser.add_argument("--no-server", action="store_true",
                        help="use an already running server")
    parser.add_argument("--browser", action="store_true",
                        help="use Chrome/Edge app mode instead of pywebview")
    parser.add_argument("--page", default="/tasks")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("link", nargs="?", default="",
                        help="knowlens:// deep link (used by the installer)")
    args = parser.parse_args()
    _configure_home(args.data_dir)
    url = f"http://127.0.0.1:{args.port}{args.page}"
    base = f"http://127.0.0.1:{args.port}"
    data_dir = os.environ.get("KNOWLENS_HOME") or os.path.join(ROOT, "data")
    deep = parse_deep_link(args.link)
    link_file = os.path.join(data_dir, "deeplink.txt")

    guard = acquire_single_instance(args.port)
    if guard is None:
        if deep:
            try:
                with open(link_file, "w", encoding="utf-8") as fh:
                    fh.write(deep)
            except Exception:
                pass
        focus_existing_window()
        return 0

    server = thread = None
    window = None
    tray = DesktopTray(APP_TITLE)
    quitting = threading.Event()

    def ensure_server():
        nonlocal server, thread
        if wait_ready(base, 0.5):
            return
        if args.no_server:
            raise RuntimeError("本地服务未运行，请先启动服务或去掉 --no-server。")
        server, thread = start_server(args.port)
        if not wait_ready(base, 90):
            raise RuntimeError("本地服务启动超时（90 秒）。")

    def resolve_target():
        page = deep or url
        path = deep or (urlparse(url).path if args.page == "/tasks" else "")
        if path == "/tasks" or path.startswith("/tasks?"):
            try:
                with urllib.request.urlopen(base + "/api/auth/status",
                                            timeout=5) as resp:
                    status = json.loads(resp.read() or b"{}")
                if status.get("setup_required"):
                    return base + "/welcome"
                if not status.get("authenticated"):
                    return base + "/login?next=" + quote(path, safe="/")
            except Exception:
                pass
        return page

    def show_window():
        if window is None:
            return
        try:
            window.show()
            restore = getattr(window, "restore", None)
            if restore:
                restore()
        except Exception:
            pass

    def quit_app():
        quitting.set()
        tray.stop()
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

    def on_closing():
        if quitting.is_set():
            return True
        try:
            window.hide()
        except Exception:
            return True
        return False

    def load_page(page):
        if window is None:
            return
        try:
            window.load_url(page)
        except Exception:
            log_desktop("load %s failed:\n%s" % (page, traceback.format_exc()))

    def watch_deeplinks():
        seen = ""
        while not quitting.is_set():
            time.sleep(0.8)
            try:
                with open(link_file, "r", encoding="utf-8") as fh:
                    link = fh.read().strip()
            except Exception:
                continue
            if not link or link == seen:
                continue
            seen = link
            try:
                os.remove(link_file)
            except Exception:
                pass
            path = parse_deep_link("knowlens://" + link.lstrip("/"))
            if path:
                show_window()
                load_page(base + path)
                log_desktop("deep link -> " + path)

    def boot_window():
        started = time.time()
        try:
            ensure_server()
            page = resolve_target()
            load_page(page)
            log_desktop("window ready in %.2fs -> %s"
                        % (time.time() - started, page))
        except Exception as exc:
            log_desktop("startup failed:\n" + traceback.format_exc())
            if window is not None:
                try:
                    window.load_html(_error_html(str(exc)))
                except Exception:
                    pass

    try:
        if args.browser:
            try:
                ensure_server()
            except Exception as exc:
                print(f"服务启动失败：{exc}")
                return 1
            page = resolve_target()
            process = open_chrome(page, args.port, data_dir)
            if process:
                process.wait()
            elif server:
                print("按 Ctrl+C 退出服务。")
                while server and not server.should_exit:
                    time.sleep(0.5)
            return 0

        try:
            import webview
            bridge = DesktopBridge(tray)
            window = webview.create_window(
                APP_TITLE, html=SPLASH_HTML, width=1440, height=960,
                min_size=(1100, 700), confirm_close=False, js_api=bridge)
            window.events.closing += on_closing
            tray.start(show_window, quit_app)

            def on_gui_start():
                threading.Thread(target=boot_window, daemon=True,
                                 name="knowlens-boot").start()
                threading.Thread(target=watch_deeplinks, daemon=True,
                                 name="knowlens-deeplink").start()

            webview.start(on_gui_start, debug=False)
            return 0
        except Exception:
            log_desktop("native window failed:\n" + traceback.format_exc())
            try:
                ensure_server()
            except Exception as exc:
                print(f"服务启动失败：{exc}")
                return 1
            page = resolve_target()
            process = open_chrome(page, args.port, data_dir)
            if process:
                process.wait()
            else:
                print("窗口启动失败，已在默认浏览器打开：", page)
                while server and not server.should_exit:
                    time.sleep(0.5)
            return 0
    except KeyboardInterrupt:
        return 0
    finally:
        tray.stop()
        # Only stop a server we started; an already-running server is external.
        stop_server(server, thread)


if __name__ == "__main__":
    sys.exit(main())