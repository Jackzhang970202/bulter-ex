# -*- coding: utf-8 -*-
"""Harness facade used by the API layer."""
from . import events, loop, session as hsession, tools as htools

_harness = None


class Harness:
    def __init__(self):
        events.init()
        events.recover_running()

    def create(self, **kwargs):
        return hsession.create(**kwargs)

    def get(self, session_id):
        return hsession.get(session_id)

    def list(self, user_id="", kind="", limit=50):
        return hsession.list_sessions(user_id, kind, limit)

    def run(self, session_id, text, approval_mode="auto", max_steps=12,
            temperature=0.2):
        return loop.run(session_id, text, approval_mode=approval_mode,
                        max_steps=max_steps, temperature=temperature)

    def resume(self, session_id, approval_mode="auto", max_steps=12,
               temperature=0.2):
        return loop.run(session_id, "", approval_mode=approval_mode,
                        max_steps=max_steps, temperature=temperature,
                        resume=True)

    def cancel(self, session_id):
        hsession.cancel(session_id)
        return hsession.get(session_id)

    def fork(self, session_id, title=""):
        return hsession.fork(session_id, title)

    def approve(self, approval_id, approved, user_id=""):
        row = events.decide_approval(approval_id, approved, user_id)
        return row

    def events(self, session_id, after_seq=0, limit=2000):
        return events.list_events(session_id, after_seq, limit)

    def export(self, session_id):
        return events.export_jsonl(session_id)

    def artifacts(self, session_id):
        return events.list_artifacts(session_id)

    def tools(self):
        return htools.specs()


def get_harness():
    global _harness
    if _harness is None:
        _harness = Harness()
    return _harness