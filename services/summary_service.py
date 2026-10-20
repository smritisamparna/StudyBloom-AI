"""Summary generation: prompt building, validation and persistence."""

from __future__ import annotations

from typing import Optional

import config
import database as db
from services import ai_service
from utils.validators import (
    SUMMARY_LENGTHS,
    SUMMARY_STYLES,
    summary_to_markdown,
    validate_summary_payload,
)

STYLE_DIRECTIVES = {
    "Quick revision": "Concise bullet points a student can glance at the night before a test.",
    "Detailed notes": "Thorough, well-structured notes that capture nuance and structure.",
    "Exam preparation": "High-yield: prioritise what is most likely to be asked in an exam.",
    "Beginner-friendly explanation": "Explain simply, assuming the reader is new to the subject. Define jargon.",
    "Key concepts and definitions": "Focus on precise definitions, terminology and core concepts.",
}

LENGTH_GUIDE = {
    "Short": "about 6-10 bullet points in total, 1 short item per section",
    "Medium": "about 12-18 bullet points in total",
    "Long": "about 20-30 bullet points in total, go deeper on each section",
}


def system_prompt(style: str) -> str:
    directive = STYLE_DIRECTIVES.get(style, STYLE_DIRECTIVES["Quick revision"])
    return (
        "You are StudyBloom AI, a careful study assistant for university students. "
        "You summarise ONLY the study material provided in the user's message.\n"
        "Rules:\n"
        "- Use only facts that appear in the provided material. Never invent facts, "
        "sources, dates or details.\n"
        "- If something is not in the material, omit it.\n"
        "- Keep the requested style: " + directive + "\n"
        "- Return strictly one JSON object with these keys:\n"
        "  'main_ideas': array of strings,\n"
        "  'terms': array of objects {\"term\": string, \"definition\": string},\n"
        "  'key_facts': array of strings,\n"
        "  'examples': array of strings (only if the material contains examples),\n"
        "  'formulas': array of strings (only if the material contains formulas/steps),\n"
        "  'takeaways': array of strings (the most important takeaways),\n"
        "  'source_only': boolean (true when everything came from the material),\n"
        "  'unsupported_notes': string (anything you could not support, else empty).\n"
        "Empty arrays are fine where the material has nothing to include."
    )


def build_user_prompt(document_title: str, text: str, style: str, length: str) -> str:
    guide = LENGTH_GUIDE.get(length, LENGTH_GUIDE["Medium"])
    trimmed = ai_service.truncate_prompt(text)
    return (
        f"Study material: \"{document_title}\"\n"
        f"Requested style: {style}\n"
        f"Requested length: {length} ({guide})\n\n"
        "--- STUDY MATERIAL START ---\n"
        f"{trimmed}\n"
        "--- STUDY MATERIAL END ---\n\n"
        "Summarise the study material above."
    )


def generate(document_id: int, style: str, length: str) -> dict:
    """Generate, validate and persist a summary for *document_id*.

    Raises ai_service errors for the UI to render.
    """
    if style not in SUMMARY_STYLES:
        raise ValueError(f"Unknown summary style: {style}")
    if length not in SUMMARY_LENGTHS:
        raise ValueError(f"Unknown summary length: {length}")

    doc = db.get_document(document_id)
    if not doc:
        raise ValueError("Document not found.")
    if not doc.get("text_content", "").strip():
        raise ValueError("This document has no extractable text to summarise.")

    payload = ai_service.chat_json(
        system_prompt(style),
        build_user_prompt(doc["title"], doc["text_content"], style, length),
        validator=validate_summary_payload,
        temperature=0.3,
        max_tokens=4096,
    )
    markdown = summary_to_markdown(payload, style, doc["title"])
    summary_id = db.save_summary(document_id, style, length, markdown)
    saved = db.get_summary(summary_id)
    return {"id": summary_id, "sections": payload, "markdown": markdown, "summary": saved}


def maybe_reuse(document_id: int, style: str, length: str,
                allow_reuse: bool = True) -> Optional[dict]:
    """Return an existing compatible summary instead of calling the API again."""
    if not allow_reuse:
        return None
    for summary in db.list_summaries(document_id=document_id):
        if summary["style"] == style and summary["length"] == length:
            return summary
    return None