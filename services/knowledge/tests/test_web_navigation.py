# -*- coding: utf-8 -*-
"""Workbench navigation must never leave the user without a way back."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, "web", name), encoding="utf-8") as fh:
        return fh.read()


def test_dashboard_links_back_to_workbench():
    html = _read("dashboard.html")
    assert 'href="/tasks"' in html
    assert "返回工作台" in html


def test_standalone_pages_link_back_to_tasks():
    for name in ("harness.html", "artifact.html"):
        html = _read(name)
        assert 'href="/tasks"' in html, name
        assert 'href="/"' not in html, name


def test_workbench_sidebar_does_not_use_legacy_home():
    html = _read("tasks.html")
    assert 'href="/tasks"' in html
    assert 'href="/observability"' in html
    assert 'href="/"' not in html


def test_switch_page_supports_browser_back():
    js = _read("tasks.js")
    assert "history.pushState" in js
    assert 'addEventListener("popstate"' in js
    assert "fromHistory" in js


def test_history_module_is_reachable():
    html = _read("tasks.html")
    assert 'data-page="history"' in html
    assert "历史记录" in html
    js = _read("tasks.js")
    assert "renderHistoryPage" in js
    assert '"/api/orchestrator/tickets?"' in js


def test_sidebar_navigation_scrolls_on_short_windows():
    css = _read("tasks.css")
    assert "max-height:52vh" in css
    assert "overflow-y:auto" in css
    assert "max-height:820px" in css