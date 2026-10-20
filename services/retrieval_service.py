"""Lightweight passage retrieval for document-grounded Q&A.

Default strategy: character-window chunking + TF-IDF (scikit-learn) with a
keyword-overlap fallback for tiny documents. The interface is intentionally
small so an embedding-based retriever can be swapped in later.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

import config


@dataclass
class Chunk:
    index: int
    text: str
    start: int
    end: int

    @property
    def label(self) -> str:
        """Human-friendly source label (character range approximates page/section)."""
        return f"passage {self.index + 1} (chars {self.start:,}–{self.end:,})"


@dataclass
class SearchResult:
    chunk: Chunk
    score: float


_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "else", "when", "of",
    "to", "in", "on", "at", "for", "with", "by", "from", "as", "is", "are",
    "was", "were", "be", "been", "being", "it", "this", "that", "these",
    "those", "what", "which", "who", "whom", "how", "why", "where", "do",
    "does", "did", "can", "could", "should", "would", "will", "shall", "may",
    "might", "must", "not", "no", "yes", "you", "your", "i", "we", "they",
    "he", "she", "my", "me", "us", "them", "his", "her", "our", "their",
    "about", "into", "than", "so", "such", "here", "there", "all", "any",
    "some", "more", "most", "other", "also", "please", "give", "explain",
}


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 1]


def content_tokens(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in _STOPWORDS]


def chunk_text(text: str, size: int = config.CHUNK_SIZE,
               overlap: int = config.CHUNK_OVERLAP) -> list[Chunk]:
    """Split text into overlapping character windows, preferring paragraph edges."""
    text = (text or "").strip()
    if not text:
        return []
    size = max(200, size)
    overlap = max(0, min(overlap, size // 2))
    chunks: list[Chunk] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            window = text[start:end]
            # Prefer to break at a paragraph or sentence boundary
            boundary = max(window.rfind("\n\n"), window.rfind(". "))
            if boundary > size // 3 and end - boundary <= size // 3:
                end = start + boundary + 1
        chunk_text_value = text[start:end].strip()
        if chunk_text_value:
            chunks.append(Chunk(index=len(chunks), text=chunk_text_value, start=start, end=end))
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


class TfidfRetriever:
    """TF-IDF cosine-similarity retriever over a list of chunks."""

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self._vectorizer = None
        self._matrix = None
        if not chunks:
            return
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer

            corpus = [c.text for c in chunks]
            if len(set(c.lower() for c in corpus)) == 1 and len(chunks) == 1:
                # sklearn refuses a single-document corpus with stop_words
                vectorizer = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
            else:
                vectorizer = TfidfVectorizer(
                    ngram_range=(1, 2), lowercase=True, stop_words="english"
                )
            self._matrix = vectorizer.fit_transform(corpus)
            self._vectorizer = vectorizer
        except Exception:
            self._vectorizer = None
            self._matrix = None

    def search(self, query: str, k: int = config.RETRIEVAL_TOP_K) -> list[SearchResult]:
        if not self.chunks:
            return []
        if self._vectorizer is not None and self._matrix is not None:
            try:
                q_vec = self._vectorizer.transform([query])
                sims = (self._matrix @ q_vec.T).toarray().ravel()
                order = sims.argsort()[::-1]
                results = [
                    SearchResult(chunk=self.chunks[i], score=float(sims[i]))
                    for i in order[:k]
                    if sims[i] > 0
                ]
                if results:
                    return results
            except Exception:
                pass
        return self._keyword_search(query, k)

    def _keyword_search(self, query: str, k: int) -> list[SearchResult]:
        query_tokens = set(content_tokens(query))
        if not query_tokens:
            return []
        scored: list[SearchResult] = []
        for chunk in self.chunks:
            tokens = content_tokens(chunk.text)
            if not tokens:
                continue
            overlap = query_tokens & set(tokens)
            if not overlap:
                continue
            density = len(overlap) / math.sqrt(len(tokens) + 1)
            score = len(overlap) / len(query_tokens) * 0.6 + density * 0.4
            scored.append(SearchResult(chunk=chunk, score=round(score, 4)))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:k]


def retrieve(
    query: str,
    document_text: str,
    k: int = config.RETRIEVAL_TOP_K,
    chunk_size: int = config.CHUNK_SIZE,
    min_score: Optional[float] = None,
) -> list[SearchResult]:
    """Convenience API: chunk the document and return the top-*k* passages."""
    chunks = chunk_text(document_text, size=chunk_size)
    retriever = TfidfRetriever(chunks)
    results = retriever.search(query, k=k)
    threshold = config.MIN_RELEVANCE_SCORE if min_score is None else min_score
    return [r for r in results if r.score >= threshold]


def build_context(results: list[SearchResult], max_chars: int = config.MAX_PROMPT_CHARS) -> str:
    """Build the grounded context block sent to the LLM."""
    parts: list[str] = []
    used = 0
    for i, res in enumerate(results, 1):
        block = f"[Passage {i} | {res.chunk.label}]\n{res.chunk.text}\n"
        if used + len(block) > max_chars:
            remaining = max_chars - used
            if remaining > 200:
                parts.append(block[:remaining] + " …\n")
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)