"""Study Library — upload, search, rename, delete study documents."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

import config
import database as db
from services import document_processor
from utils import helpers as h
from utils.validators import validate_file

st.set_page_config(page_title="Study Library · StudyBloom AI", page_icon="📚", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()

h.sidebar()

h.page_header(
    title="Study Library",
    eyebrow="Workspace",
    icon=":material/library_books:",
    subtitle=(
        f"Upload PDF, DOCX or TXT files (max {config.MAX_FILE_SIZE_MB:g} MB each), "
        "or paste your notes directly. Everything is stored locally in SQLite."
    ),
)

# ---------------------------------------------------------------------------
# Upload area
# ---------------------------------------------------------------------------
h.section("Add study material")
upload_tab, paste_tab = st.tabs(["⬆️ Upload a file", "📋 Paste text"])

with upload_tab:
    uploaded = st.file_uploader(
        "Choose a file",
        type=[e.lstrip(".") for e in sorted(config.ALLOWED_EXTENSIONS)],
        help=f"Allowed: {', '.join(sorted(config.ALLOWED_EXTENSIONS))} · "
             f"max {config.MAX_FILE_SIZE_MB:g} MB",
    )
    if uploaded is not None and uploaded.size:
        size = getattr(uploaded, "size", 0)
        ok, message = validate_file(uploaded.name, size)
        if not ok:
            st.error(message)
        else:
            data = uploaded.getvalue()
            dup = document_processor.file_hash(data)
            existing = db.find_document_by_hash(dup)
            if existing:
                st.info(
                    f"**{existing['title']}** with identical content is already in your "
                    "library (added "
                    f"{h.fmt_ts(existing['created_at'], with_time=False)}) — skipped "
                    "reprocessing."
                )
            else:
                with st.spinner("Extracting text…"):
                    result = document_processor.process_upload(
                        uploaded.name, data
                    )
                if not result.ok:
                    st.error(result.error)
                    if result.needs_ocr:
                        st.info(
                            "**Why OCR?** A scanned PDF is just an image of a page, "
                            "so there is no text layer to extract. Run it through an "
                            "OCR tool (e.g. `ocrmypdf input.pdf output.pdf`) or paste "
                            "the text manually in the next tab."
                        )
                    if result.warning:
                        st.warning(result.warning)
                else:
                    default_title = Path(uploaded.name).stem.replace("_", " ").strip() or uploaded.name
                    title = st.text_input("Document title", value=default_title, key="new_title")
                    if st.button("Save to library", type="primary"):
                        doc_id = db.add_document(
                            title=title.strip() or default_title,
                            filename=uploaded.name,
                            file_type=result.file_type,
                            file_size=len(data),
                            content_hash=result.duplicate_hash,
                            algo="upload",
                            text_content=result.text,
                            page_count=result.page_count,
                            warning=result.warning or None,
                        )
                        st.success(
                            f"Saved **{title.strip() or default_title}** — "
                            f"{result.word_count:,} words extracted from "
                            f"{result.page_count or 1} page(s)."
                        )
                        st.session_state["last_doc_id"] = doc_id
                        st.balloons()
                        st.rerun()

with paste_tab:
    with st.form("paste_form", clear_on_submit=True):
        pasted_title = st.text_input("Title", placeholder="e.g. Operating Systems — Week 4 notes")
        pasted_body = st.text_area(
            "Paste your notes", height=240,
            placeholder="Paste lecture notes, an article, a chapter…",
        )
        submitted = st.form_submit_button("Save pasted text", type="primary")
    if submitted:
        result = document_processor.process_pasted_text(pasted_title, pasted_body)
        if not result.ok:
            st.error(result.error)
        else:
            title = (pasted_title or "").strip() or "Pasted notes"
            doc_id = db.add_document(
                title=title,
                filename="",
                file_type="text",
                file_size=result.char_count,
                content_hash=result.duplicate_hash,
                algo="pasted",
                text_content=result.text,
                page_count=1,
            )
            st.success(f"Saved **{title}** — {result.word_count:,} words.")
            st.rerun()

# ---------------------------------------------------------------------------
# Library
# ---------------------------------------------------------------------------
st.write("")
h.section("Your library")
cf1, cf2, cf3 = st.columns([3, 1.4, 1.4])
search = cf1.text_input("🔍 Search title or full text", placeholder="e.g. binary search, recursion…")
date_filter = cf2.selectbox("Added", ["Any time", "Today", "Last 7 days", "Last 30 days"])
sort = cf3.selectbox("Sort by", ["Recently added", "Oldest first", "Title A–Z"])

docs = db.list_documents(sort={
    "Recently added": "recent", "Oldest first": "oldest", "Title A–Z": "title"
}[sort], search=search.strip())

if date_filter != "Any time":
    from datetime import datetime, timedelta

    days = {"Today": 1, "Last 7 days": 7, "Last 30 days": 30}[date_filter]
    cutoff = (datetime.now() - timedelta(days=days)).timestamp()
    docs = [
        d for d in docs
        if datetime.strptime(d["created_at"], "%Y-%m-%d %H:%M:%S").timestamp() >= cutoff
    ]

if not docs:
    if search or date_filter != "Any time":
        h.empty_state("🔍", "No matches", "No documents match your search/filter.",
                      "Try a different keyword or widen the date range.")
    else:
        h.empty_state(
            "📚", "Your library is empty",
            "Upload a PDF/DOCX/TXT file or paste your notes above. "
            "Saved documents power every AI feature in StudyBloom.",
        )
else:
    for doc in docs:
        status = "ready" if doc["status"] == "ready" else doc["status"]
        badges = h.pill(status, "done" if status == "ready" else "medium")
        if doc.get("needs_ocr"):
            badges += h.pill("needs OCR", "hard")
        with st.expander(
            f"{doc['title']} — {doc['file_type'].upper() or 'TEXT'} · "
            f"{doc['word_count']:,} words · {h.fmt_ts(doc['created_at'], with_time=False)}  "
            f"{badges}",
            expanded=False,
        ):
            if doc.get("warning"):
                st.warning(doc["warning"])

            full = db.get_document(doc["id"])
            preview = document_processor.preview_text(full["text_content"]) if full else ""
            st.markdown("**Preview**")
            st.text(preview or "(no text)")

            meta1, meta2, meta3, meta4 = st.columns(4)
            meta1.metric("Words", f"{full['word_count']:,}" if full else "—")
            meta2.metric("Characters", f"{full['char_count']:,}" if full else "—")
            meta3.metric("Pages", doc["page_count"] or 1)
            meta4.metric("Source", "Pasted" if doc["algo"] == "pasted" else "Upload")

            st.markdown("**Actions**")
            a1, a2, a3, a4, a5 = st.columns(5)
            a1.page_link("pages/2_AI_Summaries.py", label="Summarize",
                         use_container_width=True)
            a2.page_link("pages/3_Flashcards.py", label="🃏 Flashcards",
                         use_container_width=True)
            a3.page_link("pages/4_Practice_Quizzes.py", label="Quiz",
                         use_container_width=True)
            a4.page_link("pages/5_Ask_Your_Notes.py", label="Ask",
                         use_container_width=True)
            a5.page_link("pages/6_Revision_Planner.py", label="Plan",
                         use_container_width=True)
            st.caption(
                f"Tip: selecting document #{doc['id']} — “{doc['title']}” is saved as "
                "your last opened document, so the other pages open on it."
            )

            r1, r2 = st.columns([2, 1])
            with r1:
                new_name = st.text_input("Rename", value=doc["title"],
                                         key=f"rename_{doc['id']}")
                if st.button("Save name", key=f"save_name_{doc['id']}"):
                    if not new_name.strip():
                        st.error("Title cannot be empty.")
                    elif new_name.strip() != doc["title"]:
                        db.update_document_title(doc["id"], new_name.strip())
                        st.success("Renamed.")
                        st.rerun()
            with r2:
                if h.confirm_delete("🗑️ Delete", "Yes, delete", f"del_doc_{doc['id']}"):
                    db.delete_document(doc["id"])
                    st.success(f"Deleted “{doc['title']}” (and everything linked to it).")
                    st.rerun()

st.write("")
st.caption(
    f"{len(docs)} document(s) shown · stored in `{config.get_db_path()}`"
)
h.page_link("app.py", label="← Back to dashboard")