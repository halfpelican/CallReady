# Handover to Gemini: where CallReady stands on 8 December 2026

Written by Claude Code (the advising session) for Gemini in Antigravity, at Benjamin's request. His Claude plan ends on this day, and both Claude sessions stop with it.

Read this first, then the files it points to. The companion file `2026-12-08-claude-memory.md` in this folder is Claude's working memory for the project, copied word for word at about 12:15; it has not been refreshed since.

**This note was rewritten at about 15:15 on 8 December 2026.** The first version was a snapshot from 12:15. Work continued after 15:15 too, so check everything here against `git log` and the tree.

**What this note cannot give you.** A second Claude session orchestrated Stage 3 in the same folder. I can see what it committed and what it wrote to memory, but not its unsaved thinking. Where a statement here comes from its records and I did not check it myself, I say so.

**Trust the repository over this note.** Every lost review round in this project came from a sentence that was not checked.

---

## 0. Update at 17:15: what changed after the rest of this note was written

Sections 1 to 11 describe the state at about 15:15. This section is newer. Where the two disagree, this one is right, and `git log` is right over both.

**Commits after `3fedc51`, newest first**

| Commit | What | By |
|---|---|---|
| `3901946` | Benjamin's rulings on the contacts permission, the follow-up and the offline test (C-23), and on two of S4-1's open choices (C-12) | this session |
| `44d277e` | Benjamin's ten rulings for S4-2, recorded in C-24 | this session |
| `7c738d3` | S7-1g: the web app's half of the registration switch, ticked | the Stage 3 session |
| `8a2a7b9` | C-24: research for S4-2 and S4-3 on token storage, backup and the HTTP client | this session |
| `35c4b97` | This handover note and the takeover prompt | this session |

At 17:15 the tree was clean. `3901946`, and the commit that adds this section, waited for Benjamin's push. The backlog stood at 44 tickets done and 35 open, of which 21 come before `v0.1`.

**What that changes in the sections below**

- **Section 2:** nothing of mine is uncommitted any more. C-24 exists, is audited (FAIL, then PASS) and is committed. S7-1g is finished, so the next ticket in backlog order is S4-2.
- **Section 4, "Next":** S4-2 can now be planned without waiting on Benjamin. C-24 holds its findings and his ten rulings: the token is encrypted with a key in the Android Keystore; the token and the database are kept out of backup; the phone runs the debug build while the server is local; the client follows no redirect; there is no HTTP logging; sync has a 60-second read timeout; and so on. Read C-24's "Benjamin's rulings" section first.
- **Section 4, "Rulings waiting for Benjamin":** most rows are now ruled. What is still open:
  - C-23: what to do if a withheld call never reaches the screening service, and how the service stays active after it answers "allow". Both wait for a test on the phone.
  - C-21's S4-2 list: item 9, and the test from outside the home network in item 10.
  - C-12, "Addition, S4-1": items 2 to 5 of what the build chose are recorded and not ruled; none blocks a ticket.
- **Ruled since 15:15, for Stage 5** (C-23, "Benjamin's rulings"): the app does not ask for the contacts permission; the follow-up comes at least 10 minutes after the alert; S5-4's phone test runs with mobile data and Wi-Fi off, not in flight mode. `docs/SPEC.md` section 6 and the backlog's S5-4 line were reworded to match, in the words of the options he chose.

**Not audited.** The three "Benjamin's rulings" sections added today, in C-24, C-23 and C-12, were written by this session from the question dialogs. No auditor has read them. If one looks wrong against the options recorded in the commit messages of `44d277e` and `3901946`, ask Benjamin.

**From S7-1g's commit message, for whoever touches sign-in next:** each load of the web app with nobody signed in now makes one request to the lockout-policy route, which is open and unthrottled; before, the sign-in page asked only after a first failed attempt.

**Suites.** I do not know whether a full `pytest` run was made for S7-1g. My own last figures are in section 2.

---

## 1. Read this before you touch anything

1. **The Docker project `callready-hosted` is Benjamin's real local instance.** Since S3-4d (commit `a597f66`, decision C-25) he may load his real resume, job ads and contacts into it. Treat it as holding real data. The root `CLAUDE.md`'s last hard rule has the full text. In short:
   - Never stop, remove, rebuild or restart it.
   - Never read or print `backend/deploy/.env`.
   - Never read its data or its environment: no `docker exec`, `docker cp` or `docker logs` on that project; no `docker inspect` without a `--format` naming the fields, and never the environment; no `docker compose config` other than `--quiet`.
   - Open nothing under `%LOCALAPPDATA%\CallReady\backups` except a set's `manifest.json`.
   - A step the instance needs is written out for Benjamin to run.
2. **The container `kmp_prototype-db-1` on port 5432 belongs to another project.** Never stop, restart, reconfigure or connect to it. CallReady's development database is `callready-db-1` on 127.0.0.1:5433.
3. **Never run a migration against the development database `callready`.** Benjamin migrates it himself. Builders use a throwaway database.
4. **Your rules are the files in the tree,** not this note: `GEMINI.md`, `AGENTS.md`, `CLAUDE.md`, `backend/CLAUDE.md` and `.agents/rules/`. Since commit `d503457` they give you the orchestrator's seat. Benjamin ruled that the seat passes to you when his Claude plan ends, and that two orchestrators never work in this folder at once.
5. **Real personal data never enters the repository.** That includes his phone's network addresses, which appeared in terminal output on 8 December. Record findings, never the addresses.

## 2. The repository at about 15:15

- **Branch:** `main` at `3fedc51`. One commit, that one, waits for Benjamin's push. He pushes; nobody else does.
- **Modified, not mine:** `docs/BACKLOG.md`. The other Claude session has changed the end of the S7-1g line to "Built by `react-frontend`" and not yet committed it. It was working on S7-1g. Ask Benjamin how far that got before you touch the front end.
- **Untracked, mine:** `docs/handover/2026-12-08-takeover-prompt.md`, the message Benjamin pastes to start you. It may be committed by the time you read this.
- **Possibly in progress, mine:** a research note for S4-2, `docs/decisions/2026-12-08-C-24-phone-client-and-token-storage.md`. If it is in the tree and uncommitted, it has not been audited: ask Benjamin, and audit it before relying on it.
- **The worktree `..\CallReady-frontend`** (branch `gemini/frontend`) is retired. Removing it is Benjamin's.

Commits on 8 December, newest first:

| Commit | Ticket | By |
|---|---|---|
| `3fedc51` | S4-1: the phone's database is a cache of the server plus an outbox, schema version 2 | this session |
| `cb079d1` | S3-4d: Benjamin disabled `node.exe`'s and `code.exe`'s inbound firewall rules | the Stage 3 session |
| `a597f66` | S3-4d: the local instance checked before real data; the rule that no agent reads its data or environment | the Stage 3 session |
| `fad3c29` | S5-1: what Android documents about call screening, the alert and the end of a call | this session |
| `e65fc90` | S3-4a: Benjamin's own steps done and his phone test recorded; the line ticked | the Stage 3 session |
| `d503457` | `CLAUDE.md`: Gemini holds the orchestrator's seat; this handover folder | this session |

`cb079d1`'s message begins with an invisible byte-order mark before "S3-4d". It is pushed, so it stays; do not repeat it.

Suite counts, and how far each can be trusted:

| Suite | Count | Basis |
|---|---|---|
| Android unit tests | 434 passed in 40 suites | The builder's run at `3fedc51`'s tree; I counted the result files |
| `npm test` in `backend/frontend/` | 1410 passed in 72 files | My run on `3fedc51`'s tree, 15:01 |
| `pytest` in `backend/`, full | 8655 passed | The Stage 3 session's record at `9aaa1ff`. Not run in full since |
| `pytest`, targeted | 353 passed | My run of the eight test files that read what S4-1 changed |

A full `pytest` run takes 30 to 75 minutes on this machine. Nobody has run one since `9aaa1ff`; S4-1 and S3-4d changed one server test each, plus comments and docs.

## 3. The machine at about 15:15

Windows 11, PowerShell, 24 GB of memory. One heavy process at a time: `pytest`, `npm test`, a Docker build or Gradle.

| Thing | State |
|---|---|
| Local instance (`callready-hosted`: db, server, proxy) | Running. Proxy on 127.0.0.1:8443 (HTTPS) and 127.0.0.1:8080 (redirect only). Serves `callready.localhost:8443` and `localhost:8443`. May hold real data |
| Accounts on the instance | One Administrator, one Applicant (C-25). Registration closed |
| Development database (`callready-db-1`, port 5433) | Running. Holds one throwaway Administrator account, made for the runbook's browser check |
| Development servers (ports 8000 and 5173) | Stopped |
| Scheduled tasks | Four registered, named `CallReady hosted …`. The backup ran once by hand at 12:51 with result 0, and the hourly retry runs with result 0. The nightly aggregation (02:00) and session clearing (04:00) had not yet had a scheduled run |
| Firewall, inbound Allow rules | Disabled: Docker Desktop's two, `adb.exe`'s two, Node.js's two and Visual Studio Code's two. No rule was added |
| Network profile | The Wi-Fi network is classed Public. Unchanged |
| Gradle | No daemon running. An idle daemon holds about 1.5 GB; stop it with `.\gradlew.bat --stop` when a ticket's last Gradle command is done |
| Firefox | A profile named `CallReady` holds the local root certificate; no other profile does. Brave is his everyday browser |
| adb | Not on PATH. It is at `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`, version 37.0.1 |
| The phone | Android 16. Its USB port is broken: no charge, no data. Wireless debugging only |

Two settings files have nearly the same name. Mixing them up cost an hour on 8 December:

| File | Used by |
|---|---|
| `backend\.env` | the development server (`manage.py runserver`) and the test suite |
| `backend\deploy\.env` | the local instance. Real secrets. Never read it or print it |

How the phone reaches the instance (Benjamin's decision of 8 December, C-22): wireless debugging with `adb reverse tcp:8443 tcp:8443`, the app built against `https://localhost:8443/`. The loopback form of the reverse is refused by adb, so the phone listens on every interface while a reverse stands. He accepted that. After each session: `adb reverse --remove-all`, `adb disconnect`, `adb kill-server`, and Wireless debugging off. While a reverse stands the phone is on home Wi-Fi only with mobile data off (C-25, ruling 4). The home Wi-Fi way (runbook section 16) stays built and shut; no firewall rule is made.

## 4. Where the work stands

`docs/BACKLOG.md` sets the order. At `3fedc51`: 43 tickets done, 36 open, of which 22 come before the `v0.1` tag and 14 are the Pro phase.

### Done on 8 December

| Ticket | What it settled | Record |
|---|---|---|
| S3-4a | The local runbook, run by Benjamin for real; his phone test | `docs/deployment.md`, C-22 |
| S3-4d | The security check of the running instance; real data allowed in | C-25 |
| S5-1 | Research: call screening, the alert, the end of a call | C-23 |
| S4-1 | The phone's cache and outbox, schema version 2 | C-12, "Addition, S4-1" |

### Next, in backlog order

1. **S7-1g**, the web app's half of the registration switch. The Stage 3 session had Benjamin's go for it on 8 December, with a `react-frontend` subagent. Its state at the end is unknown to me. The web app learns the state from `registration_open` on `GET /api/auth/lockout-policy` and the code `registration_closed`; it never reads the server's sentence. It must land before S3-4c.
2. **S4-2**: the server client, the sign-in screen and token storage. Security-sensitive; it goes to `security-reviewer`. Read before planning it:
   - C-02's row for S4-2.
   - C-21, "For later tickets", the list headed S4-2 (twelve items; several are Benjamin's decisions, such as whether the phone that holds real data runs a debuggable build).
   - C-12, "Addition, S4-1", the table of what the security review raised: sign-out in one write transaction, and whether the database is included in Android's backup.
   - C-22, sections E2 to E5.
   - C-24, if it exists and is committed.
   - Two stale comments to fix while there, because S4-2 edits both files: `AndroidManifest.xml` lines 7 to 8 and `di/NetworkModule.kt` line 28 name S5-1 as the ticket that first calls the server. That ticket is S4-2.
3. **S4-3**: sync and outbox retry. C-12's table has its points: parse the reply before opening the write transaction; never wait inside it on other database work; refuse a server id that starts with `demo:`; map every server status, source and kind through each enum's `fromStoredValue`.
4. **S4-4, S4-5**: the read-only screens and demo mode.
5. **Stage 5**, the caller alert. S5-2 and S5-3 cannot be planned until Benjamin rules on the points in C-23 (below).
6. **The go-live group** (S3-4b, S3-4c, S3-5, S3-6) waits for Benjamin's word. Nothing is provisioned in any cloud.

### Rulings waiting for Benjamin

None of these is decided. Each record lists the options and chooses none.

| Where | What he has to rule |
|---|---|
| C-23, "Points for the SPEC and the backlog" | What to do if withheld calls never reach the screening service. The documentation says they do not; the Android 16 source read shows no such skip; only a real withheld call on his phone settles it |
| C-23, finding 2 | How the service stays active after it answers "allow". One candidate starts before the answer, which touches the hard rule "always responds allow first" |
| C-23, S5-2 item 6 | Whether the app asks for `READ_CONTACTS`, needed only for recruiters who are also in the phone's own address book |
| C-23, finding 6 | Whether the 10-minute follow-up may be "at least 10 minutes", or uses one of two exact-alarm routes |
| C-12, "Addition, S4-1" | Five things the build chose where C-12 was silent, and that an unknown source reads as "other" (he ruled on the unknown status only) |
| C-21, the S4-2 list | Item 6 (a debuggable build holding real data), item 9, and the test from outside the home network in item 10 |

### Small leftovers with no ticket

- Stale ticket numbers in Android comments, to fix when a ticket touches the file: `PhoneNumberNormaliserTest.kt` line 133 says S4-3 decides about SIP handles, which belongs to S5-3; `di/DemoDataEntryPoint.kt` and `di/DemoDataModule.kt` go to S4-5; `CallType.kt`, `ApplicationStatusTest.kt`, `DemoPrepCard.kt`.
- `android/app/build.gradle.kts` line 132 cites "SPEC section 9", and two test names in `DemoDataMalformedTest.kt` say "section 7"; both are the first spec's numbering.
- `backend/docs/schema-v1.md`, near line 1004, says the phone holds copies of two of the server's vocabularies. It holds four: the statuses, the live statuses, the sources and the document kinds.
- S3-5 or S3-4c should test a signed-in `DELETE` through the HTTPS proxy. A wrong trusted-origin setting would make the Devices page say "out of date" every time.
- The Devices page treats any 403 on the device route as a CSRF refusal. Re-check that if anything adds another 403 there.
- `AuthProvider.refresh` signs the user out on any failure of `/me`, and no fetch in the app has a timeout.
- At 800 px the Applications list's Next step column breaks words mid-word. The dashboard filter still says "Department". The navigation is eleven text links and wraps to two or three lines.
- One front-end test, `tests/callreadyWording.test.jsx` line 261, failed once on timing and passed on the next run (the Stage 3 session's record).

## 5. The rulings that gave you the seat

Benjamin ruled by dialog on 8 December 2026, and the text is in C-09's addition of that date, `CLAUDE.md`, `AGENTS.md` and `GEMINI.md` (commit `d503457`):

1. You are the orchestrator for the whole backlog.
2. You work in the main folder on `main`, commit each ticket by path, and never push.
3. You may run `pytest`, Gradle and Docker, one heavy process at a time, within the three never-do rules.
4. Reviews run as your own subagents, each in a fresh context with its role file and the diff.

Two things to keep in mind:

- **A review by the model that built the work is weaker than the one it replaces.** Say so in a ticket's report wherever safety rests on the review. On 8 December two tickets were saved by reviews: the security review of S4-1 found that the build's own record of how the database library behaves was wrong, by reading the library's source.
- **Your claim about subagents is untested.** You told Benjamin you can start the role files in `.claude/agents/` as subagents with a fresh context and write tools off. The first review you run is the test; show him it worked.

The eight role files in `.claude/agents/` are plain Markdown and are the brief for each seat.

## 6. Where the truth is

| Question | File |
|---|---|
| Scope | `docs/SPEC.md` (requirements `CR-nn`) |
| Order, and what is done | `docs/BACKLOG.md` |
| The full process rules | `CLAUDE.md` at the root |
| Everything inside `backend/` | `backend/CLAUDE.md`: the provider rule, the tuned constants, the ten invariants, migrations, definition of done |
| Every route and reply | `backend/docs/api-contract.md` |
| CallReady's decisions | `docs/decisions/` (`C-nn`, now up to C-25). Inherited ones are `D-nn` in `backend/docs/decisions.md` |
| How the local instance is run | `docs/deployment.md` (the runbook) and `backend/deploy/` |
| What later tickets carry from reviews | C-21, "For later tickets", one list per ticket; and C-12's "Addition, S4-1" for the phone |

Decision notes to read before the tickets that depend on them:

| Note | Read before |
|---|---|
| C-02 device tokens | S4-2, S6-4 |
| C-06 registration closed | S7-1g, S3-4c |
| C-12 phone cache and outbox, with its S4-1 addition | S4-2, S4-3, S6-4, S6-4b |
| C-13, C-14, C-15 applications, links, owner-only | any applications work |
| C-18, C-19 the Applicant role and the two accounts | anything naming a role |
| C-20, C-21, C-22, C-25 hosting, the proxy, the runbook, the instance check | all of Stage 3, and S4-2 |
| C-23 call screening | all of Stage 5, S6-3, S6-4 |

## 7. The hard rules, in short

The full text is `CLAUDE.md`, "Hard rules". Read it there; it changed on 8 December.

- No real application data, phone numbers, resumes, API keys or `local.properties` in the repository. Demo data is synthetic and obviously fake.
- Keys live in an untracked `.env` locally and in the server's environment when hosted. Never in the Android app.
- No network calls on the incoming-call path. The app never blocks, silences, rejects or records a call. It always responds "allow" first, then notifies.
- Registration is closed in any deployment reachable from the internet (C-06).
- The server stays multi-role in code. Do not remove or bypass RBAC, permission-scoped retrieval or the dual-role tests.
- Do not add features outside `docs/SPEC.md`.
- The real local instance: as section 1 says.

Also standing: P-14 (hiring-panel access, a role called "Recruiter") is not built, and no third role is seeded.

## 8. How the work is done here

The full text is `CLAUDE.md`, "Agents and orchestration", "Committing" and "When to stop". In short:

- One ticket at a time, in backlog order. A short plan first. Wait for Benjamin's approval when a plan changes the spec, the data model, a public route or a decision.
- Tests are written with the code. Show the test output before calling a ticket done.
- Each finished ticket is audited against the `CR-nn` text. Tickets touching auth, tokens, hosting, uploads or the call path also get a security review.
- One commit per ticket on `main`, message `S<stage>-<n>: <what changed>`. Stage by path only. Run `git status`, `git diff --staged` and `git log --oneline -3` before every commit.
- Stop and ask if anything unexpected is in the tree, or a staged file could hold a secret, real personal data, a dump or media.
- After a commit, report the hash, what changed, what he should read closely, and a plain-English explanation he can use in an interview.
- After two failed review rounds on a ticket, stop and ask him. He has chosen "fix and commit" most times and a third round sometimes.
- Stop at the end of each stage and tell him how many commits wait for his push.

Commands:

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

Where a lesson is my reading and not Benjamin's instruction, it says so.

**Reviews and records**

- A decision note is audited as strictly as code. Most lost rounds were false or stale sentences in notes, not code faults. Check every figure, list and claim in a note against the tree before the review.
- Never copy a claim into a note from a builder's or reviewer's report without checking it. On 8 December I recorded a builder's statement about how a library runs transactions, labelled as its reading, and it was wrong. Read the source, or say it is unverified and build nothing on it.
- When a ticket changes a fact other files state, search by meaning across docs, comments, test names and the CI workflow. S4-1 made nine sentences untrue in files it never touched, and a new test needed a line in the workflow's path list.
- A research note must choose nothing that is Benjamin's. C-23 failed a round for writing "only" where its own findings showed a second route.
- Quotations from web pages need their own check: the auditor cannot open pages. Have them fetched and compared word for word.

**The tree is shared**

- Files you did not touch that show as modified are someone else's work: do not stage, revert or tidy them.
- When another change sits in the same file, stage only your own lines. `docs/BACKLOG.md` needed this twice on 8 December: make a patch of the one hunk from `git diff -U0` and apply it with `git apply --cached --unidiff-zero`.
- Check `git log main..origin/main` before bringing work in. Reconciling `main` with `origin` is Benjamin's alone.

**Server tests that guard structure**

- Every new route must be registered in the route-listing tests (`test_configuration.py`, `test_source_rows_fail_closed.py`, `test_rbac.py`, `test_throttles.py`) or the full suite fails.
- Every new CallReady module under `apps/api` must be named `application*.py`, or the role-name scan's guard test fails.
- A front-end change that restates a server value or exports a `*_CODE` needs a case in `backend/apps/api/tests/test_front_end_constants_agreement.py`, and sometimes in `test_in_flight_codes_agreement.py`.
- `backend/apps/applications/tests/test_phone_agreement.py` reads the phone's Kotlin files as text and holds its statuses, live statuses, sources and document kinds equal to the server's. A new phone copy of a server list needs a test there and a path in `.github/workflows/backend.yml`.
- Two `pytest` runs at once collide on the test database. Check that none is running before you start one.

**This machine**

- A memory floor for Gradle has to count the idle daemon as reusable. With the daemon up, a test run needs about 2 GB more; I first set the floor at 3.5 GB free and blocked a reviewer for nothing.
- In Git Bash, a command that chains two heredocs to an interpreter hangs waiting on standard input. Write the script to a file and run the file.

**The front-end test helpers** (my reading of one slice)

- In `tests/fakeApi.js`, `heldResponse()` gives `release`, not `resolve`. `serveApi` passes a route function the URL only, so a request body is read from `answered.at(-1).body`. `ApiError`'s third argument is the details itself.

## 10. Working with Benjamin

His instructions, and what I observed. Observations are marked as mine.

- **Plain English, short, answer first.** He reviews every stage and wants to be able to explain the work in an interview.
- **He words gated lines himself:** `docs/SPEC.md`, backlog lines, the root `CLAUDE.md`, your rule files. Propose wording; expect "approved with changes".
- **An ambiguous reply is not approval.** When an edit waits on his OK, ask again with a clear question.
- **Ask for missing facts before you hand him text to paste.** On 8 December he said: "Next time, tell me to fill in the details BEFORE you give me the summary." Never give him a draft with gaps.
- **Report what is true.** Say what you ran, what it printed and what you did not run. He checks.
- **Do not suggest a USB cable for the phone.**
- **When he follows a runbook himself** (my observation): give one step at a time. Say which window, normal or Administrator, and which folder. Never put a placeholder in angle brackets inside a command he may paste; write an example value and say which part to change. A variable set in one window is gone in the next.
- **He wants the plan used.** When one session was too slow, he had two lanes run at once: one in `backend/` and `docs/`, one in `android/` and research notes, each committing only its own files. It worked because the files did not overlap and heavy processes were taken in turn.
- **He pushed back on having two environments** on 8 December, calling it cumbersome. My answer was that the separation keeps his real data away from where agents and tests work, and that the friction is the fault. Proposals put to him and not ruled on: an `ops.py` step that copies the two provider keys across without showing them; every runbook command runnable from the repository root; section 11 of the runbook made self-contained or optional.

## 11. What I did not verify

- The full `pytest` count. It is the Stage 3 session's record, and no full run has happened since `9aaa1ff`.
- Anything inside the real instance since C-25's rule: I ran no command that reads its data or environment after that rule was committed. Before it, on the same day, I counted its accounts by role and checked that its two provider keys were set, by presence only.
- Whether Benjamin has loaded real data yet.
- How far S7-1g got in the other session.
- Behaviour on the real phone of anything in S4-1: the lookup's transaction was tested under Robolectric, on an in-memory database and on a file database in write-ahead-logging mode, and never on a device.
- Whether the first scheduled nightly backup runs. It is due at 03:30 with Docker Desktop running and him logged on.
