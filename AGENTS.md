# CallReady: rules for coding agents

This file is for any coding agent that is not Claude Code. Claude Code reads `CLAUDE.md` and `backend/CLAUDE.md`, which hold the full rules. Where this file and those disagree, they win; say so instead of picking one silently.

## What this is

CallReady is an Android app plus a server that briefs the user when a recruiter calls. The server in `backend/` is a fork of a capstone project, the Organisational Knowledge Management Platform: Django 5 + DRF, PostgreSQL 16 + pgvector, a React + Vite front end, Claude Haiku 5.5 for generation and Voyage `voyage-4` for embeddings. One person uses each deployment.

## Where the truth is

| Question | File |
|---|---|
| What is in scope | `docs/SPEC.md` (requirements are `CR-nn`) |
| What order, and what is done | `docs/BACKLOG.md` |
| Every route and response shape | `backend/docs/api-contract.md` |
| Why something was decided | `docs/decisions/` (`C-nn`), `backend/docs/decisions.md` (`D-nn`) |
| Platform rules and its ten invariants | `backend/CLAUDE.md`, sections 6 and 8 |

Read `docs/SPEC.md` before any design decision. Never invent a requirement or a response shape. If something you need is missing, stop and ask.

## Layout and who owns what

```
android/            Kotlin app. Not yours unless Benjamin says so.
backend/apps/       Django apps. Claude Code's, one ticket at a time.
backend/config/     Django settings. Claude Code's.
backend/docs/       Platform docs and the API contract. Claude Code's.
backend/frontend/   The React app.
docs/               Spec, backlog, decisions. Benjamin's and the orchestrator's.
demo-data/          Synthetic data only.
```

## You work in your own folder

Claude Code works in the main checkout, a folder named `CallReady`, on the branch `main`. You work in a separate worktree of the same repository: the sibling folder `CallReady-frontend`, on the local branch `gemini/frontend` (decision C-09, addition of 1 December 2026).

- Open and edit only your own folder. Never edit anything in the main checkout.
- Inside your folder, edit only the directories your own instructions give you. Everything else is there to read.
- Do not edit `CLAUDE.md`, `backend/CLAUDE.md`, `.claude/`, `docs/` or `.github/`.
- Your folder receives new work from `main` when the orchestrator merges it in. Files outside your scope that change under you came from that. Do not revert, format, rename, move, delete or "fix" them, even when a tool offers to.
- Your work reaches `main` only through the orchestrator, one slice at a time, after its checks pass.

## Git is read-only for you

You may run `git status`, `git diff` and `git log`. Never run a git command that changes state: no `add`, `commit`, `push`, `pull`, `stash`, `checkout`, `switch`, `restore`, `reset`, `clean`, `rebase`, `merge`, worktree or branch commands. The Claude Code orchestrator commits your finished slice on your branch and takes it into `main`; Benjamin pushes.

## This machine

- Windows 11 with PowerShell. Use Windows-style commands.
- Memory is short. Run one heavy command at a time and never leave a watcher or a test run going in the background.
- Never start, stop or remove a Docker container, and never run a database command (`migrate`, `makemigrations`, `psql`, a dump or a restore). Another project on this machine owns port 5432.
- Never run `pytest` or Gradle. Those suites belong to the Claude Code side.

## Hard rules

- Real personal data never enters the repository: no real applications, names, contact details, phone numbers, resumes, call notes, dumps, media or keys, in code, tests, fixtures or docs. Test data is synthetic and obviously fake.
- API keys live in an untracked `.env`. Never read one aloud, log one, or put one in front-end or Android code.
- Authorisation is the server's job. Hiding a control is usability, not security.
- The server stays multi-role in code. Do not remove or bypass role checks, permission-scoped retrieval or the tests from both roles.
- Registration is closed in any deployment reachable from the internet. Do nothing that could reopen it.
- Do not add features outside `docs/SPEC.md`.
- Never delete, skip or weaken a test to make a suite pass.

## Stop and ask Benjamin when

- A change would alter the spec, the data model, a public route or a recorded decision.
- The API contract lacks a field or a route you need.
- A file outside your scope would have to change for your work to be correct.
- Anything in the tree looks wrong or unexpected.

## Reporting

Report what is true. Say what you ran and what it printed, what you did not run, and what you stubbed or left out. An overstated summary costs more than a blocker.
