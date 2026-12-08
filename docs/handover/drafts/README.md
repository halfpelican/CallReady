# Drafts: the rule changes that let Gemini take over

Written on 8 December 2026 by Claude Code, for Benjamin's approval.

**Status, later the same day:** Benjamin approved them ("Apply them"), and they were applied to `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, three files in `.agents/rules/` and C-09. One edit was held back: the S7-1g line in `docs/BACKLOG.md` (small edit 5), because another session had that file modified and uncommitted at the time. The changes were left uncommitted for Benjamin's word. The sentences below that say nothing has been applied describe the drafts as first written.

## Benjamin's four rulings these drafts carry

Given by dialog on 8 December 2026:

1. **Seat:** Gemini is the orchestrator for the whole backlog.
2. **Folder and git:** the main folder, on `main`; Gemini commits by path and never pushes.
3. **Heavy commands:** `pytest`, Gradle and Docker, one at a time; never the `callready-hosted` instance, the port 5432 container, or the development database's migrations.
4. **Reviews:** Gemini's own subagents, each in a fresh context with the role file and the diff. Same model, and the rules say so.

## The drafts

| File | What it is | Replaces |
|---|---|---|
| `proposed-AGENTS.md` | The whole file, rewritten | `AGENTS.md` at the root |
| `proposed-GEMINI.md` | The whole file, rewritten | `GEMINI.md` at the root |
| `proposed-CLAUDE-md-changes.md` | Nine changes, each as "now" and "proposed" | Parts of the root `CLAUDE.md` |
| `proposed-C-09-addition.md` | One dated addition | Added to C-09, before "Notes" |
| `proposed-small-edits.md` | Five sentences | Four lines in `.agents/rules/`, one in `docs/BACKLOG.md` |

## What in the drafts is not one of the four rulings

Each of these is Claude's proposal. Strike any of them without affecting the rest.

- **`security-reviewer` may run commands; `requirements-auditor` may not.** Gemini offered two ways to give a reviewer command output. The draft lets the security reviewer run commands under its rule to change nothing, with the tree and the containers compared before and after, and never more than a read-only command against `callready-hosted`. The other way is a strictly read-only reviewer that is handed output the orchestrator ran. (`proposed-GEMINI.md`, "Reviews")
- **The worktree is retired.** It follows from ruling 2, but nobody ruled on it by name. Removing `gemini/frontend` and its folder stays Benjamin's.
- **"If Claude Code works here again, Benjamin says which tool holds the seat."** One sentence in three files.
- **No merge unless Benjamin orders it by name.** The old text allowed only the worktree's merges; with the worktree retired, the draft keeps a way for him to order a platform merge.
- **Changes 8 and 9 to `CLAUDE.md`:** the `docs/` line of the repo layout, and a hard rule about the real instance.
- **The rule about throwaway Docker stacks:** a project name that is neither `callready` nor `callready-hosted`, shown to Benjamin by label before removal.

## What Gemini claimed and nobody here verified

Ruling 4 rests on Gemini's own statement about Antigravity: that it can start subagents with a role file as their instructions, in a fresh context, with write tools switched off. Claude Code could not test that. The first review Gemini runs is the test.

## How to apply, once approved

1. Reword anything you want changed, in these files.
2. Copy `proposed-AGENTS.md` over `AGENTS.md` and `proposed-GEMINI.md` over `GEMINI.md`.
3. Make the nine changes in `CLAUDE.md`, the addition in C-09 and the five small edits.
4. Commit the changed files by path. Earlier rule changes were committed with messages of this shape: `CLAUDE.md: <what changed> (C-09)`.
5. This `drafts/` folder can then be deleted; the handover note and the memory copy beside it are the lasting record.

Do this while the tree has no ticket in progress. On 8 December 2026 the other Claude session still had `docs/deployment.md` and one test file modified and uncommitted.
