# -*- coding: utf-8 -*-
"""KnowLens Harness: event-sourced agent runtime.

Architecture borrows the event model of modern agent runtimes, but is
implemented in pure Python with no external runtime:

* append-only session event log (SQLite, exportable as JSONL)
* turn → step → model stream → tool pipeline
* attempts, retries, cancellation, approvals, artifacts
* context projection + deterministic compaction
"""

from .runtime import Harness, get_harness  # noqa: F401

__all__ = ["Harness", "get_harness"]