# Changes to CLAUDE.md for the platform pivot

Input for ticket S1-7. Claude Code does not load this file on its own. Apply it, then record the edit in a dated note in `docs/decisions/`.

## 1. Root CLAUDE.md

Keep everything that is still true: the "How to work" steps, the Android conventions, the environment section's Android commands, the commit convention and the "verify, not assume" section. Change the following.

**Opening paragraph.** CallReady is an Android app plus a server. The server in `backend/` is a fork of the Organisational Knowledge Management Platform (Django 5 + DRF, PostgreSQL 16 + pgvector, React + Vite, Claude Haiku 5.5 + Voyage `voyage-4`). `docs/SPEC.md` sets scope; `docs/BACKLOG.md` sets order.

**Repo layout.**

```
android/     Kotlin, Jetpack Compose, Room cache and outbox, Hilt, Retrofit (minSdk 29)
backend/     The platform fork: apps/, config/, frontend/, docs/, its own CLAUDE.md
docs/        SPEC.md, BACKLOG.md, decisions/ (CallReady's C- decisions)
demo-data/   Synthetic data only
.claude/     All eight agents live here, at the root
.github/     CI for Android and for the platform
```

**New rule, placed before the agents table.** Before any work inside `backend/`, read `backend/CLAUDE.md`. It governs everything in that directory: the provider rule, the tuned constants, the ten invariants, the migration rules and the definition of done. Paths in `backend/CLAUDE.md` and `backend/docs/` are relative to `backend/`. Two things in it are superseded here: scope and order come from `docs/SPEC.md` and `docs/BACKLOG.md`, not the M6 gate or `M6-BUILD-PROMPT.md`; and commits use this repository's `S<stage>-<n>:` convention. Inherited decisions are `D-nn` in `backend/docs/decisions.md`; CallReady's are `C-nn` in `docs/decisions/`.

**Environment.** Replace the FastAPI commands with a pointer to `backend/README.md` and `backend/CLAUDE.md` for the platform's commands (uv, Python 3.12, Docker for PostgreSQL, `pytest`, and `npm test` in `backend/frontend/`).

**Agents table.** Replace with:

| Agent | Use it for |
|---|---|
| `django-backend` | Models, migrations, serializers, routes, auth, `backend/apps/applications/` |
| `rag-pipeline` | Ingestion, retrieval, generation, the provider interface, prep cards |
| `react-frontend` | Everything under `backend/frontend/` |
| `android-builder` | Everything under `android/` |
| `test-engineer` | The pytest and front-end suites |
| `docs-researcher` | Confirming Android, hosting, Anthropic, Voyage and library behaviour from current docs |
| `requirements-auditor` | Read-only check of finished work against the CR text in `docs/SPEC.md` |
| `security-reviewer` | Read-only review of auth, exposure, tokens, hosting and the call path |

`backend-builder` and `reviewer` are retired; delete their files. In the per-ticket steps, "send the builder's report to `reviewer`" becomes: send finished work to `requirements-auditor`, and also to `security-reviewer` when the ticket touches auth, tokens, hosting, uploads or the call path.

Keep the models paragraph: orchestrator on Fable at high effort, every subagent on `claude-opus-5-5` at `xhigh`, no model or effort override when delegating.

Parallel work: `android/` and `backend/` may run in parallel. Inside `backend/`, one agent at a time unless their files do not overlap and no migration is involved.

**Hard rules.** Remove these three, which described the old design:

- "The Gemini key lives in Secret Manager…"
- "The backend stores nothing and does not log request bodies."
- "Do not add features outside the spec (no Kanban board, no cover-letter generator)."

Keep "no network calls on the incoming-call path" and "the app never blocks, silences or rejects a call" (add "or records"). Add:

- Real personal data never enters the repository: no real applications, contact details, phone numbers, resumes, call notes, database dumps, media or keys, in code, tests, fixtures, corpus or docs.
- Anthropic and Voyage keys live in an untracked `.env` locally and in the server's environment when hosted. Never in the Android app.
- Registration is closed in any deployment reachable from the internet (C-06). Anything that could reopen it goes to `security-reviewer`.
- The server stays multi-role in code. Do not remove or bypass RBAC, permission-scoped retrieval or the dual-role tests to save time.
- Do not add features outside `docs/SPEC.md`.

**Backend conventions.** Delete the FastAPI section. Replace with one line: backend conventions are `backend/CLAUDE.md`.

**Android conventions.** Add: the server is the source of truth; Room is a read cache plus an outbox; the device token is kept in encrypted storage and never logged; the server's base URL comes from build configuration.

## 2. backend/CLAUDE.md

Add a short banner directly under the title and change nothing else:

> **This platform is now the server for CallReady.** Everything in this file still applies to work in this directory. Scope and order come from `docs/SPEC.md` and `docs/BACKLOG.md` at the repository root, not from the M6 gate or `M6-BUILD-PROMPT.md`, which are kept as the capstone's history. Paths in this file are relative to `backend/`. Requirement IDs for new work are `CR-nn`; commits use the root convention `S<stage>-<n>:`. The agents live in the root `.claude/agents/`.

Do not delete or soften any invariant, tuned constant, migration rule or provider rule.

## 3. The six platform agents

After moving them to the root `.claude/agents/`:

- Set `model: claude-opus-5-5` and add `effort: xhigh` in each.
- Where a file says to read `CLAUDE.md`, make it `backend/CLAUDE.md` and the root `CLAUDE.md`.
- Where a file gives paths such as `apps/accounts/` or `frontend/`, prefix them with `backend/`.
- Where a file names the M6 gate or FR numbers as the scope, add that new work is scoped by the `CR-nn` requirements in `docs/SPEC.md`. Keep every existing rule and every FR reference that explains existing code.
