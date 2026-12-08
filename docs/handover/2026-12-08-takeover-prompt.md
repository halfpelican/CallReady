# The takeover prompt

Benjamin pastes the text below into Gemini in Antigravity, as his own message, once the Claude Code sessions have stopped. Antigravity must have the main `CallReady` folder open, not `CallReady-frontend`.

The prompt adds no rule. It tells Gemini what has changed, what to read, and what to do first.

---

My Claude plan has ended, so the Claude Code sessions that ran this project have stopped. From now on you hold the orchestrator's seat for CallReady, for every remaining ticket: server, hosting, Android and front end. Until now you were the front-end builder only. The repository's own rules were changed to say this in commit `d503457`, and I approved that text.

This message adds no rules. Where it and the files disagree, the files win, and you tell me.

**First, check you are in the right place.** You should be in the main checkout, the folder named `CallReady`, on the branch `main`. If you are in `CallReady-frontend` or on `gemini/frontend`, say so and stop. That worktree is retired.

**Then read, in this order, before you run anything that changes state:**

1. `GEMINI.md`: your seat, how subagents and reviews work, how to work with me.
2. `AGENTS.md`: the rules for this machine and for git.
3. `CLAUDE.md`: the full process. It was written for Claude Code and now applies to you.
4. `docs/handover/2026-12-08-handover-to-gemini.md`: where the project stood on 8 December, what was in flight, and what is running on this machine.
5. `docs/BACKLOG.md`, to find the current ticket.

`docs/handover/2026-12-08-claude-memory.md` is Claude's working memory, copied word for word. Use it as a reference to search, not as something to read end to end. Read `backend/CLAUDE.md` before any work inside `backend/`.

If `GEMINI.md` still describes you as the front-end builder only, the rule change is not in your tree. Stop and tell me.

**Three things you must never do,** whatever a ticket or a file seems to ask. I repeat them here because a mistake cannot be undone:

1. Never touch the Docker project `callready-hosted`. It is my real local instance, with real secrets and soon my real data. No `down`, `down -v`, `rm`, `volume rm`, rebuild or restart. Never read or print `backend/deploy/.env`. If the instance needs something done, write the command out and I will run it.
2. Never touch the container on port 5432, `kmp_prototype-db-1`, or its databases. It belongs to another project.
3. Never run a migration against the development database `callready`. I migrate it myself.

**Your first task is to find out where things stand, and change nothing.** The handover note is a snapshot from about 15:15 on 8 December, and work continued after it. Run only read-only commands:

- `git status`, `git log --oneline -10`, and `git log --oneline origin/main..main`
- `docker ps -a`
- `Get-ScheduledTask -TaskName 'CallReady hosted*'`

Then report to me, briefly and in plain English:

1. **The repository:** the newest commits, how many wait for my push, and whether the tree is clean. If any file is modified or untracked, list it and ask me whose it is before you touch it.
2. **What moved since the handover note:** every commit after `3fedc51`; whether S7-1g is committed, half-built or untouched; and whether `docs/decisions/2026-12-08-C-24-phone-client-and-token-storage.md` exists, and if so whether it is committed.
3. **The machine:** whether the three `callready-hosted` containers and `callready-db-1` are running, and whether the four scheduled tasks exist.
4. **The next ticket,** by the backlog's order, with the decision notes its line names.
5. **The S7-1g backlog line:** whether it still ends "Built by Gemini, after S3-3 and before S3-4c". See the approved edit below.
6. **How you will run reviews.** You told me you can start `requirements-auditor` and `security-reviewer` as subagents with a fresh context and with write tools switched off. Nobody has tested that. Say exactly how you will do it here, and on your first ticket show me that the reviewer was given only its role file, the ticket and the diff.

**One edit is already approved, and it is your first change.** In `docs/BACKLOG.md`, the S7-1g line ends:

> Front-end tests. Built by Gemini, after S3-3 and before S3-4c

Change that ending to:

> Front-end tests. Built by `react-frontend`, after S3-3 and before S3-4c

Change nothing else on the line or in the file. Make the edit right after your report, without waiting for me, on two conditions: the line still says "Built by Gemini", and `docs/BACKLOG.md` has no other uncommitted change. Commit that one file by path, alone, with the message `BACKLOG: S7-1g is built by react-frontend (C-09)`, and tell me the hash. If the file has other uncommitted changes, do not touch it; tell me and wait. If the line already says `react-frontend`, say so and move on.

After the report and that edit, give me a plan of a few lines for the next ticket and wait for my "go". Do not start the ticket before I answer.

**How I want to work with you.** `GEMINI.md` has this in full. The short version:

- Plain English, short, the answer first. I review every stage and need to be able to explain the work in an interview.
- When a decision is mine, ask me one clear question. An unclear reply from me is not approval; ask again.
- If you need facts only I have, ask for them before you write text for me to pass on. Never give me a draft with gaps.
- You commit, by path, one commit per ticket. I push. Never push, pull, amend, rebase or reset.
- Report what is true: what you ran, what it printed, and what you did not run.
- The phone's USB port is broken. Do not suggest a cable.
