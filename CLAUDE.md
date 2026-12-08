# CallReady

CallReady is an Android app plus a server that briefs the user when a recruiter calls. The server in `backend/` is a fork of the Organisational Knowledge Management Platform (Django 5 + DRF, PostgreSQL 16 + pgvector, React + Vite, Claude Haiku 5.5 + Voyage `voyage-4`). `docs/SPEC.md` sets scope; `docs/BACKLOG.md` sets order. Read `docs/SPEC.md` before any design decision and `docs/BACKLOG.md` to find the current ticket.

## Repo layout

```
android/     Kotlin, Jetpack Compose, Room cache and outbox, Hilt, Retrofit (minSdk 29)
backend/     The platform fork: apps/, config/, frontend/, docs/, its own CLAUDE.md
docs/        SPEC.md, BACKLOG.md, deployment.md (the runbook), decisions/ (CallReady's C- decisions), handover/
demo-data/   Synthetic data only
.claude/     All eight agents live here, at the root
.agents/     Rules for Gemini in Antigravity, with AGENTS.md and GEMINI.md at the root
.github/     CI for Android and for the platform
```

## Environment

Windows 11, PowerShell, Android Studio, Docker Desktop, gcloud CLI. Use Windows-style commands.

```powershell
# Android
cd android
.\gradlew.bat assembleDebug
.\gradlew.bat testDebugUnitTest
.\gradlew.bat lint
```

Backend: the platform's commands are in `backend/README.md` and `backend/CLAUDE.md` (uv, Python 3.12, Docker for PostgreSQL, `pytest`, and `npm test` in `backend/frontend/`).

Update this section if a command changes. Do not leave stale commands here.

## How to work

1. One ticket at a time. Take the next unchecked ticket in `docs/BACKLOG.md` unless told otherwise.
2. Before coding, state the plan in a few lines and wait for approval on anything that changes the spec, the data model or a public API.
3. Write or update tests with the code. Run the relevant test command and show the result before saying a ticket is done.
4. When a ticket is done: tick it in the backlog, commit it, and summarise what changed and what to review. One commit per ticket, made straight on `main` with no branches or pull requests, message format `S<stage>-<n>: <what changed>`. The orchestrator commits; Benjamin pushes. "Committing" and "When to stop" below have the rules.
5. If something in the spec turns out to be wrong or impossible, stop and say so. Record the outcome in `docs/decisions/` as a short dated note.
6. Benjamin reviews every stage. Explain non-obvious code in the summary so he can talk about it in an interview.

## Agents and orchestration

The main session is the orchestrator. It plans, delegates, checks and reports. It does not write feature code itself except for small fixes to docs and config. Subagents live in `.claude/agents/`.

Since 8 December 2026 the orchestrator is Gemini in Antigravity, for every remaining ticket (Benjamin's ruling of that date; C-09's addition of that date). This file applies to it as written; `AGENTS.md` and `GEMINI.md` say how. If Claude Code works here again, Benjamin says which tool holds the seat. Two orchestrators never work in this folder at once.

Before any work inside `backend/`, read `backend/CLAUDE.md`. It governs everything in that directory: the provider rule, the tuned constants, the ten invariants, the migration rules and the definition of done. Paths in `backend/CLAUDE.md` and `backend/docs/` are relative to `backend/`. Three things in it are superseded here: scope and order come from `docs/SPEC.md` and `docs/BACKLOG.md`, not the M6 gate or `M6-BUILD-PROMPT.md`; commits use this repository's `S<stage>-<n>:` convention; and work is committed straight to `main`, so its rules for a branch per requirement and a pull request per stage do not apply (C-09). Inherited decisions are `D-nn` in `backend/docs/decisions.md`; CallReady's are `C-nn` in `docs/decisions/`.

| Agent | Use it for |
|---|---|
| `django-backend` | Models, migrations, serializers, routes, auth, `backend/apps/applications/` |
| `rag-pipeline` | Ingestion, retrieval, generation, the provider interface, prep cards |
| `react-frontend` | Everything under `backend/frontend/`, under the rule files in `.agents/rules/` |
| `android-builder` | Everything under `android/` |
| `test-engineer` | The pytest and front-end suites |
| `docs-researcher` | Confirming Android, hosting, Anthropic, Voyage and library behaviour from current docs |
| `requirements-auditor` | Read-only check of finished work against the CR text in `docs/SPEC.md` |
| `security-reviewer` | Read-only review of auth, exposure, tokens, hosting and the call path |

Models: under Gemini, subagents run on the orchestrator's own model, and the `model` and `effort` lines in the role files do not apply. Under Claude Code, the orchestrator session runs Fable at high effort, set when the session is launched (`claude --model fable --effort high`), and all eight subagents run `claude-opus-5-5` at `xhigh` effort, set in their frontmatter; when delegating, do not pass a model or effort override.

Per ticket:

1. Orchestrator reads the ticket and the spec, and gives Benjamin a short plan. Wait for approval if the plan changes the spec, the data model or a public API.
2. If the ticket depends on platform behaviour that changes, send `docs-researcher` first.
3. Delegate to the right builder with the ticket ID, the spec sections to read, and the acceptance points.
4. Send finished work to `requirements-auditor`, and also to `security-reviewer` when the ticket touches auth, tokens, hosting, uploads or the call path. Each review runs in a fresh subagent that is given its role file, the ticket and the diff, and none of the builder's or the orchestrator's reasoning. On FAIL, send the must-fix list back to the builder and review again. Stop and ask Benjamin after two failed rounds. Under Gemini a review runs on the same model that built the work, which is weaker than an independent review; the ticket's report says so wherever safety rests on the review (`GEMINI.md`, "Reviews").
5. On PASS: tick the ticket in `docs/BACKLOG.md` and commit it, following "Committing" below. Then report the commit hash, what changed, what Benjamin should read closely and the plain-English explanation, and carry on to the next ticket in the stage.

Committing (the orchestrator commits, Benjamin pushes):

- When a ticket's audit is clean, the orchestrator commits it. Subagents never run git commands that change state.
- One commit per ticket, message format `S<stage>-<n>: <what changed>`.
- Before committing, run `git status` and `git diff --staged`. Stage only the files that belong to the ticket, by path, never with `git add -A` or `git add .`. Stop and ask Benjamin if anything unexpected is in the tree, or if any staged file could hold a secret, real personal data, a database dump or uploaded media.
- Never push, pull, fetch-and-merge, amend, rebase, reset, restore, stash, force anything or delete branches. Pushing is Benjamin's. No merge is made unless Benjamin orders that one merge by name.

When to stop:

- At the end of each stage. Remind Benjamin to push and say how many commits are waiting.
- When a plan changes the spec, the schema, a public route or a decision.
- After two failed audit rounds.
- When anything in the tree looks wrong.

Parallel work: `android/` and `backend/` may run in parallel. Inside `backend/`, one agent at a time unless their files do not overlap and no migration is involved. Subagents do not run git commands that change state; only the orchestrator commits.

Gemini holds the orchestrator's seat (Benjamin's rulings of 8 December 2026; C-09's addition of that date):

- Gemini, running in Antigravity, is the orchestrator for the whole backlog. It works in this folder on `main`, commits each ticket by path, and never pushes. Its rules are this file, `backend/CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and `.agents/rules/`.
- It may run `pytest`, Gradle and Docker, one heavy process at a time, in the background with a log outside the repository. Docker is for read-only commands and for throwaway stacks of its own, which it shows Benjamin by project label before removing.
- It never touches the Docker project `callready-hosted`, which is Benjamin's real local instance, and never reads or prints `backend/deploy/.env`. It never touches the container on port 5432, which is another project's. It never runs a migration against the development database `callready`; Benjamin migrates it himself.
- Reviews run as "Per ticket", step 4, says.
- The second worktree, `..\CallReady-frontend` on the local branch `gemini/frontend`, is retired. Every slice built there (S7-1a to S7-1d, S7-1f) is in `main`. Nothing is merged into it after a commit, and nothing more is built in it. The branch is never pushed. Benjamin removes it and its folder.
- Front-end tickets, S7-1g among them, are built in this folder by a `react-frontend` subagent like any other ticket, under `.agents/rules/`. S7-1g is audited against CR-07; whether it also goes to `security-reviewer` follows "Per ticket", step 4.
- How the slices were brought in from the worktree, until 8 December 2026, is recorded in C-09's additions of 1 and 2 December 2026.

## Hard rules

- Never commit real application data, phone numbers, resumes, API keys or `local.properties`. Demo data is synthetic and uses obviously fake names and numbers.
- Real personal data never enters the repository: no real applications, contact details, phone numbers, resumes, call notes, database dumps, media or keys, in code, tests, fixtures, corpus or docs.
- Anthropic and Voyage keys live in an untracked `.env` locally and in the server's environment when hosted. Never in the Android app.
- No network calls on the incoming-call path. The call screening service does a local Room lookup only.
- The app never blocks, silences, rejects or records a call. It always responds "allow" first, then notifies.
- Registration is closed in any deployment reachable from the internet (C-06). Anything that could reopen it goes to `security-reviewer`.
- The server stays multi-role in code. Do not remove or bypass RBAC, permission-scoped retrieval or the dual-role tests to save time.
- Do not add features outside `docs/SPEC.md`.
- The Docker project `callready-hosted` on this machine is Benjamin's real local instance. No agent stops, removes, rebuilds or restarts it, or reads `backend/deploy/.env`. No agent reads its data or its environment either (Benjamin's ruling of 8 December 2026, C-25): on that project no agent runs `docker exec`, `docker cp` or `docker logs`, `docker inspect` without a `--format` that names the fields it wants and never the container's environment, or `docker compose config` other than `--quiet`; and no agent opens anything under `%LOCALAPPDATA%\CallReady\backups` except a set's `manifest.json`. A step the instance needs is written out for Benjamin to run.

## Android conventions

- MVVM: Composable → ViewModel (StateFlow) → Repository → Room DAO / Retrofit service.
- Hilt for all dependencies. No singletons by hand.
- The server is the source of truth. Room is a read cache plus an outbox. The device token is kept in encrypted storage and never logged. The server's base URL comes from build configuration.
- Room migrations are written and tested once `v0.1` is tagged. Before that, destructive migration is acceptable. The outbox is the exception: see S6-4b and C-12.
- Phone numbers are stored as E.164 via libphonenumber, default region AU.
- Unit tests for ViewModels, repositories and number matching. Number matching needs cases for mobile, landline, `+61`, `0`-prefixed, spaces, and null (private number).

## Backend conventions

Backend conventions are `backend/CLAUDE.md`.

## Things to verify, not assume

Android call-screening behaviour, hosting options and prices, and Anthropic and Voyage model names, limits and prices change. Check current official docs before implementing those parts and note what was found in `docs/decisions/`.
