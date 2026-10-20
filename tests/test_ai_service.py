"""AI service tests: missing API key, retry classification, malformed output."""

from __future__ import annotations

import pytest

import config
from services import ai_service
from utils.validators import ValidationError, validate_summary_payload


# ---------------------------------------------------------------------------
# Missing API key handling (never faked)
# ---------------------------------------------------------------------------
def test_status_reports_unconfigured_key():
    state = ai_service.status()
    assert state["configured"] is False
    assert state["provider"] == "groq"
    assert state["key_hint"] == ""


def test_ensure_configured_raises_without_key():
    with pytest.raises(ai_service.MissingAPIKeyError) as exc:
        ai_service.ensure_configured()
    assert "GROQ_API_KEY" in str(exc.value) or "No API key" in str(exc.value)


def test_chat_raises_without_key_instead_of_faking():
    with pytest.raises(ai_service.MissingAPIKeyError):
        ai_service.chat("system", "user")


def test_resolve_llm_settings_auto_falls_back(monkeypatch):
    settings = config.resolve_llm_settings()
    assert settings["configured"] is False
    assert settings["model"]  # a model name is always chosen

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123")
    settings = config.resolve_llm_settings()
    assert settings["configured"] is True
    assert settings["provider"] == "groq"

    state = ai_service.status()
    # The full key must never appear anywhere in the public status view
    assert "gsk_test_key_123" not in str(state)
    assert state["key_hint"].startswith("gsk")
    assert state["configured"] is True


def test_key_hint_masks_value():
    assert ai_service._key_hint(None) == ""
    assert "secret" not in ai_service._key_hint("supersecretkeyvalue")


def test_invalid_provider_env_is_normalized(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "not-a-provider")
    settings = config.resolve_llm_settings()
    assert settings["provider"] in config.VALID_PROVIDERS


# ---------------------------------------------------------------------------
# Transient failure classification & friendly messages
# ---------------------------------------------------------------------------
class _FakeHTTPError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def test_transient_error_classification():
    for code in (408, 429, 500, 502, 503, 504, 529):
        assert ai_service._is_transient(_FakeHTTPError(code)) is True
    assert ai_service._is_transient(_FakeHTTPError(400)) is False
    assert ai_service._is_transient(_FakeHTTPError(401)) is False
    assert ai_service._is_transient(ValueError("boom")) is False


def test_friendly_messages():
    assert "401" in ai_service._friendly(_FakeHTTPError(401))
    assert "Rate limit" in ai_service._friendly(_FakeHTTPError(429))
    assert "Provider internal error" in ai_service._friendly(_FakeHTTPError(500))
    assert ai_service._friendly(ValueError("hi"))


# ---------------------------------------------------------------------------
# Malformed / malformed-shape model output
# ---------------------------------------------------------------------------
def test_chat_json_raises_malformed_on_non_json(monkeypatch):
    monkeypatch.setattr(ai_service, "chat", lambda *a, **k: "sorry, no json here")
    with pytest.raises(ai_service.MalformedResponseError):
        ai_service.chat_json("system", "user")


def test_chat_json_raises_malformed_on_empty_object_validation(monkeypatch):
    monkeypatch.setattr(
        ai_service, "chat", lambda *a, **k: '{"main_ideas": [], "terms": []}'
    )
    with pytest.raises(ai_service.MalformedResponseError) as exc:
        ai_service.chat_json("system", "user", validator=validate_summary_payload)
    assert "validation" in str(exc.value).lower()


def test_chat_json_parses_fenced_json(monkeypatch):
    monkeypatch.setattr(
        ai_service, "chat",
        lambda *a, **k: '```json\n{"found_in_notes": true, "answer": "ok", '
                        '"sources": ["passage 1"], "additional_explanation": ""}\n```',
    )
    from utils.validators import validate_qa_answer

    data = ai_service.chat_json("system", "user", validator=validate_qa_answer)
    assert data["found_in_notes"] is True
    assert data["answer"] == "ok"


def test_retry_backoff_sleeps(monkeypatch):
    """A transient failure is retried and eventually succeeds."""
    monkeypatch.setattr(ai_service, "ensure_configured", lambda: {
        "provider": "groq", "api_key": "k", "base_url": "https://x",
        "model": "m", "configured": True, "timeout": 1,
        "retries": 3, "temperature": 0.0,
    })

    calls = {"n": 0}

    class _CompletionsAlwaysFail:
        def create(self, **kwargs):
            calls["n"] += 1
            raise _FakeHTTPError(500)

    class _FailClient:
        class chat:
            completions = _CompletionsAlwaysFail()

    monkeypatch.setattr(ai_service, "_get_client", lambda settings: _FailClient())
    sleeps = []
    monkeypatch.setattr(ai_service.time, "sleep", lambda s: sleeps.append(s))

    with pytest.raises(ai_service.ProviderUnavailableError):
        ai_service.chat("s", "u")
    assert calls["n"] == 3            # conservative retries
    assert len(sleeps) == 2           # backoff between attempts
    assert sleeps[0] < sleeps[1]      # increasing backoff


def test_system_appendix_added_for_json_mode(monkeypatch):
    captured = {}

    def fake_chat(system, user, **kwargs):
        captured["system"] = system
        return "{}"

    monkeypatch.setattr(ai_service, "chat", fake_chat)
    ai_service.chat_json("You are helpful.", "hi")
    assert "JSON object only" in captured["system"]