# CallReady — Backlog

One ticket per session. Tick the box, then commit: `S<stage>-<n>: <what changed>`. Commit at the end of every ticket, and push at the end of every stage.

## Stage 0 — Before day one (Benjamin, no Claude needed)

- [ ] S0-1 Create public GitHub repo `halfpelican/callready` with MIT licence and Android + Python `.gitignore`
- [ ] S0-2 Create a GCP project, attach billing, set a budget alert, enable Cloud Run, Artifact Registry, Secret Manager, Cloud Build
- [ ] S0-3 Create a Gemini API key in Google AI Studio and store it in Secret Manager
- [ ] S0-4 Confirm Android Studio, Docker Desktop, gcloud CLI, Python and Git are installed and signed in on the ThinkPad
- [ ] S0-5 Turn on developer options and USB debugging on the phone; confirm the phone shows up in Android Studio
- [ ] S0-6 Arrange a second number for test calls (another SIM, a landline, or a friend), including one that can call with the number withheld
- [ ] S0-7 Gather inputs outside the repo: current resume, two or three real job ads saved as text, and a list of current live applications
- [ ] S0-8 Create the Claude Project, paste in the project instructions, add SPEC.md, CLAUDE.md and BACKLOG.md as project knowledge
- [ ] S0-9 Put CLAUDE.md in the repo root, SPEC.md and BACKLOG.md in `docs/`. Commit.

## Stage 1 — Foundations (Day 1)

- [x] S1-1 Scaffold `android/` (Compose, Hilt, Room, Retrofit, minSdk 29) and `backend/` (FastAPI, pytest, ruff, Dockerfile). Both build and run a hello screen / `/health`
- [x] S1-2 Room entities, DAOs and an in-memory DAO test suite for the section 6 data model
- [x] S1-3 Phone-number normaliser and matcher with full unit tests (AU formats, null number)
- [x] S1-4 GitHub Actions: Android unit tests + lint, backend pytest + ruff
- [ ] S1-5 Synthetic demo data set in `demo-data/` and a loader

## Stage 2 — Backend live (Day 2)

- [ ] S2-1 `LlmProvider` interface, fake provider, Gemini provider with JSON schema output and one retry
- [ ] S2-2 `POST /prep-card` with Pydantic validation and tests against the fake provider
- [ ] S2-3 Shared-secret auth, no body logging, settings from environment
- [ ] S2-4 Deploy to Cloud Run with the key from Secret Manager; smoke test from PowerShell
- [ ] S2-5 Try three real job ads; tune the prompt; save before/after notes in `docs/decisions/`

## Stage 3 — Tracker (Day 3)

- [ ] S3-1 Application list screen with status filter and "live" badge
- [ ] S3-2 Add/edit application, contacts and phone numbers
- [ ] S3-3 Snapshot on Applied: paste ad text, attach resume and cover letter, copy files into app storage
- [ ] S3-4 Application detail screen
- [ ] S3-5 Demo mode switch

## Stage 4 — Caller alert (Day 4)

- [ ] S4-1 Spike: read current Android docs, answer the five verification items in SPEC section 5, write the findings to `docs/decisions/`
- [ ] S4-2 Call-screening role request flow with a clear explanation screen and notification permission
- [ ] S4-3 `CallScreeningService`: allow first, local lookup, notification for the four cases in the spec
- [ ] S4-4 Emulator tests with simulated calls, then real-phone tests: saved number, unknown number, withheld number, no live applications
- [ ] S4-5 "Not a job call" action

## Stage 5 — Prep cards and capture (Day 5)

- [ ] S5-1 Retrofit client, prep-card generation from the detail screen, cached in Room
- [ ] S5-2 Prep card screen: full layout and compact "on the call" layout
- [ ] S5-3 Notification tap deep-links to the right card or the live list
- [ ] S5-4 After-call capture form and trigger (call-end detection or the 10-minute fallback)
- [ ] S5-5 First-send privacy notice

## Stage 6 — Data science layer (Day 6)

- [ ] S6-1 `POST /match-score`: TF-IDF cosine + skills-vocabulary overlap, with tests
- [ ] S6-2 Match score and skill-gap display on the detail screen
- [ ] S6-3 Analytics screen: response rate by role type, days to first contact, callbacks by resume version, sample-size warnings
- [ ] S6-4 Notebook in `backend/notebooks/` evaluating the scorer on the demo ads

## Stage 7 — Ship v0.1 (Day 7)

- [ ] S7-1 Run the SPEC section 9 checklist on the real phone; fix what fails
- [ ] S7-1b Limit Room's destructive-migration fallback to debug builds, and put a release build on the phone, before any real data is loaded (see `docs/decisions/2026-11-29-data-model-decisions-after-s1-2.md`)
- [ ] S7-2 Load real applications into the phone (never into the repo)
- [ ] S7-3 README: the story, a screenshot of the alert, architecture diagram, how to run in demo mode
- [ ] S7-4 Tag `v0.1`, push, record a 60–90 second demo video in demo mode

## Pro phase — small tickets, one per session

- [ ] P-1 Embedding-based match score; compare with TF-IDF in the notebook and README
- [ ] P-2 Follow-up reminders from `nextStepDue`
- [ ] P-3 Most-common-questions view from CallLog
- [ ] P-4 Encrypted export/import of the database
- [ ] P-5 Room migrations and migration tests
- [ ] P-6 Accessibility and dark-theme pass
- [ ] P-7 UI tests for the add-application and alert-tap flows
- [ ] P-8 Add CallReady to resume, LinkedIn and Seek profile
