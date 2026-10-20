"""StudyBloom AI — Overview dashboard.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from datetime import datetime, timedelta

import streamlit as st

import config
import database as db
from services import flashcard_service
from utils import helpers as h

st.set_page_config(
    page_title="StudyBloom AI",
    page_icon="✿",
    layout="wide",
    initial_sidebar_state="expanded",
)

db.init_db()
h.init_session_defaults()
h.apply_theme()

# ---------------------------------------------------------------------------
# Welcome screen — immersive Temple Night scene (ThreeUI, MIT)
# ---------------------------------------------------------------------------
entered = bool(st.session_state.get("entered")) or (
    st.query_params.get("entered") == "1"
)

if not entered:
    # Full-bleed scene: kill all Streamlit chrome AND its layout space, drop
    # every container constraint, and pin the component iframe to the exact
    # viewport. The iframe's own height negotiation would otherwise settle at
    # a small fixed height (window.innerHeight inside an iframe measures the
    # iframe, not the page) — which is what created the boxed appearance.
    st.markdown(
        """
<style>
  /* SB_WELCOME_CHROME — full-bleed Temple Night welcome markers */
  /* 1 · remove chrome entirely (display:none — not visibility — so it
         occupies no layout space) */
  header[data-testid="stHeader"], #MainMenu, footer { display: none !important; }

  /* 2 · full-height chain with no scrollbars */
  html, body, #root, .stApp, [data-testid="stAppViewContainer"] {
    height: 100% !important; width: 100% !important;
    overflow: hidden !important; margin: 0 !important; padding: 0 !important;
    background: #0B0C13 !important;
  }

  /* 3 · zero every wrapper that could inset or shrink the scene */
  [data-testid="stAppViewContainer"] .main { padding: 0 !important; margin: 0 !important; }
  .block-container, [data-testid="stBlockContainer"] {
    padding: 0 !important; margin: 0 !important;
    max-width: 100% !important; width: 100% !important;
  }
  [data-testid="stElementContainer"],
  [data-testid="stVerticalBlock"] > * { margin: 0 !important; padding: 0 !important; }

  /* 4 · the welcome component is the only iframe on this page: pin it
         edge-to-edge, fixed to the viewport, behind all content */
  .block-container iframe {
    position: fixed !important; inset: 0 !important;
    width: 100vw !important; height: 100vh !important;
    border: 0 !important; margin: 0 !important; padding: 0 !important;
    z-index: 0;
  }
</style>
""",
        unsafe_allow_html=True,
    )
    choice = h.welcome_component()
    if choice in ("enter", "explore"):
        st.session_state["entered"] = True
        st.query_params["entered"] = "1"   # URL reflects state; no reload
        if choice == "enter":
            st.rerun()
        h.goto("pages/1_Study_Library.py")
    st.stop()

h.sidebar()

stats = db.dashboard_stats()
has_docs = stats["documents"] > 0


# ---------------------------------------------------------------------------
# Real trend helpers (computed from saved records only)
# ---------------------------------------------------------------------------
def _within_days(created_at: str, days: int) -> bool:
    try:
        created = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return False
    return created >= datetime.now() - timedelta(days=days)


docs_this_week = sum(1 for d in db.list_documents() if _within_days(d["created_at"], 7))
attempts = db.list_attempts(limit=50)
attempts_this_week = sum(
    1 for a in attempts if _within_days(a.get("submitted_at", ""), 7)
)

score_delta = ""
if len(attempts) >= 2:
    latest = float(attempts[0]["percentage"])
    earlier = [float(a["percentage"]) for a in attempts[1:]]
    earlier_avg = sum(earlier) / len(earlier)
    diff = round(latest - earlier_avg)
    if diff > 0:
        score_delta = f"+{diff} pts on your last quiz"
    elif diff < 0:
        score_delta = f"{diff} pts on your last quiz"


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
h.page_header(
    title="Your learning, in focus.",
    subtitle=(
        "Pick up where you left off and make your next study session count. "
        if has_docs
        else "Your study workspace is ready — start by adding your first document."
    ),
    eyebrow=f"{h.greeting()} · {datetime.now().strftime('%A, %B %d')}",
    icon="✿",
)

st.markdown(
    """
<style>
[data-testid="stSidebar"] .sb-brand { position: sticky; top: 0; }
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Search — real queries across saved content
# ---------------------------------------------------------------------------
with st.container():
    search_q = st.text_input(
        "Search",
        placeholder="Search your study space — documents, summaries, decks, quizzes…",
        key="global_search",
        label_visibility="collapsed",
    )
if search_q and search_q.strip():
    results = h.search_all(search_q.strip())
    total = sum(len(v) for v in results.values())
    if total == 0:
        h.empty_state(
            "🔍", "No matches",
            f"Nothing in your study space matches “{search_q.strip()}” yet.",
            "Try a different keyword, or upload new material.",
        )
    else:
        h.section(f"Search results — {total} match(es)")
        for doc in results["documents"]:
            h.card(
                f'{h.file_type_pill(doc["file_type"])} <b>{doc["title"]}</b>  '
                f'<span style="color:var(--text-2);font-size:.78rem">Document · '
                f"{h.fmt_ts(doc['created_at'], with_time=False)}</span>"
            )
        for s in results["summaries"]:
            h.card(
                f'{h.pill(s["style"], "info")} <b>{s["document_title"] or "Summary"}</b>  '
                f'<span style="color:var(--text-2);font-size:.78rem">Summary · '
                f"{h.fmt_ts(s['created_at'], with_time=False)}</span>"
            )
        for deck in results["decks"]:
            h.card(
                f'{h.pill(f"{deck['card_count']} cards", "rose")} <b>{deck["title"]}</b>  '
                f'<span style="color:var(--text-2);font-size:.78rem">Flashcard deck</span>'
            )
        for quiz in results["quizzes"]:
            h.card(
                f'{h.pill("Quiz", "info")} <b>{quiz["title"]}</b>  '
                f'<span style="color:var(--text-2);font-size:.78rem">Practice quiz</span>'
            )
    st.write("")


# ---------------------------------------------------------------------------
# Statistics strip — compact, directly under the header for fast scanning
# ---------------------------------------------------------------------------
h.section("Your study space at a glance")
m1, m2, m3, m4 = st.columns(4, gap="medium")
avg = stats["average_score"]
avg_str = f"{avg:.0f}%" if avg is not None else "—"
h.metric_card(
    m1, str(stats["documents"]), "Documents in library", ":material/library_books:",
    delta=f"+{docs_this_week} this week" if docs_this_week else "",
)
h.metric_card(
    m2, str(stats["cards"]), "Flashcards created", ":material/style:",
    delta=f"across {stats['decks']} deck(s)" if stats["decks"] else "",
    rose=True,
)
h.metric_card(
    m3, str(stats["quizzes_completed"]), "Quizzes completed", ":material/quiz:",
    delta=f"+{attempts_this_week} attempt(s) this week" if attempts_this_week else "",
)
h.metric_card(
    m4, avg_str, "Average quiz score", ":material/leaderboard:",
    delta=score_delta, rose=True,
)
st.write("")


# ---------------------------------------------------------------------------
# Prominent upload area
# ---------------------------------------------------------------------------
up = st.columns([4, 1.3], gap="small", vertical_alignment="center")
with up[0]:
    st.markdown(
        '<div class="sb-upload-banner">'
        '<div class="ico"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="M12 16V4m0 0 4.2 4.2M12 4 7.8 8.2"/>'
        '<path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg></div>'
        '<div><div class="t">Add study material</div>'
        '<div class="d">Drop in a PDF, DOCX or TXT file — or paste your notes. '
        "Everything stays in your local SQLite database.</div></div></div>",
        unsafe_allow_html=True,
    )
with up[1]:
    if st.button("Upload material", type="primary", use_container_width=True):
        h.goto("pages/1_Study_Library.py")
st.write("")

# ---------------------------------------------------------------------------
# Quick actions
# ---------------------------------------------------------------------------
h.section("Quick actions")
qa = st.columns(4, gap="medium")
h.action_card(
    qa[0], ":material/forum:", "Ask your notes",
    "Grounded answers with sources, drawn only from your own material.",
    "pages/5_Ask_Your_Notes.py", cta="Ask",
)
h.action_card(
    qa[1], ":material/auto_stories:", "Generate a summary",
    "Structured, exam-ready notes grounded in your document.",
    "pages/2_AI_Summaries.py", cta="Summarize", rose=True,
)
h.action_card(
    qa[2], ":material/style:", "Create flashcards",
    "Turn any document into a spaced-recall deck.",
    "pages/3_Flashcards.py", cta="Create",
)
h.action_card(
    qa[3], ":material/quiz:", "Start a practice quiz",
    "Auto-graded questions written from your own notes.",
    "pages/4_Practice_Quizzes.py", cta="Start", rose=True,
)
st.write("")


# ---------------------------------------------------------------------------
# Onboarding state for empty databases
# ---------------------------------------------------------------------------
if not has_docs:
    h.section("Get started")
    col = st.columns([1])[0]
    h.empty_state(
        "🌱", "Welcome to StudyBloom AI",
        "Add a PDF, DOCX or TXT file — or paste your notes — to unlock "
        "summaries, flashcards, auto-graded quizzes, grounded Q&A and a "
        "personal revision schedule. Everything stays in your local SQLite "
        "database.",
    )
    if col.button("Upload your first document", type="primary",
                  use_container_width=True):
        h.goto("pages/1_Study_Library.py")
    st.caption(
        "Every number on this dashboard is calculated from your saved records — "
        "nothing here is sampled or fabricated."
    )
    st.stop()


# ---------------------------------------------------------------------------
# Main content — two balanced columns
# ---------------------------------------------------------------------------
left, right = st.columns([1.25, 1], gap="large")

with left:
    h.section("Continue studying")
    for doc in stats["recent_documents"][:4]:
        row = st.columns([4.6, 1])
        with row[0]:
            st.markdown(
                f'<div class="sb-row">'
                f'<div class="ftype">{(doc["file_type"] or "TXT")[:4].upper()}</div>'
                f'<div class="main"><div class="t">{doc["title"]}</div>'
                f'<div class="m">{doc["word_count"]:,} words · '
                f"added {h.fmt_ts(doc['created_at'], with_time=False)}</div>"
                f"</div></div>",
                unsafe_allow_html=True,
            )
        with row[1]:
            if st.button("Open", key=f"open_doc_{doc['id']}",
                         use_container_width=True):
                st.session_state["last_doc_id"] = doc["id"]
                h.goto("pages/1_Study_Library.py")
    h.page_link("pages/1_Study_Library.py", label="View all documents →")
    st.write("")

    h.section("Recent summaries")
    if stats["recent_summaries"]:
        for s in stats["recent_summaries"][:3]:
            h.card(
                f'{h.pill(s["style"], "info")} <b>{s["document_title"] or "Document"}</b>'
                f'<br><span style="color:var(--text-2);font-size:.78rem">'
                f"{h.fmt_ts(s['created_at'])}</span>"
            )
        h.page_link("pages/2_AI_Summaries.py", label="Open saved summaries →")
    else:
        st.caption(
            "No summaries yet — generate one from the AI Summaries page."
        )


with right:
    h.section("Upcoming revision")
    upcoming = db.upcoming_tasks(days=14, limit=5)
    if upcoming:
        items = "".join(
            f'<div class="sb-tl-item">'
            f'<div class="when">{h.fmt_day(task["due_date"])}</div>'
            f'<div class="what">{task["title"]}</div>'
            f'<div style="font-size:.74rem;color:#777482;margin-top:.15rem">'
            f'Plan: {task["plan_title"]} · {task["minutes"]} min</div></div>'
            for task in upcoming
        )
        st.markdown(f'<div class="sb-timeline">{items}</div>',
                    unsafe_allow_html=True)
        h.page_link("pages/6_Revision_Planner.py", label="Open revision planner →")
    elif stats["plans"]:
        st.caption("All planned sessions are done — great work.")
    else:
        st.caption(
            "No revision plan yet. Build one from the Revision Planner page."
        )
    st.write("")

    h.section("Quiz performance")
    if stats["recent_attempts"]:
        for a in stats["recent_attempts"][:4]:
            pct = a["percentage"] / 100
            kind = "green" if a["percentage"] >= 70 else (
                "rose" if a["percentage"] < 50 else ""
            )
            h.bar(pct, label=a["quiz_title"],
                  right=f"{a['percentage']:.0f}% · "
                        f"{h.fmt_ts(a['submitted_at'], with_time=False)}",
                  kind=kind)
        h.page_link("pages/4_Practice_Quizzes.py", label="See all attempts →")
    else:
        st.caption("No quizzes completed yet — your scores will appear here.")

st.write("")

# ---------------------------------------------------------------------------
# Activity + progress
# ---------------------------------------------------------------------------
lower_left, lower_right = st.columns([1.25, 1], gap="large")

with lower_left:
    h.section("Study activity — last 14 days")
    frame = h.activity_dataframe(14)
    total_created = int(frame["Items created"].sum())
    if total_created:
        st.bar_chart(frame.set_index("Date"), height=210, color="#8274B8")
        st.caption(
            f"{total_created} items created (documents, summaries, decks & "
            "quizzes) over the last 14 days."
        )
    else:
        st.caption("No new study items were created in the last 14 days.")

with lower_right:
    h.section("Progress")
    total_tasks = stats["tasks_total"]
    done_tasks = stats["tasks_done"]
    h.bar(
        (done_tasks / total_tasks) if total_tasks else 0.0,
        label="Revision tasks completed",
        right=f"{done_tasks}/{total_tasks}" if total_tasks else "—",
    )
    card_stats = flashcard_service.review_stats()
    h.bar(
        card_stats["pct_known"] / 100,
        label="Flashcards mastered",
        right=(f"{card_stats['known']}/{card_stats['total']}"
               if card_stats["total"] else "—"),
        kind="rose",
    )
    if stats["weak_quizzes"]:
        h.section("Topics to strengthen")
        st.caption("Quizzes with the most incorrect answers — worth another pass:")
        for w in stats["weak_quizzes"][:3]:
            doc = w["document_title"] or "Unknown document"
            st.markdown(
                f'{h.pill(f"{w["wrong"]} wrong", "hard")} '
                f"**{w['quiz_title']}** — {doc}",
                unsafe_allow_html=True,
            )

st.write("")
st.caption(
    f"All numbers on this dashboard are calculated from your saved records in "
    f"SQLite ({config.get_db_path().name})."
)
