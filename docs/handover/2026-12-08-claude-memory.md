# Claude's working memory for CallReady, copied on 8 December 2026

This is the companion to `2026-12-08-handover-to-gemini.md`. It holds the eleven memory files Claude Code kept for this project, word for word, so that nothing is lost when the Claude plan ends.

How to read it:

- These are point-in-time notes, written by more than one Claude session between 29 November and 8 December 2026. Later entries correct earlier ones. Where a note and the repository disagree, the repository wins.
- "I" in a note is the Claude session that wrote it. Two sessions wrote here: the Stage 3 orchestrator and an advising session.
- A link in double square brackets, such as `[[thinkpad-memory-limits]]`, names another file in this document. A few links name notes that were never written.
- File paths, container names and port numbers are this machine's. No key, password, account address or phone address is in these notes.
- The first file, `MEMORY.md`, is the index.


---

## File: `MEMORY.md`

- [Platform checkout shares port 5432](platform-checkout-shares-port-5432.md) — another checkout's pgvector container holds 127.0.0.1:5432; never touch it, CallReady uses 5433 with its own project, volume and database name
- [ThinkPad memory limits](thinkpad-memory-limits.md) — 24 GB machine runs short; one Gradle command at a time, no background mutation harnesses
- [Stage 1B record and Stage 2 progress](stage-1b-approved-plan.md) — Stage 1B complete; platform merge method; Stage 2 complete (S2-1 to S2-7) with C-02, C-05, C-12 to C-16; capstone corpus and k6 removed; suite baselines (7511 / 1265 / 336), Benjamin's rulings; next is Stage 3 (S3-1) when he says
- [Orchestrator commits, Benjamin pushes](orchestrator-commits-benjamin-pushes.md) — standing rule of 2026-12-01: commit each clean ticket by path, never push or rewrite history, carry on through the stage, and when to stop
- [Gemini builds the front end in its own worktree](antigravity-frontend-files-not-mine.md) — rules are in root CLAUDE.md; after every commit on main merge main into ..\CallReady-frontend; other sessions also commit to main in this folder
- [Ambiguous reply is not approval](ambiguous-reply-is-not-approval.md) — when an edit waits on Benjamin's OK, re-ask with the question dialog instead of reading a go-ahead into a vague message
- [Long commands in the background with a log](long-commands-background-with-log.md) — run pytest, npm and Gradle in the background, log outside the tree, report from the log
- [Stage 3 coordination](stage-3-coordination.md) — rules of 2026-12-05 for hosting work while another session does the S3-0 role rename: ask before heavy processes, C-18 reserved, ticket order and when to ask
- [Ask for details before the summary](ask-for-details-before-the-summary.md) — never hand Benjamin a paste-ready text with gaps; ask for the missing facts first, then give the finished text
- [Phone's USB port is broken](phone-usb-port-broken.md) — no charge, no data (2026-12-07): never plan on a cable; wireless debugging only, and `adb reverse` over it is unconfirmed


---

## File: `stage-3-coordination.md`

---
name: stage-3-coordination
description: "Benjamin's rules for Stage 3 (hosting, CR-07) given 2026-12-05, while another Claude session does the S3-0 role rename in the same folder; order of tickets and when to ask before starting"
metadata:
  node_type: memory
  type: project
  originSessionId: 3c4fb434-fc34-4131-86b1-fbd4ed81a1a1
  modified: 2026-12-08T00:49:21.707Z
---

On 2026-12-05 Benjamin started Stage 3 (hosting, CR-07) with this session as orchestrator, while another Claude session works in the same folder on S3-0 (the role "Employee" becomes "Applicant", S3-0a to S3-0c; S3-0d redesigns which account Benjamin signs in with: an Applicant, not an Administrator). Related: [[stage-1b-approved-plan]], [[antigravity-frontend-files-not-mine]], [[orchestrator-commits-benjamin-pushes]].

**His rules for this stage:**
- S3-0 is the other session's. Do not start, edit or commit any of it. Its uncommitted files may sit in the tree under `backend/apps/**/tests/`, `backend/conftest.py`, later `backend/apps/core/constants.py`, new migrations and docs. Never stage, revert, stash or tidy them. Uncommitted changes anywhere else that are not mine: stop and ask.
- Stage only my own files by path; `git status`, `git diff --staged` and `git log --oneline -3` before every commit (the other session commits too).
- One heavy process at a time across both sessions and Gemini: before starting `pytest`, `npm test`, a Docker build or Gradle, ASK Benjamin whether the machine is free. Background with a log outside the tree. **Lifted on 2026-12-07, in his words: "You are the only session until I say so, stop asking the machine is free".** Until he says another session or Gemini is back, start heavy processes without asking (still one at a time, in the background, with a log). My reading: this also covers restarting a run the harness killed for low memory, after a look at free memory; it does not lift any other rule (unexpected files in the tree still mean stop and ask).
- After every commit on main: `git -C ..\CallReady-frontend merge main`; stop on a conflict.
- Decision notes: C-18 (the rename) and C-19 (the Applicant design) are taken, per his correction of 2026-12-05. Use C-20 onwards, or a dated addition to C-03 or C-06. S3-1's findings note is C-20.
- Never push.

**Order he set:**
1. S3-1 (docs-researcher prices C-03's one VM against the managed alternative; documents only; findings note is C-20): plan, result, commit, then STOP and report.
2. S3-2 only after he says the main folder is free of S3-0 work. Plan first: it changes configuration `security-reviewer` must see, and needs both full suites.
3. S3-3 and S3-4 not before S3-0b and S3-0d are committed (amended by him on 2026-12-05). S3-3 writes tests that name the default role, which is being renamed (C-18). S3-4 creates two accounts, an Administrator and then an Applicant, as C-19 sets out. Read C-18 and C-19 before planning either, and ask him before starting.
4. S3-5 and S3-6 as the backlog says; S3-6 is his own step.

**His S3-1 ruling (2026-12-05), which reshapes the stage:** the design is settled as one VM running Docker Compose (C-03). No provider, region or machine size is chosen and nothing is provisioned in any cloud: he runs the same Compose setup on his own machine until he says go-live. He has already used Google Cloud's trial (no credit), and about US$39 a month for the Google VM is too expensive for him; the cheapest priced fit is a flat-rate 4 GB VM in Sydney at US$24 (figures in C-20). Build S3-2 and S3-3 against the Compose setup and test them on this machine. S3-4 is split: S3-4a (runbook, local Compose run, the two accounts per C-19, local backup with one restore, how the phone reaches the local server, `security-reviewer` looks at a device token crossing home Wi-Fi); S3-4d (`security-reviewer` checks the local setup, and only then may he load real data into the LOCAL instance; he will use it for real; nothing real in the repo); then a go-live group waiting for his word: S3-4b (`docs-researcher` re-checks with current prices: a VM smaller than 4 GB once sync is capped, the flat-rate VM's backup and firewall details, whether a private phone-to-machine link could replace a public server), S3-4c (deploy; local database and media restored onto the server unless he starts empty), S3-5, S3-6. CR-07 and definition-of-done item 5 are not met and not claimed until S3-4c and S3-5. He words gated lines (SPEC, BACKLOG, C-03 status) himself; expect "approved with changes".

**Progress:** S3-1 is done (2026-12-05, commit `d8914a6`, local; C-20 is `docs/decisions/2026-12-05-C-20-hosting-priced.md`; rulings in C-03 "Addition, S3-1"; SPEC section 8 and the C-03 row reworded by him). At go-live the order is: S3-4c deploys empty or with demo data and proves its own backups, S3-5 reviews, S3-6 restores the local backup, onto a server with the same AI provider and embedding model (D-131), else re-ingest with his word. I stopped after S3-1 as he ordered. Next is S3-2, only after he says the main folder is free of S3-0 work; its plan goes to him first (publish the proxy's port only; the cap of one sync in flight per user and the sync-reply measurement now belong to S3-2; `security-reviewer` must see the configuration). Open points put to him and not answered: whether S3-4d should also check the phone's transport; C-18 line 26 and the manifest comment naming S5-1 are stale; the S4-2 backlog line has no pointer to C-20's section for it.

**Note from the S3-0 session (2026-12-05):** the whole S3-0 block is committed: S3-0a `90d941d`, S3-0b `374685f`, S3-0c `ba94768`, S3-0e `c172ac2`, S3-0d `0d7a739` (C-19 built: `delete_own_documents`, `applications 0005`; SPEC's C-06 row now says "Both accounts"). The conditions on S3-2, S3-3 and S3-4a that waited for S3-0 are met in the tree; Benjamin's word to start is still needed, as above.

**S3-2 (started 2026-12-05, after he said the folder is free of S3-0 work; S3-0a to S3-0e are committed):** split by his ruling into S3-2a (container, Compose file, Caddy proxy, settings, start-up check; only the proxy's port published; worker count recorded with per-process rate-limit counters in mind), S3-2b (sync caps: 429 with Retry-After and two named codes as server constants, whole-server figure set after measuring; no session row on the device sign-in, self-revoke and sync, a test for each) and S3-2c (C-13's three faults). BACKLOG lines are in his approved wording (edited, uncommitted until S3-2a commits). His other rulings: HTTPS only locally, from the proxy's local authority; no HSTS locally (the other checkout serves plain HTTP on the same host names); the authority's key and certificates never committed; release builds trust no local authority; `docs-researcher` confirms certificate transparency on Android 17 before S4-2 relies on a local certificate. Demo set: not in the image, mounted read-only by a one-off runbook command, only before S3-6, into one of the two accounts, sharing the server's media volume; S3-2a confirms whether it needs provider keys and spends embedding credit. Research findings note is C-21 (`docs/decisions/2026-12-05-C-21-proxy-and-container-findings.md`). S3-3 is unblocked by the S3-0 commits but still needs his word and a read of C-18 and C-19.

**S3-2a progress (2026-12-06):** built in `backend/deploy/` (Compose project `callready-hosted`, Caddy on 127.0.0.1:8443 and 8080, site `https://callready.localhost:8443`, Waitress trusts the proxy at a fixed address, `NUM_PROXIES` stays 0, start-up check under `CALLREADY_HOSTED`). Round 1 of both reviews failed (hosted flag fails open; address condition unmet on Docker Desktop; C-21 header); fix round sent to the builder. His rulings of 2026-12-06: the address condition is accepted locally (forged value ignored, gateway address recorded) and re-tested on the VM in S3-4c; while on Docker Desktop every client shares one sign-in bucket, S3-4a's runbook states it and S3-4d reviews it; reviewers' carry-overs live in C-21 "For later tickets", one auditable list per ticket, and the backlog lines S3-3, S3-4a, S3-4c, S3-4d, S3-5 carry only "Carries C-21's items for this ticket"; after the S3-2a commit remove the throwaway stack with `down -v`, `-p callready-hosted`, run from `backend/deploy/` never `backend/`, but FIRST show him the containers, volumes and networks by the callready-hosted project label and confirm none belongs to the `callready` project or the 5432 container. S3-2a is DONE: commit `9e3c494` (2026-12-06, local), pytest 7683 passed, npm test 1381; audit failed twice (second time on five false sentences), he chose fix and commit; security passed round 2. The throwaway `callready-hosted` stack (containers, six volumes, two networks) was removed with his leave, `backend/deploy/.env` and the secret-bearing scratch files deleted; the images remain. Right after the commit another session's S7-1f slice (devices page, squash-merged front end, plus edits to `test_front_end_constants_agreement.py`, `api-contract.md`, `schema-v1.md`, C-02) appeared uncommitted in the tree: not mine, untouched; I stopped and told him. Next: S3-2b (sync caps with 429 and two named codes, measurement through the proxy, session-row fix on the three routes), plan to him first and only when the folder has no ticket in progress; then S3-2c; S3-3 and S3-4a need his word and C-18/C-19 read first.

**S3-2b progress (2026-12-06):** he said the folder is free (S7-1f committed `4e3f851`). Measured through the proxy in a throwaway `callready-hosted` stack (kept STOPPED with the filled database for the build step; server container limited to 3 GiB at run time): at the limits the sync reply is 108.8 MB, 13 to 15 s, about 1.03 GB over rest; about 174 MB more stays held after each sync. His rulings: whole-server figure 1; fix the kept memory in S3-2b and re-measure, back to him if the growth cannot be stopped; account limits decided at S3-4b (item in C-21); session-row fix is one fix for every route with tests for five routes; clean-up of this stack pre-approved by the same label-check procedure, no need to ask again unless the check shows something unexpected. Builder is on the build step and must NOT rebuild the image; ask him for the machine before the final rebuild, the through-proxy check and each full suite. S3-4b's backlog line now has the pointer (approved). Built and checked on a rebuilt image (caps with `sync_in_flight` / `sync_busy`, slot freed at hand-over to Waitress, `MALLOC_ARENA_MAX=2` in compose, session middleware subclass). Further rulings: the remaining 12 to 15 MB creep is accepted with a 30-sync check at S3-4b; Retry-After becomes 60 s (was 30; the hold was 29 to 32 s on battery) — apply after the reviews with one more rebuild and hash check. Reviews: security FAIL (a NUL-byte session cookie left the sync slots held 300 s; fixed with a cookie shape check plus `ReleaseSyncSlotsMiddleware`) then PASS; audit FAIL twice (records only), he chose fix and commit. Retry-After is 60 s. He accepted, while one account syncs, that `sync_busy` discloses another account's sync and that a full account can hold the one slot; the lingering reply after a failed sync is recorded and carried to S3-5. Builder is on the final wording fixes and last rebuild; then I check sentences, run full pytest (about 31 min on mains) and npm test (he said the laptop is on mains and the machine free), commit, merge into the worktree, and remove the throwaway stack by the pre-approved label check (also delete `backend/deploy/.env` and the secret-bearing files in scratch `s3-2b`: accounts.json, token-*.txt, token-reply-*.json, auth-*.hdr, and the reviewer's `hdr\` folder).

**S3-2b is DONE:** commit `2745b36` (2026-12-06, local; pytest 7792 passed, npm test 1410). The throwaway `callready-hosted` stack was removed again by the label check and its secrets deleted; images remain. Left for later: an intermittent warning from S3-2a's in-process Waitress test (WinError 10038 at thread shutdown; test passes) and a possible NUL-byte 500 outside the session cookie (C-21 S3-5 item 12). Next: S3-2c (C-13's three faults: nested JSON 500, OPTIONS docstrings, lone surrogate); it changes responses on public routes, so its plan goes to him first. Then S3-3 and S3-4a, which need his word and C-18/C-19 read first.

**S3-2c (started 2026-12-06):** his rulings: OPTIONS answers 405 (change the FR-03 policy test that expects 200 and the contract; say what `Allow` carries on the 405 and strip OPTIONS from it or record it as accepted; test OPTIONS signed out and from both roles). S3-2c also takes both leftovers; the backlog line is reworded in his words (edited, uncommitted until the ticket commits): a NUL byte in a query parameter, path segment, JSON string or header answers no 500, and the Waitress test's socket warning is fixed in the test. The NUL fix is in ONE place: stop and ask him if it needs more. The Waitress fix changes no server setting. `test_configuration.py` pins the parser's class name. Builder works in two phases: reproduce and propose, then build on my go-ahead. Further rulings after phase 1: choice fields fixed S2-2's way, per field ("Not one of the allowed values."); the one place is a wrapper in `config/wsgi.py`, which also refuses any charset that is not UTF-8; the `Accept` and multipart `filename*` 500s of the same root are fixed in S3-2c too; he approved an extra sentence on the backlog line for those. `Allow` is stripped of OPTIONS by a middleware (my choice within his ruling). Built (uncommitted); C-21 has "What S3-2c built" and S3-5 items 13 and 14; both reviews are running (auditor reads only; security-reviewer runs targeted pytest). Then: ask him for the machine, full pytest and npm test, commit, merge into the worktree. No hosted stack was started for S3-2c, so there is nothing to clean up. Update: both reviews failed twice (round 2 on record sentences only); he chose fix and commit, accepted the UTF-8 parameter check as built (C-21 ruling 7), ruled a 2,048-character cap on `Content-Type` and `Accept` (ruling 6), approved a last backlog sentence, and said the machine is free on mains for both suites. Sentences corrected by me; full pytest started in the background (log `s3-2c-pytest-full.log` in the scratchpad), then npm test, then commit with the drafted message `s3-2c-commit-message.txt` (fill in the results), merge main into the worktree.

**S3-2c is DONE:** commit `b33d76c` (2026-12-07, local; pytest 8228 passed, npm test 1410; `main` is 2 ahead of origin: S3-2b and S3-2c). Merged into the worktree without conflict. Carried in C-21's S3-5 items 13 to 19: nothing was run through the proxy or on Linux. Two front-end test stubs still quote DRF's old choice sentence (Gemini's to tidy). Next: S3-3 (registration switch), whose plan goes to him first because it changes a public route and decides what the setting does when unset; then S3-4a, S3-4d; the go-live group waits for his word.

**S3-3 (started 2026-12-07, his "Go"):** rulings: `REGISTRATION_OPEN` unset means closed; closed `POST /api/auth/register` answers 403 with a fixed sentence and a named code `registration_closed` (a server constant; the web app reads `code`, never `detail`); with `CALLREADY_HOSTED` on the start-up check refuses registration open (hosted.E007); no test settings module, so a fixture in `backend/conftest.py` turns registration on for tests and the view reads the setting per request; `deploy/compose.yml` never passes `REGISTRATION_OPEN`, with a test (note: the server service uses `env_file`, so a value in `deploy/.env` reaches the container and only E007 stops it); S3-3 is server-only. He also wants a dated note in C-06 and a NEW backlog ticket for the web app's half (register page and its three links: nav, home, sign-in), done before S3-4c; and to be told how the web app would learn that registration is closed, with any new server reply brought to him first. Ruled by dialog the same day: the web app learns from a new field `registration_open` on `GET /api/auth/lockout-policy`, built inside S3-3 (sent to the builder); the web app's half is backlog ticket S7-1g (his approved wording, added uncommitted until S3-3 commits; built by Gemini, after S3-3 and before S3-4c). Root `CLAUDE.md` still says the slices end at S7-1f and that he removes `gemini/frontend` after S7-1f: gated, raise it with him, do not edit. Progress: built (uncommitted); security PASS round 1; audit FAIL round 1 on records only ("always says false", stale C-14/C-20), fixed by the builder and by me; parsing tightened (ASCII tested before trimming); C-06 has "Addition, S3-3" and C-21 has the carry-overs (S3-4a 10 to 12, S3-4d 6, S3-4c 6, brackets on S3-5 1, 8, 13). Round 2 of both reviews and the full pytest started together (log `s3-3-pytest-full.log` in the folder below); then npm test, commit (26 modified + 2 new files, incl. BACKLOG tick and the S7-1g line), merge into the worktree. To tell him in the report: `GEMINI.md` and root `CLAUDE.md` conflict with S7-1g (gated, his to reword); the reviewer's two S3-5 proposals (body cap at the proxy; image hosted by default). The scratchpad folder is gone: logs go to `C:\Users\mozza\AppData\Local\Temp\callready-s3-3\`.

**S3-3 is DONE:** commit `716c74e` (2026-12-07, local; pytest 8387 passed, npm test 1410; security PASS twice, audit FAIL then PASS). Merged into the worktree without conflict. After it `main` was 1 ahead of origin, so he had pushed S3-2b and S3-2c. Next: S3-4a (runbook, local Compose run, the two accounts per C-19, local backup with one restore, how the phone reaches the local server, `security-reviewer` on a device token crossing home Wi-Fi; C-21's S3-4a items 1 to 12), which needs his word and a plan first; several of its steps are his own (firewall, certificate trust, the accounts' passwords). Then S3-4d; S7-1g (Gemini) before S3-4c.

**S3-4a (started 2026-12-07, his "go" to the five-step order: runbook, local run, the two accounts by him, backup with one restore, phone reach with `security-reviewer`):** he agreed I stop for three steps that are his: the firewall rule, trusting the local certificate, opening the port to the home network. My approach: the builder (`django-backend`) works in two phases; phase 1 is read-only (design of `docs/deployment.md`, the backup job, restore with the D-131 provider check, the choices that are his); then his rulings by dialog; phase 2 builds and proves on a THROWAWAY `callready-hosted` stack with synthetic data, which I remove by his label-check procedure (show him first), so his real run starts with a new volume and new secrets (C-21 S3-4a item 1). Only he may copy the provider keys from `backend/.env` into `deploy/.env`. His rulings by dialog (2026-12-07): (1) certificate: Caddy's own root, trusted narrowly (a dedicated Firefox profile and the phone's debug build; never the Windows store); (2) home Wi-Fi: the runbook records all three ways, the Wi-Fi files are built and tested, security-reviewer reviews on paper, the port stays shut and no firewall rule is made until S4-2 can test it; USB with `adb reverse` is the first way used; (3) the LAN address is added beside 127.0.0.1 (C-21 item 3 gets a dated note), plain HTTP stays on loopback; (4) backups: `%LOCALAPPDATA%\CallReady\backups`, 14 newest sets, unencrypted while on this machine, encryption required before a copy leaves it (S3-4c); (5) throwaway removals in this ticket's proving run are pre-approved by the label check, stop only if it shows something unexpected, report the lists afterwards. Defaults I took and must tell him: server paused during a backup; scheduled commands as host tasks with `exec`, checks kept; a restore deletes device tokens and sessions; `ops.py` (Python standard library) plus two management commands; the firewall-profile question goes to security-reviewer first; the demo set is not recommended on the real local instance. Progress (2026-12-07): built and proved on the throwaway stack (restore refused twice for a wrong provider and a wrong model, then restored and matched); I removed the throwaway once by the label check; the restored throwaway is RUNNING on loopback for the security review and must be removed again (label check, `down -v` from `backend/deploy/` with `-p callready-hosted`), together with `backend/deploy/.env` and the secrets, certs and backup set under `C:\Users\mozza\AppData\Local\Temp\callready-s3-4a\`, before the commit. Both reviews are running; then fixes, full pytest and npm test. The backlog line cannot be ticked until HIS steps are done (real `deploy/.env` and provider keys, the real run, his two accounts, the Firefox profile and browser checks, registering the tasks): ask him whether to commit the build now with the line unticked and tick it in a second small commit after his run. Open question for him after the security review: the firewall rule's profile (Private as C-21 item 3 says, or the network's existing profile). Update, later on 2026-12-07: both reviews FAILED round 1 (audit: 12 must-fix, records and one backup defect; security: 2 must-fix plus observations); the builder did the fix round (ops.py gained `up` and `unpause`, a pre-start check, safer backup and restore) and is re-proving the restore after my second removal of the throwaway. His further rulings by dialog: Docker Desktop's two broad inbound Allow rules are disabled by a runbook step of his own before real data (S3-4d confirms); any further removal of the throwaway stack in S3-4a is pre-approved by the label check; COMMIT THE BUILD with the backlog line UNTICKED and tick it in a second small commit after his own steps. Then he typed that his phone's USB port is broken ([[phone-usb-port-broken]]): the USB way in ruling 2 is out for the real phone, record it in C-22 and rewrite the runbook's "first way used"; the FIREWALL PROFILE question is NOT answered (his dialog click on "Public" came with that message, so I treat it as open): docs-researcher is checking whether `adb reverse` works over wireless debugging (C-22 E5); if it does not, the home Wi-Fi rule is the phone's only local way and he said he will choose Private. Re-asked with the finding: first way = wireless `adb reverse` after his own phone test; firewall profile decided only if the Wi-Fi way is needed (C-22 ruling 8; details in [[phone-usb-port-broken]]). The builder re-proved the restore (28 s, all comparisons matched) and is on the last wording edit of runbook sections 15 and 16; I rewrote my C-22 sections (eight rulings, what was built, both proving runs) and added notes to C-21 and C-20. NEXT: round 2 of both reviews on the final tree; full pytest and npm test; final removal and clean-up; update C-22's removal sentence and C-21 item 1; commit as S3-4a with the backlog line UNTICKED; merge main into the worktree; report his steps in order (Docker rules step, real `deploy/.env` and keys, real run, Firefox profile and browser checks, two accounts, tasks, phone test). A second failed audit round means stop and ask. It happened (round 2: audit FAIL on three sentences; security FAIL on N1, a backup fingerprint that follows session variables, and W1, additions to the phone checks); his ruling: FIX, security-reviewer confirms the N1 fix ONLY, then commit, no third audit (I check the sentences against the auditor's replacements). He also ruled (C-22 ruling 9, to add) that the phone test is NOT one of the steps the S3-4a backlog tick waits for; he runs it before S4-2 relies on that way. The builder is on the final fix round; I put the security review's carry-overs into C-21 (S3-4d 7-12, S3-4c 7-10, S3-5 20-22, S4-2 2-8). Full pytest on the pre-fix tree: 8611 passed; rerun after the fix. Still to do in C-22 after the builder reports: A2 sentence (containers recreated by `up -d`), the marker sentence, the 7.8 s qualification, the `up` sentence, ruling 9, the N1 fix, the removals bullet. Before the commit: final removal of the throwaway, delete `backend/deploy/.env`, the scratch folders `callready-s3-4a` and `callready-s3-4a-security` under Temp (secrets, certs, backup sets, two logs with the real LAN address), and the empty `%LOCALAPPDATA%\CallReady`. Research is `docs/decisions/2026-12-07-C-22-local-runbook-research.md` (docs-researcher; I add rulings and what was built). Logs go to `C:\Users\mozza\AppData\Local\Temp\callready-s3-4a\`.

**S3-4a BUILD IS COMMITTED, LINE UNTICKED:** commit `9aaa1ff` (2026-12-07, local; pytest 8655 passed; npm test 1410 on the second run, the first had one timing failure in `tests/callreadyWording.test.jsx:261`, Gemini's to fix). Audit FAIL twice, security FAIL twice then PASS on the N1 fix; his ruling was fix, confirm N1, commit. Merged into the worktree. The throwaway stack, its `deploy/.env` and all scratch secrets are gone; `%LOCALAPPDATA%\CallReady` does not exist; the image `callready-hosted-server:latest` remains. The builder's logs are kept in `C:\Users\mozza\AppData\Local\Temp\callready-s3-4a\logs\` (the runbook cites them by run number). WAITING ON HIM, from `docs/deployment.md`: section 3 (fresh start; disable Docker Desktop's two inbound Allow rules, elevated), section 4 (`ops.py make-env`, then he pastes the two provider keys), sections 5 to 10 (the real run through `ops.py up`), section 9 (root into a dedicated Firefox profile), section 11 (browser checks), section 12 (two accounts, role set on the page), section 17 (register the tasks, read the repetition back). When he reports them done: record the results in C-22, tick S3-4a in the backlog in a SECOND small commit. Not part of the tick: his phone test (section 15, seven checks) before S4-2. Then S3-4d (security-reviewer on the running real instance; C-21's S3-4d items 1 to 12) before he loads real data; S7-1g (Gemini) before S3-4c; the go-live group waits for his word. Gated edits to raise with him: root `CLAUDE.md` (S7-1g, repo layout lacks `docs/deployment.md`, a never-read rule for `backend/deploy/.env`), `GEMINI.md` (S7-1g), the BACKLOG S3-4a line still says "USB", S3-6's backlog line has no pointer to C-21's S3-4c item 10.

**2026-12-08: THE `callready-hosted` STACK IS NOW BENJAMIN'S REAL LOCAL INSTANCE.** He started it from the runbook (containers and six volumes exist; `backend/deploy/.env` holds REAL secrets and provider keys; `%LOCALAPPDATA%\CallReady` holds his root `.pem` and the saved firewall-rule state). Every pre-approval to remove a `callready-hosted` stack ended with S3-4a's proving run: NEVER run `down`, `down -v`, `rm` or `volume rm` on that project, never read or print `backend/deploy/.env`, and tell every subagent the same. Read-only Docker commands are fine. He ran the phone test (results in [[phone-usb-port-broken]]) and typed his decision in THIS session on 2026-12-08: he accepts `adb reverse tcp:8443 tcp:8443`, which listens on every interface of the phone, as his phone's way in; the reverse is removed and Wireless debugging switched off after each session; the home Wi-Fi way stays built and shut, and no firewall rule is made. Runbook faults he found, to fix in S3-4a's second commit: section 12 (accounts) must come before section 11 (browser checks); section 11 must say how to start the two development servers (or point to "Running the application" in `backend/README.md`) and that the development database is separate, so its step 2 needs its own account made with `manage.py createsuperuser` from `backend`; section 3's block loses `$backend` in an elevated window and its read-back table truncates; section 9 assumes Firefox is installed; adb is not on PATH (it is at `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`). No scheduled task named CallReady was registered when I looked, so section 17 was still to do.

**Why:** two sessions and Gemini share one working folder and one 24 GB machine; the rename touches tests and role names that Stage 3 tickets would otherwise collide with.

**How to apply:** stop after S3-1 is committed; before any plan that changes the spec, schema, a public route or a decision; after two failed audit rounds; at the end of the stage with the count of commits waiting. A hosting Compose file must not reuse the capstone's names or port (the other checkout holds 127.0.0.1:5432).


---

## File: `phone-usb-port-broken.md`

---
name: phone-usb-port-broken
description: "Benjamin's real phone has a broken USB port (no charge, no data), so nothing that needs a cable works; the phone reaches the PC only over Wi-Fi"
metadata:
  node_type: memory
  type: project
  originSessionId: 317f8e9a-1cf6-4264-a58d-d423854c1217
  modified: 2026-12-08T00:46:36.632Z
---

Benjamin said on 2026-12-07 that the USB port on his phone is broken: it carries neither charge nor data. So every step that assumes a cable is out for the real phone: `adb` over USB, `adb reverse` over USB (the runbook's "first way used", his ruling 2 of 2026-12-07 in C-22, made before he mentioned this), and installing a build by cable.

**Why:** the local runbook (`docs/deployment.md`), S4-2 and S7-2 all plan around a real phone reaching the server on his PC, and the USB way was the one that needed no firewall rule.

**How to apply:** plan for wireless debugging (Android 11+, pairing code, PC connects out to the phone) for installing and debugging. Whether `adb reverse` works over wireless debugging was unconfirmed on 2026-12-07 (C-20 lists it as open); have `docs-researcher` check or test it in S4-2 before relying on it. If it does not work, the home Wi-Fi way with a firewall rule is the phone's only local path, and I advised that the rule then belongs on a Private network profile (my recommendation; his choice was not made in this session). Do not suggest a cable. Related: [[stage-3-coordination]].

**Update, later on 2026-12-07 (the S3-4a session):** `docs-researcher` checked (C-22, section E5): by adb's source code `adb reverse` works over wireless debugging, no documentation says so, and it is untested on his phone. While a reverse is up the phone listens on the port on every interface, and the reverse must be issued again whenever the connection drops. His rulings by dialog (C-22, ruling 8): the first way used for his phone is wireless debugging with `adb reverse`, ONCE HE HAS RUN E5's five checks on the phone (his own steps, possible with the phone's browser before S4-2); the home Wi-Fi way stays built and shut as the fallback; the firewall rule's profile (Private as C-21 item 3 words it, or Public with a limited rule as security-reviewer recommends, since the network is classed Public and switching it would turn on 48 other inbound rules) is decided only if the Wi-Fi way is needed.

**Update, 2026-12-08 (Benjamin ran the runbook's section 15 checks himself, with me guiding):** `adb reverse tcp:8443 tcp:8443` over wireless debugging WORKS on his phone (platform-tools 37.0.1): the phone's browser reached the local instance at `https://localhost:8443`. It survives a locked screen; it is lost on Wi-Fi off/on (the connect port changes; reconnect needs no new pairing) and on `adb kill-server`, and must be issued again. The loopback form `tcp:localhost:8443` is REJECTED by adb ("Invalid source port"), so the only working form listens on every interface of the phone: port 8443 answered at the phone's Wi-Fi address from the PC, and shut once the reverse was removed. adb worked with its two inbound firewall rules disabled (no Windows prompt). He ACCEPTED that exposure on 2026-12-08, in this session ("Accept adb reverse", after I set out that it opens the port to his whole Wi-Fi while a reverse stands and that I think it suits test sessions better than daily use): `adb reverse tcp:8443 tcp:8443` is the phone's way in, so the home Wi-Fi way stays shut and no firewall rule or profile ruling is needed. Recording it in C-22 and the runbook is the S3-4a session's job; check there that it was written down before relying on it. Check 4 (Android 17's local-network permission) waits for S4-2's debug build. adb is not on his PATH: it is at `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`. His phone's real addresses must not go into the repository.


---

## File: `antigravity-frontend-files-not-mine.md`

---
name: antigravity-frontend-files-not-mine
description: "Gemini in Antigravity builds the front end in its own worktree (..\\CallReady-frontend, branch gemini/frontend); the rules are in the root CLAUDE.md; other sessions also commit to main in this tree"
metadata:
  node_type: memory
  type: project
  originSessionId: 3c4fb434-fc34-4131-86b1-fbd4ed81a1a1
  modified: 2026-12-06T01:49:40.271Z
---

Since 2026-12-01 Gemini, running in Antigravity, builds the front end (CR-08, tickets S7-1a to S7-1d). The rules are in the root `CLAUDE.md`, section "Gemini builds the front end", and in C-09's addition of that date; read them there, they are the source of truth. `AGENTS.md`, `GEMINI.md` and `.agents/` are Gemini's rule files, tracked in the repository since commit `9967b61`; do not edit them unless Benjamin asks.

Two things the file does not make obvious:

- **After every commit I make on `main`, run `git -C ..\CallReady-frontend merge main`** (CLAUDE.md says so; it is easy to forget because it comes after the ticket is finished). Stop and tell Benjamin on a conflict.
- **Other sessions commit to `main` in this same folder.** On 2026-12-01 two commits by Benjamin's other session (`9967b61`, `f943459`) landed while I was mid-ticket, and `CLAUDE.md` changed on disk under me. Before committing, run `git log --oneline -5` as well as `git status`, and re-read `CLAUDE.md` if it changed. Files I did not touch that show as modified are someone else's work in progress: leave them out and do not revert them.
- **Squash a slice by its commit, not the branch tip, when a later slice is already committed on `gemini/frontend`.** Benjamin approved this on 2026-12-01 so Gemini is not blocked between slices: commit each slice (and any audit fix, before the next slice) on the branch by path, then `git merge --squash <that slice's commit>` in `main`. Slice commits on the branch: S7-1a `e980711` + fix `5a0193c`, S7-1b `98b4cc9` + fix `cc7621d` (both slices are in `main` since 2026-12-02: `354b776`, `d84cf4b`); S7-1c `c876c1d` + fix `d8b8499` passed its audit on the second round and is in `main` as `c21655a` (2026-12-02). S7-1d (`617be88` + fix `f2133fb`) passed `security-reviewer` and its audit on the second round and is in `main` as `92468d2` (2026-12-02). So S7-1a to S7-1d are all in `main`. S7-1e is in `main` as `5331d8d` (2026-12-03, C-17; it took a third audit look at the decision note, which Benjamin approved after two failed rounds). S7-1f (the devices page, Gemini's since Benjamin's ruling of 2026-12-02) is in `main` as `4e3f851` (2026-12-06, second formal round), so every Gemini slice is in `main` and nothing of Gemini's is open; `gemini/frontend` and its folder are Benjamin's to remove (CLAUDE.md), not mine. Also done: the rest of S3-0, the rename of the role "Employee" to "Applicant" (Benjamin's rulings of 2026-12-03 and 2026-12-05, C-18 and C-19): S3-0a is `90d941d` and S3-0b, the rename itself with Gemini's half, is `374685f`; S3-0c is `ba94768` and S3-0e (test comments rewritten, Benjamin's "Rewrite them") is `c172ac2`; S3-0d (Applicant deletes own uploads, design approved in C-19) is `0d7a739` (2026-12-05), so the S3-0 block is complete; the two accounts themselves are S3-4a's. Four of these tickets lost audit rounds to inaccurate sentences in decision notes (S3-0d lost three looks, all on documents), so verify every figure and list in a note against the tree before the audit, and let the auditor resume with its context for the re-check. Two lessons from S3-0d (my reading): when a ticket changes a fact other decisions rest on (here "one account" became two), search the older decision notes by meaning, not only by one phrase, before the audit; and never copy a claim into a note from an agent's report, the auditor's included, without checking it against the code. Benjamin migrates his development database himself, with the server and both scheduled tasks stopped (`backend/README.md`, "After a pull"); builders use a throwaway database. When a ticket mixes Gemini's files and server files, squash Gemini's commit first and let the server builder work unstaged beside it; a decision note is audited as strictly as code, so check every claim and list in it before the audit. An early read by `requirements-auditor` in Gemini's folder, before any formal round, found a real fault and test gaps in S7-1d, which was cheaper than spending a round at intake (my judgement; Benjamin did not object). When a round fails, save the agreement cases as a patch (`git diff` of the two test files) before taking them out, and `git apply` it at the next round; that worked for S7-1c. When an audit fix lands in a file the next, uncommitted slice has also edited, Benjamin approved (2026-12-01) committing only the fix's lines: build a patch of just those hunks from `git diff -U3` and `git apply --cached` it in Gemini's folder.
- **A slice that exports a `*_CODE` or restates a server value needs two server tests touched at intake**, both by `test-engineer`: `test_front_end_constants_agreement.py` (values) and `test_in_flight_codes_agreement.py` (it sweeps every `export const X_CODE` and needs the name defined in a module listed in its `SERVER_MODULES`). Run both files before the full `pytest`. Known for later: S7-1c needs `apps.applications.models` added for `JOB_AD_REQUIRED_CODE`; S7-1d's three `<kind>_already_linked` codes are built in a dict (`KIND_ALREADY_LINKED_CODES` in `apps/api/application_views.py`); Benjamin ruled on 2026-12-02 that they get named server constants (`JOB_AD_ALREADY_LINKED_CODE`, `RESUME_ALREADY_LINKED_CODE`, `COVER_LETTER_ALREADY_LINKED_CODE`, values unchanged, the dict built from them). Built and committed as S2-3c, `f05c436`. Gemini was told to export under those names; at S7-1d's intake they need `CLIENT_COPIES` rows.
- **Check `git log main..origin/main` before an intake.** On 2026-12-01 Benjamin merged `gemini/frontend` on GitHub as pull request #1, so `origin/main` held S7-1a before its audit, and committing the squash locally would have conflicted on reconcile. The fix (his ruling): he merges origin into local `main` himself (`git pull --no-rebase origin main`), then the squash brings only what origin lacks. I never pull. Probe with `git merge-tree --write-tree` to see conflicts without touching a branch.
- **Gemini's new tests often misuse `tests/fakeApi.js`** (my reading of one slice, S7-1c): `heldResponse()` gives `release`, not `resolve`; `serveApi` passes a route function the URL only, so a request body is read from `answered.at(-1).body`; `ApiError`'s third argument is the details itself.

Related: [[orchestrator-commits-benjamin-pushes]].


---

## File: `orchestrator-commits-benjamin-pushes.md`

---
name: orchestrator-commits-benjamin-pushes
description: "Standing rule from Benjamin, 2026-12-01: the orchestrator commits each ticket and carries on through the stage; Benjamin pushes; when to stop"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3c4fb434-fc34-4131-86b1-fbd4ed81a1a1
  modified: 2026-12-01T02:21:20.495Z
---

Benjamin's standing change of 2026-12-01, "you commit, I push", now written in the root `CLAUDE.md` (commit `d597fbf`). The file is the source of truth; this memory is here because he asked for it and because it reverses an older habit.

- When a ticket's audit is clean, the orchestrator commits it. Never print the git commands for him to run instead. Subagents never run state-changing git.
- One commit per ticket, `S<stage>-<n>: <what changed>`.
- Before committing: `git status` and `git diff --staged`. Stage by path only, never `git add -A` or `git add .`. Stop and ask if anything unexpected is in the tree, or a staged file could hold a secret, real personal data, a database dump or uploaded media.
- Never push, pull, fetch-and-merge, amend, rebase, reset, force anything or delete branches.
- After committing: report the hash, what changed, what he should read closely and the plain-English explanation, then carry on to the next ticket in the stage without waiting.
- Stop at the end of each stage (remind him to push, say how many commits are waiting), when a plan changes the spec, schema, a public route or a decision, after two failed audit rounds, or when anything in the tree looks wrong.

**Why:** he wants the stage to keep moving without a hand-off after every ticket, and pushing stays his.

**How to apply:** this replaces the older "stop before the next ticket" and "one ticket per session" habit recorded in earlier memories such as [[stage-1b-approved-plan]]. A parked instruction from him still comes first: see [[parked-owner-visibility-decision]].


---

## File: `ambiguous-reply-is-not-approval.md`

---
name: ambiguous-reply-is-not-approval
description: "When an edit is waiting on Benjamin's explicit OK, an ambiguous message is not that OK; ask again with the question dialog"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3c4fb434-fc34-4131-86b1-fbd4ed81a1a1
  modified: 2026-11-30T00:38:47.373Z
---

When Benjamin has said an edit needs his OK first, do not read approval into an ambiguous reply. Ask again, using the AskUserQuestion dialog, and edit only after an answer that names the thing approved.

**What happened (2026-11-30, S1-9):** the question dialog closed twice without recording answers, and he wrote "Something happened, ask me the questions again". I re-asked in plain text instead; he replied "Do as I said". I took that as a go-ahead for the runbook edits and started them. He rejected every edit and wrote "What are you doing ask me the questions again". The third dialog worked and he answered all four questions in it, including typing names under "Other".

**Why:** he had set an explicit gate ("Needs my OK before you edit"), and he answers through the dialog. My interpretation: "Do as I said" meant "ask again as I told you", not approval.

**How to apply:** if a dialog returns no answers and he asks to be asked again, send the same dialog again (shorter questions, no angle brackets or backslashes in the question text helped, though that may be coincidence). Keep gated edits out of the tree until he answers. Work that he already approved can continue meanwhile. Related: [[stage-1b-approved-plan]].


---

## File: `ask-for-details-before-the-summary.md`

---
name: ask-for-details-before-the-summary
description: "When a paste-ready summary or message for Benjamin needs facts only he has, ask for them first and hand over the finished text; never give him a draft with gaps to fill"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 317f8e9a-1cf6-4264-a58d-d423854c1217
  modified: 2026-12-08T00:50:04.175Z
---

When I write something for Benjamin to paste elsewhere (a summary for his other session, a reply to a dialog) and it needs facts only he can see, I ask for those facts first and give the text once it is complete. I do not hand over a draft with bracketed gaps for him to fill in.

**Why:** on 2026-12-08, after guiding him through the runbook's phone test, I gave him a summary for the other session with four gaps marked in brackets (Android version, a setting's state, the paired-devices list, his decision) and asked for the details in the same message. He said: "Next time, tell me to fill in the details BEFORE you give me the summary." A draft with gaps makes him edit my text by hand.

**How to apply:** before writing the paste-ready text, list what is missing as short questions and stop there. Write the text only after he answers, with nothing left in brackets. My interpretation: the same holds for any deliverable he passes on, not only summaries. Related: [[ambiguous-reply-is-not-approval]].


---

## File: `long-commands-background-with-log.md`

---
name: long-commands-background-with-log
description: "Run long test commands in the background with output written to a log file outside the tracked tree, then report from the log"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 9b8534d9-da70-4f63-8473-ded55423de8d
  modified: 2026-12-05T23:53:39.301Z
---

Full `pytest` in `backend/` takes about 75 minutes as of 2026-12-06 (Benjamin corrected my "27 to 45 minutes": a run reached 66% in 50 minutes; a later run did 1% in about 45 seconds). Quote that figure, measured from the log's own times, not the older one. A background run can also be stopped by Claude Code when system memory is critically low; do not restart it without his word.

Benjamin's instruction on 2026-11-29: run long commands (the backend `pytest` run takes about 23 minutes) in the background with their output written to a log file outside the tracked tree, such as the session scratchpad, then read the log and report from it.

**Why:** an earlier foreground pytest run lost its result to a tool error and had to be repeated.

**How to apply:** for `pytest` in `backend/`, `npm test` and Gradle, start the command in the background, redirect stdout and stderr to a scratchpad log through `cmd /d /c "... > log 2>&1"` (PowerShell 5.1 mangles native stderr otherwise), and quote counts from the log. One heavy process at a time ([[thinkpad-memory-limits]]).


---

## File: `platform-checkout-shares-port-5432.md`

---
name: platform-checkout-shares-port-5432
description: "A separate checkout of the platform owns 127.0.0.1:5432; CallReady's local database runs on 5433 with its own project, volume and database name"
metadata:
  node_type: memory
  type: project
  originSessionId: 9b8534d9-da70-4f63-8473-ded55423de8d
  modified: 2026-11-29T12:28:11.259Z
---

On Benjamin's ThinkPad there is a standalone checkout of the platform under `C:\Users\mozza\Documents\IT_Captone_Project_KMP\KMP_Prototype\` (Compose project `kmp_prototype`), often with its own Claude session running pytest in it. Its database container is `kmp_prototype-db-1`, bound to `127.0.0.1:5432` (observed 2026-11-29).

**Why:** stopping that container or sharing its server would break or corrupt the other session's test runs. Benjamin's instruction on 2026-11-29: never stop, restart, reconfigure or connect to that container or its databases.

**How to apply:** anything CallReady needs runs on port 5433 with its own Compose project name, its own volume and its own database name. Python processes whose command line contains `IT_Captone_Project_KMP` belong to the other checkout; leave them alone. See also [[thinkpad-memory-limits]].

**Permanent fix, approved by Benjamin on 2026-11-29 and built in S1-8** (commit `1d995be`, decision note C-10; [[stage-1b-approved-plan]]): `backend/docker-compose.yml` gets `${CALLREADY_DB_PORT:-5432}` for the host port and `${CALLREADY_DB_NAME:-kmp}` for `POSTGRES_DB` and the healthcheck. CI does not use that file (it has a service container on 5432), so the defaults only keep the platform's docs true. Benjamin's untracked `backend/.env` then holds:

```
COMPOSE_PROJECT_NAME=callready
CALLREADY_DB_PORT=5433
CALLREADY_DB_NAME=callready
DATABASE_URL=postgres://kmp:kmp@127.0.0.1:5433/callready
```

That gives container `callready-db-1`, volume `callready_kmp_pgdata`, database `callready` and pytest's `test_callready`. A `DATABASE_URL` pointed at 5432 by mistake makes the application's connection fail, because no `callready` database exists there. The protection is narrower for pytest: Django would create `test_callready` on the wrong server through the `postgres` maintenance database, which still leaves the other checkout's `kmp` and `test_kmp` alone. So check the port in `backend/.env` before running the suite.

`backend/.env` with these settings exists since 2026-11-29. Benjamin said that day that no other session was using the other container at that moment; it was still running and holding 5432, and the instruction not to touch it stands.


---

## File: `thinkpad-memory-limits.md`

---
name: thinkpad-memory-limits
description: "The build machine has about 24 GB RAM and runs short when Gradle, Android Studio, the emulator and test suites overlap"
metadata:
  node_type: memory
  type: project
  originSessionId: 5fa84e9f-ef86-408a-9005-9c6b5b0f5931
  modified: 2026-11-29T11:04:40.338Z
---

Benjamin's ThinkPad has 23.6 GB of RAM. On 2026-11-29 available memory fell to about 1 GB with Android Studio, a Gradle daemon (about 3.4 GB), a Kotlin daemon, the Android emulator and Docker running together, and the harness stopped a subagent's background Gradle mutation run for critically low memory.

**Why:** a killed run left a planted mutation in a source file, and verification had to wait for Benjamin to free memory.

**How to apply:** check available memory before heavy work. Run Gradle commands one at a time and reuse the existing daemon; never copy the project to run parallel builds. Tell subagents the same, and tell them not to leave mutation harnesses running in the background. Do not stop Android Studio, the emulator or Docker yourself; ask Benjamin to free memory. See also [[platform-checkout-shares-port-5432]].


---

## File: `stage-1b-approved-plan.md`

---
name: stage-1b-approved-plan
description: "Approved plan for S1-8 to S1-11 (platform adoption), the test-suite baselines measured on 2026-11-29, and Benjamin's rulings"
metadata:
  node_type: memory
  type: project
  originSessionId: 9b8534d9-da70-4f63-8473-ded55423de8d
  modified: 2026-12-02T01:19:56.829Z
---

Stage 1B of CallReady adopts the platform in `backend/`. S1-7 was done on 2026-11-29 (agents moved to the root `.claude/agents/`, both CLAUDE.md files updated, notes C-01 to C-09). Benjamin approved this plan for the rest on 2026-11-29. One ticket per session, no parallel agents, one heavy process at a time ([[thinkpad-memory-limits]]).

**Baselines at commit 82c1e83 (before S1-7, which changed no code):**
- `pytest` in `backend/`: 6104 passed, 0 failed, 0 skipped, 22 min 42 s, dual-role matrix 54/54. Run against database `callready` on port 5433.
- `npm test` in `backend/frontend/`: 1265 passed in 67 files, about 60 s. `npm run lint` and `npm run build` have not been run in this checkout yet.
- `.\gradlew.bat testDebugUnitTest`: 336 passed in 34 suites (use `--rerun` or Gradle reports up-to-date and runs nothing).
- 52 migrations apply from empty; `makemigrations --check` clean.

**State of the remote:** `main` was pushed to `origin` at 22:08 on 2026-11-29 (not by the orchestrator). The Backend workflow is red on 82c1e83 because `.github/workflows/backend.yml` still runs the FastAPI commands. S1-8 fixes it. Benjamin pushes; the orchestrator never does.

**S1-8 is done and verified:** commit `1d995be`, pushed by Benjamin; the Backend workflow was green on it on 2026-11-29 (CI on Linux: 6099 passed, 5 skipped, 25 min; front end 1265). `backend/.env` exists (untracked, no keys) and the container `callready-db-1` holds a migrated empty `callready` database; start it with `docker compose up -d` from `backend/`.

**Two follow-on tickets Benjamin added on 2026-11-29:**
- S1-8b, done, commit `26bad61` (not pushed as of 2026-11-30): the database named `callready` is refused wherever `kmp` is (D-84 guard; one list, `PROTECTED_REASONS` in `backend/scripts/measurement_record.py`). Local baseline is now 6123 passed. Consequences: the backfill commands refuse the local working database, and the hosted database in Stage 3 needs a name other than `callready` or `kmp`.
- S1-8c, done, commit `52801ba` (not pushed as of 2026-11-30): `backend/scripts/snapshot_measurement_db.py` no longer defaults `--container` to `kmp_prototype-db-1` (the other checkout's container). It asks Compose for this checkout's `db` container and refuses unless that container was created from this checkout's `backend/` folder. Local baseline is now 6157 passed. On Linux CI expect a few more skips than the 5 seen before (three Windows-only path cases).

**S1-9 is done (2026-11-30), committed locally, not pushed by the orchestrator.** 606 capstone files removed (recover from `ee5ba12`; note C-11 in `docs/decisions/`), root `.gitignore` allowlist and dump patterns, root README rewritten in UTF-8 with Benjamin's own Credit and Licence wording, and the two runbooks plus the `seed_objective02_tags.py` usage example changed to placeholders (`<this checkout>`, `<port>`) so they cannot act on the other checkout. Suites after it: `pytest` 6157 passed, `npm test` 1265 in 67 files; Android untouched. Still never follow those runbooks on this machine without setting the placeholders. C-10's "Still open" section now lists three leftovers the audit found, with no ticket yet: `backend/README.md` "One database, one provider" step 2 still gives a port 5432 address; the measurement runbook's shared `C:\kmp-measurement\<date>` folder; the alpha runbook's `docker compose up -d` with no folder named.

The plan as it was approved:

**S1-8 (orchestrator, config only; then `requirements-auditor`):**
- Move `backend/.github/workflows/ci.yml` to `.github/workflows/backend.yml`, replacing the FastAPI file. Path edits only: `working-directory: backend` and `backend/frontend`, `python-version-file: backend/.python-version`, cache paths `backend/requirements.txt` and `backend/frontend/package-lock.json`; copy the `backend/**` path filter, `workflow_dispatch`, `permissions: contents: read` and the concurrency block from `android.yml`. Service container, env, action versions and commands unchanged.
- Port fix in `backend/docker-compose.yml`, see [[platform-checkout-shares-port-5432]]. Note C-10 records it.
- Check: database up on 5433, `migrate` from empty, `makemigrations --check --dry-run`, `pytest` (6104), then `npm ci`, lint, build, `npm test` (1265). After Benjamin pushes, `gh run list` shows Backend green.

**S1-9 (orchestrator: deletions, docs, config; then `requirements-auditor`):** rule is "measurement inputs stay, outputs and demonstration records go".
- Remove: `backend/corpus/objective-02/runs/`, `objective-04/runs/`, `objective-05/runs/`, `objective-06/runs/` (594 files); `backend/corpus/demo/screening-2026-11-01.json` and `backend/corpus/demo/screening-2026-11-15-anthropic/`; `backend/docs/demonstration-script.md`, `stage-5-item-8-walk.md`, `stage-5-anthropic-alpha-walk.md`, `two-week-plan.md`, `recording-transcription-trial.md`; `backend/docs/schema-diagram/kmp-schema-v2-update.docx` and `schema-changes-since-nov5.md`. Drop the one pointer to the demonstration script from `backend/README.md`.
- Keep (Benjamin's ruling): `stage-5-clause-audit.md`, `stage-5-front-end-clauses.md`, `stage-5-item-9a.md`, `usability-findings.md`. Also keep everything tests or scripts read: all of `backend/scripts/`, `backend/tests/load/`, every corpus file outside `runs/`, `alpha-deployment.md`, `measurement-runbook.md`, `M6-BUILD-PROMPT.md`, `stage-4-*.md`, the `.puml` and `.png` schema diagrams.
- `.gitignore` (root file): keep `*.pdf`, `*.doc`, `*.docx` blocked and add `*.xlsx`, `*.xls` (Benjamin's ruling); allowlist by extension only in `backend/apps/ingestion/tests/fixtures/`, `backend/corpus/objective-02/documents/`, `backend/corpus/objective-02/invalid/`, `backend/corpus/objective-05/dev-documents/`, `backend/corpus/demo/`; add dump patterns (`*.sql`, `*.sql.gz`, `*.dump`, `*.pgdump`, `*.backup`, `*.bak`, `backups/`, `dumps/`). Do not change the literal `outbox/` line in `backend/.gitignore`: a platform test asserts it. Check: `git ls-files -ci --exclude-standard` prints nothing, plus `git check-ignore` probes.
- Root README rewritten for CallReady in UTF-8 (the current file is UTF-16). The team credit and licence wording must come from Benjamin.
- Check: both suites pass with unchanged counts; decision note lists every removed path and the commit to recover it from.

**S1-10 is done (2026-11-30), committed locally:** note C-12 (`docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md`), settled with seven rulings from Benjamin. Sync puts every application on the phone (prep cards for live ones only); cache rows are keyed by the server's id as text; Snapshot and MatchScore tables are removed; an accepted after-call note is deleted from the outbox; the outbox key is a random UUID; "most recent" uses the server's creation time; the caller lookup runs in one read transaction. SPEC CR-06 and section 7 were reworded, ticket S6-4b was added (protect unsent notes from a schema wipe), and root CLAUDE.md's migration rule points to it. S2-1, S2-5, S4-1 and S6-4 must read C-12 first.

**S1-11 is done (2026-11-30), committed locally: Stage 1B is complete.** The audit passed with no must-fix items. Two of its observations were settled by Benjamin the same day and written into both `CLAUDE.md` files and C-09: work is committed straight to `main` (no branches, no pull requests), and `backend/CLAUDE.md` now says eight subagents. Still without a ticket: the root Backend workflow runs only on pushes to `main` and on pull requests, so CI first sees a commit when Benjamin pushes.

**Platform fixes merged on 2026-11-30 (commit `4235168`, local, not pushed by the orchestrator).** Benjamin fixed invariant 2's upsert gap on the platform repository (`halfpelican/AI_Knowledge_Management_Platform`, D-144) and asked for it to be merged. The platform's `main` at `481215c` (38 commits since the import `e9f33e0`) was merged into `backend/` with `git merge -X subtree=backend platform-upstream/main`, no conflicts. The earlier "Stage 2 must not upsert a source" restriction is lifted. Still outside the cascade by Benjamin's decision: `_base_manager`, a hand-built queryset, `loaddata`, a direct `save_base()`, a historical model in a `RunPython` data migration, raw SQL, a direct chunk write. So the S2-6 demo loader must create Documents and Meetings through the model, not `loaddata`, and no data migration may write a source's visibility. New local `pytest` baseline: 6273 passed (dual-role 54/54); `npm test` unchanged at 1265. To take later platform fixes the same way: `git fetch https://github.com/halfpelican/AI_Knowledge_Management_Platform.git "+refs/heads/*:refs/remotes/platform-upstream/*"`, trial-merge in a scratch worktree, run the suite there, then merge on `main` when Benjamin says so.

**Stage 2 so far.** S2-1 is done (2026-12-01, commit `78e33bb`, local): `backend/apps/applications/` models and migration, note C-13 (`docs/decisions/2026-12-01-C-13-applications-data-model.md`) with Benjamin's rulings (owner only; source is the phone's four plus `other`; a per-application sequence number on status events). Local `pytest` baseline is now 6403 passed, dual-role 54/54. C-13's table lists what S2-2, S2-3, S2-5, S2-6 and S4-1 must pick up; one question is open for S2-2's plan to put to Benjamin: whether the server refuses a typed number containing letters (libphonenumber reads them as keypad digits) or only warns. Not yet done and needing Benjamin's OK: a `shared/` line in the root `CLAUDE.md` repo layout. While the full suite runs, subagents must not run pytest (two runs collide on the test database).

S2-2 is done (2026-12-01, commit `f9c1089`, local): nine route-and-method pairs for applications, contacts and status changes, owner only, in `backend/apps/api/application_views.py` and `application_serializers.py`; six more rulings in C-13 (owner only with 404; letters in a typed number refused; a computed `valid` flag; "Hiring Panel" default; size limits 10,000 / 1,000 characters, 50 contacts, 2,000 applications; 200 status events), with a table of what S2-3 to S7-1 pick up. It took three review rounds; Benjamin chose the third after two FAILs. Local `pytest` baseline is now 6741 passed, dual-role 63/63. The letters question is closed. Platform tests that enumerate routes (`test_configuration.py`, `test_source_rows_fail_closed.py`, `test_rbac.py`, `test_throttles.py`) must have every new route registered, or the full suite fails. Example phone numbers with letters must be decoded on a keypad and checked against the fiction allow-list.

S2-3 is done (2026-12-01, commit `2f80cb2`, local): link tables `application_documents` and `application_meetings` (migration `applications 0002`), four link routes, and the rule that Applied needs a linked job ad with extracted text; note C-14 (`docs/decisions/2026-12-01-C-14-snapshot-links.md`) with Benjamin's five rulings. Two review rounds (auditor FAIL then PASS; security no must-fix). Local `pytest` baseline is now 7113 passed, dual-role 67/67. A full run takes about 30 minutes and was once stopped by Claude Code for low memory; do not restart a stopped run without Benjamin's say. C-15 (`docs/decisions/2026-12-01-C-15-owner-only-by-default.md`, commit `eee4d25`) is Benjamin's decision that everything CallReady creates is visible to the owner role only by default, that sharing is explicit, and that new CallReady code checks permissions, never role names; P-14 (hiring-panel access) is parked in the Pro phase.

S2-3b is done (2026-12-01, commit `79f347f`, local): linking a document or meeting narrows it to the owner's role through `backend/apps/applications/links.py`, with a guard that refuses any widening and one role read per link request. Two review rounds, both failed by the auditor (round 2 on one sentence of the C-15 note); Benjamin ruled to commit without a third. Local `pytest` baseline is now 7233 passed, dual-role 67/67; a full run took 42 to 45 minutes that day. By his ruling S2-6's first step makes the linking module's narrowed-visibility parameter keyword-only (C-15's table).

S2-4 is done (2026-12-01, commit `5327a5b`, local): device-token sign-in, self-revoke, device list and revoke; table `device_tokens` (migration `applications 0003`); the platform's `LoginView` now shares one credential decision with the device route (`LoginView.decide_credentials`). C-02 is Settled with Benjamin's nine rulings (password sign-in on the phone; token only on opted-in routes: sync, after-call notes, self-revoke; 90 days unused; 365 days absolute; a password change ends tokens; one shared login function; a refused token leaves the phone's cache; tokens are deleted with their account). `security-reviewer` reviewed the design before the build. Two audit rounds failed on records and wording, and he ruled to commit without a third. Local `pytest` baseline is now 7455 passed, dual-role 70/70. S7-1f (a devices page) was added to the backlog. For Stage 3, C-02 records that a stale session cookie makes the server write an empty session row.

S2-5 is done (2026-12-02, commit `51066fa`, local): `GET /api/sync` in `backend/apps/api/application_sync.py`, token only, owner only, one REPEATABLE READ read-only snapshot, throttle scope `sync` 10/min, no migration. Benjamin's rulings are in C-12 "Addition, S2-5": one response (kept after the size was corrected: about 110 MB of JSON and over 1 GB of memory at the caps, which Stage 3 must measure and limit with one sync in flight per user); sync sends titles of linked documents and meetings; a blank or unknown link kind is tolerated on both routes. Two audit rounds failed on records and wording and he ruled to fix and commit. Local `pytest` baseline is now 7566 passed, dual-role 71/71.

Other sessions use the main folder too (Gemini slice intake S7-1a, S7-1b were committed there). If files under `backend/frontend/` are staged here and not mine, stop and ask; Benjamin may put the folder on hold.

S2-6 is done (2026-12-02, commit `08e8552`, local): management command `load_demo_data --owner <email>` (logic in `backend/apps/applications/demo_data.py`) loads `demo-data/` into an account that shows no sign of use; demo call notes are Meetings; `links.py`'s narrowed parameter is keyword-only, `owner_scope_just_read`. Decisions are in `docs/decisions/2026-11-29-demo-data-format.md` "Addition, S2-6"; C-05 has an addition for S6-4 (a note under 50 words cannot be stored as a Meeting). Audit took three rounds (Benjamin chose a third round this time, not fix-and-commit). At `08e8552`: 7687 tests collected, dual-role 71/71, Android 336. Another session committed S2-3c (`f05c436`) on main during the work.

S2-6b is done (2026-12-02, commit `f4767af`, local): `backend/corpus/`, `backend/tests/load/` (k6), 13 scripts (`server_record.py` among them), the `create_load_test_users` command and 7 test files are removed; 179 test cases removed, 47 re-pointed (a synthetic thread set in `backend/apps/ai/tests/measurement_inputs.py`, the placeholder question set, `demo-data/`), 3 added. Record is C-16 (`docs/decisions/2026-12-02-C-16-capstone-corpus-removed.md`); `08e8552` is the last commit holding the files. Benjamin worded the SPEC, BACKLOG, `backend/CLAUDE.md` section 5 note and README credit himself. `backend/CLAUDE.md` now says no value measured on the removed sets is changed until it can be re-derived. Audit failed three rounds on records and stale comments; he ruled fix and commit. Baseline now: `pytest` in `backend/` 7511 passed, dual-role 71/71; `npm test` 1265 and Android 336 not rerun since.

S2-7 is done (2026-12-02, commit `af0ef9b`, local): the stage audit passed after two documentation fixes (root README status paragraph; the S7-1 BACKLOG line and `.agents/rules/applications-api.md` now point Gemini at C-15's S7-1 row and C-12's S7-1d line). Benjamin ruled C-05 Settled. **Stage 2 is complete.** Registration is still open in code until S3-3 (recorded in C-06).

**How to apply:** Stage 2 ended on 2026-12-02 with three commits waiting for Benjamin to push (`08e8552` S2-6, `f4767af` S2-6b, `af0ef9b` S2-7); the orchestrator stopped there as the rules require. Next is Stage 3, starting with S3-1 (`docs-researcher` prices the hosting choice in C-03), only when Benjamin says to go on. Open items put to him and not answered: `.agents/rules/hiring-panel-boundary.md` line 10 still says registration is closed (his file, disagrees with the README); who builds S7-1f; whether C-16's ask-timeout carry-forward belongs on a BACKLOG line. Reconciling `main` with `origin` is always Benjamin's; the orchestrator never pulls. On two failed audit rounds he has chosen fix-and-commit and also a further round; always ask. Later tickets read C-02, C-12, C-13, C-14 and C-15. Every new CallReady `apps/api` module must be named `application*.py` or the role-name scan's guard test fails; every new route must be registered in the route-enumerating platform tests.

