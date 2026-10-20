"""SQLite persistence layer for StudyBloom AI.

Every function accepts an optional ``db_path`` so tests can point at a
temporary database. All queries are parameterized.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from typing import Any, Iterable, Optional

import config

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    filename      TEXT    NOT NULL DEFAULT '',
    file_type     TEXT    NOT NULL DEFAULT '',
    file_size     INTEGER NOT NULL DEFAULT 0,
    content_hash  TEXT    NOT NULL DEFAULT '',
    algo          TEXT    NOT NULL DEFAULT 'pasted',
    text_content  TEXT    NOT NULL DEFAULT '',
    char_count    INTEGER NOT NULL DEFAULT 0,
    word_count    INTEGER NOT NULL DEFAULT 0,
    page_count    INTEGER NOT NULL DEFAULT 0,
    status        TEXT    NOT NULL DEFAULT 'ready',
    needs_ocr     INTEGER NOT NULL DEFAULT 0,
    warning       TEXT,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS summaries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    style        TEXT    NOT NULL,
    length       TEXT    NOT NULL,
    content      TEXT    NOT NULL,
    created_at   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS decks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id  INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    title        TEXT    NOT NULL,
    created_at   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS flashcards (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id      INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    question     TEXT    NOT NULL,
    answer       TEXT    NOT NULL,
    difficulty   TEXT    NOT NULL DEFAULT 'Medium',
    card_type    TEXT    NOT NULL DEFAULT 'concept',
    review_status TEXT   NOT NULL DEFAULT 'unseen',
    position     INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS quizzes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id   INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    title         TEXT    NOT NULL,
    difficulty    TEXT    NOT NULL DEFAULT 'Medium',
    question_count INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_questions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id       INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    question_type TEXT    NOT NULL DEFAULT 'mcq',
    question      TEXT    NOT NULL,
    options       TEXT    NOT NULL DEFAULT '[]',
    answer_index  INTEGER,
    short_answer  TEXT,
    explanation   TEXT NOT NULL DEFAULT '',
    position      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id       INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    score         INTEGER NOT NULL DEFAULT 0,
    total         INTEGER NOT NULL DEFAULT 0,
    percentage    REAL    NOT NULL DEFAULT 0.0,
    started_at    TEXT    NOT NULL,
    submitted_at  TEXT
);

CREATE TABLE IF NOT EXISTS quiz_responses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id   INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    question_id  INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    user_answer  TEXT    NOT NULL DEFAULT '',
    is_correct   INTEGER NOT NULL DEFAULT 0,
    answered_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_plans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id   INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    title         TEXT    NOT NULL,
    exam_date     TEXT    NOT NULL,
    minutes_per_day INTEGER NOT NULL DEFAULT 60,
    start_date    TEXT    NOT NULL,
    confidence    TEXT    NOT NULL DEFAULT 'ok',
    priorities    TEXT NOT NULL DEFAULT '[]',
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id      INTEGER NOT NULL REFERENCES revision_plans(id) ON DELETE CASCADE,
    title        TEXT    NOT NULL,
    task_type    TEXT    NOT NULL DEFAULT 'study',
    topic        TEXT    NOT NULL DEFAULT '',
    due_date     TEXT    NOT NULL,
    minutes      INTEGER NOT NULL DEFAULT 30,
    status       TEXT    NOT NULL DEFAULT 'pending',
    created_at   TEXT    NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_summaries_doc   ON summaries(document_id);
CREATE INDEX IF NOT EXISTS idx_cards_deck      ON flashcards(deck_id);
CREATE INDEX IF NOT EXISTS idx_questions_quiz  ON quiz_questions(quiz_id);
CREATE INDEX IF NOT EXISTS idx_attempts_quiz   ON quiz_attempts(quiz_id);
CREATE INDEX IF NOT EXISTS idx_responses_att   ON quiz_responses(attempt_id);
CREATE INDEX IF NOT EXISTS idx_tasks_plan      ON revision_tasks(plan_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due       ON revision_tasks(due_date);
"""

_TS = "%Y-%m-%d %H:%M:%S"


def now() -> str:
    return datetime.now().strftime(_TS)


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------
def _path(db_path: Optional[str] = None) -> str:
    return str(db_path or config.get_db_path())


@contextmanager
def get_conn(db_path: Optional[str] = None):
    conn = sqlite3.connect(_path(db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    """Create all tables if they do not exist (idempotent)."""
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA)


def _rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def _one(cur) -> Optional[dict]:
    row = cur.fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
def add_document(
    title: str,
    filename: str = "",
    file_type: str = "",
    file_size: int = 0,
    content_hash: str = "",
    algo: str = "pasted",
    text_content: str = "",
    page_count: int = 0,
    status: str = "ready",
    needs_ocr: bool = False,
    warning: Optional[str] = None,
    db_path: Optional[str] = None,
) -> int:
    ts = now()
    words = len(text_content.split())
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO documents
               (title, filename, file_type, file_size, content_hash, algo,
                text_content, char_count, word_count, page_count, status,
                needs_ocr, warning, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                title, filename, file_type, file_size, content_hash, algo,
                text_content, len(text_content), words, page_count, status,
                1 if needs_ocr else 0, warning, ts, ts,
            ),
        )
        return int(cur.lastrowid)


def get_document(doc_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        return _one(conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)))


def list_documents(
    search: str = "",
    sort: str = "recent",
    db_path: Optional[str] = None,
) -> list[dict]:
    query = """SELECT id, title, filename, file_type, file_size, char_count,
                      word_count, page_count, status, needs_ocr, warning,
                      algo, created_at, updated_at,
                      LENGTH(text_content) AS text_len
               FROM documents"""
    params: list[Any] = []
    if search:
        query += " WHERE title LIKE ? OR text_content LIKE ?"
        like = f"%{search}%"
        params += [like, like]
    if sort == "oldest":
        query += " ORDER BY created_at ASC, id ASC"
    elif sort == "title":
        query += " ORDER BY title COLLATE NOCASE ASC"
    else:
        query += " ORDER BY created_at DESC, id DESC"
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def find_document_by_hash(content_hash: str, db_path: Optional[str] = None) -> Optional[dict]:
    if not content_hash:
        return None
    with get_conn(db_path) as conn:
        return _one(
            conn.execute(
                "SELECT * FROM documents WHERE content_hash=? ORDER BY id DESC LIMIT 1",
                (content_hash,),
            )
        )


def update_document_title(doc_id: int, title: str, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE documents SET title=?, updated_at=? WHERE id=?",
            (title.strip(), now(), doc_id),
        )
        return cur.rowcount > 0


def delete_document(doc_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------
def save_summary(document_id: int, style: str, length: str, content: str,
                 db_path: Optional[str] = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO summaries (document_id, style, length, content, created_at) VALUES (?,?,?,?,?)",
            (document_id, style, length, content, now()),
        )
        return int(cur.lastrowid)


def list_summaries(document_id: Optional[int] = None, search: str = "",
                   db_path: Optional[str] = None) -> list[dict]:
    query = """SELECT s.*, d.title AS document_title
               FROM summaries s LEFT JOIN documents d ON d.id = s.document_id"""
    params: list[Any] = []
    clauses = []
    if document_id:
        clauses.append("s.document_id = ?")
        params.append(document_id)
    if search:
        clauses.append("(s.content LIKE ? OR d.title LIKE ? OR s.style LIKE ?)")
        params += [f"%{search}%"] * 3
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY s.created_at DESC, s.id DESC"
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def get_summary(summary_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        return _one(conn.execute(
            "SELECT s.*, d.title AS document_title FROM summaries s "
            "LEFT JOIN documents d ON d.id=s.document_id WHERE s.id=?",
            (summary_id,),
        ))


def delete_summary(summary_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        return conn.execute("DELETE FROM summaries WHERE id=?", (summary_id,)).rowcount > 0


# ---------------------------------------------------------------------------
# Flashcard decks & cards
# ---------------------------------------------------------------------------
def create_deck(title: str, document_id: Optional[int] = None,
                db_path: Optional[str] = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO decks (title, document_id, created_at) VALUES (?,?,?)",
            (title, document_id, now()),
        )
        return int(cur.lastrowid)


def get_deck(deck_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        return _one(conn.execute(
            """SELECT dk.*, d.title AS document_title,
                      (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = dk.id) AS card_count,
                      (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = dk.id
                         AND c.review_status = 'known') AS known_count
               FROM decks dk LEFT JOIN documents d ON d.id = dk.document_id
               WHERE dk.id = ?""",
            (deck_id,),
        ))


def list_decks(document_id: Optional[int] = None, search: str = "",
               sort: str = "recent", db_path: Optional[str] = None) -> list[dict]:
    query = """SELECT dk.*, d.title AS document_title,
                      (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = dk.id) AS card_count,
                      (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = dk.id
                         AND c.review_status = 'known') AS known_count
               FROM decks dk LEFT JOIN documents d ON d.id = dk.document_id"""
    params: list[Any] = []
    if document_id:
        query += " WHERE dk.document_id = ?"
        params.append(document_id)
    if search:
        sep = "WHERE" if not params else "AND"
        query += f" {sep} (dk.title LIKE ? OR d.title LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    if sort == "oldest":
        query += " ORDER BY dk.created_at ASC, dk.id ASC"
    elif sort == "title":
        query += " ORDER BY dk.title COLLATE NOCASE ASC"
    else:
        query += " ORDER BY dk.created_at DESC, dk.id DESC"
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def delete_deck(deck_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        return conn.execute("DELETE FROM decks WHERE id=?", (deck_id,)).rowcount > 0


def add_card(deck_id: int, question: str, answer: str, difficulty: str = "Medium",
             card_type: str = "concept", position: int = 0,
             db_path: Optional[str] = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO flashcards
               (deck_id, question, answer, difficulty, card_type, position, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (deck_id, question, answer, difficulty, card_type, position, now()),
        )
        return int(cur.lastrowid)


def add_cards(deck_id: int, cards: Iterable[dict],
              db_path: Optional[str] = None) -> list[int]:
    return [
        add_card(
            deck_id,
            c.get("question", "").strip(),
            c.get("answer", "").strip(),
            c.get("difficulty", "Medium"),
            c.get("type", c.get("card_type", "concept")),
            i,
            db_path,
        )
        for i, c in enumerate(cards)
    ]


def list_cards(deck_id: int, db_path: Optional[str] = None) -> list[dict]:
    with get_conn(db_path) as conn:
        return _rows(conn.execute(
            "SELECT * FROM flashcards WHERE deck_id=? ORDER BY position ASC, id ASC",
            (deck_id,),
        ))


def update_card(card_id: int, question: Optional[str] = None, answer: Optional[str] = None,
                difficulty: Optional[str] = None, db_path: Optional[str] = None) -> bool:
    fields, params = [], []
    if question is not None:
        fields.append("question=?")
        params.append(question)
    if answer is not None:
        fields.append("answer=?")
        params.append(answer)
    if difficulty is not None:
        fields.append("difficulty=?")
        params.append(difficulty)
    if not fields:
        return False
    params.append(card_id)
    with get_conn(db_path) as conn:
        return conn.execute(
            f"UPDATE flashcards SET {', '.join(fields)} WHERE id=?", params
        ).rowcount > 0


def set_card_status(card_id: int, status: str, db_path: Optional[str] = None) -> bool:
    if status not in ("unseen", "known", "review"):
        raise ValueError("status must be one of: unseen, known, review")
    with get_conn(db_path) as conn:
        return conn.execute(
            "UPDATE flashcards SET review_status=? WHERE id=?", (status, card_id)
        ).rowcount > 0


def delete_card(card_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        return conn.execute("DELETE FROM flashcards WHERE id=?", (card_id,)).rowcount > 0


# ---------------------------------------------------------------------------
# Quizzes
# ---------------------------------------------------------------------------
def create_quiz(title: str, difficulty: str, questions: list[dict],
                document_id: Optional[int] = None,
                db_path: Optional[str] = None) -> int:
    ts = now()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO quizzes (document_id, title, difficulty, question_count, created_at)
               VALUES (?,?,?,?,?)""",
            (document_id, title, difficulty, len(questions), ts),
        )
        quiz_id = int(cur.lastrowid)
        for i, q in enumerate(questions):
            conn.execute(
                """INSERT INTO quiz_questions
                   (quiz_id, question_type, question, options, answer_index,
                    short_answer, explanation, position)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    quiz_id,
                    q.get("type", "mcq"),
                    q.get("question", "").strip(),
                    json.dumps(q.get("options", [])),
                    q.get("answer_index") if q.get("type") in ("mcq", "tf") else None,
                    q.get("short_answer") if q.get("type") == "short" else None,
                    q.get("explanation", ""),
                    i,
                ),
            )
        return quiz_id


def get_quiz(quiz_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        return _one(conn.execute(
            """SELECT q.*, d.title AS document_title,
                      (SELECT COUNT(*) FROM quiz_attempts a WHERE a.quiz_id = q.id
                         AND a.submitted_at IS NOT NULL) AS attempt_count,
                      (SELECT ROUND(AVG(a.percentage),1) FROM quiz_attempts a
                         WHERE a.quiz_id = q.id AND a.submitted_at IS NOT NULL) AS best_pct
               FROM quizzes q LEFT JOIN documents d ON d.id = q.document_id
               WHERE q.id = ?""",
            (quiz_id,),
        ))


def list_quizzes(document_id: Optional[int] = None, search: str = "",
                 db_path: Optional[str] = None) -> list[dict]:
    query = """SELECT q.*, d.title AS document_title,
                      (SELECT COUNT(*) FROM quiz_attempts a WHERE a.quiz_id = q.id
                         AND a.submitted_at IS NOT NULL) AS attempt_count,
                      (SELECT ROUND(AVG(a.percentage),1) FROM quiz_attempts a
                         WHERE a.quiz_id = q.id AND a.submitted_at IS NOT NULL) AS avg_pct
               FROM quizzes q LEFT JOIN documents d ON d.id = q.document_id"""
    params: list[Any] = []
    if document_id:
        query += " WHERE q.document_id = ?"
        params.append(document_id)
    if search:
        sep = "WHERE" if not params else "AND"
        query += f" {sep} (q.title LIKE ? OR d.title LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    query += " ORDER BY q.created_at DESC, q.id DESC"
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def delete_quiz(quiz_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        return conn.execute("DELETE FROM quizzes WHERE id=?", (quiz_id,)).rowcount > 0


def list_questions(quiz_id: int, db_path: Optional[str] = None) -> list[dict]:
    with get_conn(db_path) as conn:
        rows = _rows(conn.execute(
            "SELECT * FROM quiz_questions WHERE quiz_id=? ORDER BY position ASC, id ASC",
            (quiz_id,),
        ))
    for r in rows:
        try:
            r["options"] = json.loads(r.get("options") or "[]")
        except json.JSONDecodeError:
            r["options"] = []
    return rows


def start_attempt(quiz_id: int, db_path: Optional[str] = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO quiz_attempts (quiz_id, started_at) VALUES (?,?)",
            (quiz_id, now()),
        )
        return int(cur.lastrowid)


def save_responses(attempt_id: int, responses: list[dict],
                   db_path: Optional[str] = None) -> None:
    ts = now()
    with get_conn(db_path) as conn:
        for r in responses:
            conn.execute(
                """INSERT INTO quiz_responses
                   (attempt_id, question_id, user_answer, is_correct, answered_at)
                   VALUES (?,?,?,?,?)""",
                (
                    attempt_id, r["question_id"], str(r.get("user_answer", "")),
                    1 if r.get("is_correct") else 0, ts,
                ),
            )


def submit_attempt(attempt_id: int, score: int, total: int,
                   db_path: Optional[str] = None) -> None:
    pct = round((score / total) * 100, 1) if total else 0.0
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE quiz_attempts SET score=?, total=?, percentage=?, submitted_at=? WHERE id=?",
            (score, total, pct, now(), attempt_id),
        )


def get_attempt(attempt_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        return _one(conn.execute("SELECT * FROM quiz_attempts WHERE id=?", (attempt_id,)))


def list_attempts(quiz_id: Optional[int] = None, document_id: Optional[int] = None,
                  limit: int = 50, db_path: Optional[str] = None) -> list[dict]:
    query = """SELECT a.*, q.title AS quiz_title, q.difficulty, d.title AS document_title
               FROM quiz_attempts a
               JOIN quizzes q ON q.id = a.quiz_id
               LEFT JOIN documents d ON d.id = q.document_id
               WHERE a.submitted_at IS NOT NULL"""
    params: list[Any] = []
    if quiz_id:
        query += " AND a.quiz_id = ?"
        params.append(quiz_id)
    if document_id:
        query += " AND q.document_id = ?"
        params.append(document_id)
    query += " ORDER BY a.submitted_at DESC LIMIT ?"
    params.append(limit)
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def list_responses(attempt_id: int, db_path: Optional[str] = None) -> list[dict]:
    with get_conn(db_path) as conn:
        return _rows(conn.execute(
            "SELECT * FROM quiz_responses WHERE attempt_id=?", (attempt_id,)
        ))


# ---------------------------------------------------------------------------
# Revision plans
# ---------------------------------------------------------------------------
def create_plan(title: str, exam_date: str, minutes_per_day: int, start_date: str,
                confidence: str, priorities: list[str], document_id: Optional[int] = None,
                db_path: Optional[str] = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO revision_plans
               (document_id, title, exam_date, minutes_per_day, start_date,
                confidence, priorities, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (document_id, title, exam_date, minutes_per_day, start_date,
             confidence, json.dumps(priorities), now()),
        )
        return int(cur.lastrowid)


def add_tasks(plan_id: int, tasks: list[dict],
              db_path: Optional[str] = None) -> list[int]:
    ids = []
    ts = now()
    with get_conn(db_path) as conn:
        for t in tasks:
            cur = conn.execute(
                """INSERT INTO revision_tasks
                   (plan_id, title, task_type, topic, due_date, minutes, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    plan_id, t["title"], t.get("task_type", "study"),
                    t.get("topic", ""), t["due_date"], int(t.get("minutes", 30)),
                    t.get("status", "pending"), ts,
                ),
            )
            ids.append(int(cur.lastrowid))
    return ids


def get_plan(plan_id: int, db_path: Optional[str] = None) -> Optional[dict]:
    with get_conn(db_path) as conn:
        plan = _one(conn.execute(
            """SELECT p.*, d.title AS document_title FROM revision_plans p
               LEFT JOIN documents d ON d.id = p.document_id WHERE p.id=?""",
            (plan_id,),
        ))
    if plan:
        try:
            plan["priorities"] = json.loads(plan.get("priorities") or "[]")
        except json.JSONDecodeError:
            plan["priorities"] = []
    return plan


def list_plans(document_id: Optional[int] = None,
               db_path: Optional[str] = None) -> list[dict]:
    query = """SELECT p.*, d.title AS document_title,
                      (SELECT COUNT(*) FROM revision_tasks t WHERE t.plan_id = p.id) AS task_count,
                      (SELECT COUNT(*) FROM revision_tasks t WHERE t.plan_id = p.id
                         AND t.status = 'done') AS done_count
               FROM revision_plans p LEFT JOIN documents d ON d.id = p.document_id"""
    params: list[Any] = []
    if document_id:
        query += " WHERE p.document_id = ?"
        params.append(document_id)
    query += " ORDER BY p.created_at DESC, p.id DESC"
    with get_conn(db_path) as conn:
        return _rows(conn.execute(query, params))


def list_tasks(plan_id: int, db_path: Optional[str] = None) -> list[dict]:
    with get_conn(db_path) as conn:
        return _rows(conn.execute(
            "SELECT * FROM revision_tasks WHERE plan_id=? ORDER BY due_date ASC, id ASC",
            (plan_id,),
        ))


def set_task_status(task_id: int, status: str, db_path: Optional[str] = None) -> bool:
    if status not in ("pending", "done"):
        raise ValueError("status must be 'pending' or 'done'")
    completed = now() if status == "done" else None
    with get_conn(db_path) as conn:
        return conn.execute(
            "UPDATE revision_tasks SET status=?, completed_at=? WHERE id=?",
            (status, completed, task_id),
        ).rowcount > 0


def update_task(task_id: int, title: Optional[str] = None, due_date: Optional[str] = None,
                minutes: Optional[int] = None, db_path: Optional[str] = None) -> bool:
    fields, params = [], []
    if title is not None:
        fields.append("title=?")
        params.append(title)
    if due_date is not None:
        fields.append("due_date=?")
        params.append(due_date)
    if minutes is not None:
        fields.append("minutes=?")
        params.append(minutes)
    if not fields:
        return False
    params.append(task_id)
    with get_conn(db_path) as conn:
        return conn.execute(
            f"UPDATE revision_tasks SET {', '.join(fields)} WHERE id=?", params
        ).rowcount > 0


def delete_plan(plan_id: int, db_path: Optional[str] = None) -> bool:
    with get_conn(db_path) as conn:
        return conn.execute("DELETE FROM revision_plans WHERE id=?", (plan_id,)).rowcount > 0


def upcoming_tasks(days: int = 14, limit: int = 8,
                   db_path: Optional[str] = None) -> list[dict]:
    today = date.today().isoformat()
    horizon = (date.today() + timedelta(days=days)).isoformat()
    with get_conn(db_path) as conn:
        return _rows(conn.execute(
            """SELECT t.*, p.title AS plan_title FROM revision_tasks t
               JOIN revision_plans p ON p.id = t.plan_id
               WHERE t.status='pending' AND t.due_date >= ? AND t.due_date <= ?
               ORDER BY t.due_date ASC LIMIT ?""",
            (today, horizon, limit),
        ))


# ---------------------------------------------------------------------------
# Dashboard statistics (all computed from real records)
# ---------------------------------------------------------------------------
def dashboard_stats(db_path: Optional[str] = None) -> dict:
    with get_conn(db_path) as conn:
        docs = conn.execute("SELECT COUNT(*) c FROM documents").fetchone()["c"]
        cards = conn.execute("SELECT COUNT(*) c FROM flashcards").fetchone()["c"]
        decks = conn.execute("SELECT COUNT(*) c FROM decks").fetchone()["c"]
        quizzes = conn.execute(
            "SELECT COUNT(DISTINCT quiz_id) c FROM quiz_attempts WHERE submitted_at IS NOT NULL"
        ).fetchone()["c"]
        attempts = conn.execute(
            "SELECT COUNT(*) c, AVG(percentage) a FROM quiz_attempts WHERE submitted_at IS NOT NULL"
        ).fetchone()
        summaries = conn.execute("SELECT COUNT(*) c FROM summaries").fetchone()["c"]
        plans = conn.execute("SELECT COUNT(*) c FROM revision_plans").fetchone()["c"]
        tasks_done = conn.execute(
            "SELECT COUNT(*) c FROM revision_tasks WHERE status='done'"
        ).fetchone()["c"]
        tasks_total = conn.execute("SELECT COUNT(*) c FROM revision_tasks").fetchone()["c"]

        recent_docs = _rows(conn.execute(
            """SELECT id, title, file_type, word_count, created_at FROM documents
               ORDER BY created_at DESC LIMIT 5"""
        ))
        recent_summaries = _rows(conn.execute(
            """SELECT s.id, s.style, s.created_at, d.title AS document_title
               FROM summaries s LEFT JOIN documents d ON d.id = s.document_id
               ORDER BY s.created_at DESC LIMIT 4"""
        ))
        recent_attempts = _rows(conn.execute(
            """SELECT a.id, a.percentage, a.submitted_at, q.title AS quiz_title
               FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.submitted_at IS NOT NULL
               ORDER BY a.submitted_at DESC LIMIT 5"""
        ))
        activity = _rows(conn.execute(
            """SELECT substr(created_at,1,10) AS day, COUNT(*) AS count FROM documents
               GROUP BY substr(created_at,1,10)
               UNION ALL
               SELECT substr(created_at,1,10), COUNT(*) FROM summaries
               GROUP BY substr(created_at,1,10)
               UNION ALL
               SELECT substr(created_at,1,10), COUNT(*) FROM decks
               GROUP BY substr(created_at,1,10)
               UNION ALL
               SELECT substr(created_at,1,10), COUNT(*) FROM quizzes
               GROUP BY substr(created_at,1,10)"""
        ))
        weak = _rows(conn.execute(
            """SELECT q.title AS quiz_title, d.title AS document_title,
                      COUNT(*) AS wrong, COUNT(DISTINCT a.id) AS attempts
               FROM quiz_responses r
               JOIN quiz_questions qq ON qq.id = r.question_id
               JOIN quizzes q ON q.id = qq.quiz_id
               JOIN quiz_attempts a ON a.id = r.attempt_id
               LEFT JOIN documents d ON d.id = q.document_id
               WHERE r.is_correct = 0 AND a.submitted_at IS NOT NULL
               GROUP BY q.id ORDER BY wrong DESC LIMIT 5"""
        ))

    attempts_total = attempts["c"] or 0
    avg_score = round(attempts["a"] or 0.0, 1) if attempts_total else None

    return {
        "documents": docs,
        "cards": cards,
        "decks": decks,
        "quizzes_completed": quizzes,
        "attempts_total": attempts_total,
        "average_score": avg_score,
        "summaries": summaries,
        "plans": plans,
        "tasks_done": tasks_done,
        "tasks_total": tasks_total,
        "recent_documents": recent_docs,
        "recent_summaries": recent_summaries,
        "recent_attempts": recent_attempts,
        "activity": activity,
        "weak_quizzes": weak,
    }


def weak_topics(document_id: Optional[int] = None, limit: int = 6,
                db_path: Optional[str] = None) -> list[str]:
    """Return keyword topics from incorrectly answered questions (real data)."""
    query = """SELECT qq.question FROM quiz_responses r
               JOIN quiz_questions qq ON qq.id = r.question_id
               JOIN quiz_attempts a ON a.id = r.attempt_id
               JOIN quizzes q ON q.id = qq.quiz_id
               WHERE r.is_correct = 0 AND a.submitted_at IS NOT NULL"""
    params: list[Any] = []
    if document_id:
        query += " AND q.document_id = ?"
        params.append(document_id)
    with get_conn(db_path) as conn:
        questions = [row["question"] for row in conn.execute(query, params)]
    return _keywords(questions, limit)


def _keywords(texts: list[str], limit: int) -> list[str]:
    """Lightweight keyword extraction with sklearn, with a simple fallback."""
    if not texts:
        return []
    joined = " ".join(texts)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer

        vectorizer = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), max_features=200
        )
        X = vectorizer.fit_transform([joined])
        scores = zip(vectorizer.get_feature_names_out().tolist(), X.toarray()[0])
        ranked = sorted(scores, key=lambda t: t[1], reverse=True)
        return [w for w, s in ranked if s > 0][:limit]
    except Exception:
        words = [w.lower() for w in joined.split() if len(w) > 4]
        seen, out = set(), []
        for w in words:
            if w not in seen:
                seen.add(w)
                out.append(w)
            if len(out) >= limit:
                break
        return out