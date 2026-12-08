# Proposed changes to the root `CLAUDE.md`

Nine changes. Each gives the text as it stands and the text proposed. Changes 1 to 7 follow from Benjamin's four rulings of 8 December 2026. Changes 8 and 9 are extra, marked as such, and can be struck without affecting the rest.

Nothing here has been applied.

---

## 1. "How to work", item 4

**Now:**

> 4. When a ticket is done: tick it in the backlog, commit it, and summarise what changed and what to review. One commit per ticket, made straight on `main` with no branches or pull requests (the one exception is Gemini's worktree branch, below), message format `S<stage>-<n>: <what changed>`. The orchestrator commits; Benjamin pushes. "Committing" and "When to stop" below have the rules.

**Proposed:**

> 4. When a ticket is done: tick it in the backlog, commit it, and summarise what changed and what to review. One commit per ticket, made straight on `main` with no branches or pull requests, message format `S<stage>-<n>: <what changed>`. The orchestrator commits; Benjamin pushes. "Committing" and "When to stop" below have the rules.

## 2. "Agents and orchestration", opening paragraph

**Now:**

> The main session is the orchestrator. It plans, delegates, checks and reports. It does not write feature code itself except for small fixes to docs and config. Subagents live in `.claude/agents/`.

**Proposed:**

> The main session is the orchestrator. It plans, delegates, checks and reports. It does not write feature code itself except for small fixes to docs and config. Subagents live in `.claude/agents/`.
>
> Since 8 December 2026 the orchestrator is Gemini in Antigravity, for every remaining ticket (Benjamin's ruling of that date; C-09's addition of that date). This file applies to it as written; `AGENTS.md` and `GEMINI.md` say how. If Claude Code works here again, Benjamin says which tool holds the seat. Two orchestrators never work in this folder at once.

## 3. The agents table, the `react-frontend` row

**Now:**

> | `react-frontend` | Everything under `backend/frontend/`. Not used while Gemini holds the front end (see "Gemini builds the front end") |

**Proposed:**

> | `react-frontend` | Everything under `backend/frontend/`, under the rule files in `.agents/rules/` |

## 4. The "Models" paragraph

**Now:**

> Models: the orchestrator session runs Fable at high effort, set when the session is launched (`claude --model fable --effort high`). All eight subagents run `claude-opus-5-5` at `xhigh` effort, set in their frontmatter. When delegating, do not pass a model or effort override; let each agent's definition decide.

**Proposed:**

> Models: under Gemini, subagents run on the orchestrator's own model, and the `model` and `effort` lines in the role files do not apply. Under Claude Code, the orchestrator session runs Fable at high effort, set when the session is launched (`claude --model fable --effort high`), and all eight subagents run `claude-opus-5-5` at `xhigh` effort, set in their frontmatter; when delegating, do not pass a model or effort override.

## 5. "Per ticket", step 4

**Now:**

> 4. Send finished work to `requirements-auditor`, and also to `security-reviewer` when the ticket touches auth, tokens, hosting, uploads or the call path. On FAIL, send the must-fix list back to the builder and review again. Stop and ask Benjamin after two failed rounds.

**Proposed:**

> 4. Send finished work to `requirements-auditor`, and also to `security-reviewer` when the ticket touches auth, tokens, hosting, uploads or the call path. Each review runs in a fresh subagent that is given its role file, the ticket and the diff, and none of the builder's or the orchestrator's reasoning. On FAIL, send the must-fix list back to the builder and review again. Stop and ask Benjamin after two failed rounds. Under Gemini a review runs on the same model that built the work, which is weaker than an independent review; the ticket's report says so wherever safety rests on the review (`GEMINI.md`, "Reviews").

## 6. "Committing", the last bullet

**Now:**

> - Never push, pull, fetch-and-merge, amend, rebase, reset, force anything or delete branches. Pushing is Benjamin's. The only merges, and the only `git restore`, are the ones named in "Gemini builds the front end" below.

**Proposed:**

> - Never push, pull, fetch-and-merge, amend, rebase, reset, restore, stash, force anything or delete branches. Pushing is Benjamin's. No merge is made unless Benjamin orders that one merge by name.

## 7. The whole block "Gemini builds the front end", from its heading line to the bullet that ends "while Gemini is running the front-end suite."

**Now:** the block that begins

> Gemini builds the front end (Benjamin's rulings of 1 and 2 December 2026; C-09's additions of those dates):

and ends

> - One heavy process at a time still holds across both tools: do not start `pytest` while Gemini is running the front-end suite.

**Proposed, replacing all of it:**

> Gemini holds the orchestrator's seat (Benjamin's rulings of 8 December 2026; C-09's addition of that date):
>
> - Gemini, running in Antigravity, is the orchestrator for the whole backlog. It works in this folder on `main`, commits each ticket by path, and never pushes. Its rules are this file, `backend/CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and `.agents/rules/`.
> - It may run `pytest`, Gradle and Docker, one heavy process at a time, in the background with a log outside the repository. Docker is for read-only commands and for throwaway stacks of its own, which it shows Benjamin by project label before removing.
> - It never touches the Docker project `callready-hosted`, which is Benjamin's real local instance, and never reads or prints `backend/deploy/.env`. It never touches the container on port 5432, which is another project's. It never runs a migration against the development database `callready`; Benjamin migrates it himself.
> - Reviews run as "Per ticket", step 4, says.
> - The second worktree, `..\CallReady-frontend` on the local branch `gemini/frontend`, is retired. Every slice built there (S7-1a to S7-1d, S7-1f) is in `main`. Nothing is merged into it after a commit, and nothing more is built in it. The branch is never pushed. Benjamin removes it and its folder.
> - Front-end tickets, S7-1g among them, are built in this folder by a `react-frontend` subagent like any other ticket, under `.agents/rules/`. S7-1g is audited against CR-07; whether it also goes to `security-reviewer` follows "Per ticket", step 4.
> - How the slices were brought in from the worktree, until 8 December 2026, is recorded in C-09's additions of 1 and 2 December 2026.

---

## 8. Extra, not from the rulings: "Repo layout", the `docs/` line

The layout does not name the runbook or this handover.

**Now:**

> ```
> docs/        SPEC.md, BACKLOG.md, decisions/ (CallReady's C- decisions)
> ```

**Proposed:**

> ```
> docs/        SPEC.md, BACKLOG.md, deployment.md (the runbook), decisions/ (CallReady's C- decisions), handover/
> ```

## 9. Extra, not from the rulings: one more hard rule

The rule about the real instance is in the block above, where an agent reading only "Hard rules" would miss it.

**Proposed, added to the end of "Hard rules":**

> - The Docker project `callready-hosted` on this machine is Benjamin's real local instance. No agent stops, removes, rebuilds or restarts it, or reads `backend/deploy/.env`. A step the instance needs is written out for Benjamin to run.
