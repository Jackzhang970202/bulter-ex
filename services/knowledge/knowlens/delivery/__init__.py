# -*- coding: utf-8 -*-
"""Delivery orchestration: roles, stages, gates and deliverables."""
from . import schema


def init():
    schema.init()
    try:
        from . import engine
        engine.recover()
    except Exception as exc:
        print("[delivery] recover skipped:", exc)


__all__ = ["init"]