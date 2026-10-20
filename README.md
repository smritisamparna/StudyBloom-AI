# 🌸 StudyBloom AI

**Your notes. Your pace. Your smarter study routine.**

StudyBloom AI is a document-grounded AI study companion built with **Python, Streamlit, SQLite and an LLM API** (Groq by default). Upload lecture notes, PDFs or DOCX files and get structured summaries, flashcard decks, auto-graded quizzes, retrieval-powered *"Ask your notes"* Q&A, and a personalized revision schedule — all persisted locally in SQLite.

> **Problem statement.** Students accumulate study material across many files but struggle to revise it efficiently: summarising by hand is slow, making flashcards is tedious, there is no way to test yourself against your own notes, and revision is rarely scheduled. StudyBloom AI turns any document into grounded study tools while keeping every number it displays honest — all statistics come from real saved records, and every AI answer shows its source passages or says plainly that the notes don't cover it.

---

## ✨ Key features

| Feature | What it does |
|---|---|
| 🌙 **Cinematic welcome screen** | Every new session opens on an immersive, animated **Temple Night** 3D scene (Three.js r149, MIT-licensed ThreeUI component, hash-verified source) with the StudyBloom intro and two working actions: *Enter StudyBloom* (dashboard) and *Explore your study tools* (Study Library). Gracefully falls back to a cinematic gradient when WebGL is unavailable and honors reduced-motion preferences. |
| 📚 **Study Library** | Upload PDF / DOCX / TXT or paste text. Validation, dedupe by SHA-256, extraction previews, rename & delete, full-text search, date filters. Scanned PDFs are **flagged for OCR** instead of pretending text was extracted. |
| 📝 **AI Summaries** | 5 styles × 3 lengths. Structured output: main ideas, definitions, key facts, examples, formulas, takeaways. Saved to SQLite; view, copy, regenerate, delete. |
| 🃏 **Flashcards** | AI-generated decks (definitions, concepts, recall, application; Easy/Medium/Hard), deduplicated and validated. Card-by-card reveal with prev/next, **Know it / Review again** tracking, edit/add/delete cards. |
| 🎯 **Practice Quizzes** | MCQ, true/false and lenient short-answer questions with plausible distractors. Answers are hidden until you submit; grading is computed from your actual responses. Full attempt history, per-quiz averages, and **weak-topic keywords** extracted from the questions you got wrong (TF-IDF). |
| 💬 **Ask Your Notes** | TF-IDF passage retrieval over chunked documents → only the relevant passages + your question go to the model. The prompt fences against prompt injection from the document, cites source passages with relevance scores, and clearly separates *found in your notes* from *added context*. Below-threshold questions are honestly reported as "not in your notes". |
| 🕐 **Revision Planner** | LLM extracts topics; a deterministic scheduler lays out study sessions, flashcard reviews, a practice-quiz session, a checkpoint and a final review, fitted to your exam date and daily time budget. Real quiz/flashcard performance feeds adaptive reminders. |
| 🏠 **Overview dashboard** | Greeting header, quick-action cards, four compact metric cards (with honest trends only when real history exists), continue-studying rows, upcoming revision timeline, quiz performance bars, 14-day activity chart — **all computed from the SQLite records**. Onboarding state for new users, plus a global search across documents, summaries, decks and quizzes. |
| ⚙️ **Settings** | Theme (light/dark), AI provider connection status with masked key hint and setup guidance, upload/storage facts, and a one-click JSON export of all your data. |

---

## 🧱 Tech stack

- **Python 3.10+**
- **Streamlit** — UI, multipage app, custom CSS design system
- **SQLite** (stdlib `sqlite3`) — 10 related tables, FKs, parameterized queries
- **Groq** (preferred) or any OpenAI-compatible LLM endpoint — summaries, flashcards, quizzes, Q&A, topic extraction
- **PyMuPDF** — PDF text extraction · **python-docx** — DOCX extraction
- **scikit-learn** — TF-IDF retrieval + keyword analytics · **pandas** — dataframes/charts
- **pytest** — 125 automated tests incl. Streamlit `AppTest` smoke tests

---

## 📸 Screenshots

> *Add your own screenshots after running the app — placeholders below.*

| Dashboard | Library | Flashcards |
|---|---|---|
| `docs/screenshots/dashboard.png` _(to add)_ | `docs/screenshots/library.png` _(to add)_ | `docs/screenshots/flashcards.png` _(to add)_ |

| Quizzes | Ask Your Notes | Revision Planner |
|---|---|---|
| `docs/screenshots/quiz_result.png` _(to add)_ | `docs/screenshots/ask.png` _(to add)_ | `docs/screenshots/planner.png` _(to add)_ |

---

## 🏗 Architecture

```
studybloom-ai/
├── app.py                    # entrypoint: sidebar nav + dashboard
├── config.py                 # env/secrets loading, limits, provider resolution
├── database.py               # SQLite schema + parameterized CRUD + real stats
├── services/
│   ├── ai_service.py         # provider clients, retries/backoff, JSON mode, typed errors
│   ├── document_processor.py # PDF/DOCX/TXT/pasted extraction, OCR detection, hashing
│   ├── retrieval_service.py  # chunking + TF-IDF cosine retrieval (swappable for embeddings)
│   ├── summary_service.py    # summary prompts + validation + persistence
│   ├── flashcard_service.py  # deck generation + review tracking
│   ├── quiz_service.py       # quiz generation + grading + performance analytics
│   └── planner_service.py    # LLM topic extraction + deterministic scheduling
├── static/temple-night/      # Welcome-screen scene assets (ThreeUI MIT)
│   ├── component.html        # welcome UI + renderer lifecycle (original code)
│   ├── templeNightRenderer.js# Temple Night world, verbatim + SHA-256 verified
│   ├── vendor/three.module.js# three.js r149 (MIT)
│   └── THIRD-PARTY-NOTICES.txt
├── pages/
│   ├── 1_Study_Library.py
│   ├── 2_AI_Summaries.py
│   ├── 3_Flashcards.py
│   ├── 4_Practice_Quizzes.py
│   ├── 5_Ask_Your_Notes.py
│   ├── 6_Revision_Planner.py
│   └── 7_Settings.py         # appearance, AI provider status, storage & export
├── utils/
│   ├── validators.py         # file validation, AI JSON validation, grading helpers
│   ├── theme.py              # design system: tokens, component CSS, animations
│   └── helpers.py            # single sidebar nav, page headers, cards, formatting
├── .streamlit/config.toml    # 500 MB upload limit, hidden default nav, theme
└── tests/                    # pytest suite (unit + integration + AppTest smoke)
```

**Data flow:** *page (UI) → service (prompts/validation/persistence) → database (SQL) / ai_service (provider I/O).* Prompts and provider configuration never live in UI code, and every AI response is validated before it is stored.

**Welcome screen:** `app.py` gates every fresh session behind the Temple Night scene, served by Streamlit's static-file support (`server.enableStaticServing`, files under `static/` at `/app/static/`). The scene runs in a URL-based Streamlit component (`utils/helpers.welcome_component()`); its *Enter* / *Explore* buttons return their value through the documented component protocol, so Python — not the iframe — performs the navigation. The original ThreeUI renderer is shipped **byte-for-byte** (SHA-256 `9da1d88d…`, verified against both the threeui.com source bundle and the MIT GitHub repository); see `static/temple-night/THIRD-PARTY-NOTICES.txt` for full provenance and license text.

### Database schema (10 tables)

`documents` → `summaries`
`documents` → `decks` → `flashcards`
`documents` → `quizzes` → `quiz_questions`
`quizzes` → `quiz_attempts` → `quiz_responses`
`documents` → `revision_plans` → `revision_tasks`

Foreign keys with `ON DELETE CASCADE`, timestamps everywhere, and `STUDYBLOOM_DB_PATH`-driven storage under `data/studybloom.db` (git-ignored).

---

## 🚀 Installation

```bash
git clone https://github.com/smritisamparna/StudyBloom-AI.git
cd StudyBloom-AI

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

## 🔑 API key configuration (Groq, free tier)

1. Copy the env template:  `cp .env.example .env`
2. Get a key at [console.groq.com](https://console.groq.com) (free).
3. Fill it in:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your_key_here
LLM_MODEL=llama-3.3-70b-versatile
```

Alternatives (any OpenAI-compatible endpoint):

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini
# or: LLM_PROVIDER=openai_compat + LLM_BASE_URL=https://your-endpoint/v1
```

> 🔒 **Never commit keys.** `.env` is git-ignored; on Streamlit Cloud, put the key in *Secrets → `secrets.toml`* instead. The app never prints or stores key values — the sidebar only shows a masked hint like `gsk…12`. If the key is missing, AI features show setup instructions instead of faking responses.

## ▶️ Run the app

```bash
streamlit run app.py
```

Open http://localhost:8501 — the dashboard greets you; add a document in **Study Library** to unlock everything.

## 🧪 Run the tests

```bash
pytest            # 125 tests
```

Coverage includes: schema creation & persistence, PDF/DOCX/TXT/scanned/corrupted extraction, invalid & empty uploads, flashcard validation & dedupe, quiz grading (MCQ/TF/short-answer) and analytics, retrieval relevance & thresholds, missing-API-key handling for every service, malformed AI JSON handling, saved-content round trips, full end-to-end journeys with a stubbed LLM seam, and `AppTest` smoke tests for all seven pages.

## ☁️ Deployment (Streamlit Community Cloud)

1. Push the repo to GitHub (`.env`, `data/`, `*.db` are ignored by `.gitignore`).
2. On [share.streamlit.io](https://share.streamlit.io), *Deploy an app* → select the repo → main file `app.py`.
3. *Advanced settings → Secrets*:

```toml
GROQ_API_KEY = "gsk_..."
```

> ⚠️ Streamlit Cloud's filesystem is ephemeral, so the SQLite DB resets on redeploy/restart. For durable storage, point `STUDYBLOOM_DB_PATH` at a mounted volume or swap `database.py` to a hosted SQLite/Postgres service — the data layer is deliberately isolated to make that a small change.

## 🧩 Known limitations & future improvements

- **SQLite on ephemeral hosts** — local-first by design; add a mounted volume or a hosted DB for cloud persistence.
- **Retrieval is TF-IDF** — the `Retriever` interface is intentionally small; swapping in embeddings (`sentence-transformers`, Chroma, pgvector) is a drop-in upgrade.
- **Scanned PDFs need OCR** — StudyBloom refuses to fabricate text; run `ocrmypdf in.pdf out.pdf` first or paste the text.
- **Single-user, local trust model** — no auth/multi-tenancy; add an OAuth login + per-user scoping before hosting publicly.
- **Short-answer grading is lenient** (token overlap), which can occasionally over-credit.
- **Uploads capped** at 500 MB per file (Streamlit `server.maxUploadSize` + app-level validation); extracted text is stored up to 400k characters and long documents are chunked so only relevant passages reach the LLM. Files above 64 MB are extracted via a safe temporary file (cleaned up afterwards), and huge text files are decoded from a bounded prefix. The 500 MB limit does not guarantee readable text — scanned PDFs still need OCR.

---

## 📄 License

All rights reserved — no license is granted at present. Contact the author for any use beyond personal study.
