"""Service tests: missing key propagation, schedule building, persistence."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

import database as db
from services import ai_service, flashcard_service, planner_service, summary_service


# ---------------------------------------------------------------------------
# Missing API key surfaces from every service (no fake fallbacks)
# ---------------------------------------------------------------------------
def test_summary_service_raises_without_key(ready_doc, db_path):
    with pytest.raises(ai_service.MissingAPIKeyError):
        summary_service.generate(ready_doc, "Quick revision", "Short")


def test_summary_service_rejects_unknown_style(ready_doc):
    with pytest.raises(ValueError):
        summary_service.generate(ready_doc, "Style that does not exist", "Short")


def test_summary_service_rejects_empty_document(db_path):
    db.init_db(db_path)
    empty_id = db.add_document(title="No text", text_content="", db_path=db_path)
    with pytest.raises(ValueError):
        summary_service.generate(empty_id, "Quick revision", "Short")


def test_summary_reuse_returns_saved_row(ready_doc, db_path):
    summary_id = db.save_summary(ready_doc, "Quick revision", "Short", "# hi",
                                 db_path=db_path)
    reused = summary_service.maybe_reuse(ready_doc, "Quick revision", "Short",
                                         allow_reuse=True)
    assert reused is not None and reused["id"] == summary_id
    assert summary_service.maybe_reuse(ready_doc, "Detailed notes", "Short") is None
    assert summary_service.maybe_reuse(ready_doc, "Quick revision", "Short",
                                       allow_reuse=False) is None


def test_flashcard_service_requires_key(ready_doc):
    with pytest.raises(ai_service.MissingAPIKeyError):
        flashcard_service.generate(ready_doc, count=5)


def test_flashcard_service_validates_inputs(ready_doc):
    with pytest.raises(ValueError):
        flashcard_service.generate(ready_doc, count=5, difficulty="Impossible")
    with pytest.raises(ValueError):
        flashcard_service.generate(99999, count=5)


def test_review_stats_counts_real_cards(db_path, ready_doc):
    db.init_db(db_path)
    stats0 = flashcard_service.review_stats()
    assert stats0["total"] == 0

    deck_id = db.create_deck("D", ready_doc, db_path=db_path)
    c1 = db.add_card(deck_id, "Q1?", "A1", db_path=db_path)
    db.add_card(deck_id, "Q2?", "A2", db_path=db_path)
    db.set_card_status(c1, "known", db_path=db_path)

    stats = flashcard_service.review_stats(deck_id=deck_id)
    assert stats["total"] == 2
    assert stats["known"] == 1
    assert stats["pct_known"] == 50.0

    overall = flashcard_service.review_stats()
    assert overall["total"] == 2


# ---------------------------------------------------------------------------
# Planner scheduling (no LLM needed for build_schedule)
# ---------------------------------------------------------------------------
def test_build_schedule_covers_all_task_kinds():
    topics = [
        {"title": "Quicksort", "priority": "high", "suggested_sessions": 3},
        {"title": "Hash tables", "priority": "medium", "suggested_sessions": 2},
    ]
    start = date.today()
    end = start + timedelta(days=13)
    tasks = planner_service.build_schedule(
        topics, start, end, minutes_per_day=60,
        include_history_notes=False, document_id=None,
    )

    kinds = {t["task_type"] for t in tasks}
    assert "study" in kinds
    assert "quiz" in kinds
    assert "flashcards" in kinds
    assert "checkpoint" in kinds
    assert "final_review" in kinds

    for t in tasks:
        assert start.isoformat() <= t["due_date"] <= end.isoformat()
        assert t["minutes"] >= 10
        assert t["title"]
    # ordered by date
    dates = [t["due_date"] for t in tasks]
    assert dates == sorted(dates)


def test_build_schedule_rejects_bad_inputs():
    topics = [{"title": "X", "priority": "high", "suggested_sessions": 1}]
    with pytest.raises(ValueError):
        planner_service.build_schedule(topics, date.today() + timedelta(days=5),
                                       date.today(), 30)  # exam before start
    with pytest.raises(ValueError):
        planner_service.build_schedule(topics, date.today(),
                                       date.today() + timedelta(days=5), 5)  # too little time


def test_build_short_schedule_still_works():
    topics = [{"title": "Only topic", "priority": "high", "suggested_sessions": 6}]
    start = date.today()
    end = start + timedelta(days=3)
    tasks = planner_service.build_schedule(topics, start, end, 45,
                                           include_history_notes=False,
                                           document_id=None)
    assert tasks
    assert any(t["task_type"] == "final_review" for t in tasks)


def test_create_plan_persists_tasks(db_path, ready_doc):
    from datetime import date as _date

    end = _date.today() + timedelta(days=7)
    topics = [{"title": "BST", "priority": "high", "suggested_sessions": 2}]
    result = planner_service.create_plan(
        document_id=ready_doc, title="My plan", exam_date=end, minutes_per_day=60,
        confidence="ok", priorities=["BST"], topics=topics,
    )
    plan = result["plan"]
    assert plan["title"] == "My plan"
    assert plan["exam_date"] == end.isoformat()

    tasks = result["tasks"]
    assert tasks
    prog = planner_service.progress(plan["id"])
    assert prog["total"] == len(tasks)
    assert prog["done"] == 0

    db.set_task_status(tasks[0]["id"], "done")
    prog2 = planner_service.progress(plan["id"])
    assert prog2["done"] == 1


def test_plan_progress_empty_plan(db_path):
    db.init_db(db_path)
    assert planner_service.progress(9999)["pct"] == 0.0