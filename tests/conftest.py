"""Shared pytest fixtures for StudyBloom AI."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config

SAMPLE_TEXT = """\
Binary search is an efficient algorithm for finding an item in a sorted list.
It works by repeatedly dividing the search interval in half. If the middle value
is too small, search the right half; otherwise search the left half.

The time complexity of binary search is O(log n) in the worst case, which makes
it much faster than linear search for large datasets. The list must be sorted
before binary search can be applied.

A binary search tree (BST) is a node-based binary tree where each node has at
most two children. The left subtree contains keys smaller than the node, and
the right subtree contains keys larger than the node.

Hash tables map keys to values using a hash function. Collisions occur when two
keys hash to the same bucket and can be resolved with chaining or open addressing.
"""


@pytest.fixture()
def sample_text() -> str:
    return SAMPLE_TEXT


@pytest.fixture()
def db_path(tmp_path, monkeypatch) -> str:
    """A fresh temporary SQLite database for each test.

    Also points the app's default DB (used by services) at this file, so
    service-layer calls and explicit ``db_path=`` calls hit the same database.
    """
    path = str(tmp_path / "test_studybloom.db")
    monkeypatch.setenv("STUDYBLOOM_DB_PATH", path)
    return path


@pytest.fixture(autouse=True)
def _clean_llm_env(monkeypatch):
    """Make sure tests never pick up a real API key from the environment."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    yield


@pytest.fixture()
def ready_doc(db_path, sample_text) -> int:
    """Seed a ready document and return its id."""
    import database as db

    db.init_db(db_path)
    return db.add_document(
        title="Algorithms notes",
        filename="alg.txt",
        file_type="txt",
        file_size=len(sample_text),
        content_hash="abc123",
        algo="upload",
        text_content=sample_text,
        db_path=db_path,
    )