"""Reusable AI service: provider configuration, retries and JSON parsing.

Responsibilities:
  * resolve the provider/key from environment variables or Streamlit secrets
  * talk to Groq (preferred) or any OpenAI-compatible endpoint
  * retry transient failures (429/5xx/timeouts) with conservative backoff
  * return validated structured JSON and raise typed errors for the UI

Prompts live in this module so prompts/providers stay separate from the UI.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Optional

import config
from utils.validators import ValidationError, parse_json_safely


class AIServiceError(RuntimeError):
    """Base class for AI provider errors."""


class MissingAPIKeyError(AIServiceError):
    """No API key configured for the selected provider."""


class ProviderUnavailableError(AIServiceError):
    """Network failure, timeout or non-2xx response after retries."""


class MalformedResponseError(AIServiceError):
    """The model returned something we could not parse/validate."""


_client_lock = threading.Lock()
_clients: dict[str, Any] = {}


def status() -> dict:
    """Non-secret view of the current provider configuration."""
    settings = config.resolve_llm_settings()
    return {
        "configured": settings["configured"],
        "provider": settings["provider"],
        "model": settings["model"],
        # never expose the key itself, only whether it looks plausible
        "key_hint": _key_hint(settings["api_key"]),
    }


def ensure_configured() -> dict:
    settings = config.resolve_llm_settings()
    if not settings["configured"]:
        raise MissingAPIKeyError(
            f"No API key found for provider '{settings['provider']}'. "
            + _setup_short_help()
        )
    return settings


def _key_hint(key: Optional[str]) -> str:
    if not key:
        return ""
    if len(key) < 8:
        return "•••"
    return f"{key[:3]}…{key[-2:]} (ends {len(key)} chars)"

def _setup_short_help() -> str:
    return (
        "Add GROQ_API_KEY to a local .env file (see .env.example) or to "
        "Streamlit secrets, then restart the app. No fake responses are used."
    )


def _get_client(settings: dict):
    """Create/caching an OpenAI-compatible client (Groq or OpenAI)."""
    provider = settings["provider"]
    key = settings["api_key"]
    cache_key = f"{provider}:{key}:{settings['base_url']}"
    with _client_lock:
        client = _clients.get(cache_key)
        if client is not None:
            return client
        if provider == "groq":
            try:
                from groq import Groq
            except ImportError as exc:  # pragma: no cover
                raise ProviderUnavailableError(
                    "The 'groq' package is not installed. Run: pip install groq"
                ) from exc
            client = Groq(
                api_key=key,
                base_url=settings["base_url"],
                timeout=settings["timeout"],
                max_retries=0,  # we handle retries ourselves
            )
        else:
            from openai import OpenAI

            client = OpenAI(
                api_key=key,
                base_url=settings["base_url"],
                timeout=settings["timeout"],
                max_retries=0,
            )
        _clients[cache_key] = client
        return client


def _truncate(text: str, limit: int = config.MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[... truncated to fit request limits ...]"


def _is_transient(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code in (408, 409, 429, 500, 502, 503, 504, 529):
        return True
    name = type(exc).__name__.lower()
    if any(token in name for token in ("timeout", "connection", "apitimeout", "apierror")):
        if status_code is not None and 400 <= status_code < 500 and status_code != 429:
            return False
        return True
    return False


def chat(
    system: str,
    user: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: int = config.MAX_COMPLETION_TOKENS,
    json_mode: bool = False,
) -> str:
    """Single chat completion with conservative retry/backoff."""
    settings = ensure_configured()
    client = _get_client(settings)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": _truncate(user)},
    ]
    kwargs: dict[str, Any] = {
        "model": settings["model"],
        "messages": messages,
        "temperature": (
            settings["temperature"] if temperature is None else temperature
        ),
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    attempts = max(1, settings["retries"])
    last_error: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            response = client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            if not content or not str(content).strip():
                raise MalformedResponseError("The model returned an empty response.")
            return str(content)
        except MissingAPIKeyError:
            raise
        except MalformedResponseError:
            raise
        except Exception as exc:  # provider/network/JSON-mode errors
            last_error = exc
            retryable = _is_transient(exc)
            # Some providers reject response_format; retry without it once.
            if json_mode and not retryable and "response_format" in str(exc).lower():
                kwargs.pop("response_format", None)
                json_mode = False
                continue
            if not retryable or attempt == attempts - 1:
                raise ProviderUnavailableError(_friendly(exc)) from exc
            time.sleep(1.5 * (2 ** attempt))
    raise ProviderUnavailableError(_friendly(last_error or Exception("unknown error")))


def _friendly(exc: Exception) -> str:
    status_code = getattr(exc, "status_code", None)
    if status_code == 401:
        return "Authentication failed (401). Check that your API key is valid."
    if status_code == 403:
        return "Access denied (403). This API key may not have access to this model."
    if status_code == 404:
        return f"Model or endpoint not found (404). Check LLM_MODEL/LLM_BASE_URL. ({exc})"
    if status_code == 429:
        return "Rate limit or quota exceeded (429). Wait a moment and try again."
    if status_code and status_code >= 500:
        return f"Provider internal error ({status_code}). Try again shortly."
    if isinstance(exc, TimeoutError) or "timeout" in str(exc).lower():
        return "The request timed out. Try again, or shorten the document/question."
    return f"{type(exc).__name__}: {exc}"


def chat_json(
    system: str,
    user: str,
    validator=None,
    *,
    temperature: Optional[float] = None,
    max_tokens: int = config.MAX_COMPLETION_TOKENS,
) -> Any:
    """Chat call that expects JSON, parsed and optionally validated."""
    system = system.rstrip() + (
        "\n\nRespond with a single valid JSON object only. "
        "No markdown, no code fences, no commentary outside JSON."
    )
    raw = chat(
        system, user, temperature=temperature, max_tokens=max_tokens, json_mode=True
    )
    try:
        data = parse_json_safely(raw)
    except ValidationError as exc:
        raise MalformedResponseError(str(exc)) from exc
    if validator is not None:
        try:
            return validator(data)
        except ValidationError as exc:
            raise MalformedResponseError(f"AI output failed validation: {exc}") from exc
    return data


def truncate_prompt(text: str, limit: int = config.MAX_PROMPT_CHARS) -> str:
    """Public helper so services can pre-trim long documents."""
    return _truncate(text, limit)


def json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)