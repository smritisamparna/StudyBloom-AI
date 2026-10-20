"""Smart revision planner: topic extraction (LLM) + deterministic scheduling."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import config
import database as db
from services import ai_service
from utils.validators import validate_plan

CONFIDENCE_LEVELS = {
    "low": "Struggling — needs lots of revisits",
    "ok": "Some confidence — steady review works",
    "high": "Confident — mainly needs active recall",
}


def system_prompt() -> str:
    return (
        "You are StudyBloom AI, a study planner. Analyse the study material and "
        "break it into revision topics.\n"
        "Rules:\n"
        "- Only use topics that appear in the material.\n"
        "- Assign priority 'high' to the hardest/most important topics, "
        "'medium' to the rest, 'low' to minor ones.\n"
        "- Suggested_sessions is how many study sessions that topic deserves "
        "given the student's confidence (1-10).\n"
        "Return strictly one JSON object:\n"
        "{\"topics\": [{\"title\": string, \"priority\": \"high|medium|low\", "
        "\"suggested_sessions\": int}], \"notes\": string}"
    )


def build_user_prompt(title: str, text: str, confidence: str, priorities: str) -> str:
    confidence_note = CONFIDENCE_LEVELS.get(confidence, confidence)
    return (
        f"Study material: \"{title}\"\n"
        f"My confidence with this material: {confidence_note}\n"
        f"My priority topics: {priorities or 'everything'}\n\n"
        "--- STUDY MATERIAL START ---\n"
        f"{ai_service.truncate_prompt(text, 10000)}\n"
        "--- STUDY MATERIAL END ---\n\n"
        "Extract the revision topics from this material."
    )


def extract_topics(document_id: int, confidence: str = "ok",
                   priorities: Optional[list[str]] = None) -> dict:
    doc = db.get_document(document_id)
    if not doc:
        raise ValueError("Document not found.")
    if not doc.get("text_content", "").strip():
        raise ValueError("This document has no extractable text.")
    data = ai_service.chat_json(
        system_prompt(),
        build_user_prompt(
            doc["title"], doc["text_content"], confidence, ", ".join(priorities or [])
        ),
        validator=validate_plan,
        temperature=0.3,
        max_tokens=2048,
    )
    data["document_title"] = doc["title"]
    return data


def _boost_from_history(doc_id: Optional[int], topics: list[dict]) -> list[str]:
    """Suggest extra attention using *real* quiz/flashcard results (no fabrication)."""
    notes: list[str] = []
    if doc_id is None:
        return notes
    perf = __import__("services.quiz_service", fromlist=["performance_summary"]).performance_summary(
        document_id=doc_id
    )
    if perf["has_data"] and perf["weak_topics"]:
        notes.append(
            "Quiz results show extra practice is needed on: "
            + ", ".join(perf["weak_topics"][:5]) + "."
        )
    elif not perf["has_data"]:
        notes.append(
            "No quiz attempts yet for this document — the plan includes a practice "
            "quiz so real performance data can be collected."
        )
    stats = __import__("services.flashcard_service", fromlist=["review_stats"]).review_stats()
    if stats["total"] and stats["review"]:
        notes.append(
            f"{stats['review']} flashcard(s) are marked 'Review again' — schedule extra "
            "card sessions."
        )
    return notes


def build_schedule(
    topics: list[dict],
    start: date,
    exam_date: date,
    minutes_per_day: int,
    include_history_notes: bool = True,
    document_id: Optional[int] = None,
) -> list[dict]:
    """Deterministically lay out tasks across the calendar.

    Includes study sessions, practice quizzes, flashcard reviews, checkpoints
    and a final review before the exam.
    """
    if exam_date < start:
        raise ValueError("Exam date must be on or after today.")
    if minutes_per_day < 15:
        raise ValueError("Please allow at least 15 minutes per day.")

    days = (exam_date - start).days + 1
    tasks: list[dict] = []

    def add(day_offset: int, title: str, task_type: str, topic: str, minutes: int) -> None:
        if day_offset >= days:
            return
        due = (start + timedelta(days=day_offset)).isoformat()
        tasks.append(
            {
                "title": title,
                "task_type": task_type,
                "topic": topic,
                "due_date": due,
                "minutes": max(10, min(minutes, minutes_per_day)),
            }
        )

    # Weight topics: high priority & more sessions first
    weights = {"high": 3, "medium": 2, "low": 1}
    ordered = sorted(
        enumerate(topics),
        key=lambda pair: (-weights.get(pair[1].get("priority", "medium"), 2),
                          -pair[1].get("suggested_sessions", 1), pair[0]),
    )

    # First-pass days: leave the last 2 days (or 20%) for final review.
    final_window = 2 if days >= 6 else max(1, days // 4)
    study_days = max(1, days - final_window)
    budget = study_days * minutes_per_day

    session_minutes = 40 if minutes_per_day >= 60 else 25
    plan: list[tuple[str, str, int]] = []  # (topic, kind) -> minutes
    for _, topic in ordered:
        sessions = max(1, min(int(topic.get("suggested_sessions", 1) or 1), 10))
        for i in range(sessions):
            kind = "plan" if i == 0 else "revise"
            plan.append((topic["title"], kind, session_minutes))

    # Trim to the time budget (low priority sessions go first)
    total = sum(m for _, _, m in plan)
    while total > budget and plan:
        _, _, m = plan.pop()
        total -= m

    # Lay the study sessions on consecutive days (2/day if the schedule is short)
    per_day = 1 if days > 10 else 2
    day_offset = 0
    used_today = 0
    for idx, (topic, kind, minutes) in enumerate(plan):
        if used_today >= per_day:
            day_offset += 1
            used_today = 0
        if day_offset >= study_days:
            break
        if kind == "plan":
            title = f"Study: {topic}"
        else:
            title = f"Review: {topic} (spaced repetition)"
        add(day_offset, title, "study", topic, minutes)
        used_today += 1

        # Insert a flashcard review every 3rd session if there are decks/cards
        if idx % 3 == 2:
            add(day_offset, "Flashcard review session", "flashcards",
                topic, min(20, minutes_per_day // 3))

    # Practice quiz once enough material has been covered
    quiz_day = max(1, study_days // 2)
    add(quiz_day, "Practice quiz session", "quiz", "", max(20, minutes_per_day // 2))

    # Revision checkpoint 75% through
    checkpoint_day = max(quiz_day + 1, int(study_days * 0.75))
    add(checkpoint_day, "Revision checkpoint — self-test weak areas", "checkpoint",
        "", max(20, minutes_per_day // 2))

    # Daily short recaps for low-confidence long runs
    # Final review block before the exam
    for offset, label in (
        (days - final_window, "Final review: full sweep of key takeaways"),
        (days - 1, "Final review: practice questions + formula/definition recall"),
        (days - 1, "Day-before review: light pass, no new material"),
    ):
        add(offset, label, "final_review", "", min(minutes_per_day, 45))

    tasks.sort(key=lambda t: (t["due_date"], t["task_type"]))
    # de-duplicate exact duplicates on the same day
    seen = set()
    unique = []
    for t in tasks:
        key = (t["due_date"], t["title"].lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(t)
    if include_history_notes and document_id is not None:
        notes = _boost_from_history(document_id, topics)
        if notes:
            unique.append(
                {
                    "title": "Adaptive reminder: " + " ".join(notes),
                    "task_type": "adaptive",
                    "topic": "",
                    "due_date": (start + timedelta(days=min(1, days - 1))).isoformat(),
                    "minutes": 10,
                }
            )
    return unique


def create_plan(
    document_id: int,
    title: str,
    exam_date: date,
    minutes_per_day: int,
    confidence: str,
    priorities: list[str],
    topics: Optional[list[dict]] = None,
) -> dict:
    """Extract topics (unless given), build the schedule and persist everything."""
    if topics is None:
        topics = extract_topics(document_id, confidence, priorities)["topics"]
    if not topics:
        raise ValueError("No topics could be derived from this document.")

    start = date.today()
    tasks = build_schedule(
        topics, start, exam_date, minutes_per_day,
        include_history_notes=True, document_id=document_id,
    )
    plan_id = db.create_plan(
        title=title or f"Revision plan until {exam_date.isoformat()}",
        exam_date=exam_date.isoformat(),
        minutes_per_day=minutes_per_day,
        start_date=start.isoformat(),
        confidence=confidence,
        priorities=priorities or [],
        document_id=document_id,
    )
    db.add_tasks(plan_id, tasks)
    return {"plan": db.get_plan(plan_id), "tasks": db.list_tasks(plan_id), "topics": topics}


def progress(plan_id: int) -> dict:
    tasks = db.list_tasks(plan_id)
    total = len(tasks)
    done = sum(1 for t in tasks if t["status"] == "done")
    minutes = sum(t["minutes"] for t in tasks if t["status"] == "done")
    return {
        "total": total,
        "done": done,
        "pct": round(done / total * 100, 1) if total else 0.0,
        "minutes_done": minutes,
    }