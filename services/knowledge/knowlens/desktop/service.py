# -*- coding: utf-8 -*-
"""Signed update manifest: verify before offering a download.

Manifest JSON: {version, url, sha256, signature}
The signature is Ed25519 over ``version\\nurl\\nsha256``.
The public key comes from ``KNOWLENS_UPDATE_PUBKEY`` (base64 raw 32 bytes),
so a tampered manifest or URL is rejected before anything is downloaded.
"""
import base64
import json
import os
import time
import urllib.request

from .. import config


class UpdateError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _pubkey():
    raw = (os.environ.get("KNOWLENS_UPDATE_PUBKEY") or "").strip()
    if not raw:
        return None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(raw))


def _message(manifest):
    return ("%s\n%s\n%s" % (manifest.get("version", ""),
                            manifest.get("url", ""),
                            manifest.get("sha256", ""))).encode("utf-8")


def verify(manifest, pub):
    """Raise UpdateError unless ``signature`` matches the manifest fields."""
    try:
        pub.verify(base64.b64decode(manifest.get("signature") or ""),
                   _message(manifest))
    except Exception:
        raise UpdateError("UPDATE_SIGNATURE_INVALID", "更新包签名校验失败")


def _version(text):
    parts = []
    for piece in str(text or "").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts)


def _fetch(url, timeout=10):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download(url, dest, expected_sha, limit=600 * 1024 * 1024):
    import hashlib
    if not str(url).lower().startswith(("http://", "https://")):
        raise UpdateError("UPDATE_FETCH_FAILED", "更新地址必须是 http(s)")
    digest = hashlib.sha256()
    size = 0
    tmp = dest + ".part"
    try:
        request = urllib.request.Request(url, headers={
            "User-Agent": "KnowLens/" + config.VERSION})
        with urllib.request.urlopen(request, timeout=60) as resp, \
                open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise UpdateError("UPDATE_TOO_LARGE", "更新包超过 600MB")
                digest.update(chunk)
                fh.write(chunk)
        if digest.hexdigest() != str(expected_sha or "").lower():
            raise UpdateError("UPDATE_CHECKSUM_MISMATCH",
                              "更新包校验失败，已拒绝")
        os.replace(tmp, dest)
        return size
    except UpdateError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    except Exception as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise UpdateError("UPDATE_FETCH_FAILED", f"下载失败: {exc}", 502)


def download(manifest=None, loader=None):
    """Verify the signed manifest, download the installer and check its hash."""
    pub = _pubkey()
    if not pub:
        raise UpdateError("UPDATE_NOT_CONFIGURED", "未配置更新公钥")
    if manifest is None:
        url = (os.environ.get("KNOWLENS_UPDATE_URL") or "").strip()
        if not url:
            raise UpdateError("UPDATE_NOT_CONFIGURED", "未配置更新源")
        try:
            manifest = (loader or _fetch)(url)
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError("UPDATE_FETCH_FAILED", f"无法获取更新清单: {exc}", 502)
    verify(manifest, pub)
    version = str(manifest.get("version") or "").strip()
    if not version or not manifest.get("url") or not manifest.get("sha256"):
        raise UpdateError("UPDATE_INVALID", "更新清单缺少字段")
    folder = os.path.join(config.DATA, "updates", version)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, "KnowLens-Setup.exe")
    size = _download(manifest["url"], dest, manifest["sha256"])
    with open(os.path.join(folder, "manifest.json"), "w",
              encoding="utf-8") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2))
    return {"ok": True, "version": version, "path": dest, "bytes": size,
            "sha256": manifest["sha256"], "staged": True,
            "note": "安装包已校验并暂存；由用户确认后运行安装。"}


def _safe_version(version):
    value = str(version or "").strip()
    if not value or any(ch not in "0123456789." for ch in value):
        raise UpdateError("UPDATE_INVALID", "版本号不合法")
    return value


def _marker_path():
    return os.path.join(config.DATA, "updates", "current.json")


def _read_marker():
    try:
        with open(_marker_path(), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _write_marker(data):
    os.makedirs(os.path.dirname(_marker_path()), exist_ok=True)
    with open(_marker_path(), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=2))


def _staged_installer(version):
    version = _safe_version(version)
    folder = os.path.join(config.DATA, "updates", version)
    exe = os.path.join(folder, "KnowLens-Setup.exe")
    if not os.path.isfile(exe):
        raise UpdateError("UPDATE_NOT_STAGED", "该版本尚未下载", 404)
    try:
        with open(os.path.join(folder, "manifest.json"), "r",
                  encoding="utf-8") as fh:
            manifest = json.load(fh)
    except Exception:
        raise UpdateError("UPDATE_INVALID", "缺少已签名清单")
    import hashlib
    digest = hashlib.sha256()
    with open(exe, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != str(manifest.get("sha256") or "").lower():
        raise UpdateError("UPDATE_CHECKSUM_MISMATCH", "暂存安装包已被修改")
    return exe, manifest


def _launch(exe):
    import subprocess
    return subprocess.Popen([exe, "/S"], close_fds=True)


def apply_update(version, runner=None):
    """Launch a verified staged installer; record the previous version."""
    exe, manifest = _staged_installer(version)
    marker = _read_marker()
    previous = str(marker.get("version") or "")
    try:
        (runner or _launch)(exe)
    except Exception as exc:
        raise UpdateError("UPDATE_APPLY_FAILED", f"启动安装失败: {exc}", 500)
    _write_marker({"version": _safe_version(version), "previous": previous,
                   "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "manifest": manifest.get("version") or version})
    return {"ok": True, "version": version, "previous": previous,
            "launched": True,
            "note": "安装程序已启动；完成后重启应用。"}


def rollback_update(version="", runner=None):
    marker = _read_marker()
    raw = str(version or marker.get("previous") or "").strip()
    if not raw:
        raise UpdateError("UPDATE_NO_ROLLBACK", "没有可回滚的历史版本", 404)
    target = _safe_version(raw)
    exe, _ = _staged_installer(target)
    try:
        (runner or _launch)(exe)
    except Exception as exc:
        raise UpdateError("UPDATE_APPLY_FAILED", f"启动安装失败: {exc}", 500)
    _write_marker({"version": target,
                   "previous": marker.get("version") or "",
                   "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "manifest": target})
    return {"ok": True, "version": target, "launched": True}


def check(loader=None, current=None):
    current = current or config.VERSION
    pub = _pubkey()
    if not pub:
        return {"configured": False, "update_available": False,
                "current": current, "reason": "未配置更新公钥"}
    url = (os.environ.get("KNOWLENS_UPDATE_URL") or "").strip()
    if not url:
        return {"configured": False, "update_available": False,
                "current": current, "reason": "未配置更新源"}
    try:
        manifest = (loader or _fetch)(url)
    except Exception as exc:
        raise UpdateError("UPDATE_FETCH_FAILED", f"无法获取更新清单: {exc}", 502)
    verify(manifest, pub)
    return {
        "configured": True, "verified": True, "current": current,
        "version": manifest.get("version") or "",
        "url": manifest.get("url") or "",
        "sha256": manifest.get("sha256") or "",
        "notes": manifest.get("notes") or "",
        "update_available": _version(manifest.get("version")) > _version(current),
    }