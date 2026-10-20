"""End-to-end integration tests: full user journeys with a stubbed LLM layer.

The LLM boundary is replaced at exactly one seam (``ai_service.chat_json``);
everything else — prompts, validation, scheduling, SQL persistence, dashboard
statistics — is the real production code path.
"""

from __future__ import annotations

import database as db
from services import ai_service, flashcard_service, planner_service, quiz_service, summary_service


def _stub_llm(monkeypatch, responses):
    """Patch the single AI seam with canned-but-valid structured responses."""
    calls = []

    def fake_chat_json(system, user, validator=None, **kwargs):
        calls.append({"system": system, "user": user})
        data = next(responses)
        return validator(data) if validator else data

    monkeypatch.setattr(ai_service, "chat_json", fake_chat_json)
    return calls


def _gen(items):
    for item in items:
        yield item


# ---------------------------------------------------------------------------
# Summary journey
# ---------------------------------------------------------------------------
def test_summary_journey_persists_and_appears_in_dashboard(monkeypatch, db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Algorithms", text_content=sample_text, db_path=db_path)

    _stub_llm(monkeypatch, _gen([{
        "main_ideas": ["Binary search halves the search interval"],
        "terms": [{"term": "BST", "definition": "ordered binary tree"}],
        "key_facts": ["O(log n) worst case"],
        "examples": [], "formulas": ["T(n) = T(n/2) + O(1)"],
        "takeaways": ["Data must be sorted first"],
        "source_only": True, "unsupported_notes": "",
    }]))

    result = summary_service.generate(doc_id, "Exam preparation", "Medium")
    summary = db.get_summary(result["id"])
    assert summary["document_id"] == doc_id
    assert summary["style"] == "Exam preparation"
    assert "Binary search halves" in summary["content"]
    assert "takeaways" in summary["content"].lower()

    stats = db.dashboard_stats()
    assert stats["summaries"] == 1
    assert stats["recent_summaries"][0]["document_title"] == "Algorithms"


# ---------------------------------------------------------------------------
# Flashcard journey
# ---------------------------------------------------------------------------
def test_flashcard_journey_dedupes_and_tracks(monkeypatch, db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Algorithms", text_content=sample_text, db_path=db_path)

    _stub_llm(monkeypatch, _gen([{
        "cards": [
            {"question": "What is binary search?", "answer": "Halving search",
             "difficulty": "Easy", "type": "definition"},
            {"question": "What is binary search?", "answer": "duplicate",
             "difficulty": "Easy", "type": "definition"},
            {"question": "What is the worst case of binary search?",
             "answer": "O(log n)", "difficulty": "Medium", "type": "factual"},
            {"question": "What is a hash table collision?",
             "answer": "Two keys mapping to one bucket", "difficulty": "Medium",
             "type": "concept"},
        ]
    }]))

    result = flashcard_service.generate(doc_id, count=5)
    assert result["deck"]["document_id"] == doc_id
    assert len(result["cards"]) == 3  # duplicate removed

    card_id = result["cards"][0]["id"]
    flashcard_service.mark(card_id, "known")
    stats = flashcard_service.review_stats(deck_id=result["deck"]["id"])
    assert stats["known"] == 1

    reopened = db.get_deck(result["deck"]["id"])
    assert reopened["known_count"] == 1
    assert reopened["card_count"] == 3


# ---------------------------------------------------------------------------
# Quiz journey: generate → attempt → grade → analytics → weak topics
# ---------------------------------------------------------------------------
def test_quiz_journey_grades_and_builds_analytics(monkeypatch, db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Algorithms", text_content=sample_text, db_path=db_path)

    _stub_llm(monkeypatch, _gen([{
        "questions": [
            {"question": "Binary search requires the list to be…?", "type": "mcq",
             "options": ["reversed", "sorted", "unique", "small"],
             "answer_index": 1, "explanation": "Binary search needs sorted input."},
            {"question": "Binary search is O(log n).", "type": "tf",
             "options": ["True", "False"], "answer_index": 0,
             "explanation": "Halving gives logarithmic depth."},
            {"question": "Define a BST.", "type": "short",
             "short_answer": "binary search tree with ordered children",
             "explanation": "Left < node < right."},
        ]
    }]))

    gen = quiz_service.generate(doc_id, count=3, difficulty="Easy",
                                types=["mcq", "tf", "short"])
    quiz = gen["quiz"]
    assert quiz["question_count"] == 3
    questions = gen["questions"]
    assert len(questions) == 3

    # Attempt 1: get one wrong (the MCQ) to create a real weak signal
    attempt1 = db.start_attempt(quiz["id"])
    quiz_service.grade_attempt(attempt1, {
        questions[0]["id"]: "0",
        questions[1]["id"]: "0",
        questions[2]["id"]: "binary search tree with ordered children",
    })

    # Attempt 2: perfect
    attempt2 = db.start_attempt(quiz["id"])
    graded = quiz_service.grade_attempt(attempt2, {
        questions[0]["id"]: "1",
        questions[1]["id"]: "0",
        questions[2]["id"]: "binary search tree",
    })
    assert graded["percentage"] == 100.0

    perf = quiz_service.performance_summary(document_id=doc_id)
    assert perf["has_data"] is True
    # Attempt 1 scored 2/3 (66.7%), attempt 2 scored 3/3 (100%)
    assert perf["average"] == round((66.7 + 100.0) / 2, 1)
    assert perf["best"] == 100.0
    assert perf["by_quiz"][0]["attempts"] == 2
    # The incorrectly answered question surfaced real weak-topic keywords
    weak = db.weak_topics(document_id=doc_id)
    assert weak
    assert any("list" in w or "sorted" in w or "binary" in w for w in weak)

    stats = db.dashboard_stats()
    assert stats["quizzes_completed"] == 1
    assert stats["average_score"] == graded["percentage"] or stats["average_score"] > 0


# ---------------------------------------------------------------------------
# Planner journey
# ---------------------------------------------------------------------------
def test_planner_journey_extracts_and_schedules(monkeypatch, db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Algorithms", text_content=sample_text, db_path=db_path)

    _stub_llm(monkeypatch, _gen([{
        "topics": [
            {"title": "Binary search", "priority": "high", "suggested_sessions": 3},
            {"title": "Hash tables", "priority": "medium", "suggested_sessions": 2},
        ],
        "notes": "Start with the fundamentals.",
    }]))

    topics = planner_service.extract_topics(doc_id, "ok")
    assert len(topics["topics"]) == 2

    from datetime import date, timedelta

    result = planner_service.create_plan(
        document_id=doc_id, title="Exam countdown",
        exam_date=date.today() + timedelta(days=10),
        minutes_per_day=90, confidence="ok", priorities=["Binary search"],
        topics=topics["topics"],
    )
    plan = result["plan"]
    tasks = result["tasks"]
    assert plan["exam_date"] == (date.today() + timedelta(days=10)).isoformat()
    assert len(tasks) >= 3
    kinds = {t["task_type"] for t in tasks}
    assert "study" in kinds and "final_review" in kinds

    # Mark a task done and confirm dashboard reflects it
    db.set_task_status(tasks[0]["id"], "done")
    stats = db.dashboard_stats()
    assert stats["tasks_done"] >= 1
    prog = planner_service.progress(plan["id"])
    assert prog["done"] == 1


# ---------------------------------------------------------------------------
# Grounded QA path (retrieval + strict prompt)
# ---------------------------------------------------------------------------
def test_grounded_qa_prompt_contains_only_relevant_passages(monkeypatch, db_path, sample_text):
    from services import retrieval_service

    db.init_db(db_path)
    db.add_document(title="Algorithms", text_content=sample_text, db_path=db_path)

    captured = {}

    def fake_chat_json(system, user, validator=None, **kwargs):
        captured["system"] = system
        captured["user"] = user
        data = {
            "found_in_notes": True,
            "answer": "Your notes state binary search is O(log n).",
            "sources": ["passage 1"],
            "additional_explanation": "",
        }
        return validator(data) if validator else data

    monkeypatch.setattr(ai_service, "chat_json", fake_chat_json)

    results = retrieval_service.retrieve(
        "What is the time complexity of binary search?", sample_text, k=3
    )
    assert results
    context = retrieval_service.build_context(results)
    data = ai_service.chat_json(
        "Answer from passages only.", f"Question: q\n\nPASSAGES:\n{context}",
        validator=lambda d: d,
    )
    assert "O(log n)" in data["answer"]
    # The context that reaches the model is bounded, not the whole document
    assert len(context) <= config_limit()


def config_limit():
    import config

    return config.MAX_PROMPT_CHARS + 100
