"""Quiz generation, interactive grading and performance analytics."""

from __future__ import annotations

from typing import Optional

import config
import database as db
from services import ai_service
from utils.validators import (
    is_short_answer_correct,
    validate_quiz,
)

TYPE_LABELS = {"mcq": "Multiple choice", "tf": "True / False", "short": "Short answer"}


def system_prompt(include_short: bool) -> str:
    types = ["mcq", "tf"] + (["short"] if include_short else [])
    return (
        "You are StudyBloom AI, an assessment generator. Create quiz questions ONLY "
        "from the study material provided — never invent facts.\n"
        "Rules:\n"
        f"- Question types allowed: {', '.join(types)}.\n"
        "- 'mcq': exactly 4 distinct options with exactly one 'answer_index' (0-3).\n"
        "- 'tf': options must be exactly [\"True\", \"False\"], 'answer_index' is 0 or 1.\n"
        "- Distractors for mcq must be plausible and drawn from common "
        "misconceptions present or implied in the material.\n"
        "- 'explanation' must justify the correct answer using the material.\n"
        "- Each question must be unambiguous and self-contained.\n"
        "Return strictly one JSON object:\n"
        "{\"questions\": [{\"question\": string, \"type\": \"mcq|tf|short\", "
        "\"options\": [string], \"answer_index\": int|null, \"short_answer\": string|null, "
        "\"explanation\": string}]}"
    )


def build_user_prompt(title: str, text: str, count: int, difficulty: str,
                      types: list[str]) -> str:
    return (
        f"Study material: \"{title}\"\n"
        f"Number of questions: {count}\n"
        f"Difficulty: {difficulty}\n"
        f"Question types: {', '.join(types)}\n\n"
        "--- STUDY MATERIAL START ---\n"
        f"{ai_service.truncate_prompt(text)}\n"
        "--- STUDY MATERIAL END ---\n\n"
        f"Generate exactly {count} questions."
    )


def generate(
    document_id: int,
    count: int = 8,
    difficulty: str = "Medium",
    types: Optional[list[str]] = None,
    title: str = "",
) -> dict:
    """Generate a quiz from a document, validate it and save it."""
    count = max(3, min(int(count), config.MAX_QUIZ_QUESTIONS))
    types = types or ["mcq", "tf"]
    if not types:
        raise ValueError("Select at least one question type.")

    doc = db.get_document(document_id)
    if not doc:
        raise ValueError("Document not found.")
    if not doc.get("text_content", "").strip():
        raise ValueError("This document has no extractable text to quiz on.")

    raw = ai_service.chat_json(
        system_prompt(include_short="short" in types),
        build_user_prompt(doc["title"], doc["text_content"], count, difficulty, types),
        validator=lambda data: data,
        temperature=0.4,
        max_tokens=5000,
    )
    questions = validate_quiz(raw, max_questions=count)

    # Keep only the requested types; backfill if the model over-delivered on one kind.
    filtered = [q for q in questions if q["type"] in types]
    if not filtered:
        raise ValueError("The AI did not return questions of the selected types.")
    filtered = filtered[:count]

    quiz_title = title.strip() or f"{doc['title']} — {difficulty} quiz"
    quiz_id = db.create_quiz(quiz_title, difficulty, filtered, document_id)
    return {
        "quiz": db.get_quiz(quiz_id),
        "questions": db.list_questions(quiz_id),
    }


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------
def grade(question: dict, user_answer: Optional[str]) -> bool:
    """Grade a single question. `user_answer` is an option index or free text."""
    qtype = question.get("question_type") or question.get("type", "mcq")
    if qtype in ("mcq", "tf"):
        if user_answer is None or str(user_answer).strip() == "":
            return False
        try:
            selected = int(str(user_answer).strip())
        except ValueError:
            return False
        return selected == question.get("answer_index")
    return is_short_answer_correct(str(user_answer or ""), question.get("short_answer") or "")


def grade_attempt(attempt_id: int, answers: dict[int, Optional[str]],
                  db_path: Optional[str] = None) -> dict:
    """Grade and persist an attempt.

    ``answers`` maps question_id -> selected option index (str/int) or typed text.
    """
    attempt = db.get_attempt(attempt_id, db_path)
    if not attempt:
        raise ValueError("Attempt not found.")
    questions = db.list_questions(attempt["quiz_id"], db_path)
    if not questions:
        raise ValueError("This quiz has no questions.")

    responses: list[dict] = []
    score = 0
    results: list[dict] = []
    for q in questions:
        answer = answers.get(q["id"])
        correct = grade(q, answer)
        if correct:
            score += 1
        responses.append(
            {
                "question_id": q["id"],
                "user_answer": "" if answer is None else str(answer),
                "is_correct": correct,
            }
        )
        results.append({"question": q, "user_answer": answer, "is_correct": correct})

    db.save_responses(attempt_id, responses, db_path)
    total = len(questions)
    db.submit_attempt(attempt_id, score, total, db_path)
    saved = db.get_attempt(attempt_id, db_path)
    return {
        "attempt": saved,
        "score": score,
        "total": total,
        "percentage": round(score / total * 100, 1) if total else 0.0,
        "results": results,
    }


def performance_summary(document_id: Optional[int] = None,
                        db_path: Optional[str] = None) -> dict:
    """Historical performance + weak topics, all computed from saved attempts."""
    attempts = db.list_attempts(document_id=document_id, db_path=db_path)
    if not attempts:
        return {
            "has_data": False,
            "attempts": [],
            "average": None,
            "best": None,
            "by_quiz": [],
            "weak_topics": [],
        }
    percentages = [a["percentage"] for a in attempts]
    weak = db.weak_topics(document_id=document_id, db_path=db_path)

    by_quiz: list[dict] = []
    seen: dict[int, dict] = {}
    for a in attempts:
        entry = seen.get(a["quiz_id"])
        if entry is None:
            entry = {
                "quiz_id": a["quiz_id"],
                "quiz_title": a["quiz_title"],
                "document_title": a.get("document_title"),
                "attempts": 0,
                "total_score": 0.0,
                "best": 0.0,
            }
            seen[a["quiz_id"]] = entry
            by_quiz.append(entry)
        entry["attempts"] += 1
        entry["total_score"] += a["percentage"]
        entry["best"] = max(entry["best"], a["percentage"])
    for entry in by_quiz:
        entry["average"] = round(entry["total_score"] / entry["attempts"], 1)

    return {
        "has_data": True,
        "attempts": attempts,
        "average": round(sum(percentages) / len(percentages), 1),
        "best": round(max(percentages), 1),
        "by_quiz": by_quiz,
        "weak_topics": weak,
    }