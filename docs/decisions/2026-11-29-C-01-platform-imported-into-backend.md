# C-01: the platform is imported into `backend/`, and CallReady keeps its repository

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: the whole repository layout, `backend/`, the README (S1-9), CI (S1-8)

## Decision

CallReady keeps its existing repository and history. The Organisational Knowledge Management Platform (`halfpelican/KMP_Prototype`) is imported into `backend/` with `git subtree add`, replacing the FastAPI scaffold, and the team that built it is credited in the README.

## What was done (S1-6, by hand)

- `cd2bee1` removed the FastAPI scaffold and adopted the v0.2 spec, backlog and agent definitions.
- `9d14da9` imported the platform into `backend/` with its full history.
- `82c1e83` ticked the backlog.

## Consequences

- Paths in the platform's own documents (`backend/CLAUDE.md`, `backend/docs/`, `backend/README.md`) are relative to `backend/`.
- The platform's decisions keep their `D-nn` numbers in `backend/docs/decisions.md`. CallReady's decisions are `C-nn` notes in this folder.
- The platform's tests read files by path from `backend/` (its `CLAUDE.md`, `.gitignore`, `.env.example`, `docs/alpha-deployment.md`, `docs/measurement-runbook.md`, `tests/load/`, `scripts/` and the corpus inputs), so those stay where they are.
- The repository has no licence file yet. The README credit is written in S1-9 with the wording Benjamin agreed with the team.
