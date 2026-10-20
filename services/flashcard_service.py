"""Flashcard generation, deck persistence and review tracking."""

from __future__ import annotations

from typing import Optional

import config
import database as db
from services import ai_service
from utils.validators import DIFFICULTIES, validate_flashcards

CARD_TYPE_HINTS = (
    "definitions", "conceptual questions", "factual recall", "application-based questions"
)


def system_prompt() -> str:
    return (
        "You are StudyBloom AI, a flashcard generator for students. "
        "Create flashcards ONLY from the study material provided.\n"
        "Rules:\n"
        "- Ground every question and answer in the material; never invent facts.\n"
        "- Avoid duplicates, vague questions and questions like 'What is this document?'.\n"
        "- Mix question kinds: " + ", ".join(CARD_TYPE_HINTS) + ".\n"
        "- Difficulty must be 'Easy', 'Medium' or 'Hard'.\n"
        "- type must be one of: definition, concept, factual, application, recall.\n"
        "- Each question must be self-contained and specific.\n"
        "Return strictly one JSON object:\n"
        "{\"cards\": [{\"question\": string, \"answer\": string, "
        "\"difficulty\": \"Easy|Medium|Hard\", "
        "\"type\": \"definition|concept|factual|application|recall\"}]}"
    )


def build_user_prompt(title: str, text: str, count: int, difficulty: str,
                      focus: str = "") -> str:
    focus_line = f"Focus area: {focus}\n" if focus else ""
    return (
        f"Study material: \"{title}\"\n"
        f"{focus_line}"
        f"How many cards: {count}\n"
        f"Overall difficulty: {difficulty or 'mixed'}\n\n"
        "--- STUDY MATERIAL START ---\n"
        f"{ai_service.truncate_prompt(text)}\n"
        "--- STUDY MATERIAL END ---\n\n"
        f"Generate {count} distinct flashcard questions."
    )


def generate(
    document_id: int,
    count: int = 10,
    difficulty: str = "Mixed",
    deck_title: str = "",
    focus: str = "",
) -> dict:
    """Generate flashcards, validate/dedupe them, save deck + cards."""
    count = max(3, min(int(count), config.MAX_FLASHCARDS))
    if difficulty and difficulty != "Mixed" and difficulty not in DIFFICULTIES:
        raise ValueError(f"Unknown difficulty: {difficulty}")

    doc = db.get_document(document_id)
    if not doc:
        raise ValueError("Document not found.")
    if not doc.get("text_content", "").strip():
        raise ValueError("This document has no extractable text to use.")

    # Ask for a few extra so dedupe/validation still leaves `count` cards.
    requested = min(count + 5, config.MAX_FLASHCARDS)
    raw = ai_service.chat_json(
        system_prompt(),
        build_user_prompt(doc["title"], doc["text_content"], requested, difficulty, focus),
        validator=lambda data: data,
        temperature=0.4,
        max_tokens=4096,
    )
    cards = validate_flashcards(raw, max_cards=count)

    title = deck_title.strip() or f"{doc['title']} — {len(cards)} cards"
    deck_id = db.create_deck(title, document_id)
    db.add_cards(deck_id, cards)
    deck = db.get_deck(deck_id)
    saved_cards = db.list_cards(deck_id)
    return {"deck": deck, "cards": saved_cards, "discarded": max(0, count + 5 if requested else 0)}


def preview(deck_id: int) -> list[dict]:
    return db.list_cards(deck_id)


def mark(card_id: int, status: str) -> None:
    db.set_card_status(card_id, status)


def review_stats(deck_id: Optional[int] = None) -> dict:
    """Real review progress computed from saved card statuses."""
    decks = db.list_decks() if deck_id is None else [db.get_deck(deck_id)]
    decks = [d for d in decks if d]
    total = known = review = unseen = 0
    for deck in decks:
        for card in db.list_cards(deck["id"]):
            total += 1
            status = card.get("review_status", "unseen")
            if status == "known":
                known += 1
            elif status == "review":
                review += 1
            else:
                unseen += 1
    return {
        "total": total,
        "known": known,
        "review": review,
        "unseen": unseen,
        "pct_known": round(known / total * 100, 1) if total else 0.0,
    }