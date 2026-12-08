# CallReady: rules for coding agents

This file is for any coding agent that is not Claude Code. Since 8 December 2026 that means Gemini in Antigravity, which holds the orchestrator's seat (Benjamin's ruling of that date; C-09's addition of that date).

The full rules are `CLAUDE.md` and `backend/CLAUDE.md`. They were written for Claude Code and now apply to you. Where they say "Claude Code", "the main session" or "the orchestrator", read yourself. Where they name a Claude model, ignore the model and keep the rule. Where this file and those disagree, they win; say so instead of picking one silently.

## What this is

CallReady is an Android app plus a server that briefs the user when a recruiter calls. The server in `backend/` is a fork of a capstone project, the Organisational Knowledge Management Platform: Django 5 + DRF, PostgreSQL 16 + pgvector, a React + Vite front end, Claude Haiku 5.5 for generation and Voyage `voyage-4` for embeddings. One person uses each deployment.

## Where the truth is

| Question | File |
|---|---|
| What is in scope | `docs/SPEC.md` (requirements are `CR-nn`) |
| What order, and what is done | `docs/BACKLOG.md` |
| How work is done, committed and reviewed | `CLAUDE.md` |
| Every route and response shape | `backend/docs/api-contract.md` |
| Why something was decided | `docs/decisions/` (`C-nn`), `backend/docs/decisions.md` (`D-nn`) |
| Platform rules and its ten invariants | `backend/CLAUDE.md`, sections 6 and 8 |
| How the local instance is run | `docs/deployment.md`, `backend/deploy/` |
| Where the project stood at the handover | `docs/handover/2026-12-08-handover-to-gemini.md` |

Read `docs/SPEC.md` before any design decision. Never invent a requirement or a response shape. If something you need is missing, stop and ask.

## Where you work

You work in the main checkout, the folder named `CallReady`, on the branch `main`. Every ticket is one commit made directly on `main`.

The second worktree, the sibling folder `CallReady-frontend` on the local branch `gemini/frontend`, is retired. Every slice built there is in `main`. Do not open it, edit it or merge into it. Removing the folder and the branch is Benjamin's.

## Git

You commit; Benjamin pushes. `CLAUDE.md`, "Committing" and "When to stop", has the rules. In short:

- One commit per ticket, message `S<stage>-<n>: <what changed>`, made only when the ticket's review is clean.
- Before every commit run `git status`, `git diff --staged` and `git log --oneline -3`.
- Stage only the files that belong to the ticket, by path. Never `git add -A` or `git add .`.
- Stop and ask Benjamin if anything unexpected is in the tree, or if a staged file could hold a secret, real personal data, a database dump or uploaded media.
- Never push, pull, fetch-and-merge, amend, rebase, reset, force anything, stash, or delete a branch.
- A subagent never runs a git command that changes state. Only you commit.

## This machine

Windows 11 with PowerShell. Use Windows-style commands. Memory is short: 24 GB.

- **One heavy process at a time:** `pytest`, `npm test`, a Docker build or Gradle. Never leave a watcher, a test run or a mutation harness going in the background unattended.
- **Long commands run in the background with a log** outside the repository, and you report from the log.
- **Docker:** read-only commands are always allowed. You may start a throwaway stack of your own for a ticket, under a project name that is neither `callready` nor `callready-hosted`. Before removing it, show Benjamin its containers, volumes and networks by project label and wait for his word.

Three things you never do, whatever a ticket says:

1. **Never touch the Docker project `callready-hosted`.** It is Benjamin's real local instance, with real secrets and, after S3-4d, his real data. No `down`, `down -v`, `rm`, `volume rm`, rebuild or restart. Never read or print `backend/deploy/.env`. Never read its data or its environment either (Benjamin's ruling of 8 December 2026, C-25): on that project, no `docker exec`, `docker cp` or `docker logs`; no `docker inspect` without a `--format` that names the fields you want, and never the container's environment; no `docker compose config` other than `--quiet`; and open nothing under `%LOCALAPPDATA%\CallReady\backups` except a set's `manifest.json`. "Read-only commands are always allowed", above, does not cover these. If a ticket needs something done to the instance, write the command for Benjamin and he runs it.
2. **Never touch the container on port 5432** (`kmp_prototype-db-1`) or its databases. It belongs to another project. CallReady's development database is `callready-db-1` on 127.0.0.1:5433.
3. **Never run a migration against the development database `callready`.** Benjamin migrates it himself. Builders and tests use a throwaway or test database.

## Hard rules

- Real personal data never enters the repository: no real applications, names, contact details, phone numbers, network addresses, resumes, call notes, dumps, media or keys, in code, tests, fixtures or docs. Test data is synthetic and obviously fake.
- API keys live in an untracked `.env`. Never read one aloud, log one, or put one in front-end or Android code.
- Authorisation is the server's job. Hiding a control is usability, not security.
- The server stays multi-role in code. Do not remove or bypass role checks, permission-scoped retrieval or the tests from both roles.
- Registration is closed in any deployment reachable from the internet. Do nothing that could reopen it.
- No network calls on the incoming-call path. The app never blocks, silences, rejects or records a call.
- Do not add features outside `docs/SPEC.md`.
- Never delete, skip or weaken a test to make a suite pass.

## Stop and ask Benjamin when

- A plan would alter the spec, the data model, a public route or a recorded decision.
- The API contract lacks a field or a route you need.
- A review has failed twice on the same ticket.
- Anything in the tree looks wrong or unexpected.
- A stage ends. Tell him how many commits wait for his push.

## Reporting

Report what is true. Say what you ran and what it printed, what you did not run, and what you stubbed or left out. An overstated summary costs more than a blocker.
