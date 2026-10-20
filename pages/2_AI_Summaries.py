"""AI Summaries — generate, view, copy, regenerate and delete summaries."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

import database as db
from services import ai_service, summary_service
from utils import helpers as h
from utils.validators import SUMMARY_LENGTHS, SUMMARY_STYLES

st.set_page_config(page_title="AI Summaries · StudyBloom AI", page_icon="📝", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()

h.sidebar()

h.page_header(
    title="AI Summaries",
    eyebrow="Workspace",
    icon=":material/auto_stories:",
    subtitle=(
        "Structured study summaries grounded strictly in your document — main ideas, "
        "definitions, key facts, examples, formulas and takeaways."
    ),
)

generate_tab, saved_tab = st.tabs(["✨ Generate", "🗂️ Saved summaries"])

with generate_tab:
    doc_id = h.document_picker("summary")
    if doc_id is None:
        st.stop()

    s1, s2 = st.columns([2, 1])
    style = s1.selectbox("Summary style", SUMMARY_STYLES,
                         help="How the summary should read.")
    length = s2.selectbox("Approximate length", SUMMARY_LENGTHS, index=1)

    reuse = st.toggle(
        "Reuse an identical saved summary instead of calling the AI again",
        value=True,
        help="Safer on rate limits — returns the saved summary when style & length match.",
    )

    if st.button("Generate summary", type="primary"):
        if not h.require_api_key():
            st.stop()
        existing = summary_service.maybe_reuse(doc_id, style, length, allow_reuse=reuse)
        if existing:
            st.session_state["viewing_summary"] = existing["id"]
            st.info("Found an identical saved summary — showing it without a new API call.")
        else:
            try:
                with st.spinner("Reading your notes and writing the summary…"):
                    result = summary_service.generate(doc_id, style, length)
                st.session_state["viewing_summary"] = result["id"]
                st.success("Summary generated and saved to your library.")
            except ai_service.MissingAPIKeyError as exc:
                st.error(str(exc))
                h.require_api_key()
            except ai_service.AIServiceError as exc:
                st.error(f"AI request failed: {exc}")
            except ValueError as exc:
                st.error(str(exc))

    summary_id = st.session_state.get("viewing_summary")
    if summary_id:
        summary = db.get_summary(summary_id)
        if summary:
            st.write("")
            h.section(f"{summary['style']} summary · {summary['length']}")
            st.caption(
                f"Source: **{summary.get('document_title') or 'Unknown'}** · "
                f"generated {h.fmt_ts(summary['created_at'])}"
            )
            b1, b2, b3 = st.columns([1, 1, 1])
            if b1.button("Copy Markdown"):
                st.code(summary["content"], language="markdown")
                st.caption("Select the block above and copy it.")
            if b2.button("Regenerate"):
                st.session_state.pop("viewing_summary", None)
                try:
                    with st.spinner("Regenerating with the same settings…"):
                        result = summary_service.generate(
                            summary["document_id"], summary["style"], summary["length"]
                        )
                    st.session_state["viewing_summary"] = result["id"]
                    st.rerun()
                except ai_service.AIServiceError as exc:
                    st.error(f"AI request failed: {exc}")
            if b3.button("Delete"):
                db.delete_summary(summary_id)
                st.session_state.pop("viewing_summary", None)
                st.success("Summary deleted.")
                st.rerun()
            st.markdown("---")
            st.markdown(summary["content"])
        else:
            st.session_state.pop("viewing_summary", None)

with saved_tab:
    f1, f2 = st.columns([3, 2])
    search = f1.text_input("Search summaries & documents", key="sum_search")
    only_doc = f2.selectbox("Document", ["All documents"] + [
        d["title"] for d in db.list_documents()
    ], key="sum_doc_filter")

    rows = db.list_summaries(search=search.strip())
    if only_doc != "All documents":
        rows = [r for r in rows if r.get("document_title") == only_doc]

    if not rows:
        h.empty_state(
            "📝", "No saved summaries yet",
            "Generate your first summary from the Generate tab — summaries are "
            "stored in SQLite so you can revisit them any time.",
        )
    else:
        for s in rows:
            title = s.get("document_title") or "Unknown document"
            with st.expander(
                f"{s['style']} · {title} · {h.fmt_ts(s['created_at'], with_time=False)}"
            ):
                st.caption(f"Length: {s['length']}")
                st.markdown(s["content"][:2500] + ("\n…" if len(s["content"]) > 2500 else ""))
                r1, r2 = st.columns([1, 1])
                if r1.button("Open in Generate tab", key=f"open_sum_{s['id']}"):
                    st.session_state["viewing_summary"] = s["id"]
                    st.rerun()
                if r2.button("Delete", key=f"del_sum_{s['id']}"):
                    db.delete_summary(s["id"])
                    st.success("Deleted.")
                    st.rerun()

h.page_link("app.py", label="← Back to dashboard")