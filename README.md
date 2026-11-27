# SpecTalk — Conversational Requirements Collector

> Turn messy client discovery calls into clean, developer-ready software requirements documents—via text or voice.

---

## The Problem

Before developers can write a single line of code, someone has to run a **discovery call** with the client. In practice, those calls often go poorly:
- Clients forget critical details (user roles, permissions, data fields, deadlines).
- Answers are vague (*"users will log in"*, *"we need a dashboard"*).
- Ideas come out in random order, leaving developers with scattered notes and unanswered questions.

## The Solution

**SpecTalk** is an AI-guided discovery interviewer that conducts a structured, friendly intake conversation—**one focused question at a time**—and converts the conversation into a clean **Software Requirements Specification (SRS)** ready to hand to a development team.

If an answer is missing or ambiguous, SpecTalk flags that area as needing clarification and asks a simpler, concrete follow-up question. Once all required areas are covered, it generates a structured document you can preview and download as **Markdown (`.md`)** or **PDF (`.pdf`)**.

---

## Key Features

- **Text & Voice Modes (Switch Anytime):** Start in Text or Voice mode and toggle between them mid-interview. Voice mode uses the browser's built-in **Web Speech API** (`SpeechRecognition` + `speechSynthesis`) with continuous listening (no mid-sentence cutoffs) and natural voice selection.
- **One Question at a Time:** Extracts everything you already explained upfront and asks only one short, focused question per turn for what is still missing.
- **Smart Clarification Probing:** Detects vague answers (e.g. mentioning login without defining roles/permissions) and asks a simpler follow-up before marking the item complete.
- **Live 6-Part Developer Checklist:** Tracks discovery progress in real time:
  1. **Problem & Goal** — What problem it solves and why build it
  2. **Users & Roles** — Who uses it and their permission levels
  3. **Main Features** — Core workflows and capabilities
  4. **Data to Store** — Entities, fields, and records
  5. **Integrations** — Auth, payments, email/notifications, third-party tools
  6. **Deadline & Budget** — Target timeline, budget, and constraints
- **Structured Spec & Exports:** Generates a complete document with **Summary, User Roles, Feature List (with priorities), Data Model, Integrations, Timeline & Budget, MVP vs. Phase 2 Priorities, and Open Questions**—exportable to **Markdown** or **PDF**.
- **Resilient LLM Fallback:** Automatically falls back across 3 high-throughput Gemini models (`gemini-3.6-flash` → `gemini-3.5-flash` → `gemini-3.5-flash-lite`) on rate limits or transient errors.
- **SQLite Persistence:** Stores every discovery session, message history, checklist state, and generated spec locally.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Backend** | Python, FastAPI, Uvicorn, HTTPX, Pydantic |
| **Database** | SQLite (`spectalk.db`, WAL mode) |
| **LLM** | Google Gemini REST API (`gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`) |
| **PDF Export** | `fpdf2` |
| **Frontend** | HTML, CSS, Vanilla JavaScript, Browser Web Speech API |

---

## Project Structure

```text
spectalk/
├── app/
│   ├── config.py        # Environment & Gemini model fallback configuration
│   ├── database.py      # SQLite schema & session/message/checklist CRUD
│   ├── llm.py           # Structured JSON interview & spec generation prompts
│   ├── exporter.py      # Markdown (.md) and PDF (.pdf) document generators
│   └── main.py          # FastAPI routes & static file serving
├── static/
│   ├── index.html       # Split-pane UI: Sessions, Interview Chat, Live Checklist
│   ├── styles.css       # Clean light-theme styling
│   └── app.js           # Chat loop, continuous Web Speech STT/TTS, spec modal
├── .env.example         # Environment variable template
├── requirements.txt
└── README.md
```

---

## Getting Started

### 1. Clone the repository
```bash
git clone https://github.com/Varadkanhere/SpecTalk.git
cd SpecTalk
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment variables
Copy `.env.example` to `.env` and add your Gemini API key:
```bash
cp .env.example .env
```
Edit `.env`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODELS=gemini-3.6-flash,gemini-3.5-flash,gemini-3.5-flash-lite
DATABASE_PATH=spectalk.db
```

### 4. Run the application
```bash
uvicorn app.main:app --reload --port 8000
```
Open **http://localhost:8000** in **Chrome** or **Edge** (recommended for full Web Speech API voice support).

---

## Design Notes

- **Deciding when an answer is "complete enough":** Instead of using a fixed script, SpecTalk passes the full transcript and current 6-item checklist state to the LLM as structured JSON on every turn. Each item is explicitly scored as `pending`, `needs_clarification`, or `complete` with extracted summaries and gap notes.
- **Privacy & Security:** API keys (`.env`) and local SQLite databases (`*.db`, `*.db-shm`, `*.db-wal`) are excluded via `.gitignore`.
