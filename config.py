"""Central configuration for StudyBloom AI.

All secrets are read from environment variables (or ``.env`` via python-dotenv)
or from Streamlit secrets. No keys are ever hard-coded here.
"""

from __future__ import annotations

import os
from pathlib import Path

try:  # optional: load .env for local development
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional at runtime
    pass

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("STUDYBLOOM_DATA_DIR", str(BASE_DIR / "data")))
DEFAULT_DB_PATH = DATA_DIR / "studybloom.db"


def get_db_path() -> Path:
    """Resolve the SQLite database path (creates the parent directory)."""
    path = Path(os.getenv("STUDYBLOOM_DB_PATH", str(DEFAULT_DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# Document limits
# ---------------------------------------------------------------------------
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
# Upload limit: 500 MB per file (also enforced by Streamlit itself via
# .streamlit/config.toml -> server.maxUploadSize = 500).
MAX_FILE_SIZE_MB = float(os.getenv("STUDYBLOOM_MAX_FILE_MB", "500"))
MAX_FILE_SIZE_BYTES = int(MAX_FILE_SIZE_MB * 1024 * 1024)
# Files above this size are extracted via a safe temporary file instead of
# holding a second full copy in memory (PDF/DOCX parsers prefer paths).
LARGE_FILE_BYTES = 64 * 1024 * 1024
# Very large plain-text files are decoded from a bounded prefix: the stored
# document is capped at MAX_TEXT_CHARS anyway, so decoding GBs of text would
# only waste memory.
TEXT_DECODE_PREFIX_BYTES = 8 * 1024 * 1024
MAX_TEXT_CHARS = 400_000          # hard cap on stored document text
PREVIEW_CHARS = 1_200             # preview shown in the library
EMPTY_DOC_MIN_CHARS = 40          # below this, treat extraction as empty

# Chunking / retrieval
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
RETRIEVAL_TOP_K = 6
MIN_RELEVANCE_SCORE = 0.05        # below this, a passage is "not in notes"

# ---------------------------------------------------------------------------
# LLM provider configuration
# ---------------------------------------------------------------------------
VALID_PROVIDERS = ("auto", "groq", "openai", "openai_compat")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "llama-3.3-70b-versatile"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"

LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "3"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))
MAX_PROMPT_CHARS = int(os.getenv("LLM_MAX_PROMPT_CHARS", "14000"))
MAX_COMPLETION_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "4096"))

# Generation caps
MAX_FLASHCARDS = 40
MAX_QUIZ_QUESTIONS = 25
MAX_SUMMARY_CHARS_MARGIN = 400


def _streamlit_secret(name: str) -> str | None:
    """Read a secret from Streamlit's secrets.toml when available."""
    try:
        import streamlit as st

        return st.secrets.get(name)  # type: ignore[no-any-return]
    except Exception:
        return None


def resolve_api_key(provider: str) -> str | None:
    """Return the API key for *provider* from env vars or Streamlit secrets."""
    if provider == "groq":
        return (
            os.getenv("GROQ_API_KEY")
            or _streamlit_secret("GROQ_API_KEY")
            or None
        )
    if provider in ("openai", "openai_compat"):
        return (
            os.getenv("OPENAI_API_KEY")
            or _streamlit_secret("OPENAI_API_KEY")
            or None
        )
    return None


def resolve_llm_settings() -> dict:
    """Resolve the active provider, key, base URL and model.

    Returns a dict with ``provider``, ``api_key``, ``base_url``, ``model`` and
    ``configured`` (bool) plus a human readable ``message`` when not configured.
    """
    requested = (os.getenv("LLM_PROVIDER") or "auto").strip().lower()
    if requested not in VALID_PROVIDERS:
        requested = "auto"

    if requested == "auto":
        provider = "groq" if resolve_api_key("groq") else (
            "openai" if resolve_api_key("openai") else "groq"
        )
    else:
        provider = requested

    api_key = resolve_api_key(provider)
    base_url = os.getenv("LLM_BASE_URL") or (
        GROQ_BASE_URL if provider == "groq" else "https://api.openai.com/v1"
    )
    default_model = GROQ_DEFAULT_MODEL if provider == "groq" else OPENAI_DEFAULT_MODEL
    model = (
        os.getenv("LLM_MODEL")
        or _streamlit_secret("LLM_MODEL")
        or default_model
    )

    return {
        "provider": provider,
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "configured": bool(api_key),
        "timeout": LLM_TIMEOUT,
        "retries": LLM_MAX_RETRIES,
        "temperature": LLM_TEMPERATURE,
    }


SETUP_INSTRUCTIONS = """\
### 🔑 API key not configured

StudyBloom AI needs an LLM API key to generate summaries, flashcards, quizzes
and answers. Nothing is faked while the key is missing.

**Setup (local development):**

1. Copy the example file: `cp .env.example .env`
2. Get a free key from [Groq Console](https://console.groq.com) (recommended)
   or [OpenAI](https://platform.openai.com/api-keys)
3. Paste it into `.env`:
   ```
   LLM_PROVIDER=groq
   GROQ_API_KEY=gsk_your_key_here
   ```
4. Restart Streamlit: `streamlit run app.py`

**Setup (Streamlit Cloud):** add the key under *Advanced settings → Secrets*:
```toml
GROQ_API_KEY = "gsk_..."
```
"""