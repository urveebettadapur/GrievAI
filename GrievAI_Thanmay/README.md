# GrievAI

GrievAI is a civic grievance intake and officer review prototype. It keeps a citizen's original report separate from its explainable analysis, stores a status history, and provides an admin workspace for related incidents, resolution review, and repeated issue patterns.

## What is included

- Citizen complaint form with language selection, locality and landmark, acknowledgement ID, and browser speech recognition with editable transcript.
- Offline complaint queue saved in IndexedDB (with a local storage fallback) and synchronized on reconnection or app open. Live tracking and analysis require a connection.
- FastAPI REST API with SQLite persistence, unique client keys for idempotent retries, validation, and interactive API docs at `/docs`.
- Transparent rule based category baseline, department routing, extracted phrase evidence, confidence signal, and the SRS weighted priority score. Safety terms trigger a critical review override. Sentiment does not change priority.
- Staff login, grievance search and filters, detail/history, AI correction, status changes, citizen feedback, and a negative feedback review flag.
- Candidate incidents based on locality, category/issue family, recent time window, and text overlap; officers can confirm, split, or reject. A hypothesis remains explicitly unverified until an officer confirms it.
- Recurrence view with complaint counts, open cases, and resolution review signals.
- Overview, department workload, locality counts, export to CSV, and an installable service-worker shell.

## Revised USP status

1. **Cross-complaint correlation and root cause intelligence — partially functional.** The demo groups local, recent, same-category cases and shows overlap and an explicitly labelled root-cause hypothesis. Officer confirm, split, and reject actions work. It uses lexical overlap rather than sentence embeddings, and family mapping is a small in-code baseline rather than admin-configurable settings.
2. **Explainable and evidence-driven AI — functional baseline.** Decisions show lexical category evidence, heuristic confidence, priority factor values, and safety override terms. Staff can correct the category. The classifier is a transparent heuristic, not a trained model; confidence is not a calibrated probability.
3. **Resolution verification and accountability — functional baseline.** Officers can resolve or reopen with a history entry. Citizens can rate/comment; negative or persistence feedback creates a review flag. That flag is a request for officer assessment, not a misconduct finding.
4. **Recurring issue and escalation intelligence — functional baseline.** The dashboard aggregates locality/category recurrence, unresolved cases, and resolution review counts with clear reasons. It does not yet include a time-decay score, department trend comparison, or persistence beyond this demo dataset.

## Stack and data

Python 3.10+, FastAPI, Pydantic, SQLite, and a responsive HTML/CSS/JavaScript PWA shell. SQLite keeps the hackathon demo self-contained; PostgreSQL is not configured. Semantic vector search, trained scikit-learn models, spaCy, translation, and server-side ASR are not included. Browser speech recognition is optional and availability/language quality depend on the browser. The initial six dashboard records are synthetic and are labeled as such; no real citizen data is included. Priority weights and boundaries are illustrative starting assumptions from the SRS.

Staff data is stored in SQLite with PBKDF2-HMAC password hashes. Demo accounts are created on first database initialization: `officer / demo123` and `admin / demo123`. Replace this demonstration login with signed short-lived sessions and role/department enforcement before any deployment. The current prototype gate distinguishes staff and admin roles but does not enforce department scoped reads. Do not expose it to public networks as-is.

## Run locally (Windows PowerShell)

```powershell
cd C:\Github\GrievAI\GrievAI
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn backend.app:app --reload
```

Open `http://127.0.0.1:8000` for the workspace and `http://127.0.0.1:8000/docs` for API documentation. The database is created as `grievai.db` on startup. To point it elsewhere, set `GRIEVAI_DB`; `.env.example` documents the optional setting (the app does not parse `.env` automatically).

Run the API and workflow checks with `python -m unittest discover -s tests -v`.

The UI has no Node build step. For a first startup, network access is needed to install Python dependencies. Fonts may fall back to system fonts when Google Fonts is unavailable. Browser speech recognition requires browser support and microphone permission.

## API quick reference

| Method and path | Purpose |
|---|---|
| `POST /api/complaints` | Submit; retries with the same `client_key` return the existing grievance |
| `GET /api/complaints` | List and filter with `q`, `status`, `priority`, `category`, `locality` |
| `GET /api/complaints/{id}` | Complaint, analysis, timeline, feedback, related cases |
| `PATCH /api/complaints/{id}/status` | Staff status history and assignment lifecycle |
| `PATCH /api/complaints/{id}/analysis` | Staff category/priority correction |
| `POST /api/feedback` | Citizen rating and issue persistence feedback |
| `GET /api/incidents` | Candidate/verified groupings with members and evidence |
| `PATCH /api/incidents/{id}` | Staff `confirm`, `split`, `reject` actions |
| `GET /api/recurrence` | Locality/category recurring issue indicators |
| `GET /api/analytics` | Database aggregates for dashboard/reporting |
| `POST /api/login` | Demo staff sign-in; send returned token as `X-Staff-Token` |

## Demo walkthrough

1. Open the workspace and choose **Citizen portal**. Submit a Jayanagar water complaint and note the generated grievance ID. Try the same phrase with a unique client key through `/docs` to see the API contract.
2. Open **Incident intelligence**. Inspect the synthetic Jayanagar candidate and its hypothesis, then sign in and confirm/split/reject the grouping.
3. Open a grievance detail. Review the original text, confidence signal, extracted evidence, factor values, and rule explanation. Sign in to correct the category or update status.
4. Mark a complaint resolved, submit a low rating or say the issue continues, and inspect **Resolution review**. Reopen it as an officer.
5. Open **Recurring issues** and **Analytics & reports** to see counts calculated from the saved demo records.

## Limitations and next steps

The browser queue retries on app open or a return to online, but does not register the Background Sync API. Voice capture uses browser speech APIs, not a server ASR model; audio is not retained. Staff authentication is demonstration-grade, and there is no citizen identity model, CSRF/session protection, production authorization policy, or department data isolation. No real dataset or model evaluation is supplied, so accuracy, fairness by language, critical recall, speech WER, and backtest metrics are not claimed. Geographic panels are locality summaries/schematic tiles, not geocoded maps. No PostgreSQL or migration workflow is included.

Before production: use PostgreSQL migrations, signed short-lived auth sessions and a real role/department policy; add IndexedDB and background sync; use a multilingual embedding model with officer-confirmed group candidates; add curated labeled training/evaluation data; validate priority and recurrence thresholds with civic experts; and implement retention controls for any future audio/image uploads.
