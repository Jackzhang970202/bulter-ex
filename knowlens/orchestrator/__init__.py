# -*- coding: utf-8 -*-
"""WorkBuddy-style task orchestration: triggers, tickets, workers, outbox."""

from . import engine, schema, tickets, triggers  # noqa: F401

__all__ = ["schema", "tickets", "triggers", "engine", "init"]


def init(start_triggers=False):
    schema.init()
    engine.recover()
    if start_triggers:
        triggers.start()