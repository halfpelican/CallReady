# Proposed addition to C-09

To be added to `docs/decisions/2026-11-29-C-09-ids-commits-and-platform-rules.md`, after "Addition, 2026-12-02: the devices page is Gemini's too" and before "Notes". Nothing here has been applied.

---

## Addition, 2026-12-08: Gemini holds the orchestrator's seat

Decided by Benjamin on 2026-12-08, by dialog. Reason: the Claude Code sessions stop when his Claude plan ends, and the backlog had 40 open tickets at commit `9aaa1ff`.

His four rulings:

1. **Seat.** Gemini in Antigravity is the orchestrator for the whole remaining backlog: server, hosting, Android and front end. It follows the same process as before: a plan, a builder, a review, one commit per ticket.
2. **Folder and git.** Gemini works in the main folder on `main`. It commits each ticket, staged by path. It never pushes, pulls, amends, rebases, resets or deletes a branch. Benjamin pushes.
3. **Heavy commands.** Gemini may run `pytest`, Gradle and Docker, one heavy process at a time, in the background with a log outside the repository. Docker is for read-only commands and for its own throwaway stacks, which it shows Benjamin before removing. In every case it never touches the `callready-hosted` instance, the container on port 5432, or the development database's migrations.
4. **Reviews.** `requirements-auditor` and `security-reviewer` run as Gemini's own subagents, each in a fresh context that is given its role file from `.claude/agents/`, the ticket and the diff, and none of the builder's reasoning. Gemini stated that it can do this, and that such a subagent runs on Gemini's model and not on an independent one. A review by the model that built the work is weaker than the review it replaces; the rules say so, and a ticket's report says so wherever safety rests on the review.

What follows from them:

- The addition of 2026-12-01 no longer describes how work reaches `main`. The second worktree, `CallReady-frontend` on the local branch `gemini/frontend`, is retired: every slice built there is in `main`, nothing is merged into it after a commit, and Benjamin removes it and its folder. `main` keeps a linear history with one commit per ticket.
- S7-1g, the web app's half of the registration switch, is built on `main` by a `react-frontend` subagent, like any other ticket.
- "The orchestrator" in both `CLAUDE.md` files now means Gemini. The `model` and `effort` lines in the role files were set for Claude Code and do not apply to Gemini's subagents.
- The rule that the orchestrator stops and asks after two failed review rounds is unchanged.
- If Claude Code works in this repository again, Benjamin says which tool holds the seat. Two orchestrators never work in the folder at once.

One point is worded in `GEMINI.md` and was not a separate ruling: `requirements-auditor` runs with no write tools and no shell, while `security-reviewer` may run commands under its rule to change nothing, with the tree and the containers compared before and after. Benjamin's approval of that file's text settles it.

The text is in the root `CLAUDE.md`, "Gemini holds the orchestrator's seat", in `AGENTS.md` and in `GEMINI.md`. Where the project stood on the day is in `docs/handover/2026-12-08-handover-to-gemini.md`.
