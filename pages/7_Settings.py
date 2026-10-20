"""Settings — appearance, AI provider status, storage and upload configuration."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

import config
import database as db
from services import ai_service
from utils import helpers as h
from utils import theme

st.set_page_config(page_title="Settings · StudyBloom AI", page_icon="⚙", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()
h.sidebar()

h.page_header(
    title="Settings",
    eyebrow="System",
    icon=":material/settings:",
    subtitle=(
        "Appearance, AI provider configuration and local storage. "
        "Credentials are read from the environment — never displayed in full "
        "and never written to the database."
    ),
)

# ---------------------------------------------------------------------------
# Appearance
# ---------------------------------------------------------------------------
h.section("Appearance")
with st.container(border=True):
    mode = st.radio(
        "Theme",
        ["Dark", "Light"],
        index=0 if st.session_state.get("dark_mode", True) else 1,
        horizontal=True,
        help="Midnight (Temple Night) is the primary theme; light is warm ivory.",
    )
    want_dark = mode == "Dark"
    if want_dark != st.session_state.get("dark_mode", True):
        st.session_state["dark_mode"] = want_dark
        st.rerun()
    st.caption(
        "Animations follow your system's reduced-motion preference "
        "automatically."
    )

# ---------------------------------------------------------------------------
# AI provider
# ---------------------------------------------------------------------------
h.section("AI provider")
state = ai_service.status()
with st.container(border=True):
    c1, c2 = st.columns([1, 1])
    with c1:
        st.markdown("**Connection status**")
        st.markdown(
            h.pill("Connected", "done") if state["configured"]
            else h.pill("Not configured", "hard"),
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown("**Active configuration**")
        st.markdown(
            f"`{state.get('provider', '—')}` · `{state.get('model', '—')}`"
        )
    if state["configured"]:
        st.caption(
            f"Key detected ({state.get('key_hint', '•••')}) — the full value is "
            "never shown, logged or stored by the app."
        )
    else:
        st.error(
            "No API key found — AI features show setup instructions instead of "
            "faking output."
        )
        st.markdown(config.SETUP_INSTRUCTIONS)
    st.caption(
        "Supported: Groq (recommended, free tier) or any OpenAI-compatible "
        "endpoint via LLM_PROVIDER / LLM_BASE_URL. Configure keys in a local "
        ".env file (see .env.example) or in your deployment's secrets — "
        "never in source code."
    )

# ---------------------------------------------------------------------------
# Uploads & storage
# ---------------------------------------------------------------------------
h.section("Uploads & storage")
with st.container(border=True):
    u1, u2 = st.columns(2)
    with u1:
        st.markdown("**Uploads**")
        st.markdown(
            f"- Max file size: **{config.MAX_FILE_SIZE_MB:g} MB** per file "
            "(enforced server-side and by Streamlit itself)\n"
            f"- Allowed types: {', '.join(sorted(e.lstrip('.') for e in config.ALLOWED_EXTENSIONS))}\n"
            f"- Stored text capped at {config.MAX_TEXT_CHARS:,} characters "
            "(larger files are truncated with a clear warning)\n"
            "- Scanned/image-only PDFs are flagged for OCR — the app never "
            "pretends to extract text that isn't there"
        )
    with u2:
        db_path = config.get_db_path()
        try:
            db_mb = os.path.getsize(db_path) / (1024 * 1024)
        except OSError:
            db_mb = 0.0
        st.markdown("**Local database (SQLite)**")
        stats = db.dashboard_stats()
        st.markdown(
            f"- File: `{db_path.name}` ({db_mb:.2f} MB)\n"
            f"- Documents: **{stats['documents']}** · Summaries: "
            f"**{stats['summaries']}** · Decks: **{stats['decks']}**\n"
            f"- Quizzes: **{stats['quizzes_completed']}** · "
            f"Revision plans: **{stats['plans']}**\n"
            "- Everything lives on this machine — nothing is uploaded to a "
            "StudyBloom server"
        )

    with st.container(border=True):
        st.markdown("**Export your data**")
        st.caption(
            "Download documents, summaries, flashcard decks and quiz history "
            "as JSON."
        )
        if st.button("Build export file"):
            payload = {
                "exported_from": str(db_path),
                "documents": db.list_documents(),
                "summaries": db.list_summaries(),
                "decks": [
                    {**deck, "cards": db.list_cards(deck["id"])}
                    for deck in db.list_decks()
                ],
                "quiz_attempts": db.list_attempts(limit=1000),
            }
            st.session_state["export_payload"] = payload
            st.rerun()
        if "export_payload" in st.session_state:
            st.download_button(
                "Download studybloom_export.json",
                data=json.dumps(
                    st.session_state["export_payload"], indent=2, default=str
                ),
                file_name="studybloom_export.json",
                mime="application/json",
                on_click=lambda: st.session_state.pop("export_payload", None),
            )

# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------
h.section("About")
with st.container(border=True):
    st.markdown(
        f"**StudyBloom AI** v{h.APP_VERSION} — *Your notes. Your pace. "
        "Your smarter study routine.*\n\n"
        "Python · Streamlit · SQLite · scikit-learn retrieval · "
        "Groq/OpenAI-compatible LLM. "
        "The design system (colors, typography, components) lives in "
        "`utils/theme.py`; navigation and shared widgets in `utils/helpers.py`."
    )
    if st.button("Reload app"):
        st.rerun()
