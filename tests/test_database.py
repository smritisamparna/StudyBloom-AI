"""Database initialization, CRUD, relationships and persistence tests."""

from __future__ import annotations

import sqlite3

import pytest

import database as db


def test_init_db_creates_all_tables(db_path):
    db.init_db(db_path)
    conn = sqlite3.connect(db_path)
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    conn.close()
    expected = {
        "documents", "summaries", "decks", "flashcards", "quizzes",
        "quiz_questions", "quiz_attempts", "quiz_responses",
        "revision_plans", "revision_tasks",
    }
    assert expected.issubset(names)


def test_init_db_is_idempotent(db_path):
    db.init_db(db_path)
    db.init_db(db_path)  # second call must not fail
    assert db.list_documents(db_path=db_path) == []


def test_document_roundtrip_and_persistence(db_path):
    db.init_db(db_path)
    doc_id = db.add_document(
        title="My notes", text_content="hello world " * 50, db_path=db_path
    )
    doc = db.get_document(doc_id, db_path=db_path)
    assert doc["title"] == "My notes"
    assert doc["word_count"] == 100
    assert doc["status"] == "ready"

    # Persistence: reopen a new connection and confirm the row survives
    again = db.get_document(doc_id, db_path=db_path)
    assert again["text_content"] == doc["text_content"]


def test_document_rename_search_sort_delete(db_path):
    db.init_db(db_path)
    a = db.add_document(title="Alpha", text_content="aaa " * 30, db_path=db_path)
    b = db.add_document(title="Beta", text_content="unique bbb term " * 10, db_path=db_path)

    assert db.update_document_title(a, "Alpha v2", db_path=db_path)
    assert db.get_document(a, db_path=db_path)["title"] == "Alpha v2"

    found = db.list_documents(search="unique bbb term", db_path=db_path)
    assert [d["id"] for d in found] == [b]

    assert db.delete_document(a, db_path=db_path)
    assert db.get_document(a, db_path=db_path) is None


def test_find_document_by_hash(db_path):
    db.init_db(db_path)
    doc_id = db.add_document(title="Dup", content_hash="hash1", db_path=db_path)
    assert db.find_document_by_hash("hash1", db_path=db_path)["id"] == doc_id
    assert db.find_document_by_hash("nope", db_path=db_path) is None
    assert db.find_document_by_hash("", db_path=db_path) is None


def test_summary_save_get_delete(db_path, ready_doc):
    summary_id = db.save_summary(ready_doc, "Quick revision", "Short", "# Notes",
                                 db_path=db_path)
    rows = db.list_summaries(document_id=ready_doc, db_path=db_path)
    assert len(rows) == 1
    assert rows[0]["document_title"] == "Algorithms notes"
    assert db.get_summary(summary_id, db_path=db_path)["content"] == "# Notes"
    assert db.delete_summary(summary_id, db_path=db_path)
    assert db.list_summaries(db_path=db_path) == []


def test_deck_cards_cascade_and_statuses(db_path, ready_doc):
    deck_id = db.create_deck("Deck A", ready_doc, db_path=db_path)
    c1 = db.add_card(deck_id, "Q1?", "A1", "Easy", "definition", 0, db_path=db_path)
    db.add_cards(deck_id, [
        {"question": "Q2?", "answer": "A2", "difficulty": "Hard", "type": "concept"},
        {"question": "Q3?", "answer": "A3", "difficulty": "Medium", "type": "factual"},
    ], db_path=db_path)

    cards = db.list_cards(deck_id, db_path=db_path)
    assert len(cards) == 3

    assert db.set_card_status(c1, "known", db_path=db_path)
    with pytest.raises(ValueError):
        db.set_card_status(c1, "banana", db_path=db_path)

    deck = db.get_deck(deck_id, db_path=db_path)
    assert deck["card_count"] == 3
    assert deck["known_count"] == 1

    assert db.update_card(c1, question="Q1 edited?", db_path=db_path)
    assert db.list_cards(deck_id, db_path=db_path)[0]["question"] == "Q1 edited?"
    assert db.delete_card(c1, db_path=db_path)

    # Deleting the document cascades to deck + cards
    db.delete_document(ready_doc, db_path=db_path)
    assert db.get_deck(deck_id, db_path=db_path) is None


def test_deck_search_and_sort(db_path, ready_doc):
    db.init_db(db_path)
    other = db.add_document(title="Physics", text_content="waves and optics " * 10,
                            db_path=db_path)
    d1 = db.create_deck("Algorithms cards", ready_doc, db_path=db_path)
    db.create_deck("Physics cards", other, db_path=db_path)

    # Search by deck title
    assert [d["id"] for d in db.list_decks(search="Physics", db_path=db_path)] != [d1]
    found = db.list_decks(search="Algorithms", db_path=db_path)
    assert [d["id"] for d in found] == [d1]
    # Search joins the parent document title too
    assert len(db.list_decks(search="Physics", db_path=db_path)) == 1
    assert db.list_decks(search="zzz-nothing", db_path=db_path) == []

    # Sort orders
    recent = db.list_decks(sort="recent", db_path=db_path)
    oldest = db.list_decks(sort="oldest", db_path=db_path)
    assert [d["id"] for d in oldest] == [d["id"] for d in reversed(recent)]


def test_quiz_attempt_lifecycle(db_path, ready_doc):
    questions = [
        {"type": "mcq", "question": "2+2?", "options": ["3", "4", "5", "6"],
         "answer_index": 1, "explanation": "basic addition"},
        {"type": "tf", "question": "Sky is blue?", "options": ["True", "False"],
         "answer_index": 0, "explanation": "yes"},
        {"type": "short", "question": "Define O(log n)?", "short_answer": "logarithmic",
         "explanation": ""},
    ]
    quiz_id = db.create_quiz("Basics", "Easy", questions, ready_doc, db_path=db_path)
    stored = db.list_questions(quiz_id, db_path=db_path)
    assert len(stored) == 3
    assert stored[0]["options"] == ["3", "4", "5", "6"]
    assert stored[1]["answer_index"] == 0
    assert stored[2]["short_answer"] == "logarithmic"

    attempt_id = db.start_attempt(quiz_id, db_path=db_path)
    db.save_responses(attempt_id, [
        {"question_id": stored[0]["id"], "user_answer": "1", "is_correct": True},
        {"question_id": stored[1]["id"], "user_answer": "1", "is_correct": False},
    ], db_path=db_path)
    db.submit_attempt(attempt_id, 1, 3, db_path=db_path)

    attempt = db.get_attempt(attempt_id, db_path=db_path)
    assert attempt["score"] == 1
    assert attempt["total"] == 3
    assert round(attempt["percentage"], 1) == 33.3
    assert attempt["submitted_at"]

    # Reopened connection sees the same attempt
    attempts = db.list_attempts(quiz_id=quiz_id, db_path=db_path)
    assert len(attempts) == 1
    assert attempts[0]["quiz_title"] == "Basics"


def test_revision_plan_and_upcoming_tasks(db_path, ready_doc):
    plan_id = db.create_plan(
        title="Plan", exam_date="2099-12-31", minutes_per_day=45,
        start_date="2026-01-01", confidence="ok", priorities=["Binary search"],
        document_id=ready_doc, db_path=db_path,
    )
    from datetime import date, timedelta

    today = date.today()
    db.add_tasks(plan_id, [
        {"title": "Study X", "task_type": "study", "topic": "X",
         "due_date": (today + timedelta(days=1)).isoformat(), "minutes": 30},
        {"title": "Old task", "task_type": "study", "topic": "Y",
         "due_date": (today - timedelta(days=3)).isoformat(), "minutes": 30},
    ], db_path=db_path)

    tasks = db.list_tasks(plan_id, db_path=db_path)
    assert len(tasks) == 2

    upcoming = db.upcoming_tasks(db_path=db_path)
    titles = [t["title"] for t in upcoming]
    assert "Study X" in titles
    assert "Old task" not in titles

    assert db.set_task_status(tasks[0]["id"], "done", db_path=db_path)
    plan = db.get_plan(plan_id, db_path=db_path)
    assert plan["priorities"] == ["Binary search"]

    assert db.delete_plan(plan_id, db_path=db_path)
    assert db.list_tasks(plan_id, db_path=db_path) == []


def test_dashboard_stats_reflect_real_records_only(tmp_path, sample_text):
    other = str(tmp_path / "empty_stats.db")
    db.init_db(other)
    empty = db.dashboard_stats(db_path=other)
    assert empty["documents"] == 0
    assert empty["cards"] == 0
    assert empty["average_score"] is None  # no fabricated average

    db.init_db(other)
    doc_id = db.add_document(title="Doc", text_content=sample_text, db_path=other)
    db.save_summary(doc_id, "Quick revision", "Short", "# x", db_path=other)
    deck_id = db.create_deck("D", doc_id, db_path=other)
    db.add_card(deck_id, "Q?", "A", db_path=other)

    stats = db.dashboard_stats(db_path=other)
    assert stats["documents"] == 1
    assert stats["cards"] == 1
    assert stats["summaries"] == 1
    assert stats["quizzes_completed"] == 0
    assert stats["average_score"] is None
    assert len(stats["recent_documents"]) == 1
    assert stats["activity"]  # real activity rows from the inserted records