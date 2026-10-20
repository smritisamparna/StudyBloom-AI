"""Shared UI helpers: sidebar, page headers, cards, formatting, widgets.

The visual layer lives in ``utils.theme``; this module wires it to real
widgets. Every page calls :func:`sidebar` (exactly one navigation) and
:func:`page_header`, so the layout and design system stay identical app-wide.
"""

from __future__ import annotations

from datetime import datetime, date
from typing import Optional

import pandas as pd
import streamlit as st
from streamlit.components.v1 import declare_component

import config
import database as db
from utils import theme

PALETTE = theme.PALETTE

APP_VERSION = "1.1"

# Single source of truth for navigation: (page, label, material icon).
NAV_SECTIONS: list[tuple[str, list[tuple[str, str, str]]]] = [
    (
        "Workspace",
        [
            ("app.py", "Overview", ":material/dashboard:"),
            ("pages/1_Study_Library.py", "Study Library", ":material/library_books:"),
            ("pages/2_AI_Summaries.py", "AI Summaries", ":material/auto_stories:"),
            ("pages/3_Flashcards.py", "Flashcards", ":material/style:"),
            ("pages/4_Practice_Quizzes.py", "Practice Quizzes", ":material/quiz:"),
        ],
    ),
    (
        "AI Tools",
        [
            ("pages/5_Ask_Your_Notes.py", "Ask Your Notes", ":material/forum:"),
            ("pages/6_Revision_Planner.py", "Revision Planner", ":material/calendar_month:"),
        ],
    ),
]

SETTINGS_PAGE = "pages/7_Settings.py"


# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
def apply_theme() -> None:
    """Inject the StudyBloom design system (idempotent per script run)."""
    theme.apply(dark=bool(st.session_state.get("dark_mode", True)))


# ---------------------------------------------------------------------------
# Navigation — rendered once per page via sidebar()
# ---------------------------------------------------------------------------
def sidebar() -> None:
    """The app's single navigation sidebar (brand · groups · status · version)."""
    with st.sidebar:
        st.markdown(
            '<div class="sb-brand">'
            '<div class="logo">S</div>'
            "<div>"
            '<div class="name">StudyBloom AI</div>'
            '<div class="workspace">AI Study Workspace</div>'
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

        for section_name, items in NAV_SECTIONS:
            st.markdown(
                f'<div class="sb-nav-label">{section_name}</div>',
                unsafe_allow_html=True,
            )
            for page, label, icon in items:
                page_link(page, label=label, icon=icon)

        st.markdown('<div class="sb-side-footer">', unsafe_allow_html=True)
        page_link(SETTINGS_PAGE, label="Settings", icon=":material/settings:")
        want_dark = st.toggle(
            "Midnight theme",
            value=bool(st.session_state.get("dark_mode", True)),
            key="dark_mode_toggle",
            help="Switch between the midnight Temple Night theme and warm ivory.",
        )
        if want_dark != bool(st.session_state.get("dark_mode", True)):
            st.session_state["dark_mode"] = want_dark
            st.rerun()
        st.markdown(_provider_status_html(), unsafe_allow_html=True)
        st.markdown(
            f'<div class="sb-version">v{APP_VERSION} · local SQLite · '
            f"uploads ≤ {config.MAX_FILE_SIZE_MB:g} MB</div>",
            unsafe_allow_html=True,
        )


def _provider_status_html() -> str:
    """Non-secret AI provider status line for the sidebar."""
    try:
        from services import ai_service

        state = ai_service.status()
    except Exception:  # pragma: no cover - status must never break the sidebar
        state = {"configured": False}
    if state.get("configured"):
        label = f"{state.get('provider', 'llm').title()} · {state.get('model', '')}".strip(" ·")
        return (
            f'<div class="sb-status" title="AI provider connected">'
            f'<span class="sb-dot on"></span>{label}</div>'
        )
    return (
        '<div class="sb-status" title="Add an API key in Settings">'
        '<span class="sb-dot off"></span>AI key not configured</div>'
    )


def welcome_component():
    """Full-viewport Temple Night welcome scene (ThreeUI, MIT).

    A URL-based Streamlit component: the browser loads
    ``/app/static/temple-night/component.html`` **relative to the page's own
    origin**, which runs the hash-verified Three.js renderer and returns
    ``"enter"`` or ``"explore"`` through the documented component protocol so
    Python can navigate.

    The URL must stay path-relative (never host-derived): behind a reverse
    proxy the ``Host`` header may be rewritten to an internal address, and
    a ``//host/...`` URL would then point at the *user's own machine* and the
    scene would never load. A path is resolved by the browser against wherever
    the app page itself loaded from — proxy, tunnel or localhost.
    """
    component = declare_component(
        "temple_night_welcome",
        url="/app/static/temple-night/component.html",
    )
    return component(key="temple_welcome", default=None)


def goto(page: str) -> None:
    """Navigate to another app page, degrading gracefully outside the app."""
    try:
        st.switch_page(page)
    except Exception:
        # e.g. running a page standalone in tests — no page graph available.
        st.session_state["pending_page"] = page


def page_link(page: str, label: str, icon=None, **kwargs):
    """st.page_link that degrades gracefully when the page can't be resolved.

    Streamlit resolves page_link paths against the entrypoint. When a page is
    executed standalone (e.g. in tests via AppTest), the link target may not
    exist — retry without the icon, then fall back to a disabled button.
    """
    try:
        return st.page_link(page, label=label, icon=icon, **kwargs)
    except Exception:
        if icon is not None:
            try:
                return st.page_link(page, label=label, **kwargs)
            except Exception:
                pass
        return st.button(
            label,
            disabled=True,
            use_container_width=kwargs.get("use_container_width", False),
            key=f"fallback_{page}_{label}"[:80],
        )


# ---------------------------------------------------------------------------
# Page building blocks
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Inline SVG icons for HTML contexts
# ---------------------------------------------------------------------------
# Streamlit only resolves `:material/…` shortcodes in widget `icon=` params
# (st.page_link, st.button, …). Inside st.markdown(unsafe_allow_html=True) HTML
# they are NOT processed — they render as literal text. Anything embedded in
# markup therefore must be a real SVG.
_SVG_PATHS: dict[str, str] = {
    "dashboard": '<rect x="3" y="3" width="7.5" height="8" rx="1.6"/>'
                 '<rect x="13.5" y="3" width="7.5" height="5" rx="1.6"/>'
                 '<rect x="13.5" y="11" width="7.5" height="10" rx="1.6"/>'
                 '<rect x="3" y="14" width="7.5" height="7" rx="1.6"/>',
    "library_books": '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16.5H6.5A2.5 2.5 0 0 0 4 22z"/>'
                     '<path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H13v16.5h4.5a2.5 2.5 0 0 1 2.5 2.5z"/>'
                     '<path d="M12 6v14"/>',
    "auto_stories": '<path d="M12 6.8C10.4 5.3 8.3 4.7 4 4.7v13.1c4.3 0 6.4.6 8 2.1 1.6-1.5 3.7-2.1 8-2.1V4.7c-4.3 0-6.4.6-8 2.1z"/>'
                    '<path d="M12 6.8v13.1"/>',
    "style": '<rect x="3" y="5.5" width="13" height="15" rx="2.2"/>'
             '<path d="M8 3h10.8A2.2 2.2 0 0 1 21 5.2V16"/>',
    "quiz": '<rect x="3.5" y="3.5" width="17" height="17" rx="4.5"/>'
            '<path d="M8.4 12.2l2.5 2.5 4.7-5.2"/>',
    "forum": '<path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2H9.5L4.6 21v-4.5H6a2 2 0 0 1-2-2z"/>',
    "calendar_month": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/>'
                      '<path d="M3.5 9.8h17M8 3v4M16 3v4"/>',
    "leaderboard": '<rect x="4" y="11.5" width="3.6" height="7" rx="1.2"/>'
                   '<rect x="10.2" y="6.5" width="3.6" height="12" rx="1.2"/>'
                   '<rect x="16.4" y="14.5" width="3.6" height="4" rx="1.2"/>'
                   '<path d="M3 21h18"/>',
    "settings": '<circle cx="12" cy="12" r="3.1"/>'
                '<path d="M12 2.8l1.2 2.6 2.8-.5 1 2.7 2.7 1-.5 2.8L21.6 12l-1.9 2.1.5 2.8-2.7 1-1 2.7-2.8-.5L12 21.2l-1.2-2.6-2.8.5-1-2.7-2.7-1 .5-2.8L2.4 12l1.9-2.1-.5-2.8 2.7-1 1-2.7 2.8.5z"/>',
    "check_circle": '<circle cx="12" cy="12" r="8.6"/><path d="M8.4 12.2l2.5 2.5 4.7-5.2"/>',
    "replay": '<path d="M4.5 12a7.5 7.5 0 1 0 2.4-5.5L4 9"/><path d="M4 4.5V9h4.5"/>',
    "arrow_back": '<path d="M19.5 12H5m0 0 6-6m-6 6 6 6"/>',
    "arrow_forward": '<path d="M4.5 12H19m0 0-6-6m6 6-6 6"/>',
    "upload_file": '<path d="M12 16V4m0 0 4.2 4.2M12 4 7.8 8.2"/>'
                   '<path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
}


def svg_icon(name: str, size: int = 18) -> str:
    """Inline SVG for icon strings embedded in HTML markup.

    Accepts ``":material/library_books:"`` (canonical Streamlit form) or a
    bare ``"library_books"`` and returns a stroke icon that inherits
    ``currentColor``. Plain glyphs
    (e.g. ``"✿"``) pass through as text. Unknown ``:material`` shortcodes
    return "" — raw shortcode text must never reach the UI.
    """
    key = name.strip()
    if key.startswith(":material/"):
        key = key[len(":material/"):].rstrip(":")
    path = _SVG_PATHS.get(key)
    if path is None:
        return "" if name.strip().startswith(":material") else name
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true" style="display:block">'
        f"{path}</svg>"
    )


def page_header(title: str, subtitle: str = "", eyebrow: str = "",
                icon: str = "") -> None:
    """Consistent page header: eyebrow badge, serif headline, subtitle."""
    eyebrow_html = ""
    if eyebrow or icon:
        eyebrow_html = (
            f'<div class="eyebrow"><span class="ico">{svg_icon(icon, 15)}'
            f"</span>{eyebrow}</div>"
        )
    sub_html = f'<p class="sub">{subtitle}</p>' if subtitle else ""
    st.markdown(
        f'<div class="sb-page-head sb-enter">{eyebrow_html}'
        f"<h1>{title}</h1>{sub_html}</div>",
        unsafe_allow_html=True,
    )


def section(title: str) -> None:
    st.markdown(f'<div class="sb-section">{title}</div>', unsafe_allow_html=True)


def card(content_html: str) -> None:
    st.markdown(f'<div class="sb-card">{content_html}</div>', unsafe_allow_html=True)


def metric_card(col, value: str, label: str, icon: str = "",
                delta: str = "", rose: bool = False, animate: bool = True) -> None:
    """Compact metric card inside *col* (icon · value · label · optional trend)."""
    delta_html = ""
    if delta:
        kind = "up" if delta.startswith("+") else "flat"
        delta_html = f'<div class="delta {kind}">{delta}</div>'
    cls = "sb-metric sb-enter-2" if animate else "sb-metric"
    with col:
        st.markdown(
            f'<div class="{cls}">'
            f'<div class="ico{" rose" if rose else ""}">{svg_icon(icon, 17)}</div>'
            f'<div class="body"><div class="val">{value}</div>'
            f'<div class="lbl">{label}</div>{delta_html}</div></div>',
            unsafe_allow_html=True,
        )


def action_card(col, icon: str, title: str, description: str,
                page: str, cta: str = "Open", rose: bool = False) -> None:
    """Dashboard quick-action card: icon, title, description + working link."""
    with col:
        shell = st.container(border=True)
        with shell:
            st.markdown(
                f'<div class="sb-action-head">'
                f'<div class="ico{" rose" if rose else ""}">{svg_icon(icon, 19)}</div>'
                f'<div class="t">{title}</div>'
                f'<div class="d">{description}</div></div>',
                unsafe_allow_html=True,
            )
            page_link(page, label=f"{cta}  →", use_container_width=True)


def bar(value: float, label: str = "", right: str = "", kind: str = "") -> None:
    """Animated horizontal progress bar (value 0..1) with an optional caption."""
    pct = max(0.0, min(1.0, float(value)))
    left = f"<b>{label}</b>" if label else ""
    right_html = f"<span>{right}</span>" if right else f"<span>{pct * 100:.0f}%</span>"
    st.markdown(
        f'<div class="sb-bar-row">{left}{right_html}</div>'
        f'<div class="sb-bar {kind}"><i style="width:{pct * 100:.1f}%"></i></div>',
        unsafe_allow_html=True,
    )


def empty_state(icon: str, title: str, body: str, hint: str = "") -> None:
    hint_html = f'<p class="hint">{hint}</p>' if hint else ""
    st.markdown(
        f'<div class="sb-empty sb-enter"><div class="icon">{icon}</div>'
        f"<h3>{title}</h3><p>{body}</p>{hint_html}</div>",
        unsafe_allow_html=True,
    )


def pill(text: str, kind: str = "info") -> str:
    return f'<span class="sb-pill {kind}">{text}</span>'


def difficulty_pill(level: str) -> str:
    level = (level or "").lower()
    return pill(level.title() if level else "Medium",
                level if level in ("easy", "medium", "hard") else "info")


def file_type_pill(file_type: str) -> str:
    """Small file-type chip for document rows."""
    ft = (file_type or "text").lower()
    kind = "rose" if ft in ("docx", "text") else "info"
    return pill((ft or "text").upper(), kind)


def toast(message: str, icon: str = "✓") -> None:
    """Success toast, guarded for environments without st.toast."""
    try:
        st.toast(message, icon=icon)
    except Exception:  # pragma: no cover
        st.success(message)


def confirm_delete(button_label: str, confirm_label: str, key: str) -> bool:
    """Two-step delete confirmation stored in session state."""
    if st.session_state.get(key):
        c1, c2 = st.columns([1, 1])
        if c2.button("✓ " + confirm_label, key=key + "_confirm",
                     type="primary"):
            st.session_state[key] = False
            return True
        if c1.button("Cancel", key=key + "_cancel"):
            st.session_state[key] = False
            st.rerun()
        return False
    if st.button(button_label, key=key):
        st.session_state[key] = True
        st.rerun()
    return False


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def fmt_ts(ts: Optional[str], with_time: bool = True) -> str:
    if not ts:
        return "—"
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(ts, fmt)
            return dt.strftime("%b %d, %Y %H:%M" if with_time else "%b %d, %Y")
        except ValueError:
            continue
    return str(ts)


def fmt_day(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    today = date.today()
    delta = (d - today).days
    rel = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(delta, d.strftime("%a"))
    return f"{d.strftime('%b %d')} · {rel}"


def greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def file_size_str(size: int) -> str:
    if size <= 0:
        return "—"
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    return f"{size / (1024 * 1024 * 1024):.2f} GB"


# ---------------------------------------------------------------------------
# Reusable widgets
# ---------------------------------------------------------------------------
def require_api_key() -> bool:
    """Show setup instructions and return False when no key is configured."""
    from services import ai_service

    state = ai_service.status()
    if state["configured"]:
        return True
    st.error("AI features need an API key — nothing is faked while it's missing.")
    st.markdown(config.SETUP_INSTRUCTIONS)
    return False


def document_picker(key_prefix: str = "doc", include_all: bool = False,
                    only_ready: bool = True) -> Optional[int]:
    """Shared document selector. Returns a document id or None."""
    docs = db.list_documents(sort="recent")
    if only_ready:
        docs = [d for d in docs if d["status"] == "ready"]
    if not docs:
        empty_state(
            "📚", "No study material yet",
            "Upload a PDF, DOCX or TXT file (or paste your notes) to unlock "
            "summaries, flashcards, quizzes, Q&A and revision plans.",
            "Start in the Study Library from the sidebar.",
        )
        return None
    options = {f"{d['title']}  ·  {fmt_ts(d['created_at'], with_time=False)}": d["id"]
               for d in docs}
    labels = list(options.keys())
    if include_all:
        labels = ["All documents"] + labels
    # Default to the first real document: index=None would make selectbox
    # return None until the user picks, and options[None] raised KeyError on a
    # fresh session whenever documents existed. With include_all, slot 0 is
    # "All documents" (which returns None → st.stop()), so default past it.
    index = 1 if include_all else 0
    last_id = st.session_state.get("last_doc_id")
    if last_id in options.values():
        index = labels.index(
            next(k for k, v in options.items() if v == last_id)
        )
        if include_all:
            index += 1
    label = st.selectbox("Study document", labels, index=index,
                         key=f"{key_prefix}_select")
    if include_all and label == "All documents":
        return None
    return options[label]


def activity_dataframe(days: int = 14) -> pd.DataFrame:
    """Study-activity series built from real DB records (docs/summaries/decks/quizzes)."""
    stats = db.dashboard_stats()
    counts: dict[str, int] = {}
    for row in stats["activity"]:
        counts[row["day"]] = counts.get(row["day"], 0) + row["count"]
    today = date.today()
    idx = [(today - pd.Timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    frame = pd.DataFrame(
        {
            "Date": [datetime.strptime(d, "%Y-%m-%d").strftime("%b %d") for d in idx],
            "Items created": [counts.get(d, 0) for d in idx],
        }
    )
    return frame


def search_all(query: str, limit: int = 5) -> dict:
    """Search real saved content across documents, summaries, decks and quizzes."""
    query = (query or "").strip()
    if not query:
        return {}
    return {
        "documents": db.list_documents(search=query)[:limit],
        "summaries": db.list_summaries(search=query)[:limit],
        "decks": db.list_decks(search=query)[:limit],
        "quizzes": db.list_quizzes(search=query)[:limit],
    }


def init_session_defaults() -> None:
    ss = st.session_state
    ss.setdefault("dark_mode", True)   # midnight Temple Night theme by default
    # Keep the sidebar toggle and the Settings radio on the same truth:
    # reconcile the toggle's widget key BEFORE it renders this run.
    if ss.get("dark_mode_toggle") is not None and (
        bool(ss["dark_mode_toggle"]) != bool(ss["dark_mode"])
    ):
        ss["dark_mode_toggle"] = bool(ss["dark_mode"])
    ss.setdefault("flashcard_index", 0)
