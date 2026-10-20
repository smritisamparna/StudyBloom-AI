"""Tests for shared UI helper logic (no browser required)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import database as db
from utils import helpers as h


def test_search_all_queries_real_saved_content(db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Binary Search Trees", text_content=sample_text,
                             db_path=db_path)
    db.save_summary(doc_id, "Quick revision", "Short", "# BST notes", db_path=db_path)
    deck_id = db.create_deck("BST deck", doc_id, db_path=db_path)
    db.add_card(deck_id, "What is a BST?", "A ordered tree", db_path=db_path)

    results = h.search_all("Binary")
    assert [d["title"] for d in results["documents"]] == ["Binary Search Trees"]
    assert len(results["decks"]) == 1
    assert len(results["summaries"]) == 1


def test_search_all_empty_and_no_match_states(db_path):
    db.init_db(db_path)
    assert h.search_all("") == {}
    assert h.search_all("   ") == {}
    assert h.search_all("zzz-no-such-term") == {
        "documents": [], "summaries": [], "decks": [], "quizzes": [],
    }


def test_formatting_helpers():
    assert h.file_size_str(0) == "—"
    assert h.file_size_str(1024) == "1.0 KB"
    assert h.file_size_str(500 * 1024 * 1024) == "500.0 MB"
    assert h.fmt_ts(None) == "—"
    assert h.fmt_ts("2026-01-02 03:04:05", with_time=False) == "Jan 02, 2026"
    assert h.greeting() in ("Good morning", "Good afternoon", "Good evening")


def test_difficulty_pill_classes():
    assert 'class="sb-pill easy"' in h.difficulty_pill("Easy")
    assert 'class="sb-pill hard"' in h.difficulty_pill("hard")
    assert 'class="sb-pill info"' in h.difficulty_pill("unknown")
