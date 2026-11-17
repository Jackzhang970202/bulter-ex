# -*- coding: utf-8 -*-
"""DB-configured gateway channels must not be mistaken for the test stub."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from knowlens.platform import llm_client  # noqa: E402


def _db_channel():
    return {"name": "db-provider", "protocol": "openai",
            "model": "some-model", "base_url": "http://127.0.0.1:9",
            "api_key": "test-key"}


def test_stub_gate_respects_passed_channels(monkeypatch):
    monkeypatch.delenv("KNOWLENS_LLM_STUB", raising=False)
    monkeypatch.setattr(llm_client, "_channels", lambda: [])
    assert llm_client.stub_mode([]) is True
    assert llm_client.stub_mode([_db_channel()]) is False


def test_explicit_stub_still_wins(monkeypatch):
    monkeypatch.setenv("KNOWLENS_LLM_STUB", "1")
    assert llm_client.stub_mode([_db_channel()]) is True


def test_stream_uses_db_channel_instead_of_stub(monkeypatch):
    monkeypatch.delenv("KNOWLENS_LLM_STUB", raising=False)
    monkeypatch.setattr(llm_client, "_channels", lambda: [])

    def boom(*args, **kwargs):
        raise llm_client.LLMError("TEST_DOWN", "channel unavailable")

    monkeypatch.setattr(llm_client, "_post", boom)
    events = []
    try:
        for event in llm_client.stream(
                [{"role": "user", "content": "hi"}],
                channels=[_db_channel()]):
            events.append(event)
    except llm_client.LLMError:
        pass
    assert all(event.get("name") != "stub" for event in events)


def test_channel_model_hint_suffix_is_stripped(monkeypatch):
    monkeypatch.delenv("KNOWLENS_LLM_STUB", raising=False)
    monkeypatch.setattr(llm_client, "_channels", lambda: [])
    captured = {}

    def fake_post(channel, body, stream=False):
        captured["model"] = body["model"]
        return {"fake": True}

    monkeypatch.setattr(llm_client, "_post", fake_post)
    monkeypatch.setattr(llm_client, "_parse_anthropic",
                        lambda resp: {"text": "ok", "tool_calls": [],
                                      "usage": {"in": 1, "out": 1}})
    channel = dict(_db_channel(), protocol="anthropic",
                   model="deepseek-v4.1-flash-1017[1m]")
    out = llm_client.complete([{"role": "user", "content": "hi"}],
                              channels=[channel])
    assert out["text"] == "ok"
    assert captured["model"] == "deepseek-v4.1-flash-1017"


def test_complete_uses_db_channel_instead_of_stub(monkeypatch):
    monkeypatch.delenv("KNOWLENS_LLM_STUB", raising=False)
    monkeypatch.setattr(llm_client, "_channels", lambda: [])

    def probe(messages, tools=None, model=None, temperature=0.2,
              max_tokens=4000, json_mode=False, channels=None):
        return {"ok": True}

    monkeypatch.setattr(llm_client, "_post", lambda *a, **k: {"fake": True})
    monkeypatch.setattr(llm_client, "_parse_openai",
                        lambda resp: {"text": "real", "tool_calls": [],
                                      "usage": {"in": 1, "out": 1}})
    out = llm_client.complete([{"role": "user", "content": "hi"}],
                              channels=[_db_channel()])
    assert out["text"] == "real"
    assert out.get("channel") == "db-provider"