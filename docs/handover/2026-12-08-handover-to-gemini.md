# Handover to Gemini: where CallReady stands on 8 December 2026

Written by Claude Code (the advising session) for Gemini in Antigravity, at Benjamin's request. His Claude plan ends within hours of this note, so both Claude sessions stop.

Read this first, then the files it points to. The companion file `2026-12-08-claude-memory.md` in this folder is Claude's working memory for the project, copied word for word.

**What this note cannot give you.** A second Claude session was orchestrating Stage 3 in the same folder. I can see what it committed and what it wrote to memory, but not its unsaved thinking. Where a statement here comes from its memory and I did not check it myself, I say so.

**Trust the repository over this note.** Before relying on anything here, check it against the tree. Every lost audit round in this project came from a sentence that was not checked.

---

## 1. Read this before you touch anything

1. **The Docker project `callready-hosted` is Benjamin's real local instance.** It has run since 8 December 2026 with real secrets and provider keys, and will hold his real data after S3-4d. Never run `down`, `down -v`, `rm` or `volume rm` on it. Never read or print `backend/deploy/.env`. Read-only Docker commands are fine. Every earlier approval to remove a `callready-hosted` stack ended with S3-4a's proving run.
2. **The container `kmp_prototype-db-1` on port 5432 belongs to another project.** Never stop, restart, reconfigure or connect to it. CallReady's development database is `callready-db-1` on 127.0.0.1:5433.
3. **Never run a migration against the development database `callready`.** Benjamin migrates it himself. Builders use a throwaway database.
4. **Your own rule files forbid most of what an orchestrator does.** `AGENTS.md` and `GEMINI.md` limit you to `backend/frontend/` in your own worktree, with read-only git and no `pytest`, Docker, Gradle or database commands. Until Benjamin rewords them, they stand. Section 5 lists the rulings he has to make.
5. **Real personal data never enters the repository.** That includes his phone's network addresses, which appeared in terminal output on 8 December. Record findings, never the addresses.

## 2. The repository right now

Checked on 8 December 2026 at about 12:15 local time.

- **Branch:** `main` at `9aaa1ff` (S3-4a's build). It is one commit ahead of `origin/main`, waiting for Benjamin to push. He pushes; nobody else does.
- **Uncommitted:** `docs/deployment.md` is modified. That is the other Claude session's work in progress on the runbook fixes listed in section 4. It is not mine. Ask Benjamin whether it is finished before you build on it.
- **Untracked:** this folder, `docs/handover/`. I left it uncommitted; committing it is Benjamin's call.
- **Your worktree:** `..\CallReady-frontend` on the local branch `gemini/frontend`, at `501ae43`, level with `main` and clean. Every slice you built (S7-1a to S7-1d, S7-1f) is in `main`. The branch is never pushed.

Recent commits on `main`, newest first:

| Commit | Ticket |
|---|---|
| `9aaa1ff` | S3-4a: the local runbook, a pre-start check, a backup with a proved restore. Backlog line still unticked |
| `716c74e` | S3-3: registration closed unless the environment opens it |
| `b33d76c` | S3-2c: no 500 for malformed input; OPTIONS answers 405 |
| `2745b36` | S3-2b: one sync at a time; no session row for a dead cookie |
| `4e3f851` | S7-1f: the Devices page |
| `9e3c494` | S3-2a: the container, the Compose stack, the HTTPS proxy |

Suite counts last recorded (from the other session's memory, not rerun by me):

| Suite | Count | Where and when |
|---|---|---|
| `pytest` in `backend/` | 8655 passed | at `9aaa1ff`. A full run takes 30 to 75 minutes on this machine |
| `npm test` in `backend/frontend/` | 1410 passed | at `9aaa1ff`. One timing failure on the first run, in `tests/callreadyWording.test.jsx:261`; it passed on the second. Yours to fix |
| Android unit tests | 336 passed | last run in November 2026; nothing under `android/` has changed since |

## 3. The machine right now

Windows 11, PowerShell, 24 GB of memory. One heavy process at a time: `pytest`, `npm test`, a Docker build or Gradle.

| Thing | State on 8 December 2026 |
|---|---|
| Local instance (`callready-hosted`: db, server, proxy) | Running. Proxy on 127.0.0.1:8443 (HTTPS) and 127.0.0.1:8080 (redirect only). Serves `callready.localhost:8443` and `localhost:8443` |
| Provider keys in the instance | Both set; the server's system check reports no issues |
| Accounts on the instance | One Administrator, one Applicant. Registration closed |
| Development database (`callready-db-1`, port 5433) | Running. Migrations level with the tree. Holds one throwaway Administrator account, made for the runbook's browser check |
| Development servers (ports 8000 and 5173) | Running when I last looked. Benjamin started them for one check and can stop them |
| Scheduled tasks | Four registered, named `CallReady hosted …`: backup 03:30, aggregation 02:00, session clearing 04:00, meeting-summary retry hourly. The hourly one ran once at 12:03 with result 0. The first nightly backup had not yet run |
| Firewall | Docker Desktop's two inbound Allow rules: disabled. `adb.exe`'s two inbound Allow rules: disabled, and Benjamin is leaving them off. No rule was added |
| Network profile | The Wi-Fi network is classed Public. Benjamin has not changed it |
| Firefox | Installed on 8 December. A profile named `CallReady` holds the local root certificate; no other profile does. Brave is his everyday browser |
| `%LOCALAPPDATA%\CallReady` | Holds the exported root `.pem`, the saved firewall-rule file, `logs\`, and `backups\` once the first backup runs |
| adb | Not on PATH. It is at `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`, version 37.0.1 |
| The phone | Android 16. Its USB port is broken: no charge, no data. Wireless debugging only |

There are two settings files with nearly the same name. Mixing them up cost an hour on 8 December:

| File | Used by |
|---|---|
| `backend\.env` | the development server (`manage.py runserver`) and the test suite |
| `backend\deploy\.env` | the local instance. Real secrets. Never read it or print it |

## 4. Where the work stands

`docs/BACKLOG.md` sets the order. Forty tickets are open: 26 before the `v0.1` tag and 14 in the Pro phase.

### In flight: S3-4a's second commit

S3-4a's build is committed with its backlog line unticked, by Benjamin's ruling. The line is ticked in a second small commit once his own steps are done and recorded. On 8 December he did them, and I checked each from this machine:

| His step (section of `docs/deployment.md`) | Result |
|---|---|
| 3: fresh start; Docker Desktop's two inbound rules off | Done. Both rules read back as disabled; the saved file holds their first state |
| 4: `make-env`, then the two provider keys | Done. The keys first went into `backend\.env` by mistake, then into `backend\deploy\.env` |
| 5 to 10: the real run, smoke checks | Done. `registration_open` false; register answers 403 with `registration_closed`; plain HTTP answers 308; no HSTS header |
| 9: the root in a dedicated Firefox profile | Done, in the profile `CallReady` |
| 11: browser checks | Done by his word: no certificate warning, and both sign-ins held side by side |
| 12: the two accounts | Done. One Administrator, one Applicant |
| 17: the four scheduled tasks | Done. Repetition read back as `Interval PT1H`, `Duration` empty, `StopAtDurationEnd True` |

What the second commit still needs. If the other Claude session finished it, you will see it in `git log`; if not, it is yours once Benjamin re-seats you:

- Record those results in `docs/decisions/2026-12-07-C-22-local-runbook-research.md`.
- Record the phone test and his decision (below) in C-22 and in the runbook's section 15.
- Fix the runbook faults he found (below).
- Tick S3-4a in `docs/BACKLOG.md`.

### The phone test (runbook section 15), run by Benjamin on 8 December 2026

| Check | Result |
|---|---|
| 0 | Android 16; platform-tools 37.0.1 |
| 1 | Pass. `adb reverse tcp:8443 tcp:8443` over wireless debugging was accepted and listed. The phone's browser got `"registration_open":false` at `https://localhost:8443/api/auth/lockout-policy`, past the certificate warning. It needed `localhost` in `CALLREADY_SITE_ADDRESS` and `ALLOWED_HOSTS` first |
| 2 | Screen locked: connection and reverse survived. Wi-Fi off and on: both lost; Wireless debugging switched itself off; the connect port changed; no new pairing needed. `adb kill-server`: both lost, no automatic reconnect |
| 3 | With `tcp:8443` the phone listens on every interface (`*:8443`), and the port answered at the phone's Wi-Fi address from the PC. The loopback form `tcp:localhost:8443` is refused by adb: `Invalid source port`. No global IPv6 address on Wi-Fi; two on mobile-network interfaces. The test from outside the home network was not run |
| 4 | Does not apply on Android 16. The app's own request waits for S4-2's debug build |
| 5 | Pass. With `adb.exe`'s two inbound rules disabled, connect, reverse, the page and pairing all worked, with no Windows prompt |
| 6 | Pass. After `adb reverse --remove-all` and `adb disconnect`, the phone's port refused. Paired devices: only this PC |

One detail for the record: after the Wi-Fi toggle, the dead connection stayed listed as `offline` for a short while. While it was listed, `adb reverse` and `adb reverse --list` failed with "more than one device/emulator". It then cleared by itself. This was seen once and not timed.

**Benjamin's decision, typed on 8 December 2026:** he accepts `adb reverse tcp:8443 tcp:8443`, which listens on every interface of the phone, as his phone's way in. The reverse is removed and Wireless debugging switched off after each session. The home Wi-Fi way (runbook section 16) stays built and shut. No firewall rule is made, so the Private-or-Public profile question never needs a ruling. `localhost` stays in both lines of `backend\deploy\.env`.

### Runbook faults Benjamin hit, to fix

- Section 3: the block loses `$backend` when moved to an elevated window, and its read-back table truncates on a normal-width window (`Format-List` fits).
- Section 4: the keys sentence names `backend\deploy\.env` and then `backend\.env` in the next line; say plainly which file each program reads.
- Section 9: assumes Firefox is installed.
- Section 11: never says how to start the two development servers, or that the development database is separate and needs its own account (`manage.py createsuperuser` from `backend`).
- Sections 11 and 12 are in the wrong order: 11 signs in before 12 has made the accounts.
- Section 15: adb is not on PATH; the connect port is not the pairing port and changes after a reconnect; a placeholder in angle brackets fails if typed as written in PowerShell.
- General: `docker @dc …` and `ops.py` commands work only from the repository root.

### Next, in order

1. **S3-4a's second commit**, as above.
2. **S3-4d:** a security review of the running real instance (C-21's items for S3-4d, 1 to 12). Only after it may Benjamin load his real resume, job ads and contacts.
3. **S7-1g:** the web app's half of the registration switch. It is a front-end slice, given to you, and must land before S3-4c. The web app learns the state from `registration_open` on `GET /api/auth/lockout-policy` and from the code `registration_closed`; it never reads the server's sentence.
4. **The go-live group** (S3-4b, S3-4c, S3-5, S3-6) waits for Benjamin's word. Nothing is provisioned in any cloud.
5. **Stages 4 and 5** (Android sync, the caller alert) do not need hosting and can run against the local instance. S6-5 and S3-6 need the hosted server.

## 5. What Benjamin must rule on before you can take over

I did not edit `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` or `.agents/rules/`. He words those himself. Each row is a ruling he has to make, with my recommendation.

**Update, later on 8 December 2026.** Benjamin ruled by dialog: Gemini is the orchestrator for the whole backlog; it works in the main folder on `main` and commits by path, never pushing; it may run `pytest`, Gradle and Docker, one heavy process at a time; reviews run as Gemini's own subagents, each in a fresh context with the role file and the diff. The rule text that carries those rulings was drafted in `docs/handover/drafts/`, approved by him, and applied to `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.agents/rules/` and C-09 the same day. Those files, as they stand in the tree you open, are your rules; if they still describe you as the front-end builder only, the change was not committed, so ask Benjamin. One edit was held back: the S7-1g line in `docs/BACKLOG.md` still says "Built by Gemini" and should say "Built by `react-frontend`", once he approves that line.

| Question | Why it matters | My recommendation |
|---|---|---|
| Is Gemini now the orchestrator, or still only the front-end builder? | Your rule files give you the front end only. Everything in section 4 except S7-1g is outside that | Decide ticket by ticket. S7-1g fits your seat today with no rule change |
| Which folder do you work in? | You are told never to edit the main checkout. An orchestrator has to | If you orchestrate, work in the main checkout on `main`, and retire the worktree once S7-1g is in |
| May you commit? | `AGENTS.md` makes git read-only for you. The process is "the orchestrator commits, Benjamin pushes" | Yes for commits by path, one per ticket. Never push, pull, amend, rebase, reset or delete branches |
| May you run `pytest`, Docker, Gradle and database commands? | Forbidden to you now. No server or Android ticket can be finished without them | Yes, one heavy process at a time, with the three never-do rules in section 1 kept |
| Who audits and who does the security review? | The process sends every ticket to `requirements-auditor`, and many to `security-reviewer`. Both are Claude subagents and stop with the plan | Run each review as a separate, fresh conversation that reads the role file in `.claude/agents/` and the diff, and nothing of the builder's reasoning. Tell Benjamin plainly that a review by the same model that built the work is weaker than the independent one it replaces |
| Does the two-failed-rounds rule stay? | After two failed audit rounds the orchestrator stops and asks him | Keep it |

The eight role files in `.claude/agents/` are plain Markdown. They are the best brief you have for each seat: `django-backend`, `rag-pipeline`, `react-frontend`, `android-builder`, `test-engineer`, `docs-researcher`, `requirements-auditor`, `security-reviewer`.

## 6. Where the truth is

| Question | File |
|---|---|
| Scope | `docs/SPEC.md` (requirements `CR-nn`) |
| Order, and what is done | `docs/BACKLOG.md` |
| The full process rules | `CLAUDE.md` at the root. `AGENTS.md` says that where it and `CLAUDE.md` disagree, `CLAUDE.md` wins |
| Everything inside `backend/` | `backend/CLAUDE.md`: the provider rule, the tuned constants, the ten invariants, migrations, definition of done |
| Every route and reply | `backend/docs/api-contract.md` |
| CallReady's decisions | `docs/decisions/` (`C-nn`). Inherited ones are `D-nn` in `backend/docs/decisions.md` |
| How the local instance is run | `docs/deployment.md` (the runbook) and `backend/deploy/` |
| What later tickets carry from reviews | C-21, "For later tickets": one list per ticket |

Decision notes to read before the tickets that depend on them:

| Note | Read before |
|---|---|
| C-02 device tokens | anything touching sign-in on the phone, S4-2, S6-4 |
| C-06 registration closed | S7-1g, S3-4c |
| C-12 phone cache and outbox | S4-1, S4-3, S6-4, S6-4b |
| C-13, C-14, C-15 applications, links, owner-only | any applications work |
| C-18, C-19 the Applicant role and the two accounts | anything naming a role |
| C-20, C-21, C-22 hosting, the proxy, the local runbook | all of Stage 3, and S4-2 |

## 7. The hard rules, as written in `CLAUDE.md`

- Never commit real application data, phone numbers, resumes, API keys or `local.properties`. Demo data is synthetic and uses obviously fake names and numbers.
- Real personal data never enters the repository: no real applications, contact details, phone numbers, resumes, call notes, database dumps, media or keys, in code, tests, fixtures, corpus or docs.
- Anthropic and Voyage keys live in an untracked `.env` locally and in the server's environment when hosted. Never in the Android app.
- No network calls on the incoming-call path. The call screening service does a local Room lookup only.
- The app never blocks, silences, rejects or records a call. It always responds "allow" first, then notifies.
- Registration is closed in any deployment reachable from the internet (C-06). Anything that could reopen it goes to `security-reviewer`.
- The server stays multi-role in code. Do not remove or bypass RBAC, permission-scoped retrieval or the dual-role tests to save time.
- Do not add features outside `docs/SPEC.md`.

Also standing: P-14 (hiring-panel access, a role called "Recruiter") is not built, and no third role is seeded.

## 8. How the work is done here

The full text is `CLAUDE.md`, "Agents and orchestration", "Committing" and "When to stop". In short:

- One ticket at a time, in backlog order. A short plan first. Wait for Benjamin's approval when a plan changes the spec, the data model, a public route or a decision.
- Tests are written with the code. Show the test output before calling a ticket done.
- Each finished ticket is audited against the `CR-nn` text. Tickets touching auth, tokens, hosting, uploads or the call path also get a security review.
- One commit per ticket on `main`, message `S<stage>-<n>: <what changed>`. Stage by path only, never `git add -A` or `git add .`. Run `git status`, `git diff --staged` and `git log --oneline -3` before every commit.
- Stop and ask if anything unexpected is in the tree, or a staged file could hold a secret, real personal data, a dump or media.
- After a commit, report the hash, what changed, what he should read closely, and a plain-English explanation he can use in an interview.
- Stop at the end of each stage and tell him how many commits wait for his push.

Commands (from `CLAUDE.md` and `backend/README.md`):

```powershell
# Server suite, from backend\
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# Front end, from backend\frontend\
npm run lint
npm run build
npm test

# Android, from android\
.\gradlew.bat assembleDebug
.\gradlew.bat testDebugUnitTest
.\gradlew.bat lint
```

Run long commands in the background with their output in a log file outside the repository, and report from the log.

## 9. What Claude learned the hard way

These are lessons from the memory file, in my words. Where one is my reading and not Benjamin's instruction, it says so.

**Audits and records**

- A decision note is audited as strictly as code. Most lost rounds were false or stale sentences in notes, not code faults. Check every figure, list and claim in a note against the tree before the audit.
- Never copy a claim into a note from a builder's or reviewer's report without checking it against the code.
- When a ticket changes a fact other decisions rest on, search the older notes by meaning, not by one phrase. "One account" became two, and older notes still said one.
- After two failed rounds, ask. He has chosen "fix and commit" most times and a third round sometimes.

**The tree is shared**

- More than one session has committed to `main` in this folder. Files you did not touch that show as modified are someone else's work: do not stage, revert or tidy them.
- Check `git log main..origin/main` before bringing work in. Reconciling `main` with `origin` is Benjamin's alone.

**Server tests that guard structure**

- Every new route must be registered in the route-listing tests (`test_configuration.py`, `test_source_rows_fail_closed.py`, `test_rbac.py`, `test_throttles.py`) or the full suite fails.
- Every new CallReady module under `apps/api` must be named `application*.py`, or the role-name scan's guard test fails.
- A front-end slice that restates a server value or exports a `*_CODE` needs a case in `backend/apps/api/tests/test_front_end_constants_agreement.py`, and sometimes in `test_in_flight_codes_agreement.py`. Run both files before the full suite.
- Two `pytest` runs at once collide on the test database.

**The front-end test helpers** (my reading of one slice)

- In `tests/fakeApi.js`, `heldResponse()` gives `release`, not `resolve`. `serveApi` passes a route function the URL only, so a request body is read from `answered.at(-1).body`. `ApiError`'s third argument is the details itself.

**Small open items nobody has a ticket for**

- S3-5 or S3-4c should test a signed-in `DELETE` through the HTTPS proxy. A wrong trusted-origin setting would make the Devices page say "out of date" every time.
- The Devices page treats any 403 on the device route as a CSRF refusal. Re-check that if anything adds another 403 there.
- `AuthProvider.refresh` signs the user out on any failure of `/me`, and no fetch in the app has a timeout.
- The Devices intro says "Phones signed in" though ended rows are listed; `max-width` on a table cell in `Devices.css` has no effect; `devices.test.jsx` hard-codes the hour and renders only the `=== 1` branch.
- At 800 px the Applications list's Next step column breaks words mid-word. The dashboard filter still says "Department". The navigation is eleven text links and wraps to two or three lines.
- Two front-end test stubs still quote DRF's old choice sentence (from the other session's memory).

## 10. Working with Benjamin

His instructions, and what I observed. Observations are marked as mine.

- **Plain English, short, answer first.** He reviews every stage and wants to be able to explain the work in an interview.
- **He words gated lines himself:** `docs/SPEC.md`, backlog lines, the root `CLAUDE.md`, your rule files. Propose wording; expect "approved with changes".
- **An ambiguous reply is not approval.** When an edit waits on his OK, ask again with a clear question. Do not read a go-ahead into "do as I said".
- **Ask for missing facts before you hand him text to paste.** On 8 December he said: "Next time, tell me to fill in the details BEFORE you give me the summary." Never give him a draft with gaps.
- **Report what is true.** Say what you ran, what it printed and what you did not run. He checks.
- **Do not suggest a USB cable for the phone.**
- **When he follows a runbook himself** (my observation from 8 December): give one step at a time. Say which window, normal or Administrator, and which folder. Never put a placeholder in angle brackets inside a command he may paste; write an example value and say which part to change. Expect that a variable set in one window is gone in the next.
- **He pushed back on having two environments** on 8 December, calling it cumbersome. My answer was that the separation keeps his real data away from where agents and tests work, and that the friction is the fault. Proposals put to him and not ruled on: an `ops.py` step that copies the two provider keys across without showing them; every runbook command runnable from the repository root; section 11 made self-contained or optional.

## 11. What I did not verify

- The suite counts in section 2. They are the other session's records.
- Whether the other session has recorded 8 December's results in C-22, or finished its edit of `docs/deployment.md`.
- The browser checks in section 11 of the runbook. Benjamin told me the results; I could see only supporting signs.
- Whether the first nightly backup runs. It is due at 03:30 with Docker Desktop running and him logged on.
- Anything on the phone beyond what its terminal output and his answers showed.
