# -*- coding: utf-8 -*-
"""Account document sources: Tencent Docs / ima / Lexiang style APIs.

The connector stores a gateway URL and an access token. The gateway must
return a JSON document list (`items` / `data.items` / `docs`) whose entries
contain `name`/`title` and `content`, or a `url` to fetch. Documents are
materialised into a shared workspace so tasks can read them with file tools.
"""
import json
import os
import re
import time

import requests

from ..harness import tools as htools
from ..platform import services, tools as pf_tools

_token_cache = {}


def _access_token(config, connector_id=""):
    if config.get("access_token"):
        return config["access_token"]
    if config.get("token"):
        return config["token"]
    token_url = config.get("token_url") or ""
    client_id = config.get("client_id") or ""
    client_secret = config.get("client_secret") or ""
    if not (token_url and client_id and client_secret):
        return ""
    cached = _token_cache.get(connector_id)
    if cached and cached[1] > time.time() + 30:
        return cached[0]
    if not pf_tools.safe_url(token_url):
        raise ValueError("token_url 不允许访问")
    resp = requests.post(token_url, data={
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": config.get("scope") or "",
    }, timeout=20)
    if resp.status_code >= 400:
        raise ValueError(f"获取 access token 失败：HTTP {resp.status_code}")
    data = resp.json()
    token = data.get("access_token") or ""
    if not token:
        raise ValueError("token 响应没有 access_token")
    expires = int(data.get("expires_in") or 3600)
    _token_cache[connector_id] = (token, time.time() + expires)
    return token


def _headers(config, connector_id=""):
    token = _access_token(config, connector_id)
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
        headers["X-Access-Token"] = token
    return headers


def _list_url(config):
    if config.get("list_url"):
        return config["list_url"]
    base = (config.get("base_url") or "").rstrip("/")
    path = config.get("list_path") or "/documents"
    if not path.startswith("/"):
        path = "/" + path
    return base + path


def _parse_items(data):
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for key in ("items", "docs", "documents", "data"):
        value = data.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            for nested in ("items", "docs", "documents"):
                if isinstance(value.get(nested), list):
                    return value[nested]
    return []


def _safe_name(name, fallback):
    base = os.path.basename(str(name or "").replace("\\", "/"))
    base = re.sub(r"[^\w.\- 一-鿿]", "_", base).strip()
    return base[:80] or fallback


def sync(connector, limit=20, user_id=""):
    config = connector.get("config") or {}
    url = _list_url(config)
    if not url or not pf_tools.safe_url(url):
        raise ValueError("文档源 URL 缺失或不允许访问")
    headers = _headers(config, connector["id"])
    resp = requests.get(url, headers=headers, timeout=30)
    if resp.status_code >= 400:
        raise ValueError(f"文档源返回 HTTP {resp.status_code}")
    try:
        data = resp.json()
    except Exception as exc:
        raise ValueError(f"文档源返回非 JSON：{exc}")
    items = _parse_items(data)[:max(1, min(int(limit), 50))]
    workspace = config.get("target_workspace") or "source-" + \
        re.sub(r"[^\w\-]", "", connector.get("name") or connector["id"])[:30]
    root = os.path.abspath(os.path.join(htools.WORKSPACE_DIR, workspace))
    if not root.startswith(os.path.abspath(htools.WORKSPACE_DIR) + os.sep):
        raise ValueError("目标工作区名称无效")
    os.makedirs(root, exist_ok=True)
    imported, errors = [], []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("title") or f"doc-{index}.md"
        content = item.get("content")
        if content is None and item.get("url"):
            try:
                doc_resp = requests.get(
                    item["url"], headers=headers, timeout=30)
                if doc_resp.status_code < 400:
                    content = doc_resp.text
            except Exception as exc:
                errors.append({"name": name, "error": str(exc)})
                continue
        if content is None:
            errors.append({"name": name, "error": "没有 content 或 url"})
            continue
        text = content if isinstance(content, str) else json.dumps(
            content, ensure_ascii=False)
        filename = _safe_name(name, f"doc-{index}.md")
        if not os.path.splitext(filename)[1]:
            filename += ".md"
        path = os.path.join(root, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text[:2_000_000])
        imported.append({"name": filename, "bytes": len(text.encode("utf-8"))})
    return {"workspace": workspace, "imported": imported, "errors": errors,
            "total": len(imported)}