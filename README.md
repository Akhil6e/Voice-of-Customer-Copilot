# Voice of Customer Copilot

A Voice of Customer (VoC) Copilot: paste in messy customer feedback from multiple
sources (App Store reviews, support tickets, sales call notes, interview transcripts)
and get back structured, cited, actionable product insights — themes ranked by
frequency and severity, churn signals, and roadmap recommendations.

> **Stack note:** the original spec called for Next.js + Prisma. This build instead
> uses **FastAPI** for the backend and **Streamlit** for the frontend (per request),
> with **SQLite via SQLAlchemy** for storage and the **Anthropic Claude API** for
> analysis.

## Tech stack

- **Backend:** FastAPI (Python) + SQLAlchemy + SQLite
- **Frontend:** Streamlit
- **AI:** Anthropic Claude API (`claude-opus-5` by default, configurable)
- **Charts:** Plotly (via `streamlit-plotly`)

## Project layout

```
backend/
  app/
    main.py          # FastAPI app + routes
    models.py         # SQLAlchemy models (Batch, Analysis)
    schemas.py        # Pydantic request/response schemas
    database.py       # SQLite engine/session setup
    prompts.py         # System prompts (analysis, merge, theme-cap) + guardrails
    ai_client.py       # Anthropic API wrapper + JSON parsing/retry
    analysis.py        # Chunking, merge pass, theme cap, guardrail enforcement
    evals.py           # Grounding / overlap / vague / coverage checks
  requirements.txt
  .env.example
frontend/
  streamlit_app.py     # Main dashboard (add feedback + analysis results)
  pages/
    1_📊_Evals.py       # /evals page
  utils/
    api_client.py       # Thin HTTP client for the FastAPI backend
  requirements.txt
seed/
  zomato_reviews.txt    # 51 fake Zomato Play Store reviews
  saas_tickets.txt       # 30 fake SaaS support tickets
```

## Setup

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --reload --port 8000
```

The API is now running at `http://localhost:8000` (interactive docs at
`http://localhost:8000/docs`). A local `voc.db` SQLite file is created automatically
on first run.

### 2. Frontend

In a second terminal:

```bash
cd frontend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

This opens the app in your browser (default `http://localhost:8501`). It expects
the backend at `http://localhost:8000` — override with the `API_BASE_URL`
environment variable if needed.

## Core flow

1. **Add feedback** (left panel): pick a source type (App Store Review, Support
   Ticket, Sales Call, User Interview, Other), paste raw feedback, click **Add
   batch**. Repeat for as many sources as you like — or click one of the **Load
   sample** buttons to instantly load the bundled seed datasets.
2. **Analyze** (right panel): click **Analyze** to send all batches to Claude in a
   single structured prompt. The system prompt instructs the model to identify
   5–15 themes with frequency/severity/quotes, flag churn signals, and recommend a
   product action per theme.
3. **Review results**: a bar chart of themes by frequency (colored by severity),
   expandable theme cards with cited quotes, a churn signals warning banner, and a
   roadmap summary table (themes marked Quick Fix / Roadmap Item, sorted by
   severity).
4. Every analysis is saved to SQLite (timestamp, the exact batches used, the raw
   output, theme count) and can be revisited from the dropdown in the Analysis
   panel.

## Eval layer (`/evals` page in the Streamlit sidebar)

- **Grounding check** — every cited quote is checked via case-insensitive,
  whitespace-normalized substring match against the original input. Reports
  total/verified/hallucinated counts and a grounding score.
- **Theme overlap check** — flags theme pairs where >60% of cited quotes overlap
  as possible duplicates.
- **Vague vs. specific check** — flags theme descriptions under 10 words or that
  are mostly generic phrasing ("users are unhappy") with no specifics.
- **Coverage check** — what percentage of input feedback items were cited in at
  least one theme or churn signal; flags below 50%.

Each check is shown with a 🟢/🟡/🔴 indicator plus a details view (e.g. the actual
hallucinated quotes, or which theme pairs are likely duplicates).

## Failure modes handled

- **Long input** is automatically chunked (by character/item thresholds) into
  groups, analyzed separately, then merged with a follow-up "consolidate these
  theme lists" pass.
- **Malformed JSON** from the model triggers one retry with a stricter prompt. If
  it still can't be parsed, the raw text is shown in the UI with a warning instead
  of silently failing.
- **Fewer than 5 feedback items** (heuristic: newline/blank-line-separated blocks)
  triggers an in-app warning that results may not be statistically meaningful.
- **More than 15 themes** triggers an automatic second pass asking the model to
  merge similar themes down to 15 or fewer.

## Guardrails

Baked into the system prompt (see `backend/app/prompts.py`), and enforced a second
time in code as a safety net (`backend/app/analysis.py::_enforce_guardrails`):

- Never invent quotes — use `"No direct quote available"` if none exists.
- Never recommend "Won't Fix" for a Critical-severity theme (auto-corrected to
  "Investigate Further" if the model gets this wrong).
- Merge down to at most 15 themes.

## Seed data

`seed/zomato_reviews.txt` (51 fake Play Store reviews, 1–5 stars, covering delivery
speed, food quality, pricing, app UX, and refund issues) and
`seed/saas_tickets.txt` (30 fake support tickets covering onboarding confusion,
billing errors, feature requests, and integration bugs) can be loaded with one
click from the main dashboard — no manual copy-pasting needed to try a full demo.
