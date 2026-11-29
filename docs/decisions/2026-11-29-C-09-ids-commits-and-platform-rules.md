# C-09: requirement IDs, commits, and which rules govern backend work

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: every ticket

## Decision

- Requirement IDs for CallReady are `CR-nn`. The platform's `FR-nn` and `NFR-nn` IDs stay where they explain existing code.
- Commits keep this repository's convention: `S<stage>-<n>: <what changed>`, one per ticket. The platform's conventional-commit format (`backend/CLAUDE.md` section 7) is superseded by this for new work.
- The platform's migration rules and its ten invariants in `backend/CLAUDE.md` apply to all backend work.

## Who commits

Decided by Benjamin on 2026-11-29 during S1-7: the orchestrator may make the commit for a ticket. Subagents never run git commands that change state. Benjamin pushes.

## Notes

- Scope and order come from `docs/SPEC.md` and `docs/BACKLOG.md`, not from the M6 gate or `backend/M6-BUILD-PROMPT.md`.
- The part of the platform's definition of done that asks for `requirements-auditor` to report no gaps still applies, read against the CR text.
