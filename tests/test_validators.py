"""Validation tests: flashcards, summary payloads, plan payloads, JSON parsing."""

from __future__ import annotations

import pytest

from utils.validators import (
    SUMMARY_LENGTHS,
    SUMMARY_STYLES,
    ValidationError,
    parse_json_safely,
    summary_to_markdown,
    validate_flashcards,
    validate_plan,
    validate_summary_payload,
)


# ---------------------------------------------------------------------------
# JSON parsing (malformed AI responses)
# ---------------------------------------------------------------------------
def test_parse_json_plain_object():
    assert parse_json_safely('{"a": 1}') == {"a": 1}


def test_parse_json_with_code_fences():
    assert parse_json_safely('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_safely('```\n{"b": 2}\n```') == {"b": 2}


def test_parse_json_extracts_embedded_object():
    assert parse_json_safely('Sure! Here it is: {"x": true} hope that helps') == {"x": True}


def test_parse_json_rejects_garbage():
    with pytest.raises(ValidationError):
        parse_json_safely("")
    with pytest.raises(ValidationError):
        parse_json_safely("not json at all")


# ---------------------------------------------------------------------------
# Flashcards
# ---------------------------------------------------------------------------
def _cards():
    return {"cards": [
        {"question": "What is binary search?", "answer": "A halving search algorithm.",
         "difficulty": "Easy", "type": "definition"},
        {"question": "What is binary search?", "answer": "duplicate dropped",
         "difficulty": "Easy", "type": "definition"},
        {"question": "Explain", "answer": "too vague and dropped"},
        {"question": "Short", "answer": "ok"},
    ]}


def test_validate_flashcards_dedupes_and_drops_vague():
    cards = validate_flashcards(_cards())
    assert len(cards) == 1  # duplicate + vague/short entries removed
    assert cards[0]["difficulty"] in ("Easy", "Medium", "Hard")
    assert cards[0]["type"] in (
        "definition", "concept", "factual", "application", "recall",
    )


def test_validate_flashcards_normalizes_unknown_fields():
    data = {"cards": [
        {"question": "Define amortized complexity?", "answer": "Average per op",
         "difficulty": "extreme!", "type": "banana"},
    ]}
    cards = validate_flashcards(data)
    assert cards[0]["difficulty"] == "Medium"
    assert cards[0]["type"] == "concept"


def test_validate_flashcards_respects_limit():
    many = {"cards": [
        {"question": f"What is topic number {i}?", "answer": f"Answer {i}"}
        for i in range(60)
    ]}
    assert len(validate_flashcards(many, max_cards=12)) == 12


def test_validate_flashcards_rejects_bad_shapes():
    with pytest.raises(ValidationError):
        validate_flashcards({"cards": "nope"})
    with pytest.raises(ValidationError):
        validate_flashcards([])
    with pytest.raises(ValidationError):
        validate_flashcards({"cards": [{"question": "?", "answer": ""}]})


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
def test_validate_summary_payload_accepts_full_structure():
    payload = validate_summary_payload({
        "main_ideas": ["Idea one", "Idea two"],
        "terms": [{"term": "BST", "definition": "Binary search tree"},
                  {"bad": "shape"}],
        "key_facts": ["fact"],
        "examples": ["example"],
        "formulas": ["O(log n)"],
        "takeaways": ["takeaway"],
        "source_only": True,
        "unsupported_notes": "",
    })
    assert len(payload["main_ideas"]) == 2
    assert len(payload["terms"]) == 1
    assert payload["terms"][0]["term"] == "BST"
    assert payload["formulas"] == ["O(log n)"]


def test_validate_summary_payload_must_not_be_empty():
    with pytest.raises(ValidationError):
        validate_summary_payload({"main_ideas": [], "terms": []})
    with pytest.raises(ValidationError):
        validate_summary_payload("not a dict")


def test_summary_to_markdown_contains_sections():
    payload = validate_summary_payload({
        "main_ideas": ["Topic A"], "terms": [{"term": "T", "definition": "D"}],
        "key_facts": ["F"], "takeaways": ["K"], "examples": [], "formulas": [],
        "formulas_present": False, "source_only": True, "unsupported_notes": "",
    })
    md = summary_to_markdown(payload, "Exam preparation", "Algorithms")
    for heading in ("Main ideas", "Important terms", "Key facts", "Most important takeaways"):
        assert heading in md
    assert "Algorithms" in md


def test_summary_styles_and_lengths_are_complete():
    assert len(SUMMARY_STYLES) == 5
    assert SUMMARY_LENGTHS == ("Short", "Medium", "Long")


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------
def test_validate_plan_topics():
    data = validate_plan({
        "topics": [
            {"title": "Quicksort", "priority": "high", "suggested_sessions": 4},
            {"title": "Quicksort", "priority": "low"},   # duplicate dropped
            {"title": "  ", "priority": "x"},              # empty dropped
            "not-a-dict",
            {"title": "Hash tables", "priority": "weird", "suggested_sessions": "99"},
        ],
        "notes": "n",
    })
    titles = [t["title"] for t in data["topics"]]
    assert titles == ["Quicksort", "Hash tables"]
    assert data["topics"][0]["priority"] == "high"
    assert data["topics"][1]["priority"] == "medium"  # normalized
    assert data["topics"][1]["suggested_sessions"] == 10  # capped


def test_validate_plan_rejects_empty():
    with pytest.raises(ValidationError):
        validate_plan({"topics": []})
    with pytest.raises(ValidationError):
        validate_plan([1, 2, 3])


def test_validate_plan_notes_string():
    data = validate_plan({"topics": [{"title": "X"}], "notes": 123})
    assert isinstance(data["notes"], str)