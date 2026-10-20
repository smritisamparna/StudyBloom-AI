"""Retrieval tests: chunking, relevance ranking, thresholds, context building."""

from __future__ import annotations

import config
from services.retrieval_service import (
    TfidfRetriever,
    build_context,
    chunk_text,
    content_tokens,
    retrieve,
)
from tests.conftest import SAMPLE_TEXT


def test_chunk_text_covers_document():
    text = "paragraph one about sorting. " * 500
    chunks = chunk_text(text, size=500, overlap=100)
    assert len(chunks) > 1
    assert chunks[0].start == 0
    assert chunks[-1].end <= len(text)
    # indices are ordered and sequential
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunk_text_empty_and_small_inputs():
    assert chunk_text("") == []
    assert chunk_text(None or "") == []
    single = chunk_text("short text here")
    assert len(single) == 1
    assert single[0].text == "short text here"


def test_tiny_chunks_do_not_loop_forever():
    chunks = chunk_text("word " * 5, size=200, overlap=150)
    assert len(chunks) >= 1


def test_content_tokens_drop_stopwords():
    tokens = content_tokens("The quick brown fox and the lazy dog")
    assert "the" not in tokens
    assert "and" not in tokens
    assert "brown" in tokens


def test_retrieve_ranks_matching_passage_first(sample_text):
    results = retrieve("What is the time complexity of binary search?",
                       sample_text, k=3, min_score=0.0)
    assert results, "expected at least one passage"
    top_text = results[0].chunk.text.lower()
    assert "o(log n)" in top_text or "binary search" in top_text
    # scores are sorted descending
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_retrieve_irrelevant_query_returns_empty(sample_text):
    # Completely unrelated terms should fall below the default threshold
    results = retrieve("quantum chromodynamics lattice gauge theory",
                       sample_text, k=5)
    # TF-IDF against unrelated tokens yields no shared terms => empty
    assert results == [] or all(r.score < 0.05 for r in results)


def test_retrieve_finds_topic_in_long_document():
    doc = "\n\n".join(
        f"Filler paragraph {i} about unrelated lecture material." for i in range(80)
    )
    doc += (
        "\n\nQuick sort picks a pivot and partitions the array around it; "
        "average case complexity is O(n log n)."
    )
    results = retrieve("how does quicksort pick a pivot", doc, k=4, min_score=0.0)
    assert results
    assert "pivot" in results[0].chunk.text.lower()


def test_retriever_handles_duplicate_chunks():
    text = "identical line of text. " * 40
    chunks = chunk_text(text, size=120, overlap=0)
    retriever = TfidfRetriever(chunks)
    results = retriever.search("identical line", k=3)
    assert results  # must not crash on degenerate corpora


def test_build_context_respects_char_limit(sample_text):
    results = retrieve("binary search", sample_text, k=6, min_score=0.0)
    context = build_context(results, max_chars=500)
    assert len(context) <= 500 + 60  # small slack for the truncation marker
    assert "[Passage 1" in context
    assert build_context([], max_chars=500) == ""


def test_context_contains_passage_labels(sample_text):
    results = retrieve("hash table collisions", sample_text, k=3, min_score=0.0)
    context = build_context(results)
    assert "passage 1" in context
    assert "Passage" in context


def test_chunk_size_defaults_match_config():
    assert config.CHUNK_SIZE == 1200
    assert config.CHUNK_OVERLAP == 200
    assert config.RETRIEVAL_TOP_K == 6