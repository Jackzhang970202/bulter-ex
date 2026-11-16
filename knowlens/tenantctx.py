# -*- coding: utf-8 -*-
"""Per-request tenant context for legacy (non-tenant-aware) query paths."""
from contextvars import ContextVar

tenant_id = ContextVar("knowlens_tenant", default="t_default")


def current():
    return tenant_id.get() or "t_default"


def set_current(value):
    return tenant_id.set(value or "t_default")


def reset(token):
    try:
        tenant_id.reset(token)
    except Exception:
        pass