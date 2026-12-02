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

## Addition, 2026-11-30: work is committed straight to `main`

Decided by Benjamin on 2026-11-30, after the S1-11 audit pointed out that nothing superseded the platform's branching rules while Stage 1B had been committed straight to `main`.

Every ticket is one commit made directly on `main`. There are no feature branches and no pull requests. Three rules in `backend/CLAUDE.md` therefore do not apply to new work: a branch per requirement and a pull request per stage (section 7), and "committed on its branch" (section 8, item 4). Both `CLAUDE.md` files say so.

One consequence: the Backend workflow runs on a push to `main` and on pull requests, so a ticket's commit is first seen by CI when Benjamin pushes it.

## Addition, 2026-12-01: one local branch, for Gemini's worktree

Decided by Benjamin on 2026-12-01, when Gemini in Antigravity began building the front end (CR-08) beside Claude Code.

Gemini works in a second worktree of this repository, a sibling folder named `CallReady-frontend`, on the local branch `gemini/frontend`. Reason: in one shared folder a half-finished front-end edit can fail the server suite, which reads some front-end files, and the two tools share one staging area.

- `main` is unchanged: every ticket is still one commit made directly on it, and its history stays linear.
- A slice reaches `main` only through the orchestrator: it commits the slice on `gemini/frontend`, squashes that branch into `main` (`git merge --squash`), runs both suites and the audit, and commits it as its ticket (S7-1a to S7-1d).
- If the audit fails, the orchestrator returns `backend/frontend/` in the main folder to `HEAD`. The work is safe on the branch.
- After each commit on `main`, the orchestrator merges `main` into `gemini/frontend`, so Gemini sees the current API contract.
- `gemini/frontend` is never pushed and has no pull request. Benjamin removes it and its folder after S7-1d is committed.
- Gemini still runs no git command that changes state.

The steps are in the root `CLAUDE.md`, "Gemini builds the front end".

## Addition, 2026-12-02: the devices page is Gemini's too

Decided by Benjamin on 2026-12-02. S7-1f, the devices page of CR-06, named no builder. Gemini builds it as one more slice, after S7-1d, by the same steps. So where the addition above says "S7-1a to S7-1d", read "S7-1a to S7-1d and S7-1f", and the branch and its folder are removed after S7-1f is committed, not after S7-1d. S7-1e stays with `django-backend`. Because S7-1f lists and revokes device tokens, its intake goes to `security-reviewer` as well as `requirements-auditor`.

## Notes

- Scope and order come from `docs/SPEC.md` and `docs/BACKLOG.md`, not from the M6 gate or `backend/M6-BUILD-PROMPT.md`.
- The part of the platform's definition of done that asks for `requirements-auditor` to report no gaps still applies, read against the CR text.
