"""Document text extraction: PDF (PyMuPDF), DOCX, TXT/MD, pasted text.

All extraction is graceful: failures return a structured result with a clear
human-readable message instead of raising.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import config
from utils.validators import _extension, validate_file


@dataclass
class ExtractResult:
    filename: str
    file_type: str
    text: str = ""
    page_count: int = 0
    char_count: int = 0
    word_count: int = 0
    needs_ocr: bool = False
    error: str = ""
    warning: str = ""
    duplicate_hash: str = ""
    ok: bool = False
    pages_preview: list[str] = field(default_factory=list)


def file_hash(data: bytes) -> str:
    """SHA-256 of the raw bytes — used to skip re-processing unchanged files."""
    return hashlib.sha256(data).hexdigest()


def process_upload(filename: str, data: bytes) -> ExtractResult:
    """Validate and extract text from an uploaded file."""
    ext = _extension(filename)
    result = ExtractResult(filename=filename, file_type=ext.lstrip("."))

    ok, message = validate_file(filename, len(data))
    if not ok:
        result.error = message
        return result

    try:
        if ext == ".pdf":
            text, pages, needs_ocr, warn = _extract_pdf(data)
        elif ext == ".docx":
            text, pages, needs_ocr, warn = _extract_docx(data)
        elif ext in (".txt", ".md"):
            text, pages, needs_ocr, warn = _extract_text(data)
        else:  # pragma: no cover - guarded by validate_file
            result.error = f"Unsupported file type: {ext}"
            return result
    except Exception as exc:  # corrupted / unexpected binary content
        result.error = f"Could not read '{filename}': {type(exc).__name__}: {exc}"
        return result

    result.page_count = pages
    result.needs_ocr = needs_ocr
    result.warning = warn
    text = text.strip()

    if needs_ocr:
        result.error = (
            "This looks like a scanned/image-only PDF — no selectable text was "
            "found. Run OCR (e.g. `ocrmypdf` or Adobe Acrobat) or paste the text "
            "manually before using the AI tools. StudyBloom does not pretend to "
            "have extracted text that isn't there."
        )
        result.text = ""
        return result

    if len(text) < config.EMPTY_DOC_MIN_CHARS:
        result.error = (
            f"No readable text found (only {len(text)} characters). "
            "The document may be empty, image-based, or password protected."
        )
        return result

    truncated = False
    if len(text) > config.MAX_TEXT_CHARS:
        text = text[: config.MAX_TEXT_CHARS]
        truncated = True
        result.warning = (
            f"Document truncated to the first {config.MAX_TEXT_CHARS:,} characters "
            "to stay within size limits."
        )
    if truncated and warn:
        result.warning = warn + " " + result.warning

    result.text = text
    result.char_count = len(text)
    result.word_count = len(text.split())
    result.duplicate_hash = file_hash(data)
    result.ok = True
    result.pages_preview = [text[: config.PREVIEW_CHARS]]
    return result


def process_pasted_text(title: str, text: str, source_label: str = "pasted text") -> ExtractResult:
    """Validate text pasted directly into the app."""
    ext = ".txt"
    result = ExtractResult(filename=source_label, file_type="text")
    cleaned = (text or "").strip()
    if len(cleaned) < config.EMPTY_DOC_MIN_CHARS:
        result.error = (
            f"Please provide at least {config.EMPTY_DOC_MIN_CHARS} characters of text."
        )
        return result
    if len(cleaned) > config.MAX_TEXT_CHARS:
        cleaned = cleaned[: config.MAX_TEXT_CHARS]
        result.warning = (
            f"Pasted text truncated to the first {config.MAX_TEXT_CHARS:,} characters."
        )
    result.text = cleaned
    result.char_count = len(cleaned)
    result.word_count = len(cleaned.split())
    result.page_count = 1
    result.duplicate_hash = file_hash(cleaned.encode("utf-8"))
    result.ok = True
    result.pages_preview = [cleaned[: config.PREVIEW_CHARS]]
    _ = ext, title
    return result


# ---------------------------------------------------------------------------
# Extractors
# ---------------------------------------------------------------------------
def _temp_path(data: bytes, suffix: str):
    """Write *data* to a safe temporary file; caller must unlink the path.

    Streamlit buffers uploads in server memory, but PDF/DOCX parsers are far
    more memory-efficient when they can random-access a file instead of
    holding a second full copy — so for large payloads we spill once to disk.
    """
    import tempfile

    handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        handle.write(data)
        return handle.name
    finally:
        handle.close()


def _extract_pdf(data: bytes) -> tuple[str, int, bool, str]:
    """Return (text, pages, needs_ocr, warning)."""
    import os

    import pymupdf  # PyMuPDF

    temp_name = None
    source = data
    if len(data) > config.LARGE_FILE_BYTES:
        temp_name = _temp_path(data, ".pdf")
        source = temp_name
    try:
        if temp_name:
            doc = pymupdf.open(source, filetype="pdf")
        else:
            doc = pymupdf.open(stream=source, filetype="pdf")
    finally:
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:  # pragma: no cover - best effort cleanup
                pass
    try:
        if doc.is_encrypted and doc.needs_pass:
            return "", doc.page_count, False, ""
        page_texts: list[str] = []
        total = 0
        for page in doc:
            page_text = page.get_text("text") or ""
            page_texts.append(page_text)
            total += len(page_text.strip())
        pages = doc.page_count
        if pages == 0:
            return "", 0, False, ""
        # Heuristic: a page with near-zero extractable text is likely scanned.
        avg_per_page = total / pages
        if total < config.EMPTY_DOC_MIN_CHARS or avg_per_page < 25:
            sampled = sum(1 for t in page_texts if len(t.strip()) < 25)
            if sampled >= max(1, pages // 2):
                return "", pages, True, ""
            return "", pages, False, ""
        warning = ""
        if pages > 400:
            warning = f"Large PDF ({pages} pages); extraction may take a moment."
        return "\n\n".join(page_texts), pages, False, warning
    finally:
        doc.close()


def _extract_docx(data: bytes) -> tuple[str, int, bool, str]:
    """Extract paragraphs and table cells from a DOCX file."""
    import io
    import os

    import docx  # python-docx

    temp_name = None
    if len(data) > config.LARGE_FILE_BYTES:
        temp_name = _temp_path(data, ".docx")
        document = docx.Document(temp_name)
        try:
            os.unlink(temp_name)
        except OSError:  # pragma: no cover - best effort cleanup
            pass
    else:
        document = docx.Document(io.BytesIO(data))
    parts: list[str] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n".join(parts)
    return text, 1, False, ""


def _extract_text(data: bytes) -> tuple[str, int, bool, str]:
    """Decode a TXT/MD file, trying UTF-8 then Latin-1.

    Very large files are decoded from a bounded prefix: stored documents are
    capped at ``config.MAX_TEXT_CHARS`` anyway, so decoding gigabytes would
    only waste memory.
    """
    prefix_note = ""
    if len(data) > config.TEXT_DECODE_PREFIX_BYTES:
        data = data[: config.TEXT_DECODE_PREFIX_BYTES]
        prefix_note = (
            f"Large text file: only the first "
            f"{config.TEXT_DECODE_PREFIX_BYTES // (1024 * 1024)} MB was decoded "
            "(the stored document is capped at "
            f"{config.MAX_TEXT_CHARS:,} characters regardless)."
        )
    try:
        text = data.decode("utf-8", errors="ignore" if prefix_note else "strict")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
            return (re.sub(r"\r\n?", "\n", text), 1, False,
                    "Decoded using Latin-1 fallback encoding.")
        except UnicodeDecodeError as exc:
            raise ValueError("file is not valid text") from exc
    # Strip a UTF-8 BOM
    if text.startswith("\ufeff"):
        text = text[1:]
    return re.sub(r"\r\n?", "\n", text), 1, False, prefix_note


def preview_text(text: str, limit: int = config.PREVIEW_CHARS) -> str:
    """Return a truncated preview with an ellipsis marker."""
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " …"