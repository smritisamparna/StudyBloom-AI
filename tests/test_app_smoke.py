"""Smoke tests: every Streamlit page loads without runtime exceptions."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st = pytest.importorskip("streamlit.testing.v1")
AppTest = st.AppTest

PAGES = [
    "app.py",
    "pages/1_Study_Library.py",
    "pages/2_AI_Summaries.py",
    "pages/3_Flashcards.py",
    "pages/4_Practice_Quizzes.py",
    "pages/5_Ask_Your_Notes.py",
    "pages/6_Revision_Planner.py",
    "pages/7_Settings.py",
]


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYBLOOM_DB_PATH", str(tmp_path / "app_smoke.db"))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.chdir(ROOT)


@pytest.mark.parametrize("page", PAGES)
def test_page_loads_without_exception(page):
    at = AppTest.from_file(str(ROOT / page)).run(timeout=60)
    assert not at.exception, f"{page} raised: {at.exception}"


PICKER_PAGES = [
    "pages/2_AI_Summaries.py",
    "pages/3_Flashcards.py",
    "pages/4_Practice_Quizzes.py",
    "pages/5_Ask_Your_Notes.py",
    "pages/6_Revision_Planner.py",
]


@pytest.mark.parametrize("page", PICKER_PAGES)
def test_picker_page_loads_in_fresh_session_with_documents(page):
    """Regression: a brand-new browser session (no ``last_doc_id``) with
    documents already in the library must load every picker page.

    The empty-library smoke test exits before the selectbox, so it cannot
    catch this: ``document_picker`` used to pass ``index=None``, the selectbox
    then returned ``None`` on first render, and ``options[None]`` raised
    ``KeyError`` — Streamlit's red error screen on five of seven pages.
    """
    import database as db

    db.init_db()  # isolated DB via the _isolated_db autouse fixture
    doc_id = db.add_document(
        title="Algorithms notes",
        filename="alg.txt",
        file_type="txt",
        file_size=40,
        content_hash="regression-hash",
        algo="upload",
        text_content="Binary search divides a sorted list in half each step.",
    )
    assert doc_id

    at = AppTest.from_file(str(ROOT / page)).run(timeout=60)
    assert not at.exception, (
        f"{page} raised with a fresh session and documents present: "
        f"{at.exception}"
    )
    # The picker must show a concrete preselected document, not an empty slot.
    labels = [str(s.value) for s in at.selectbox]
    assert labels, f"{page} rendered no document picker"
    assert all(label and label != "None" for label in labels), labels


def test_welcome_screen_shows_first_then_dashboard_after_enter():
    """Fresh sessions land on the Temple Night welcome screen; entering shows
    the dashboard. The welcome chrome is identifiable by its dark-canvas CSS."""
    at = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
    assert not at.exception
    text = " ".join(str(m.value) for m in at.markdown)
    assert "SB_WELCOME_CHROME" in text  # welcome branch rendered (full-bleed CSS)
    assert "Documents in library" not in text  # dashboard hidden behind welcome
    assert at.session_state.get("entered") is not True

    at.session_state["entered"] = True  # what the Enter button's value does
    at.run(timeout=60)
    assert not at.exception
    text = " ".join(str(m.value) for m in at.markdown)
    assert "Documents in library" in text
    assert "SB_WELCOME_CHROME" not in text


def test_welcome_fullscreen_css_rules_present():
    """The welcome chrome CSS must pin the scene edge-to-edge at the parent
    level: chrome removed from layout, containers zeroed, iframe fixed to the
    exact viewport. (Visual confirmation happens in the browser preview.)"""
    at = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
    assert not at.exception
    css = "\n".join(str(m.value) for m in at.markdown)
    assert "SB_WELCOME_CHROME" in css
    assert "header[data-testid=\"stHeader\"], #MainMenu, footer { display: none !important; }" in css
    assert "position: fixed !important; inset: 0 !important;" in css
    assert "width: 100vw !important; height: 100vh !important;" in css
    assert "overflow: hidden !important" in css
    assert "max-width: 100% !important" in css
    assert ".block-container iframe" in css  # the selector that owns the scene


def test_entered_query_param_deep_links_to_dashboard():
    """/?entered=1 must skip the welcome screen (e.g. a bookmarked link)."""
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.query_params["entered"] = "1"
    at.run(timeout=60)
    assert not at.exception
    text = " ".join(str(m.value) for m in at.markdown)
    assert "Documents in library" in text  # dashboard rendered directly
    assert "SB_WELCOME_CHROME" not in text  # welcome chrome not rendered


def test_dashboard_shows_empty_state_for_new_user():
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.session_state["entered"] = True
    at.run(timeout=60)
    text = " ".join(str(m.value) for m in at.markdown)
    assert "Welcome to StudyBloom AI" in text or "Your learning, in focus" in text
    # Metric cards are custom HTML — real zeros, no fabricated numbers
    assert "Documents in library" in text
    assert '<div class="val">0</div>' in text
    assert "Upload your first document" in str(
        [b.label for b in at.button]
    )


def test_dashboard_single_sidebar_navigation_no_duplicates():
    """The redesign must render exactly one navigation (h.sidebar) per page."""
    for page in PAGES:
        source = (ROOT / page).read_text()
        assert source.count("h.sidebar()") == 1, f"{page} must call h.sidebar() once"
        assert 'st.markdown("### 🌸 StudyBloom AI")' not in source, (
            f"{page} still builds a duplicate branded sidebar"
        )


def test_library_page_renders_upload_and_empty_state():
    at = AppTest.from_file(str(ROOT / "pages/1_Study_Library.py")).run(timeout=60)
    text = " ".join(str(m.value) for m in at.markdown)
    assert "Study Library" in text
    assert "library is empty" in text or "Search title" in str(
        [i.label for i in at.text_input]
    )


def test_ask_page_stops_without_documents():
    at = AppTest.from_file(str(ROOT / "pages/5_Ask_Your_Notes.py")).run(timeout=60)
    text = " ".join(str(m.value) for m in at.markdown)
    assert "Ask" in text


def test_no_raw_material_shortcodes_in_rendered_output():
    """`\":material/foo:\"` is only resolved in Streamlit widget `icon=` params;
    inside st.markdown HTML it renders as literal text (the "broken icons"
    bug). Every page's rendered output must contain real SVGs — or plain
    glyphs — and never a raw shortcode string."""
    for page in PAGES:
        at = AppTest.from_file(str(ROOT / page))
        if page == "app.py":
            at.session_state["entered"] = True  # render the dashboard itself
        at.run(timeout=60)
        assert not at.exception, f"{page} raised: {at.exception}"
        text = " ".join(str(m.value) for m in at.markdown)
        assert ":material" not in text, (
            f"{page} renders a raw icon shortcode as text: "
            f"{text[text.index(':material'):text.index(':material') + 60]!r}"
        )


def test_welcome_component_url_is_path_relative():
    """The scene iframe URL must stay path-relative so the browser resolves it
    against the page's own origin. A host-derived URL (built from the Host
    header) breaks behind a reverse proxy, where that header may be rewritten
    to an internal address — the iframe then points at the user's own machine
    and the welcome screen renders blank."""
    src = (ROOT / "utils" / "helpers.py").read_text()
    assert 'url="/app/static/temple-night/component.html"' in src
    assert 'headers.get("host")' not in src, "no host-derived component URL"


def test_dashboard_ships_svg_icons_and_night_backdrop():
    """Dashboard must embed real inline SVG icons (metrics, quick actions) and
    the Temple Night atmospheric backdrop (mist/starfield layers + centered
    content width)."""
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.session_state["entered"] = True
    at.run(timeout=60)
    assert not at.exception
    text = " ".join(str(m.value) for m in at.markdown)
    assert text.count("<svg") >= 8, "metric/action icons must be inline SVG"
    assert "sb-mist-drift" in text        # drifting starfield/mist layer
    assert ".stApp::before" in text       # behind-content atmosphere
    assert "min(1400px, 100%)" in text    # centered, bounded content width