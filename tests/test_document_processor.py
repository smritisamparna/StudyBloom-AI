"""Document extraction tests: TXT, PDF, DOCX, invalid and empty uploads."""

from __future__ import annotations

import io

import pytest

import config
from services import document_processor
from utils.validators import validate_file


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------
def test_validate_file_rejects_bad_inputs():
    assert validate_file("notes.pdf", 100)[0] is True
    ok, msg = validate_file("malware.exe", 100)
    assert not ok and "Unsupported" in msg
    ok, msg = validate_file("", 100)
    assert not ok
    ok, msg = validate_file("empty.txt", 0)
    assert not ok and "empty" in msg.lower()
    ok, msg = validate_file("big.pdf", config.MAX_FILE_SIZE_BYTES + 1)
    assert not ok and "exceeds" in msg


def test_file_hash_is_stable():
    assert document_processor.file_hash(b"abc") == document_processor.file_hash(b"abc")
    assert document_processor.file_hash(b"abc") != document_processor.file_hash(b"abd")


# ---------------------------------------------------------------------------
# TXT / pasted
# ---------------------------------------------------------------------------
def test_extract_txt_utf8_and_bom():
    body = "Café résumé notes about recursion.\nSecond line."
    result = document_processor.process_upload("notes.txt", ("\ufeff" + body).encode("utf-8"))
    assert result.ok
    assert "recursion" in result.text
    assert result.word_count > 5
    assert not result.needs_ocr


def test_extract_txt_latin1_fallback():
    body = "Notes on naïve résumé encoding: café naïveté, résumé, jalapeño. " * 3
    result = document_processor.process_upload("old.txt", body.encode("latin-1"))
    assert result.ok
    assert "café" in result.text
    assert result.warning  # fallback encoding is reported to the user


def test_rejects_wrong_extension():
    result = document_processor.process_upload("app.exe", b"MZ binary junk")
    assert not result.ok
    assert "Unsupported" in result.error


def test_rejects_empty_file():
    result = document_processor.process_upload("empty.txt", b"")
    assert not result.ok


def test_text_file_with_garbage_bytes_is_handled():
    # Zero bytes decode fine in latin-1 but produce no useful text
    result = document_processor.process_upload("weird.txt", b"\x00\x01\x02")
    assert not result.ok
    assert result.error  # a clear message, not an exception


# ---------------------------------------------------------------------------
# Pasted text
# ---------------------------------------------------------------------------
def test_pasted_text_validation():
    short = document_processor.process_pasted_text("t", "too short")
    assert not short.ok

    good = document_processor.process_pasted_text(
        "Lecture 4", "Notes on quicksort and merge sort. " * 5
    )
    assert good.ok
    assert good.word_count > 20

    huge = document_processor.process_pasted_text("t", "x" * (config.MAX_TEXT_CHARS + 50))
    assert huge.ok
    assert huge.char_count == config.MAX_TEXT_CHARS
    assert "truncated" in huge.warning.lower()


# ---------------------------------------------------------------------------
# PDF (created in-memory with PyMuPDF)
# ---------------------------------------------------------------------------
def _make_pdf(pages_text: list[str]) -> bytes:
    import pymupdf  # PyMuPDF writes real PDFs for extraction tests

    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def test_extract_pdf_with_text():
    pdf = _make_pdf([
        "Chapter 1: Quicksort partitions an array around a pivot element.",
        "Chapter 2: Merge sort divides the array recursively then merges.",
    ])
    result = document_processor.process_upload("notes.pdf", pdf)
    assert result.ok, result.error
    assert "Quicksort" in result.text
    assert result.page_count == 2
    assert result.file_type == "pdf"


def test_scanned_pdf_flags_ocr_instead_of_faking_text():
    scanned = _make_pdf(["", ""])  # pages with no text layer
    result = document_processor.process_upload("scan.pdf", scanned)
    assert not result.ok
    assert result.needs_ocr
    assert "OCR" in result.error
    assert result.text == ""


def test_corrupted_pdf_returns_error_not_crash():
    result = document_processor.process_upload("broken.pdf", b"%PDF-1.7 garbage not a pdf")
    assert not result.ok
    assert result.error  # graceful failure message

# ---------------------------------------------------------------------------
# 500 MB upload limit + large-file handling
# ---------------------------------------------------------------------------
def test_default_upload_limit_is_500_mb():
    assert config.MAX_FILE_SIZE_MB == 500
    assert config.MAX_FILE_SIZE_BYTES == 500 * 1024 * 1024


def test_streamlit_config_enforces_500_mb_server_side():
    toml_path = config.BASE_DIR / ".streamlit" / "config.toml"
    content = toml_path.read_text()
    assert "maxUploadSize = 500" in content
    assert "showSidebarNavigation = false" in content


def test_validate_file_accepts_previously_rejected_sizes():
    # 250 MB used to be rejected by the old 200 MB Streamlit default.
    ok, msg = validate_file("lecture.pdf", 250 * 1024 * 1024)
    assert ok, msg
    ok, msg = validate_file("notes.docx", 499 * 1024 * 1024)
    assert ok, msg


def test_validate_file_still_rejects_above_limit():
    ok, msg = validate_file("huge.pdf", 501 * 1024 * 1024)
    assert not ok
    assert "500" in msg


def test_large_text_file_is_prefix_decoded_and_capped():
    big = b"Alpha beta gamma delta epsilon zeta. " * 300_000  # ~10 MB
    assert len(big) > config.TEXT_DECODE_PREFIX_BYTES
    result = document_processor.process_upload("big.txt", big)
    assert result.ok, result.error
    assert result.char_count == config.MAX_TEXT_CHARS
    assert "MB was decoded" in result.warning or "truncated" in result.warning


def test_large_pdf_uses_temp_file_and_cleans_up(monkeypatch):
    """Files above LARGE_FILE_BYTES spill to a safe temp file, then unlink."""
    import os
    import tempfile

    pdf = _make_pdf(["Chapter 1: Quicksort partitions an array around a pivot."])
    monkeypatch.setattr(config, "LARGE_FILE_BYTES", 10)  # force the temp-file path
    before = set(os.listdir(tempfile.gettempdir()))
    result = document_processor.process_upload("big.pdf", pdf)
    assert result.ok, result.error
    assert "pivot" in result.text
    after = set(os.listdir(tempfile.gettempdir()))
    assert after == before, "temporary extraction file was not cleaned up"
