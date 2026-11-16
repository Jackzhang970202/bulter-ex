# -*- coding: utf-8 -*-
"""WorkBuddy-style task orchestration: triggers, tickets, workers, outbox."""

from . import engine, schema, tickets, triggers  # noqa: F401

__all__ = ["schema", "tickets", "triggers", "engine", "init"]


def init(start_triggers=False):
    schema.init()
    engine.recover()
    try:
        from ..jobs import queue
        queue.init()
        queue.recover()
        engine.start_workers()
    except Exception as exc:
        print("job queue init skipped:", exc)
    if start_triggers:
        triggers.start()