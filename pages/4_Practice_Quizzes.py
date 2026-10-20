"""Practice Quizzes — generate from documents, take attempts, review analytics."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd
import streamlit as st

import database as db
from services import ai_service, quiz_service
from utils import helpers as h
from utils.validators import DIFFICULTIES

st.set_page_config(page_title="Practice Quizzes · StudyBloom AI", page_icon="🎯", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()

h.sidebar()

h.page_header(
    title="Practice Quizzes",
    eyebrow="Workspace",
    icon=":material/quiz:",
    subtitle=(
        "Auto-graded quizzes written from your own notes — nothing is revealed until "
        "you submit."
    ),
)

gen_tab, take_tab, hist_tab = st.tabs(["✨ Generate", "📝 Take a quiz", "📈 Performance"])

with gen_tab:
    doc_id = h.document_picker("quiz")
    if doc_id is None:
        st.stop()

    g1, g2 = st.columns([1, 1])
    count = g1.slider("Number of questions", 3, 25, 6)
    difficulty = g2.selectbox("Difficulty", DIFFICULTIES, index=1)

    st.markdown("**Question types**")
    t1, t2, t3 = st.columns(3)
    use_mcq = t1.checkbox("Multiple choice", value=True)
    use_tf = t2.checkbox("True / False", value=True)
    use_short = t3.checkbox("Short answer", value=False,
                            help="Graded leniently against the model's answer key.")
    types = [t for t, on in (("mcq", use_mcq), ("tf", use_tf), ("short", use_short)) if on]
    if not types:
        st.warning("Pick at least one question type.")

    if st.button("Generate quiz", type="primary", disabled=not types):
        if not h.require_api_key():
            st.stop()
        try:
            with st.spinner("Writing questions from your document…"):
                result = quiz_service.generate(
                    doc_id, count=count, difficulty=difficulty, types=types
                )
            st.session_state["active_quiz"] = result["quiz"]["id"]
            st.session_state.pop("quiz_results", None)
            st.success(
                f"Created “{result['quiz']['title']}” with "
                f"{len(result['questions'])} validated questions."
            )
            st.rerun()
        except ai_service.MissingAPIKeyError as exc:
            st.error(str(exc))
            h.require_api_key()
        except ai_service.AIServiceError as exc:
            st.error(f"AI request failed: {exc}")
        except ValueError as exc:
            st.error(str(exc))

    quizzes = db.list_quizzes()
    if quizzes:
        st.write("")
        h.section("Existing quizzes")
        for q in quizzes:
            meta = (
                f"{q['title']} — {q['question_count']} questions · {q['difficulty']} · "
                f"{q['attempt_count']} attempt(s) · "
                f"{h.fmt_ts(q['created_at'], with_time=False)}"
            )
            if st.button(meta, key=f"pick_quiz_{q['id']}", use_container_width=True):
                st.session_state["active_quiz"] = q["id"]
                st.session_state.pop("quiz_results", None)

with take_tab:
    quizzes = db.list_quizzes()
    if not quizzes:
        h.empty_state(
            "🎯", "No quizzes yet",
            "Generate a quiz from the Generate tab first — questions come from "
            "your uploaded study material.",
        )
        st.stop()

    options = {f"{q['title']} · {q['question_count']} questions": q["id"] for q in quizzes}
    active = st.session_state.get("active_quiz")
    default_index = list(options.values()).index(active) if active in options.values() else 0
    chosen = st.selectbox("Quiz", list(options.keys()), index=default_index)
    quiz_id = options[chosen]
    quiz = db.get_quiz(quiz_id)
    questions = db.list_questions(quiz_id)
    results = st.session_state.get("quiz_results")

    st.caption(
        f"Document: **{quiz.get('document_title') or 'Unknown'}** · "
        f"difficulty {quiz['difficulty']} · your attempts: {quiz['attempt_count']}"
    )

    if results and results.get("quiz_id") == quiz_id:
        # ------------------------------------------------------------------
        # Result view (after submission)
        # ------------------------------------------------------------------
        att = results["attempt"]
        emoji = "🎉" if results["percentage"] >= 80 else ("🙂" if results["percentage"] >= 50 else "📚")
        st.success(
            f"{emoji} Scored **{results['score']}/{results['total']} "
            f"({results['percentage']:.0f}%)** — saved to your history."
        )
        h.section("Review — answers & explanations")
        for i, res in enumerate(results["results"], 1):
            q = res["question"]
            mark = "✅" if res["is_correct"] else "❌"
            qtype = quiz_service.TYPE_LABELS.get(q["question_type"], q["question_type"])
            with st.expander(f"{mark} Q{i}. {q['question']}  ({qtype})",
                             expanded=not res["is_correct"]):
                if q["question_type"] in ("mcq", "tf"):
                    chosen_idx = None
                    ua = res["user_answer"]
                    if ua not in (None, ""):
                        try:
                            chosen_idx = int(ua)
                        except ValueError:
                            chosen_idx = None
                    for idx, opt in enumerate(q["options"]):
                        if idx == q["answer_index"]:
                            st.markdown(f"**✔ {opt}** *(correct)*")
                        elif idx == chosen_idx:
                            st.markdown(f"✘ ~~{opt}~~ *(your answer)*")
                        else:
                            st.markdown(f"  {opt}")
                else:
                    st.markdown(f"**Correct answer:** {q['short_answer']}")
                    st.markdown(f"**Your answer:** {res['user_answer'] or '(blank)'}")
                if q["explanation"]:
                    st.info(f"Why: {q['explanation']}")

        if st.button("Retake this quiz", type="primary"):
            st.session_state.pop("quiz_results", None)
            st.rerun()
        st.stop()

    # ------------------------------------------------------------------
    # Answering view — nothing graded/revealed until the form is submitted
    # ------------------------------------------------------------------
    if not questions:
        st.warning("This quiz has no questions.")
        st.stop()

    st.markdown(f"**{len(questions)} questions** — answer everything, then submit.")
    answer_map: dict[int, str] = {}

    with st.form("quiz_form"):
        for i, q in enumerate(questions, 1):
            label = f"Q{i}. {q['question']}"
            qtype = q["question_type"]
            if qtype == "mcq":
                choice = st.radio(
                    label, q["options"], key=f"q_{q['id']}", index=None
                )
                answer_map[q["id"]] = (
                    "" if choice is None else str(q["options"].index(choice))
                )
            elif qtype == "tf":
                choice = st.radio(label, ["True", "False"], key=f"q_{q['id']}", index=None)
                answer_map[q["id"]] = "" if choice is None else str(
                    ["True", "False"].index(choice)
                )
            else:
                answer_map[q["id"]] = st.text_input(
                    label, key=f"q_{q['id']}",
                    placeholder="Type your answer in your own words…",
                )
            st.markdown("---")

        unanswered = [k for k, v in answer_map.items() if v in ("", None)]
        submitted = st.form_submit_button(
            "✅ Submit answers", type="primary",
            disabled=bool(unanswered),
        )
        if unanswered:
            st.caption(f"{len(unanswered)} question(s) still unanswered.")

    if submitted:
        attempt_id = db.start_attempt(quiz_id)
        graded = quiz_service.grade_attempt(attempt_id, answer_map)
        st.session_state["quiz_results"] = {
            "quiz_id": quiz_id,
            "attempt": {
                **(graded["attempt"] or {}),
                "quiz_id": quiz_id,
                "started_at": (graded["attempt"] or {}).get("started_at"),
                "submitted_at": (graded["attempt"] or {}).get("submitted_at"),
            },
            "score": graded["score"],
            "total": graded["total"],
            "percentage": graded["percentage"],
            "results": graded["results"],
        }
        st.rerun()

with hist_tab:
    perf = quiz_service.performance_summary()
    if not perf["has_data"]:
        h.empty_state(
            "📈", "No attempts yet",
            "Take a quiz and your scores, averages and weak topics will appear here. "
            "Nothing on this page is simulated — every number comes from graded attempts.",
        )
        st.stop()

    m1, m2, m3 = st.columns(3)
    m1.metric("Attempts", len(perf["attempts"]))
    m2.metric("Average score", f"{perf['average']:.0f}%")
    m3.metric("Best score", f"{perf['best']:.0f}%")

    if perf["by_quiz"]:
        h.section("By quiz")
        df = pd.DataFrame(
            [
                {
                    "Quiz": b["quiz_title"],
                    "Document": b.get("document_title") or "Unknown",
                    "Attempts": b["attempts"],
                    "Average %": b["average"],
                    "Best %": b["best"],
                }
                for b in perf["by_quiz"]
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)

        chart_df = df.set_index("Quiz")[["Average %", "Best %"]]
        st.bar_chart(chart_df, height=260)

    if perf["weak_topics"]:
        h.section("Topics to strengthen")
        st.caption("Keywords extracted from questions you answered incorrectly (real attempts):")
        st.markdown(" ".join(h.pill(t, "hard") for t in perf["weak_topics"]),
                    unsafe_allow_html=True)

    h.section("Attempt history")
    rows = [
        {
            "Quiz": a["quiz_title"],
            "Document": a.get("document_title") or "Unknown",
            "Score": f"{a['score']}/{a['total']}",
            "Percent": a["percentage"],
            "When": h.fmt_ts(a["submitted_at"]),
        }
        for a in perf["attempts"]
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

h.page_link("app.py", label="← Back to dashboard")