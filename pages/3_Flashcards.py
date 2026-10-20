"""Flashcards — generate decks, study with reveal, track review progress."""

from __future__ import annotations

import html
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

import database as db
from services import ai_service, flashcard_service
from utils import helpers as h
from utils.validators import CARD_TYPES, DIFFICULTIES

st.set_page_config(page_title="Flashcards · StudyBloom AI", page_icon="🃏", layout="wide")

db.init_db()
h.init_session_defaults()
h.apply_theme()

h.sidebar()

h.page_header(
    title="Flashcards",
    eyebrow="Workspace",
    icon=":material/style:",
    subtitle=(
        "Turn any document into spaced-recall cards — then review them and track "
        "what you actually know."
    ),
)

# Deck overview stats (real data)
stats = flashcard_service.review_stats()
g1, g2, g3, g4 = st.columns(4)
g1.metric("Decks", len(db.list_decks()))
g2.metric("Cards", stats["total"])
g3.metric("Mastered", f"{stats['known']}")
g4.metric("Need review", f"{stats['review']}")
st.write("")

gen_tab, decks_tab = st.tabs(["✨ Generate deck", "🗂️ Saved decks"])

with gen_tab:
    doc_id = h.document_picker("flash")
    if doc_id is None:
        st.stop()

    f1, f2, f3 = st.columns([1, 1, 1.4])
    count = f1.slider("Number of cards", 3, 40, 10)
    difficulty = f2.selectbox("Difficulty", ["Mixed"] + list(DIFFICULTIES))
    focus = f3.text_input("Optional focus", placeholder="e.g. sorting algorithms only")

    if st.button("🃏 Generate flashcards", type="primary"):
        if not h.require_api_key():
            st.stop()
        try:
            with st.spinner(f"Building {count} grounded flashcards…"):
                result = flashcard_service.generate(
                    doc_id, count=count, difficulty=difficulty, focus=focus.strip()
                )
            st.session_state["active_deck"] = result["deck"]["id"]
            st.session_state["card_index"] = 0
            st.session_state.pop("card_revealed", None)
            st.success(
                f"Created deck “{result['deck']['title']}” with "
                f"{len(result['cards'])} unique cards (duplicates/vague cards dropped)."
            )
            st.rerun()
        except ai_service.MissingAPIKeyError as exc:
            st.error(str(exc))
            h.require_api_key()
        except ai_service.AIServiceError as exc:
            st.error(f"AI request failed: {exc}")
        except ValueError as exc:
            st.error(str(exc))

with decks_tab:
    ds1, ds2 = st.columns([3, 1.3])
    deck_search = ds1.text_input("🔍 Search decks & their documents", key="deck_search",
                                 placeholder="e.g. week 4, algorithms…")
    deck_sort = ds2.selectbox("Sort", ["Recently added", "Oldest first"],
                              key="deck_sort")
    decks = db.list_decks(
        search=deck_search.strip(),
        sort="oldest" if deck_sort == "Oldest first" else "recent",
    )
    if not decks:
        if deck_search.strip():
            h.empty_state("🔍", "No matching decks",
                          "No decks match that search.",
                          "Clear the search box to see all decks.")
        else:
            h.empty_state(
                "🃏", "No decks yet",
                "Generate a deck above from one of your study documents, or visit the "
                "Study Library to upload material first.",
            )
    else:
        if deck_search.strip():
            st.caption(f"{len(decks)} deck(s) matching “{deck_search.strip()}”")
        for deck in decks:
            pct = round(deck["known_count"] / deck["card_count"] * 100) if deck["card_count"] else 0
            written = (
                f"{deck['title']} — {deck['card_count']} cards · {pct}% mastered · "
                f"{h.fmt_ts(deck['created_at'], with_time=False)}"
            )
            if st.button(written, key=f"open_deck_{deck['id']}",
                         use_container_width=True):
                st.session_state["active_deck"] = deck["id"]
                st.session_state["card_index"] = 0
                st.session_state.pop("card_revealed", None)

active_deck_id = st.session_state.get("active_deck")
if active_deck_id:
    deck = db.get_deck(active_deck_id)
    cards = db.list_cards(active_deck_id)
    if not deck:
        st.session_state.pop("active_deck", None)
        st.stop()

    st.write("")
    h.section(deck["title"])

    if not cards:
        st.warning("This deck has no cards. Generate a new deck instead.")
        st.stop()

    idx = int(st.session_state.get("card_index", 0)) % len(cards)
    st.session_state["card_index"] = idx
    card = cards[idx]
    revealed = bool(st.session_state.get("card_revealed", False))

    # Progress bar
    deck_stats = flashcard_service.review_stats(deck_id=active_deck_id)
    st.progress(deck_stats["pct_known"] / 100,
                text=f"Mastered {deck_stats['known']}/{deck_stats['total']} cards")

    # Card face — centered card with a flip-in reveal
    st.markdown(
        f'<div class="sb-flashcard sb-reveal">'
        f'<div class="face-label">Card {idx + 1} / {len(cards)}</div>'
        f'<div class="q">{html.escape(card["question"])}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"{h.difficulty_pill(card['difficulty'])} "
        f"{h.pill(card.get('card_type', 'concept'), 'info')} "
        f"{h.pill(card['review_status'], 'done' if card['review_status'] == 'known' else 'todo')}",
        unsafe_allow_html=True,
    )

    if not revealed:
        if st.button("Reveal answer", type="primary", key="reveal_btn"):
            st.session_state["card_revealed"] = True
            st.rerun()
    else:
        st.markdown(
            f'<div class="sb-flashcard sb-reveal" style="min-height:0">'
            f'<div class="face-label">Answer</div>'
            f'<div class="a">{html.escape(card["answer"])}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        k1, k2 = st.columns(2)
        if k1.button("Know it", key="know_it", use_container_width=True,
                     icon=":material/check_circle:"):
            flashcard_service.mark(card["id"], "known")
            st.session_state["card_index"] = (idx + 1) % len(cards)
            st.session_state["card_revealed"] = False
            st.rerun()
        if k2.button("Review again", key="review_again", use_container_width=True,
                     icon=":material/replay:"):
            flashcard_service.mark(card["id"], "review")
            st.session_state["card_index"] = (idx + 1) % len(cards)
            st.session_state["card_revealed"] = False
            st.rerun()

    # Navigation
    cols = st.columns([1, 1, 1])
    if cols[0].button("Previous", disabled=idx == 0, use_container_width=True,
                      icon=":material/arrow_back:"):
        st.session_state["card_index"] = idx - 1
        st.session_state["card_revealed"] = False
        st.rerun()
    if cols[2].button("Next", disabled=idx == len(cards) - 1, use_container_width=True,
                      icon=":material/arrow_forward:"):
        st.session_state["card_index"] = idx + 1
        st.session_state["card_revealed"] = False
        st.rerun()

    # Card CRUD
    with st.expander("Edit card / add card / delete card"):
        e1, e2, e3 = st.columns([3, 1.4, 1])
        with e1:
            new_q = st.text_area("Question", value=card["question"], key="edit_q", height=80)
            new_a = st.text_area("Answer", value=card["answer"], key="edit_a", height=80)
        with e2:
            new_diff = st.selectbox("Difficulty", DIFFICULTIES,
                                    index=DIFFICULTIES.index(card["difficulty"]),
                                    key="edit_diff")
            if st.button("Save changes", use_container_width=True):
                db.update_card(card["id"], question=new_q.strip(), answer=new_a.strip(),
                               difficulty=new_diff)
                st.success("Card updated.")
                st.rerun()
        with e3:
            if h.confirm_delete("🗑️ Delete card", "Confirm delete", f"del_card_{card['id']}"):
                db.delete_card(card["id"])
                st.success("Card deleted.")
                st.session_state["card_index"] = 0
                st.session_state["card_revealed"] = False
                st.rerun()

        st.markdown("**Add a card to this deck**")
        a1, a2, a3, a4 = st.columns([3, 3, 1, 1])
        add_q = a1.text_input("New question", key="add_q")
        add_a = a2.text_input("New answer", key="add_a")
        add_diff = a3.selectbox("Level", DIFFICULTIES, key="add_diff")
        add_type = a4.selectbox("Type", CARD_TYPES, key="add_type")
        if st.button("Add card"):
            if not add_q.strip() or not add_a.strip():
                st.error("Question and answer are required.")
            else:
                db.add_card(active_deck_id, add_q.strip(), add_a.strip(), add_diff, add_type)
                st.success("Card added.")
                st.rerun()

    if st.button("Delete this deck", key="del_deck_btn"):
        if h.confirm_delete("", "Yes, delete this deck", f"del_deck_{active_deck_id}"):
            db.delete_deck(active_deck_id)
            st.session_state.pop("active_deck", None)
            st.success("Deck deleted.")
            st.rerun()

h.page_link("app.py", label="← Back to dashboard")