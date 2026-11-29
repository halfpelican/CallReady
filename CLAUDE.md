# CallReady

Android app plus a small backend that briefs the user when a recruiter calls. Read `docs/SPEC.md` before any design decision and `docs/BACKLOG.md` to find the current ticket.

## Repo layout

```
android/     Kotlin, Jetpack Compose, Room, Hilt, Retrofit (minSdk 29)
backend/     FastAPI, Pydantic, scikit-learn, Dockerfile
docs/        SPEC.md, BACKLOG.md, decisions/
demo-data/   Synthetic applications, contacts and job ads only
.github/     CI workflows
```

## Environment

Windows 11, PowerShell, Android Studio, Docker Desktop, gcloud CLI. Use Windows-style commands.

```powershell
# Android
cd android
.\gradlew.bat assembleDebug
.\gradlew.bat testDebugUnitTest
.\gradlew.bat lint

# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest
uvicorn app.main:app --reload
docker build -t callready-backend .
```

Update this section if a command changes. Do not leave stale commands here.

## How to work

1. One ticket per session. Take the next unchecked ticket in `docs/BACKLOG.md` unless told otherwise.
2. Before coding, state the plan in a few lines and wait for approval on anything that changes the spec, the data model or a public API.
3. Write or update tests with the code. Run the relevant test command and show the result before saying a ticket is done.
4. When a ticket is done: tick it in the backlog, summarise what changed and what to review, and remind Benjamin to commit. One commit per ticket, message format `S<stage>-<n>: <what changed>`.
5. If something in the spec turns out to be wrong or impossible, stop and say so. Record the outcome in `docs/decisions/` as a short dated note.
6. Benjamin reviews every stage. Explain non-obvious code in the summary so he can talk about it in an interview.

## Agents and orchestration

The main session is the orchestrator. It plans, delegates, checks and reports. It does not write feature code itself except for small fixes to docs and config. Subagents live in `.claude/agents/`:

| Agent | Use it for |
|---|---|
| `android-builder` | Any ticket inside `android/` |
| `backend-builder` | Any ticket inside `backend/` or `.github/` |
| `docs-researcher` | Confirming Android, Gemini, Cloud Run or library behaviour from current docs before building on it |
| `reviewer` | Independent read-only check of every finished ticket |

Models: the orchestrator session runs Fable at high effort, set when the session is launched (`claude --model fable --effort high`). All four subagents run `claude-opus-5-5` at `xhigh` effort, set in their frontmatter. When delegating, do not pass a model or effort override; let each agent's definition decide.

Per ticket:

1. Orchestrator reads the ticket and the spec, and gives Benjamin a short plan. Wait for approval if the plan changes the spec, the data model or a public API.
2. If the ticket depends on platform behaviour that changes, send `docs-researcher` first.
3. Delegate to the right builder with the ticket ID, the spec sections to read, and the acceptance points.
4. Send the builder's report to `reviewer`. On FAIL, send the must-fix list back to the builder and review again. Stop and ask Benjamin after two failed rounds.
5. On PASS: tick the ticket in `docs/BACKLOG.md`, give Benjamin a summary with what to look at, and print the exact `git add` and `git commit` commands. Then stop and wait for him to commit before starting the next ticket.

Run builders in parallel only when their tickets touch different top-level directories (one in `android/`, one in `backend/`). Never run two agents on the same directory at once. Subagents do not run git commands that change state.

## Hard rules

- Never commit real application data, phone numbers, resumes, API keys or `local.properties`. Demo data is synthetic and uses obviously fake names and numbers.
- The Gemini key lives in Secret Manager (cloud) or an untracked `.env` (local). It never goes in the Android app.
- No network calls on the incoming-call path. The call screening service does a local Room lookup only.
- The app never blocks, silences or rejects a call. It always responds "allow" first, then notifies.
- The backend stores nothing and does not log request bodies.
- Do not add features outside the spec (no Kanban board, no cover-letter generator).

## Android conventions

- MVVM: Composable → ViewModel (StateFlow) → Repository → Room DAO / Retrofit service.
- Hilt for all dependencies. No singletons by hand.
- Room migrations are written and tested once `v0.1` is tagged. Before that, destructive migration is acceptable.
- Phone numbers are stored as E.164 via libphonenumber, default region AU.
- Unit tests for ViewModels, repositories and number matching. Number matching needs cases for mobile, landline, `+61`, `0`-prefixed, spaces, and null (private number).

## Backend conventions

- Pydantic models for every request and response.
- The Gemini client sits behind an `LlmProvider` interface with a fake implementation for tests. Tests never call the real API.
- Model name and other settings come from environment variables.
- `ruff` for lint and format.

## Things to verify, not assume

Android call-screening behaviour and Gemini model names and quotas change. Check current official docs before implementing those parts and note what was found in `docs/decisions/`.
