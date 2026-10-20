"""Smart Revision Planner — AI topic extraction + deterministic scheduling."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd
import streamlit as st

import database as db
from services import ai_service, planner_service
from utils import helpers as h
from utils.validators import DIFFICULTIES  # noqa: F401  (kept for future use)

st.set_page_config(page_title="Revision Planner · StudyBloom AI", page_icon="🕐", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()

h.sidebar()

h.page_header(
    title="Revision Planner",
    eyebrow="AI Tools",
    icon=":material/calendar_month:",
    subtitle=(
        "A realistic countdown schedule: study sessions, spaced flashcard reviews, "
        "practice quizzes, checkpoints and a final review — fitted to your calendar."
    ),
)

create_tab, plans_tab = st.tabs(["🗓 Create a plan", "✅ My plans"])

with create_tab:
    doc_id = h.document_picker("plan")
    if doc_id is None:
        st.stop()

    c1, c2, c3 = st.columns([1.2, 1, 1])
    exam_date = c1.date_input(
        "Exam / target date", value=date.today() + timedelta(days=14),
        min_value=date.today() + timedelta(days=1),
        help="The last day you want everything finished by.",
    )
    minutes = c2.number_input("Study time per day (min)", 15, 480, 60, step=15)
    confidence = c3.selectbox(
        "Current confidence",
        ["low", "ok", "high"],
        index=1,
        format_func=lambda c: planner_service.CONFIDENCE_LEVELS[c].split(" — ")[0],
    )

    # Step 1 — extract topics
    if "plan_topics" not in st.session_state or st.session_state.get("plan_topics_doc") != doc_id:
        if st.button("1️⃣ Extract topics with AI", type="primary"):
            if not h.require_api_key():
                st.stop()
            try:
                with st.spinner("Reading the document and splitting it into topics…"):
                    data = planner_service.extract_topics(doc_id, confidence)
                st.session_state["plan_topics"] = data["topics"]
                st.session_state["plan_topics_doc"] = doc_id
                st.rerun()
            except ai_service.AIServiceError as exc:
                st.error(f"AI request failed: {exc}")
            except ValueError as exc:
                st.error(str(exc))

    topics = st.session_state.get("plan_topics") or []
    if topics:
        h.section("2️⃣ Choose your priorities")
        priority_choice = st.multiselect(
            "Topics to prioritise (leave all selected to use the AI's own weighting)",
            [t["title"] for t in topics],
            default=[t["title"] for t in topics if t["priority"] == "high"] or
                    [t["title"] for t in topics[:3]],
        )
        topic_preview = pd.DataFrame(topics)
        topic_preview.columns = ["Topic", "AI priority", "Suggested sessions"]
        st.dataframe(topic_preview, use_container_width=True, hide_index=True)

        focus_note = st.text_input(
            "Anything specific to focus on?", placeholder="e.g. past-paper questions"
        )

        if st.button("Create revision plan", type="primary"):
            # Reprioritise around the student's chosen focus
            for t in topics:
                if t["title"] in priority_choice:
                    t["priority"] = "high"
            try:
                source_doc = db.get_document(doc_id)
                source_title = source_doc["title"] if source_doc else "Revision"
                target_date = exam_date if isinstance(exam_date, date) else exam_date[0]
                with st.spinner("Laying out your schedule…"):
                    result = planner_service.create_plan(
                        document_id=doc_id,
                        title=f"{source_title} — until {target_date.isoformat()}",
                        exam_date=target_date,
                        minutes_per_day=int(minutes),
                        confidence=confidence,
                        priorities=priority_choice,
                        topics=topics,
                    )
                st.session_state["active_plan"] = result["plan"]["id"]
                st.session_state.pop("plan_topics", None)
                st.success(
                    f"Plan created with {len(result['tasks'])} scheduled tasks. "
                    "Open **My plans** to work through it."
                )
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except ai_service.AIServiceError as exc:
                st.error(f"AI request failed: {exc}")
        if focus_note:
            st.caption(f"Focus note: *{focus_note}*")

with plans_tab:
    plans = db.list_plans()
    if not plans:
        h.empty_state(
            "🕐", "No revision plans yet",
            "Create a plan from the other tab — you'll get dated tasks for studying, "
            "flashcards, quizzes, checkpoints and a final review.",
        )
        st.stop()

    options = {}
    for p in plans:
        key = (
            f"{p['title']} — {p['done_count']}/{p['task_count']} done "
            f"(until {p['exam_date']})"
        )
        options[key] = p["id"]
    active = st.session_state.get("active_plan")
    default_idx = list(options.values()).index(active) if active in options.values() else 0
    chosen = st.selectbox("Plan", list(options.keys()), index=default_idx)
    plan_id = options[chosen]
    st.session_state["active_plan"] = plan_id

    plan = db.get_plan(plan_id)
    tasks = db.list_tasks(plan_id)
    prog = planner_service.progress(plan_id)

    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Tasks", prog["total"])
    p2.metric("Completed", prog["done"])
    p3.metric("Exam date", plan["exam_date"])
    p4.metric("Minutes/day", plan["minutes_per_day"])
    st.progress(prog["pct"] / 100, text=f"Overall progress: {prog['pct']:.0f}%")

    if plan.get("priorities"):
        st.caption("Priorities: " + ", ".join(plan["priorities"]))

    # Weak-area signals from real performance (no fabrication)
    weak = db.weak_topics(document_id=plan.get("document_id"))
    if weak:
        st.info("Quiz history suggests extra attention on: " + ", ".join(weak))
    elif plan.get("document_id"):
        no_quiz = not db.list_attempts(document_id=plan["document_id"])
        if no_quiz:
            st.caption(
                "No graded quiz attempts for this document yet — the plan includes a "
                "practice-quiz session so real data can be collected."
            )

    h.section("Schedule")
    by_date: dict[str, list[dict]] = {}
    for t in tasks:
        by_date.setdefault(t["due_date"], []).append(t)

    type_icon = {
        "study": "📘", "flashcards": "🃏", "quiz": "🎯",
        "checkpoint": "🧭", "final_review": "🏁", "adaptive": "💡",
    }
    today_iso = date.today().isoformat()

    for day in sorted(by_date):
        day_tasks = by_date[day]
        done_in_day = sum(1 for t in day_tasks if t["status"] == "done")
        st.markdown(
            f"**{h.fmt_day(day)}** {h.pill(f'{done_in_day}/{len(day_tasks)}', 'info')}",
            unsafe_allow_html=True,
        )
        for t in day_tasks:
            icon = type_icon.get(t["task_type"], "📘")
            done = t["status"] == "done"
            row = st.columns([0.5, 5, 1.4, 1.6, 1.2])
            with row[0]:
                changed = st.checkbox(
                    "✓", value=done, key=f"task_{t['id']}",
                    label_visibility="collapsed",
                )
            with row[1]:
                style = "text-decoration:line-through;opacity:.55" if done else ""
                st.markdown(
                    f"<span style='{style}'>{icon} {t['title']}</span>",
                    unsafe_allow_html=True,
                )
            with row[2]:
                st.caption(f"{t['minutes']} min")
            with row[3]:
                if t["task_type"] != "adaptive":
                    st.caption(t["task_type"].replace("_", " "))
            with row[4]:
                if changed != done:
                    db.set_task_status(t["id"], "done" if changed else "pending")
                    st.rerun()

        if day < today_iso and done_in_day < len(day_tasks):
            st.caption("⚠️ Overdue — reschedule by editing below or mark as done.")

    # Editing tasks
    with st.expander("✏️ Edit a task"):
        if tasks:
            e1, e2, e3, e4 = st.columns([3, 1.4, 1.4, 1])
            task_map = {f"#{t['id']} {t['title'][:40]}": t for t in tasks}
            pick = e1.selectbox("Task", list(task_map.keys()))
            task = task_map[pick]
            new_title = e2.text_input("Title", value=task["title"])
            new_date = e3.date_input(
                "Due date", value=date.fromisoformat(task["due_date"])
            )
            if e4.button("Save"):
                db.update_task(task["id"], title=new_title.strip(),
                               due_date=new_date.isoformat())
                st.success("Task updated.")
                st.rerun()
        else:
            st.caption("This plan has no tasks.")

    d1, d2, d3 = st.columns([1, 1, 1])
    if d2.button("Delete this plan"):
        if h.confirm_delete("", "Yes, delete this plan", f"del_plan_{plan_id}"):
            db.delete_plan(plan_id)
            st.session_state.pop("active_plan", None)
            st.success("Plan deleted.")
            st.rerun()

h.page_link("app.py", label="← Back to dashboard")