"""Quiz validation, grading, scoring and performance-analytics tests."""

from __future__ import annotations

import pytest

import database as db
from services import quiz_service
from utils.validators import (
    ValidationError,
    is_short_answer_correct,
    validate_quiz,
)


# ---------------------------------------------------------------------------
# AI output validation (malformed responses)
# ---------------------------------------------------------------------------
def _valid_mcq():
    return {
        "question": "What is the time complexity of binary search?",
        "type": "mcq",
        "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
        "answer_index": 1,
        "explanation": "Binary search halves the range each step.",
    }


def test_validate_quiz_accepts_good_payload():
    questions = validate_quiz({"questions": [_valid_mcq()]})
    assert len(questions) == 1
    assert questions[0]["answer_index"] == 1
    assert len(questions[0]["options"]) == 4


def test_validate_quiz_rejects_non_list_payloads():
    with pytest.raises(ValidationError):
        validate_quiz({"questions": "not a list"})
    with pytest.raises(ValidationError):
        validate_quiz(["nope"])
    with pytest.raises(ValidationError):
        validate_quiz({"questions": []})


def test_validate_quiz_drops_bad_answer_index_and_wrong_option_count():
    bad_index = dict(_valid_mcq(), answer_index=9)
    only_two = dict(_valid_mcq(), options=["a", "b"])
    good = _valid_mcq()
    out = validate_quiz({"questions": [bad_index, only_two, good]})
    assert len(out) == 1
    assert out[0]["answer_index"] == 1


def test_validate_quiz_resolves_answer_by_string_match():
    q = dict(_valid_mcq())
    q.pop("answer_index")
    q["answer"] = "O(log n)"
    out = validate_quiz({"questions": [q]})
    assert out[0]["answer_index"] == 1


def test_validate_quiz_normalizes_true_false():
    tf = {
        "question": "Python is statically typed.",
        "type": "tf",
        "options": ["True", "False"],
        "answer_index": 1,
        "explanation": "Python is dynamically typed.",
    }
    out = validate_quiz({"questions": [tf]})
    assert out[0]["type"] == "tf"
    assert out[0]["options"] == ["True", "False"]

    broken = dict(tf, options=["yes", "maybe", "True"])
    with pytest.raises(ValidationError):
        validate_quiz({"questions": [broken]})


def test_validate_quiz_short_answer_requires_key():
    with_answer = {
        "question": "Define amortized analysis.",
        "type": "short",
        "answer": "Average cost per operation over a sequence.",
        "explanation": "",
    }
    out = validate_quiz({"questions": [with_answer]})
    assert out[0]["type"] == "short"
    assert out[0]["short_answer"]

    missing = dict(with_answer)
    missing.pop("answer")
    with pytest.raises(ValidationError):
        validate_quiz({"questions": [missing]})


def test_validate_quiz_deduplicates_repeated_questions():
    out = validate_quiz({"questions": [_valid_mcq(), _valid_mcq()]})
    assert len(out) == 1


def test_validate_quiz_respects_max_questions():
    many = [dict(_valid_mcq(), question=f"Question number {i}?") for i in range(20)]
    assert len(validate_quiz({"questions": many}, max_questions=5)) == 5


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------
def test_grade_mcq_and_tf():
    mcq = {"question_type": "mcq", "answer_index": 2}
    assert quiz_service.grade(mcq, "2") is True
    assert quiz_service.grade(mcq, 2) is True
    assert quiz_service.grade(mcq, "0") is False
    assert quiz_service.grade(mcq, None) is False
    assert quiz_service.grade(mcq, "") is False
    assert quiz_service.grade(mcq, "not-an-int") is False

    tf = {"question_type": "tf", "answer_index": 0}
    assert quiz_service.grade(tf, "0") is True
    assert quiz_service.grade(tf, "1") is False


def test_grade_short_answer_lenient_matching():
    assert is_short_answer_correct("Logarithmic time", "logarithmic time")
    assert is_short_answer_correct("It runs in O(log n) time", "O(log n) time")
    assert is_short_answer_correct("divide the array in half each time",
                                   "divide the array into half each time")
    assert not is_short_answer_correct("", "anything")
    assert not is_short_answer_correct("quick sort pivot", "merge sort recursion")
    q = {"question_type": "short", "short_answer": "pivot element"}
    assert quiz_service.grade(q, "the pivot element") is True


def test_grade_attempt_scores_and_persists(db_path, sample_text):
    db.init_db(db_path)
    doc_id = db.add_document(title="Doc", text_content=sample_text, db_path=db_path)
    questions = [
        {"type": "mcq", "question": "2+2?", "options": ["3", "4", "5", "6"],
         "answer_index": 1, "explanation": "e"},
        {"type": "tf", "question": "1 > 2?", "options": ["True", "False"],
         "answer_index": 1, "explanation": "e"},
        {"type": "short", "question": "Define hash table?", "short_answer": "key value map",
         "explanation": "e"},
    ]
    quiz_id = db.create_quiz("Q", "Medium", questions, doc_id, db_path=db_path)
    attempt_id = db.start_attempt(quiz_id, db_path=db_path)
    stored = db.list_questions(quiz_id, db_path=db_path)

    answers = {
        stored[0]["id"]: "1",          # correct
        stored[1]["id"]: "0",          # incorrect
        stored[2]["id"]: "a key value map structure",  # correct (lenient)
    }
    result = quiz_service.grade_attempt(attempt_id, answers, db_path=db_path)

    assert result["score"] == 2
    assert result["total"] == 3
    assert result["percentage"] == 66.7
    assert [r["is_correct"] for r in result["results"]] == [True, False, True]

    attempt = db.get_attempt(attempt_id, db_path=db_path)
    assert attempt["score"] == 2 and attempt["submitted_at"]
    responses = db.list_responses(attempt_id, db_path=db_path)
    assert len(responses) == 3


def test_performance_summary_no_data_and_weak_topics(db_path, sample_text):
    db.init_db(db_path)
    perf = quiz_service.performance_summary(db_path=db_path)
    assert perf["has_data"] is False
    assert perf["average"] is None
    assert perf["weak_topics"] == []

    doc_id = db.add_document(title="Doc", text_content=sample_text, db_path=db_path)
    questions = [
        {"type": "mcq", "question": "What is binary search tree ordering?",
         "options": ["left smaller right larger", "random", "sorted reverse", "none"],
         "answer_index": 0, "explanation": "BST rule"},
        {"type": "tf", "question": "Hash tables need sorted keys?", "options": ["True", "False"],
         "answer_index": 1, "explanation": "They don't"},
    ]
    quiz_id = db.create_quiz("Quiz", "Easy", questions, doc_id, db_path=db_path)
    attempt_id = db.start_attempt(quiz_id, db_path=db_path)
    stored = db.list_questions(quiz_id, db_path=db_path)
    quiz_service.grade_attempt(attempt_id, {
        stored[0]["id"]: "1",   # wrong
        stored[1]["id"]: "1",   # correct
    }, db_path=db_path)

    perf = quiz_service.performance_summary(document_id=doc_id, db_path=db_path)
    assert perf["has_data"] is True
    assert perf["average"] == 50.0
    assert perf["best"] == 50.0
    assert perf["by_quiz"][0]["attempts"] == 1
    # weak topics are extracted from the (real) incorrect answer
    assert perf["weak_topics"]