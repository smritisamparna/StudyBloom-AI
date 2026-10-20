"""StudyBloom AI design system — tokens, component CSS, animations.

Dark-first "Temple Night" identity: deep midnight backgrounds with soft
atmospheric washes, restrained glass surfaces, muted lavender / moonlight /
dusty rose accents, Fraunces display serif + Inter UI. An optional light
ivory theme is injected by :func:`apply` when the theme toggle is off.

Everything here is styling-only: it never changes what a widget does, so a
browser without support for the newest CSS simply renders a plainer version.
"""

from __future__ import annotations

import streamlit as st

# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------
PALETTE = {
    "bg": "#0D0E15",             # deep midnight app background
    "bg_2": "#141624",           # raised midnight
    "surface": "rgba(27, 29, 45, .78)",   # glass panel
    "surface_solid": "#181A29",
    "surface_2": "rgba(156, 143, 212, .12)",
    "accent": "#9C8FD4",         # muted lavender
    "accent_bright": "#BCAEEA",  # readable lavender on dark
    "accent_deep": "#BCAEEA",    # alias used by components as text accent
    "accent_soft": "rgba(156, 143, 212, .16)",
    "rose": "#D99AB8",           # dusty rose
    "rose_soft": "rgba(217, 154, 184, .16)",
    "text": "#ECEAF4",           # moonlight text
    "text_2": "#A5A1BA",         # muted secondary
    "border": "rgba(180, 168, 226, .16)",
    "border_soft": "rgba(180, 168, 226, .10)",
    "success": "#7BC9A4",
    "warning": "#E0B771",
    "danger": "#E58FA6",
}

FONT_SERIF = "Fraunces, Georgia, 'Times New Roman', serif"
FONT_SANS = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"

BASE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,500;9..144,600&family=Inter:wght@400;500;600;700&display=swap');

:root {
  --bg: #0D0E15;
  --bg-2: #141624;
  --surface: rgba(27, 29, 45, .78);
  --surface-solid: #181A29;
  --surface-2: rgba(156, 143, 212, .12);
  --accent: #9C8FD4;
  --accent-text: #BCAEEA;
  --accent-soft: rgba(156, 143, 212, .16);
  --rose: #D99AB8;
  --rose-soft: rgba(217, 154, 184, .16);
  --text: #ECEAF4;
  --text-2: #A5A1BA;
  --border: rgba(180, 168, 226, .16);
  --shadow-1: 0 1px 2px rgba(0, 0, 0, .35), 0 8px 26px rgba(0, 0, 0, .28);
  --shadow-2: 0 2px 6px rgba(0, 0, 0, .4), 0 16px 40px rgba(0, 0, 0, .34);
  --radius: 14px;
  --radius-lg: 18px;
  --font-serif: 'Fraunces', Georgia, serif;
  --font-sans: 'Inter', system-ui, sans-serif;
  --ease: cubic-bezier(.2, .7, .3, 1);
}

html, body, [class*="css"], .stApp { font-family: var(--font-sans); }
/* No stray horizontal scrollbar from full-width blocks on narrow viewports. */
body { overflow-x: hidden; }

/* Atmospheric midnight backdrop — Temple Night treatment. The interactive
   WebGL scene lives on the welcome screen only: Streamlit rebuilds the whole
   DOM on every page/rerun, so a scene component cannot persist across
   navigation without a full WebGL restart on each page. These layers carry the
   same identity everywhere else: moon haze, valley mist, edge vignette and a
   faint drifting starfield (.stApp::before, behind all content). */
.stApp {
  position: relative; z-index: 0;   /* stacking context: keeps ::before above
                                       this background but below content */
  background:
    radial-gradient(1500px 950px at 50% 45%, rgba(5,6,11,0) 58%, rgba(5,6,11,.5) 100%),
    radial-gradient(circle at 78% -14%, rgba(226,231,255,.16) 0%, rgba(226,231,255,0) 44%),
    radial-gradient(1100px 520px at 12% -8%, rgba(156, 143, 212, .16) 0%, rgba(156,143,212,0) 60%),
    radial-gradient(900px 460px at 92% 4%, rgba(217, 154, 184, .10) 0%, rgba(217,154,184,0) 55%),
    radial-gradient(1200px 700px at 50% 115%, rgba(88, 101, 168, .14) 0%, rgba(88,101,168,0) 60%),
    linear-gradient(180deg, #0D0E15 0%, #101120 52%, #0B0C13 100%);
  background-attachment: fixed;
}
.stApp::before {
  content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
  background-image:
    radial-gradient(1.6px 1.6px at 14% 24%, rgba(226,231,255,.55), rgba(226,231,255,0) 100%),
    radial-gradient(1.3px 1.3px at 63% 12%, rgba(226,231,255,.45), rgba(226,231,255,0) 100%),
    radial-gradient(1.4px 1.4px at 38% 68%, rgba(217,154,184,.4),  rgba(217,154,184,0) 100%),
    radial-gradient(1.1px 1.1px at 84% 42%, rgba(226,231,255,.4),  rgba(226,231,255,0) 100%),
    radial-gradient(1.2px 1.2px at 27% 86%, rgba(156,143,212,.4),  rgba(156,143,212,0) 100%),
    radial-gradient(1.5px 1.5px at 91% 78%, rgba(226,231,255,.35), rgba(226,231,255,0) 100%),
    radial-gradient(620px 300px at 32% 102%, rgba(88,101,168,.13), rgba(88,101,168,0) 72%);
  background-size: 540px 540px, 540px 540px, 540px 540px, 540px 540px,
                   540px 540px, 540px 540px, auto;
  animation: sb-mist-drift 140s linear infinite;
}
@keyframes sb-mist-drift {
  from { background-position: 0 0, 0 0, 0 0, 0 0, 0 0, 0 0, 0 0; }
  to   { background-position: -540px -540px, -540px -540px, -540px -540px,
         -540px -540px, -540px -540px, -540px -540px, -140px -70px; }
}

/* ---------------------------------------------------------------------
   Typography
--------------------------------------------------------------------- */
h1, h2, h3, h4 {
  font-family: var(--font-serif);
  color: var(--text);
  letter-spacing: -0.015em;
  font-weight: 500;
}
h1 { font-size: 2.1rem; line-height: 1.15; }
h2 { font-size: 1.55rem; }
h3 { font-size: 1.2rem; }
p, li, label, .stMarkdown, .stText { color: #C9C5D8; font-size: .95rem; }
.stMarkdown caption, div[data-testid="stCaptionContainer"] {
  color: var(--text-2); font-size: .82rem; line-height: 1.5;
}
strong, .stMarkdown strong { color: var(--text); }

/* ---------------------------------------------------------------------
   Layout — full-width, consistent margins, no squeezed containers
--------------------------------------------------------------------- */
.block-container {
  padding-top: 2.2rem;
  padding-left: 2.4rem;
  padding-right: 2.4rem;
  padding-bottom: 3.5rem;
  /* Proper reading width, centered with consistent margins on wide screens. */
  max-width: min(1400px, 100%);
  margin-left: auto;
  margin-right: auto;
}
.stApp > header { visibility: hidden; }

@keyframes sb-fade-up {
  from { opacity: 0; transform: translateY(10px); }
  to   { opacity: 1; transform: translateY(0); }
}
@keyframes sb-grow { from { width: 0; } }
@keyframes sb-flip-in {
  0%   { opacity: 0; transform: perspective(900px) rotateX(-62deg); transform-origin: top center; }
  100% { opacity: 1; transform: perspective(900px) rotateX(0deg); transform-origin: top center; }
}
@keyframes sb-shimmer {
  0%   { background-position: -420px 0; }
  100% { background-position: 420px 0; }
}
@keyframes sb-mist {
  0%, 100% { opacity: .5; transform: translateX(0); }
  50%      { opacity: .8; transform: translateX(-2%); }
}
.sb-enter { animation: sb-fade-up .45s var(--ease) both; }
.sb-enter-2 { animation: sb-fade-up .45s .07s var(--ease) both; }
.sb-enter-3 { animation: sb-fade-up .45s .14s var(--ease) both; }
.sb-reveal { animation: sb-flip-in .38s var(--ease) both; }

/* ---------------------------------------------------------------------
   Glass panel primitive (shared surfaces)
--------------------------------------------------------------------- */
.glass {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  box-shadow: var(--shadow-1);
}

/* ---------------------------------------------------------------------
   Page header
--------------------------------------------------------------------- */
.sb-page-head { margin-bottom: 1.25rem; }
.sb-page-head .eyebrow {
  display: inline-flex; align-items: center; gap: .45rem;
  font-size: .68rem; font-weight: 600; letter-spacing: .16em;
  text-transform: uppercase; color: var(--accent-text);
  background: var(--accent-soft); border: 1px solid rgba(156,143,212,.3);
  border-radius: 999px; padding: .24rem .75rem; margin-bottom: .75rem;
}
.sb-page-head .eyebrow .ico { font-size: .8rem; display: inline-grid; place-items: center; }
.sb-page-head h1 { margin: 0 0 .4rem; color: var(--text); }
.sb-page-head .sub {
  color: var(--text-2); font-size: .95rem; line-height: 1.6;
  max-width: 78ch; margin: 0;
}
.sb-page-head .actions { display: flex; gap: .5rem; margin-top: .9rem; flex-wrap: wrap; }

/* ---------------------------------------------------------------------
   Sidebar — brand, grouped navigation, footer status
--------------------------------------------------------------------- */
div[data-testid="stSidebar"] {
  background:
    radial-gradient(420px 300px at 0% 0%, rgba(156,143,212,.14) 0%, rgba(156,143,212,0) 70%),
    linear-gradient(180deg, #12131F 0%, #0E0F18 100%);
  border-right: 1px solid var(--border);
}
div[data-testid="stSidebar"] > div { background: transparent; }

.sb-brand { display: flex; align-items: center; gap: .7rem; padding: .4rem 0 1.1rem; }
.sb-brand .logo {
  width: 34px; height: 34px; border-radius: 11px; flex: 0 0 34px;
  background: linear-gradient(135deg, #7E6FC4 0%, #9C8FD4 55%, #D99AB8 130%);
  color: #0E0F18; font-family: var(--font-serif); font-weight: 600; font-size: 1.1rem;
  display: grid; place-items: center;
  box-shadow: 0 6px 18px rgba(156, 143, 212, .35);
}
.sb-brand .name { font-weight: 600; font-size: 1rem; color: var(--text); line-height: 1.1; }
.sb-brand .workspace {
  font-size: .65rem; font-weight: 600; letter-spacing: .15em;
  text-transform: uppercase; color: var(--text-2); margin-top: .15rem;
}

.sb-nav-label {
  font-size: .66rem; font-weight: 700; letter-spacing: .16em;
  text-transform: uppercase; color: #7D7894;
  margin: 1.1rem 0 .35rem; padding-left: .5rem;
}

div[data-testid="stSidebar"] div[data-testid="stPageLink"] { margin: .07rem 0; }
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a {
  display: flex; align-items: center; gap: .6rem;
  padding: .46rem .68rem; border-radius: 10px;
  border: 1px solid transparent;
  color: #B4B0C6; font-size: .88rem; font-weight: 500;
  text-decoration: none; white-space: nowrap;
  transition: background .16s var(--ease), color .16s var(--ease),
              border-color .16s var(--ease);
}
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a:hover {
  background: rgba(156, 143, 212, .12);
  border-color: var(--border);
  color: var(--text);
}
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a[aria-current="page"] {
  background: linear-gradient(120deg, rgba(156,143,212,.24), rgba(217,154,184,.14));
  border-color: rgba(156,143,212,.4);
  color: #E4DEF8;
  font-weight: 600;
}

.sb-side-footer {
  border-top: 1px solid var(--border);
  margin-top: 1.2rem; padding-top: .8rem;
}
.sb-status {
  display: flex; align-items: center; gap: .5rem;
  font-size: .78rem; color: var(--text-2);
  padding: .4rem .6rem; border-radius: 10px;
  background: rgba(255,255,255,.04); border: 1px solid var(--border);
}
.sb-dot { width: 7px; height: 7px; border-radius: 50%; flex: 0 0 7px; display: inline-block; }
.sb-dot.on  { background: var(--success); box-shadow: 0 0 0 3px rgba(123,201,164,.16); }
.sb-dot.off { background: var(--danger);  box-shadow: 0 0 0 3px rgba(229,143,166,.16); }
.sb-version { font-size: .7rem; color: #6E6A84; margin-top: .55rem; letter-spacing: .03em; }

/* ---------------------------------------------------------------------
   Metric cards
--------------------------------------------------------------------- */
.sb-metric {
  display: flex; align-items: flex-start; gap: .85rem;
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: .9rem 1.05rem;
  height: 100%; box-shadow: var(--shadow-1);
  backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  transition: transform .18s var(--ease), box-shadow .18s var(--ease),
              border-color .18s var(--ease);
}
.sb-metric:hover {
  transform: translateY(-2px); box-shadow: var(--shadow-2);
  border-color: rgba(156,143,212,.38);
}
.sb-metric .ico {
  width: 34px; height: 34px; flex: 0 0 34px; border-radius: 10px;
  display: grid; place-items: center; font-size: 1rem;
  background: var(--accent-soft); color: var(--accent-text);
  border: 1px solid rgba(156,143,212,.3);
}
.sb-metric .ico.rose { background: var(--rose-soft); color: var(--rose); border-color: rgba(217,154,184,.3); }
.sb-metric .body { min-width: 0; }
.sb-metric .val {
  font-family: var(--font-serif); font-size: 1.45rem; font-weight: 600;
  color: var(--text); line-height: 1.1; letter-spacing: -.01em;
}
.sb-metric .lbl { font-size: .75rem; color: var(--text-2); margin-top: .2rem; }
.sb-metric .delta { font-size: .72rem; font-weight: 600; margin-top: .3rem; }
.sb-metric .delta.up   { color: var(--success); }
.sb-metric .delta.flat { color: var(--text-2); font-weight: 500; }

/* ---------------------------------------------------------------------
   Quick-action cards
--------------------------------------------------------------------- */
.sb-action-head {
  display: flex; flex-direction: column; gap: .3rem;
  padding: .2rem .25rem .35rem;
}
.sb-action-head .ico {
  width: 36px; height: 36px; border-radius: 11px; display: grid;
  place-items: center; font-size: 1.05rem; margin-bottom: .35rem;
  background: var(--accent-soft); color: var(--accent-text);
  border: 1px solid rgba(156,143,212,.3);
  transition: transform .18s var(--ease);
}
.sb-action-head .ico.rose { background: var(--rose-soft); color: var(--rose); border-color: rgba(217,154,184,.3); }
.sb-action-head .t {
  font-family: var(--font-serif); font-size: 1.05rem; font-weight: 550;
  color: var(--text); line-height: 1.25;
}
.sb-action-head .d { font-size: .8rem; color: var(--text-2); line-height: 1.5; }

[data-testid="stContainer"]:has(.sb-action-head) {
  background: var(--surface); border: 1px solid var(--border) !important;
  border-radius: var(--radius); box-shadow: var(--shadow-1);
  backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  transition: transform .18s var(--ease), box-shadow .18s var(--ease),
              border-color .18s var(--ease);
}
[data-testid="stContainer"]:has(.sb-action-head):hover {
  transform: translateY(-2px); box-shadow: var(--shadow-2);
  border-color: rgba(156,143,212,.4);
}
[data-testid="stContainer"]:has(.sb-action-head):hover .ico { transform: scale(1.07); }
[data-testid="stContainer"]:has(.sb-action-head) [data-testid="stPageLink"] { margin-top: .35rem; }
[data-testid="stContainer"]:has(.sb-action-head) [data-testid="stPageLink"] a {
  justify-content: center; width: 100%; font-weight: 600;
  color: var(--accent-text); background: var(--accent-soft);
  border-color: rgba(156,143,212,.3);
}
[data-testid="stContainer"]:has(.sb-action-head) [data-testid="stPageLink"] a:hover {
  background: var(--accent); color: #14121F; border-color: var(--accent);
}

/* ---------------------------------------------------------------------
   Upload banner (prominent CTA)
--------------------------------------------------------------------- */
.sb-upload-banner {
  display: flex; align-items: center; gap: 1.1rem;
  padding: 1.15rem 1.35rem;
  border: 1px dashed rgba(156,143,212,.45);
  border-radius: var(--radius-lg);
  background:
    linear-gradient(120deg, rgba(156,143,212,.14) 0%, rgba(217,154,184,.08) 100%);
  transition: border-color .18s var(--ease), box-shadow .18s var(--ease);
}
.sb-upload-banner:hover { border-color: rgba(156,143,212,.7); box-shadow: var(--shadow-1); }
.sb-upload-banner .ico {
  width: 44px; height: 44px; flex: 0 0 44px; border-radius: 13px;
  display: grid; place-items: center; font-size: 1.25rem;
  background: rgba(156,143,212,.22); color: #DCD4F5;
  border: 1px solid rgba(156,143,212,.4);
}
.sb-upload-banner .t {
  font-family: var(--font-serif); font-size: 1.1rem; font-weight: 550; color: var(--text);
}
.sb-upload-banner .d { font-size: .82rem; color: var(--text-2); margin-top: .15rem; }

/* ---------------------------------------------------------------------
   Sections, cards, pills, empty states
--------------------------------------------------------------------- */
.sb-section {
  font-size: .7rem; font-weight: 700; letter-spacing: .15em;
  text-transform: uppercase; color: #8B86A3;
  margin: 1.6rem 0 .75rem; display: flex; align-items: center; gap: .75rem;
}
.sb-section::after { content: ""; flex: 1; height: 1px;
  background: linear-gradient(90deg, var(--border), transparent); }

.sb-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem 1.15rem;
  box-shadow: var(--shadow-1); margin-bottom: .7rem;
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
}

.sb-pill {
  display: inline-block; font-size: .7rem; font-weight: 600;
  border-radius: 999px; padding: .18rem .62rem; margin: 0 .3rem .3rem 0;
  border: 1px solid transparent; white-space: nowrap; line-height: 1.35;
}
.sb-pill.easy   { background: rgba(123,201,164,.14); color: var(--success); border-color: rgba(123,201,164,.3); }
.sb-pill.medium { background: rgba(224,183,113,.14); color: var(--warning); border-color: rgba(224,183,113,.3); }
.sb-pill.hard   { background: rgba(229,143,166,.14); color: var(--danger);  border-color: rgba(229,143,166,.3); }
.sb-pill.info   { background: var(--accent-soft); color: var(--accent-text); border-color: rgba(156,143,212,.3); }
.sb-pill.done   { background: rgba(123,201,164,.14); color: var(--success); border-color: rgba(123,201,164,.3); }
.sb-pill.todo   { background: rgba(255,255,255,.06); color: var(--text-2); border-color: var(--border); }
.sb-pill.rose   { background: var(--rose-soft); color: var(--rose); border-color: rgba(217,154,184,.3); }

.sb-empty {
  text-align: center; padding: 2.5rem 1.6rem;
  border: 1px dashed rgba(156,143,212,.4); border-radius: var(--radius-lg);
  background: rgba(156,143,212,.06);
}
.sb-empty .icon {
  width: 48px; height: 48px; margin: 0 auto .85rem; border-radius: 15px;
  display: grid; place-items: center; font-size: 1.3rem;
  background: var(--accent-soft); color: var(--accent-text);
  border: 1px solid rgba(156,143,212,.35);
}
.sb-empty h3 { margin: 0 0 .4rem; font-size: 1.18rem; color: var(--text); }
.sb-empty p { color: var(--text-2); max-width: 540px; margin: 0 auto .5rem;
  font-size: .9rem; line-height: 1.6; }
.sb-empty .hint { font-size: .8rem; color: #7D7894; }

/* ---------------------------------------------------------------------
   Progress bars
--------------------------------------------------------------------- */
.sb-bar {
  height: 7px; border-radius: 999px; background: rgba(255,255,255,.07);
  overflow: hidden; border: 1px solid var(--border);
}
.sb-bar > i {
  display: block; height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, var(--accent), #C3B4EE);
  box-shadow: 0 0 12px rgba(156,143,212,.45);
  animation: sb-grow .7s var(--ease) both;
}
.sb-bar.rose > i { background: linear-gradient(90deg, var(--rose), #EBC3D3);
  box-shadow: 0 0 12px rgba(217,154,184,.4); }
.sb-bar.green > i { background: linear-gradient(90deg, #4E9E7B, #7BC9A4);
  box-shadow: 0 0 12px rgba(123,201,164,.4); }
.sb-bar-row {
  display: flex; align-items: center; justify-content: space-between;
  font-size: .8rem; color: var(--text-2); margin: .5rem 0 .3rem; gap: 1rem;
}
.sb-bar-row b { color: var(--text); font-weight: 600; }

/* ---------------------------------------------------------------------
   Document rows
--------------------------------------------------------------------- */
.sb-row {
  display: flex; align-items: center; gap: .85rem;
  padding: .75rem .9rem; border: 1px solid var(--border);
  background: var(--surface); border-radius: var(--radius);
  margin-bottom: .55rem; backdrop-filter: blur(10px);
  transition: border-color .16s var(--ease), box-shadow .16s var(--ease),
              transform .16s var(--ease);
}
.sb-row:hover { border-color: rgba(156,143,212,.4); box-shadow: var(--shadow-1);
  transform: translateX(2px); }
.sb-row .ftype {
  width: 36px; height: 36px; flex: 0 0 36px; border-radius: 10px;
  display: grid; place-items: center; font-size: .6rem; font-weight: 700;
  letter-spacing: .04em; color: var(--accent-text);
  background: var(--accent-soft); border: 1px solid rgba(156,143,212,.3);
}
.sb-row .ftype.rose { background: var(--rose-soft); color: var(--rose);
  border-color: rgba(217,154,184,.3); }
.sb-row .main { flex: 1; min-width: 0; }
.sb-row .t {
  font-weight: 600; font-size: .92rem; color: var(--text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.sb-row .m { font-size: .77rem; color: var(--text-2); margin-top: .1rem; }
.sb-row .side { display: flex; align-items: center; gap: .4rem; flex-wrap: wrap;
  justify-content: flex-end; }

/* ---------------------------------------------------------------------
   Flashcard
--------------------------------------------------------------------- */
.sb-flashcard {
  background: linear-gradient(160deg, rgba(30,32,50,.92) 0%, rgba(21,23,38,.92) 100%);
  border: 1px solid rgba(156,143,212,.3);
  border-radius: var(--radius-lg); padding: 1.7rem 1.8rem;
  box-shadow: var(--shadow-2); min-height: 250px;
  display: flex; flex-direction: column; justify-content: center;
  position: relative; overflow: hidden;
}
.sb-flashcard::before {
  content: ""; position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(500px 200px at 20% 0%, rgba(156,143,212,.14), transparent 70%);
}
.sb-flashcard .face-label {
  font-size: .66rem; font-weight: 700; letter-spacing: .17em;
  text-transform: uppercase; color: var(--accent-text); margin-bottom: .75rem;
}
.sb-flashcard .q {
  font-family: var(--font-serif); font-size: 1.35rem; font-weight: 550;
  color: var(--text); line-height: 1.42;
}
.sb-flashcard .a {
  font-size: .98rem; color: #CFCBDE; line-height: 1.68;
  border-top: 1px solid var(--border); padding-top: 1rem; margin-top: 1rem;
}

/* ---------------------------------------------------------------------
   Chat bubbles (Ask Your Notes)
--------------------------------------------------------------------- */
.sb-msg { display: flex; margin: .6rem 0; }
.sb-msg .bubble {
  max-width: 86%; padding: .85rem 1.1rem; font-size: .93rem;
  line-height: 1.62; border-radius: 16px;
}
.sb-msg.user { justify-content: flex-end; }
.sb-msg.user .bubble {
  background: linear-gradient(135deg, #8677C8 0%, #9C8FD4 100%); color: #0F0F1A;
  border-bottom-right-radius: 6px; box-shadow: var(--shadow-1);
  font-weight: 500;
}
.sb-msg.assistant .bubble {
  background: var(--surface); color: #CFCBDE;
  border: 1px solid var(--border); border-bottom-left-radius: 6px;
  backdrop-filter: blur(10px); box-shadow: var(--shadow-1);
}
.sb-skeleton {
  height: 14px; border-radius: 7px; margin: .55rem 0;
  background: linear-gradient(90deg, rgba(156,143,212,.10) 25%,
              rgba(217,154,184,.14) 50%, rgba(156,143,212,.10) 75%);
  background-size: 840px 100%;
  animation: sb-shimmer 1.4s linear infinite;
}
.sb-skeleton.s2 { width: 92%; }
.sb-skeleton.s3 { width: 74%; }

/* ---------------------------------------------------------------------
   Timeline (Revision Planner / dashboard)
--------------------------------------------------------------------- */
.sb-timeline { border-left: 2px solid rgba(156,143,212,.35); margin-left: .55rem;
  padding-left: 1.15rem; }
.sb-tl-item { position: relative; padding: .1rem 0 1rem; }
.sb-tl-item::before {
  content: ""; position: absolute; left: -1.36rem; top: .4rem;
  width: 9px; height: 9px; border-radius: 50%;
  background: var(--bg-2); border: 2px solid var(--accent);
  box-shadow: 0 0 10px rgba(156,143,212,.5);
}
.sb-tl-item.done::before { background: var(--success); border-color: var(--success);
  box-shadow: 0 0 10px rgba(123,201,164,.5); }
.sb-tl-item .when { font-size: .68rem; font-weight: 700; letter-spacing: .11em;
  text-transform: uppercase; color: var(--text-2); }
.sb-tl-item .what { font-size: .9rem; font-weight: 550; color: var(--text);
  margin-top: .12rem; }

/* ---------------------------------------------------------------------
   Buttons
--------------------------------------------------------------------- */
.stButton>button, .stFormSubmitButton>button, div[data-testid="stPageLink"] a {
  transition: all .16s var(--ease);
}
.stButton>button {
  border-radius: 10px; border: 1px solid var(--border);
  background: rgba(255,255,255,.05); color: var(--text);
  font-weight: 600; font-size: .86rem; padding: .44rem 1.05rem;
  backdrop-filter: blur(8px);
}
.stButton>button:hover {
  border-color: rgba(156,143,212,.5); background: rgba(156,143,212,.14);
  color: var(--text); transform: translateY(-1px);
}
.stButton>button[kind="primary"], .stFormSubmitButton>button[kind="primary"] {
  background: linear-gradient(135deg, #8677C8 0%, #9C8FD4 100%);
  border: 1px solid rgba(188,174,234,.5);
  color: #100F1A;
  box-shadow: 0 6px 18px rgba(156, 143, 212, .35);
}
.stButton>button[kind="primary"]:hover {
  background: linear-gradient(135deg, #9385D4 0%, #AB9EE0 100%);
  color: #100F1A;
}
button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px;
}
.stButton>button:disabled { opacity: .5; transform: none; cursor: not-allowed; }

/* ---------------------------------------------------------------------
   Inputs, tabs, expanders, alerts
--------------------------------------------------------------------- */
.stTextInput input, .stTextArea textarea, .stNumberInput input,
.stSelectbox select, .stDateInput input, .stTimeInput input {
  border-radius: 10px; border: 1px solid var(--border);
  background: rgba(13,14,21,.6); color: var(--text); font-size: .92rem;
  transition: border-color .15s var(--ease), box-shadow .15s var(--ease);
}
.stTextInput input::placeholder, .stTextArea textarea::placeholder { color: #6E6A84; }
.stTextInput input:focus, .stTextArea textarea:focus,
.stSelectbox select:focus, .stNumberInput input:focus {
  border-color: var(--accent); box-shadow: 0 0 0 3px rgba(156,143,212,.2);
}
.stSelectbox [data-testid="stSelectbox"] { background: transparent; }
[data-testid="stPopover"] { background: var(--surface-solid); border: 1px solid var(--border); }

div[data-testid="stTabs"] button { font-weight: 600; font-size: .88rem;
  color: var(--text-2); letter-spacing: .01em; }
div[data-testid="stTabs"] button[aria-selected="true"] { color: var(--accent-text); }
div[data-testid="stTabs"] div[data-baseweb="tab-list"] {
  background: rgba(255,255,255,.04); border: 1px solid var(--border);
  border-radius: 12px; padding: .28rem; gap: .2rem;
}
div[data-testid="stTabs"] button[aria-selected="true"] {
  background: linear-gradient(120deg, rgba(156,143,212,.24), rgba(217,154,184,.14));
  border-radius: 9px; border: 1px solid rgba(156,143,212,.32);
}

[data-testid="stExpander"] {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius);
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
}
[data-testid="stExpander"] summary { font-size: .92rem; font-weight: 550;
  color: var(--text); }
[data-testid="stMetric"] {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: .75rem .95rem;
}
[data-testid="stMetricLabel"] { color: var(--text-2); }
[data-testid="stMetricValue"] { color: var(--text); font-family: var(--font-serif); }
[data-testid="stMetricDelta"] { color: var(--success); }

div[data-testid="stAlert"] { border-radius: var(--radius); font-size: .88rem; }
[data-testid="stToast"] { border-radius: 12px; font-size: .86rem; }
div[data-testid="stProgress"] [role="progressbar"] > div {
  transition: width .6s var(--ease);
}

/* Code / markdown code */
code, pre, .stCodeBlock {
  background: rgba(13,14,21,.7) !important;
  border: 1px solid var(--border);
  color: #CFC9E8;
}
code { font-size: .85em; }

/* Content links (st.page_link inside pages) */
div[data-testid="stElementContainer"] div[data-testid="stPageLink"] a {
  font-size: .85rem; font-weight: 600; color: var(--accent-text);
  border-radius: 9px;
}

/* Dataframes / tables */
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border: 1px solid var(--border); border-radius: var(--radius);
}

/* ---------------------------------------------------------------------
   Responsive
--------------------------------------------------------------------- */
@media (max-width: 900px) {
  .block-container { padding-left: 1.2rem; padding-right: 1.2rem; padding-top: 1.5rem; }
  h1 { font-size: 1.7rem; }
}
@media (max-width: 700px) {
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    width: 100% !important; min-width: calc(100% - 0.5rem);
  }
  .sb-metric { padding: .85rem .95rem; }
  .sb-metric .val { font-size: 1.4rem; }
  .sb-flashcard { padding: 1.25rem 1.15rem; min-height: 210px; }
  .sb-flashcard .q { font-size: 1.15rem; }
  .sb-msg .bubble { max-width: 94%; }
  .sb-upload-banner { flex-direction: column; align-items: flex-start; }
  .block-container { padding-bottom: 4.5rem; }
}

/* ---------------------------------------------------------------------
   Accessibility — respect reduced motion
--------------------------------------------------------------------- */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: .01ms !important;
    scroll-behavior: auto !important;
  }
}
</style>
"""

# ---------------------------------------------------------------------------
# Light (warm ivory) alternative — injected when the theme toggle is off
# ---------------------------------------------------------------------------
LIGHT_CSS = """
<style>
.stApp {
  background:
    radial-gradient(1000px 460px at 100% -4%, rgba(217, 154, 184, .10) 0%, rgba(217,154,184,0) 60%),
    radial-gradient(900px 420px at 0% 0%, rgba(130, 116, 184, .08) 0%, rgba(130,116,184,0) 55%),
    #FAF9F7 !important;
  background-attachment: fixed;
}
/* Night-sky layers are midnight-only. */
.stApp::before { display: none !important; }
:root {
  --bg: #FAF9F7;
  --surface: #FFFFFF;
  --surface-solid: #FFFFFF;
  --surface-2: #F1EEF8;
  --accent: #8274B8;
  --accent-text: #5F5395;
  --accent-soft: #EFEBF8;
  --rose: #A45F7E;
  --rose-soft: #F9EEF3;
  --text: #292733;
  --text-2: #777482;
  --border: #E9E5E8;
  --shadow-1: 0 1px 2px rgba(41,39,51,.04), 0 4px 14px rgba(41,39,51,.05);
  --shadow-2: 0 2px 4px rgba(41,39,51,.05), 0 12px 28px rgba(41,39,51,.08);
}
h1, h2, h3, h4 { color: var(--text); }
p, li, label, .stMarkdown, .stText { color: #45414F; }
.stMarkdown caption, div[data-testid="stCaptionContainer"] { color: var(--text-2); }
strong, .stMarkdown strong { color: var(--text); }

div[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #F6F4F9 0%, #F4F1F6 100%) !important;
  border-right-color: #E9E5E8 !important;
}
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a { color: #55515F; }
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a:hover {
  background: #FFFFFF; border-color: #E9E5E8; color: var(--text);
}
div[data-testid="stSidebar"] div[data-testid="stPageLink"] a[aria-current="page"] {
  background: #EFEBF8; border-color: #DED5F1; color: #5F5395;
}
.sb-brand .name { color: var(--text); }
.sb-nav-label { color: #97939F; }
.sb-status { background: #FFFFFF; border-color: #E9E5E8; }
.sb-version { color: #A19DAA; }
.sb-side-footer { border-top-color: #E9E5E8; }

.sb-metric, .sb-card, .sb-row {
  background: #FFFFFF !important; border-color: #E9E5E8 !important;
  backdrop-filter: none !important; box-shadow: var(--shadow-1) !important;
}
.sb-metric .val, .sb-flashcard .q, .sb-row .t, .sb-action-head .t,
.sb-upload-banner .t { color: var(--text) !important; }
.sb-flashcard {
  background: linear-gradient(160deg, #FFFFFF 0%, #FCFAFE 100%) !important;
  border-color: #E4DDF4 !important;
}
.sb-flashcard .a { color: #45414F; }
[data-testid="stContainer"]:has(.sb-action-head) {
  background: #FFFFFF !important; border-color: #E9E5E8 !important;
  backdrop-filter: none !important;
}
.sb-upload-banner {
  background: linear-gradient(120deg, rgba(130,116,184,.10), rgba(217,154,184,.10)) !important;
  border-color: #D8CFEC !important;
}
.sb-upload-banner .ico { background: #EFEBF8; color: #5F5395; border-color: #DED5F1; }
.sb-empty { background: rgba(255,255,255,.8); border-color: #D8D2E4; }
.sb-empty h3 { color: var(--text); }
.sb-section { color: #8F8B9B; }
.sb-section::after { background: linear-gradient(90deg, #E9E5E8, transparent); }
.sb-msg.assistant .bubble {
  background: #FFFFFF; border-color: #E9E5E8; color: #45414F;
  backdrop-filter: none;
}
.sb-msg.user .bubble { background: linear-gradient(135deg, #8274B8, #A08ED0); color: #FFF; }
.sb-skeleton { background: linear-gradient(90deg, #EFEDF2 25%, #F8F7FA 50%, #EFEDF2 75%);
  background-size: 840px 100%; }
.sb-bar { background: #F1EFF4; border-color: #E9E5E8; }
.sb-timeline { border-left-color: #DED5F1; }
.sb-tl-item::before { background: #FFFFFF; border-color: #8274B8; box-shadow: none; }

.stTextInput input, .stTextArea textarea, .stSelectbox select,
.stNumberInput input, .stDateInput input, .stTimeInput input {
  background: #FFFFFF !important; border-color: #E9E5E8 !important; color: var(--text) !important;
}
.stTextInput input::placeholder, .stTextArea textarea::placeholder { color: #9A96A6; }
.stButton>button {
  background: #FFFFFF !important; border-color: #E4DFF0 !important; color: var(--text) !important;
  backdrop-filter: none !important;
}
.stButton>button:hover { background: #F4F1FB !important; border-color: #CFC7E6 !important; }
.stButton>button[kind="primary"], .stFormSubmitButton>button[kind="primary"] {
  background: linear-gradient(135deg, #8274B8, #9C8FD4) !important;
  color: #FFFFFF !important; border-color: transparent !important;
}
div[data-testid="stTabs"] div[data-baseweb="tab-list"] {
  background: #FFFFFF; border-color: #E9E5E8;
}
div[data-testid="stTabs"] button { color: var(--text-2); }
div[data-testid="stTabs"] button[aria-selected="true"] {
  background: #EFEBF8; color: #5F5395; border-color: #DED5F1;
}
[data-testid="stExpander"], [data-testid="stMetric"] {
  background: #FFFFFF !important; border-color: #E9E5E8 !important;
  backdrop-filter: none !important;
}
[data-testid="stMetricValue"] { color: var(--text); }
code, pre, .stCodeBlock { background: #F6F4F9 !important; border-color: #E9E5E8; color: #4A3F74; }
[data-testid="stPopover"] { background: #FFFFFF; border-color: #E9E5E8; }
div[data-testid="stElementContainer"] div[data-testid="stPageLink"] a { color: #5F5395; }
</style>
"""


def apply(dark: bool = True) -> None:
    """Inject the design system (idempotent within one script run).

    ``dark=True`` (the default) is the Temple Night midnight theme;
    ``dark=False`` injects the warm ivory light theme.
    """
    st.markdown(BASE_CSS, unsafe_allow_html=True)
    if not dark:
        st.markdown(LIGHT_CSS, unsafe_allow_html=True)
