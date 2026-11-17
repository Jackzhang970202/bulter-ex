# -*- coding: utf-8 -*-
"""Desktop launcher helpers: deep links and single-instance plumbing."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import run_desktop


def test_deep_link_page():
    assert run_desktop.parse_deep_link("knowlens://tasks/42") == "/tasks/42"
    assert run_desktop.parse_deep_link("knowlens://dashboard") == "/dashboard"
    assert (run_desktop.parse_deep_link("knowlens://tasks?ticket=t1")
            == "/tasks?ticket=t1")


def test_deep_link_rejects_other_schemes_and_hosts():
    assert run_desktop.parse_deep_link("http://example.com/tasks") == ""
    assert run_desktop.parse_deep_link("") == ""
    assert run_desktop.parse_deep_link("knowlens://../../etc/passwd") == ""
    assert run_desktop.parse_deep_link("knowlens://tasks/..\\..\\x") == ""
    assert run_desktop.parse_deep_link("knowlens://tasks/%2e%2e/admin") == ""


def test_deep_link_rejects_unknown_pages():
    assert run_desktop.parse_deep_link("knowlens://admin/keys") == ""
    assert run_desktop.parse_deep_link("knowlens://tasks/../admin") == ""


def test_deep_link_keeps_known_subpaths():
    assert run_desktop.parse_deep_link("knowlens://tasks/") == "/tasks/"
    assert run_desktop.parse_deep_link("knowlens://observability") == "/observability"