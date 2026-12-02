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

## Addition, 2026-12-02: C-16

The third consequence above no longer holds in full. C-16 (`2026-12-02-C-16-capstone-corpus-removed.md`) removes `tests/load/`, the corpus inputs, thirteen of the scripts and the management command that only served them, with the tests that read them; git history keeps them at `08e8552`. The platform's tests still read `CLAUDE.md`, `.gitignore`, `.env.example`, both runbooks and nine of the ten files that stay in `scripts/`; the exception is `verify_schema_diagram.py`, which nothing reads and which serves the schema diagrams. The same ticket corrects the README credit: the load-test scripts and the Objective 02 corpus it credited are no longer in the working tree.
