"""Validation helpers: uploads, AI structured output, flashcards, quizzes."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

import config

DIFFICULTIES = ("Easy", "Medium", "Hard")
CARD_TYPES = ("definition", "concept", "factual", "application", "recall")
SUMMARY_STYLES = (
    "Quick revision",
    "Detailed notes",
    "Exam preparation",
    "Beginner-friendly explanation",
    "Key concepts and definitions",
)
SUMMARY_LENGTHS = ("Short", "Medium", "Long")
QUESTION_TYPES = ("mcq", "tf", "short")
TOPIC_LABELS = {  # friendly labels for quiz question tagging
    "definition": "Definitions",
    "concept": "Concepts",
    "factual": "Key facts",
    "application": "Application",
    "recall": "Recall",
}


class ValidationError(ValueError):
    """Raised when user input or AI output fails validation."""


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------
def validate_file(filename: str, size_bytes: int) -> tuple[bool, str]:
    """Return ``(ok, message)`` for an uploaded file."""
    if not filename or not filename.strip():
        return False, "No file selected."
    ext = _extension(filename)
    if ext not in config.ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(config.ALLOWED_EXTENSIONS))
        return False, f"Unsupported file type '{ext or 'unknown'}'. Allowed: {allowed}."
    if size_bytes <= 0:
        return False, "The file is empty (0 bytes)."
    if size_bytes > config.MAX_FILE_SIZE_BYTES:
        limit_mb = f"{config.MAX_FILE_SIZE_MB:g}"
        return False, (
            f"File is {size_bytes / (1024 * 1024):.1f} MB which exceeds the "
            f"{limit_mb} MB limit. Split it or paste the text instead."
        )
    return True, "OK"


def _extension(filename: str) -> str:
    name = filename.strip().lower()
    idx = name.rfind(".")
    return name[idx:] if idx > 0 else ""


# ---------------------------------------------------------------------------
# JSON parsing
# ---------------------------------------------------------------------------
def parse_json_safely(text: str) -> Any:
    """Parse a JSON object from an LLM response, tolerating code fences."""
    if not text or not text.strip():
        raise ValidationError("The AI returned an empty response.")
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Fall back to the outermost {...}
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Malformed JSON from the AI: {exc.msg}") from exc
    raise ValidationError("The AI did not return JSON.")


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _clean_str(value: Any, max_len: int = 600) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:max_len]


# ---------------------------------------------------------------------------
# Summary payload
# ---------------------------------------------------------------------------
def validate_summary_payload(data: Any) -> dict:
    """Validate the summary JSON returned by the LLM."""
    if not isinstance(data, dict):
        raise ValidationError("Summary response must be a JSON object.")
    sections = {
        "main_ideas": [_clean_str(x, 400) for x in _as_list(data.get("main_ideas")) if _clean_str(x)],
        "terms": [],
        "key_facts": [_clean_str(x, 400) for x in _as_list(data.get("key_facts")) if _clean_str(x)],
        "examples": [_clean_str(x, 500) for x in _as_list(data.get("examples")) if _clean_str(x)],
        "formulas": [_clean_str(x, 300) for x in _as_list(data.get("formulas")) if _clean_str(x)],
        "takeaways": [_clean_str(x, 300) for x in _as_list(data.get("takeaways")) if _clean_str(x)],
        "source_only": bool(data.get("source_only", True)),
        "unsupported_notes": _clean_str(data.get("unsupported_notes", ""), 400),
    }
    for term in _as_list(data.get("terms")):
        if isinstance(term, dict):
            t = _clean_str(term.get("term"), 160)
            d = _clean_str(term.get("definition"), 400)
            if t and d:
                sections["terms"].append({"term": t, "definition": d})
    total = (
        len(sections["main_ideas"]) + len(sections["terms"])
        + len(sections["key_facts"]) + len(sections["takeaways"])
    )
    if total == 0:
        raise ValidationError("The AI returned an empty summary.")
    return sections


def summary_to_markdown(sections: dict, style: str, doc_title: str) -> str:
    """Render validated summary sections as Markdown for saving/display."""
    lines = [f"# {doc_title}", f"*Style: {style}*", ""]

    def section(title: str, items: list[str], numbered: bool = False) -> None:
        if not items:
            return
        lines.append(f"## {title}")
        for i, item in enumerate(items, 1):
            prefix = f"{i}." if numbered else "•"
            lines.append(f"{prefix} {item}")
        lines.append("")

    section("Main ideas", sections["main_ideas"], numbered=True)
    if sections["terms"]:
        lines.append("## Important terms and definitions")
        for t in sections["terms"]:
            lines.append(f"- **{t['term']}:** {t['definition']}")
        lines.append("")
    section("Key facts and concepts", sections["key_facts"])
    section("Examples from the source", sections["examples"])
    section("Formulas & processes", sections["formulas"])
    section("Most important takeaways", sections["takeaways"])
    if sections.get("unsupported_notes"):
        lines.append(f"> {sections['unsupported_notes']}")
    return "\n".join(lines).strip() + "\n"


# ---------------------------------------------------------------------------
# Flashcards
# ---------------------------------------------------------------------------
def normalize_question(question: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", question.lower()).strip()


def validate_flashcards(data: Any, max_cards: Optional[int] = None) -> list[dict]:
    """Validate + de-duplicate the flashcard JSON returned by the LLM."""
    if isinstance(data, dict):
        raw = data.get("cards")
    else:
        raw = data
    if not isinstance(raw, list):
        raise ValidationError("Flashcard response must be a list under 'cards'.")
    limit = max_cards or config.MAX_FLASHCARDS
    seen: set[str] = set()
    cards: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        question = _clean_str(item.get("question"), 400)
        answer = _clean_str(item.get("answer"), 800)
        if len(question) < 8 or len(answer) < 2:
            continue
        key = normalize_question(question)
        if not key or key in seen:
            continue
        # Reject vague / non-question cards
        if question.lower().rstrip("?").strip() in ("what", "explain", "define", "describe"):
            continue
        diff = _clean_str(item.get("difficulty"), 20).capitalize()
        if diff not in DIFFICULTIES:
            diff = "Medium"
        ctype = _clean_str(item.get("type", "concept"), 30).lower()
        ctype = ctype if ctype in CARD_TYPES else "concept"
        seen.add(key)
        cards.append(
            {"question": question, "answer": answer, "difficulty": diff, "type": ctype}
        )
        if len(cards) >= limit:
            break
    if not cards:
        raise ValidationError("No usable flashcards were returned by the AI.")
    return cards


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------
def validate_quiz(data: Any, max_questions: Optional[int] = None) -> list[dict]:
    """Validate quiz JSON: options, answer indices, explanations."""
    if isinstance(data, dict):
        raw = data.get("questions")
    else:
        raw = data
    if not isinstance(raw, list) or not raw:
        raise ValidationError("Quiz response must contain a 'questions' list.")

    limit = max_questions or config.MAX_QUIZ_QUESTIONS
    questions: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        question = _clean_str(item.get("question"), 500)
        if len(question) < 5:
            continue
        key = normalize_question(question)
        if key in seen:
            continue

        qtype = _clean_str(item.get("type"), 10).lower()
        if qtype not in QUESTION_TYPES:
            qtype = "mcq"
        explanation = _clean_str(item.get("explanation"), 600)

        if qtype in ("mcq", "tf"):
            options = [_clean_str(o, 220) for o in _as_list(item.get("options"))]
            options = [o for o in options if o]
            # de-duplicate options case-insensitively
            deduped, seen_opts = [], set()
            for o in options:
                if o.lower() not in seen_opts:
                    seen_opts.add(o.lower())
                    deduped.append(o)
            options = deduped
            expected = 2 if qtype == "tf" else 4
            if len(options) != expected:
                if qtype == "tf" and len(options) == 2:
                    pass
                else:
                    continue
            idx = item.get("answer_index")
            if isinstance(idx, str) and idx.isdigit():
                idx = int(idx)
            if not isinstance(idx, int) or not (0 <= idx < len(options)):
                # try to locate the answer string
                ans = _clean_str(item.get("answer"), 220)
                idx = next(
                    (i for i, o in enumerate(options) if o.lower() == ans.lower()), None
                )
                if idx is None:
                    continue
            if qtype == "tf":
                opts_l = [o.lower() for o in options]
                # normalize to a sensible True/False ordering
                if sorted(opts_l) != ["false", "true"] and set(opts_l) != {"true", "false"}:
                    continue
                if opts_l[idx] not in ("true", "false"):
                    continue
            questions.append(
                {
                    "type": qtype,
                    "question": question,
                    "options": options,
                    "answer_index": int(idx),
                    "short_answer": None,
                    "explanation": explanation,
                }
            )
        else:  # short answer
            answer = _clean_str(item.get("answer") or item.get("short_answer"), 400)
            if not answer:
                continue
            questions.append(
                {
                    "type": "short",
                    "question": question,
                    "options": [],
                    "answer_index": None,
                    "short_answer": answer,
                    "explanation": explanation,
                }
            )
        seen.add(key)
        if len(questions) >= limit:
            break
    if not questions:
        raise ValidationError("No usable quiz questions were returned by the AI.")
    return questions


def is_short_answer_correct(user_answer: str, expected: str) -> bool:
    """Lenient grading for short-answer questions."""
    def norm(s: str) -> str:
        s = s.lower()
        s = re.sub(r"[^a-z0-9\s]", " ", s)
        return re.sub(r"\s+", " ", s).strip()

    user, exp = norm(user_answer), norm(expected)
    if not user:
        return False
    if user == exp:
        return True
    if len(exp) >= 6 and exp in user:
        return True
    if len(user) >= 6 and user in exp:
        return True
    user_tokens, exp_tokens = set(user.split()), set(exp.split())
    if not exp_tokens:
        return False
    overlap = len(user_tokens & exp_tokens) / len(exp_tokens)
    return overlap >= 0.6


def validate_qa_answer(data: Any) -> dict:
    """Validate the grounded Q&A JSON."""
    if not isinstance(data, dict):
        raise ValidationError("Answer response must be a JSON object.")
    answer = _clean_str(data.get("answer"), 4000)
    if not answer:
        raise ValidationError("The AI returned an empty answer.")
    sources = [_clean_str(s, 600) for s in _as_list(data.get("sources")) if _clean_str(s)]
    return {
        "found_in_notes": bool(data.get("found_in_notes", True)),
        "answer": answer,
        "sources": sources,
        "additional": _clean_str(data.get("additional_explanation", ""), 2000),
    }


def validate_plan(data: Any) -> dict:
    """Validate the planner's topic breakdown JSON."""
    if not isinstance(data, dict):
        raise ValidationError("Plan response must be a JSON object.")
    raw = _as_list(data.get("topics"))
    seen: set[str] = set()
    topics: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = _clean_str(item.get("title"), 160)
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        priority = _clean_str(item.get("priority"), 10).lower()
        priority = priority if priority in ("high", "medium", "low") else "medium"
        try:
            sessions = int(item.get("suggested_sessions", 1))
        except (TypeError, ValueError):
            sessions = 1
        sessions = max(1, min(sessions, 10))
        topics.append({"title": title, "priority": priority, "suggested_sessions": sessions})
    if not topics:
        raise ValidationError("No study topics could be extracted from the document.")
    return {"topics": topics, "notes": _clean_str(data.get("notes", ""), 600)}