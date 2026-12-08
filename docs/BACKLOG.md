# CallReady — Backlog (v0.2, platform in backend/)

One ticket per session step. Tick the box, then commit: `S<stage>-<n>: <what changed>`. Push at the end of every stage with CI green.

Backend work also follows `backend/CLAUDE.md`: its invariants, its migration rules, and both of its test suites passing.

## Done

- [x] S1-1 Android and backend scaffolds
- [x] S1-2 Room entities, DAOs and in-memory DAO tests
- [x] S1-3 Phone-number normaliser and caller matcher with unit tests
- [x] S1-4 GitHub Actions for Android and backend

## Stage 1 — finish foundations

- [x] S1-5 Synthetic demo data set in `demo-data/` and a loader (unchanged; finish this in the current session before the pivot)

## Stage 1B — adopt the platform

- [x] S1-6 (Benjamin, by hand) Remove the FastAPI scaffold and import the platform into `backend/` with `git subtree add`. Copy in the v0.2 `docs/SPEC.md`, `docs/BACKLOG.md`, `docs/CLAUDE-CHANGES.md` and the two updated agent files. Agree the licence and README credit with the team in writing
- [x] S1-7 Apply `docs/CLAUDE-CHANGES.md`: update the root `CLAUDE.md`, add the banner to `backend/CLAUDE.md`, move the six platform agents from `backend/.claude/agents/` to the root `.claude/agents/`, set every agent to `model: claude-opus-5-5` and `effort: xhigh`, retire `backend-builder` and `reviewer`, write decision notes C-01 to C-09 in `docs/decisions/`
- [x] S1-8 Move the platform's CI workflow to the root `.github/workflows/` with `backend/` as its working directory, replacing `backend.yml`. Local check: database container up, `migrate`, `pytest`, and `npm test` in `backend/frontend/` all pass from the new location. CI green
- [x] S1-8b Guard the database named `callready` exactly as the platform guards `kmp` (D-84 decision 1, C-10): the measurement scripts and the classify and summarise commands refuse it, with tests
- [x] S1-8c `backend/scripts/snapshot_measurement_db.py` no longer defaults to the container `kmp_prototype-db-1`: it uses this checkout's own Compose database container, or refuses when it cannot tell which that is (C-10's known hazard), with tests and the runbook updated
- [x] S1-9 Remove the capstone measurement corpus and gate-only documents from the working tree (history keeps them), listing what was removed in a decision note. Root README rewritten for CallReady with the team credit. Also fix the paths in `backend/docs/measurement-runbook.md` and `backend/docs/alpha-deployment.md` that name the capstone's own checkout and port 5432, so that following them cannot act on another checkout (C-10, "Still open")
- [x] S1-10 Decision note on the phone's data: the Room schema becomes a read cache plus an outbox, and the server is the source of truth. List which entities change and which stay. No code yet
- [x] S1-11 `requirements-auditor`: confirm nothing the platform's invariants, scripts or tests rely on was removed or broken by the move

## Stage 2 — Applications on the server

- [x] S2-1 CR-01: `backend/apps/applications/` models and migration (Application, Contact, PhoneNumber, StatusEvent), E.164 normalisation on save, matching the phone's status list
- [x] S2-2 CR-01: routes for applications, contacts and status changes; API contract and schema docs updated; tests from both roles
- [x] S2-3 CR-02: link Documents and Meetings to an Application; "Applied" requires the ad text and records the resume and cover letter sent
- [x] S2-3b C-15: linking a Document or Meeting to an Application narrows it to the owner's role, in the same transaction and through the model, so its chunks are re-stamped. A narrowing that takes access away from another role needs `manage_documents` or `manage_meetings`. Unlinking never widens. Tests from both roles that an Employee session cannot see, search, ask about or infer owner-only material; `security-reviewer` review
- [x] S2-3c CR-02: the three per-kind already-linked refusal codes get named constants in `backend/apps/api/application_views.py` (`JOB_AD_ALREADY_LINKED_CODE`, `RESUME_ALREADY_LINKED_CODE`, `COVER_LETTER_ALREADY_LINKED_CODE`), with `KIND_ALREADY_LINKED_CODES` built from them and every value unchanged, so the web app's copies can be held equal to the server's by name (Benjamin's ruling of 2 December 2026). No reply changes. Done before S7-1d is taken into `main`
- [x] S2-4 CR-06: device-token sign-in for the phone (C-02), token list and revoke; `security-reviewer` review
- [x] S2-5 CR-06: one sync route returning every application with its contacts and numbers, and prep-card state for the live ones, for the signed-in user (C-12)
- [x] S2-6 CR-13: synthetic server-side demo corpus (job ads, resumes, call notes) and a loader command
- [x] S2-6b CR-13: remove backend/corpus/ and backend/tests/load/ with the scripts and the management command that only serve them and the tests of those (C-16; history keeps them). Tests of a property CallReady still needs are re-pointed at synthetic inputs, or dropped only where another kept test holds the property, and C-16 names, for each dropped test, the kept test that holds its property, by file and test name. The root .gitignore loses its exceptions for the corpus folders. The README's team credit is corrected in the same commit. Decision note C-16 lists what went, every test removed or re-pointed with the reason, the suite's count before and after on this machine, and the last commit that holds it; C-11 gains a dated pointer to it
- [x] S2-7 `requirements-auditor` on CR-01, CR-02 and the server side of CR-06, and on S2-6b: nothing the platform's invariants, RBAC, scoping or dual-role tests, or C-10's database guards, rely on was removed

## Stage 3 — Hosting

- S3-0 The role "Employee" becomes "Applicant" (Benjamin's ruling of 3 December 2026; plan approved and three further rulings recorded on 5 December 2026). The stored role name, the constant, the API's replies and the web app change, by new migrations; applied migrations are not edited. "Administrator" keeps its name. Test fixture and test function names keep "employee". Done before S3-3 and S3-4a, while every database is local and synthetic. C-18 records the rulings and the migration's design and conditions; S3-0b completes it with what was built
  - [x] S3-0a Server tests stop depending on the role's spelling, with no value changed: an explicit role-to-fixture map where a fixture name is built from the role's name, one helper that maps a frozen migration's role name to today's for the tests that run frozen seed and backfill code against live data, and quoted role literals replaced by the constant. `test-engineer`
  - [x] S3-0b The rename, in one commit. Server: the constant's value, with `APPLICANT_ROLE_NAME` and a temporary `EMPLOYEE_ROLE_NAME` alias; a state-only migration for the role name's choices and a reversible data migration that renames the roles row and rewrites `visible_to_roles` on documents, chunks and meetings in one transaction, with its test; the Applicant role's description becomes "Can keep applications and add, search and ask about documents and calls"; the measurement questions file; living docs and the API contract; C-18. Front end, by Gemini: the role's value, "Everyone (Applicants and Administrators)", the register page, the component sheet's examples, and the role literals in six of its test files. The tests' migration-executor helpers are changed to target one node, since the rename's migration otherwise makes them build a plan Django refuses. `security-reviewer` passed the plan on 5 December 2026 on C-18's five conditions (refuse when the new name is already stored or a chunk disagrees with its source; check again before commit; an exact reverse; the server stopped while it runs; the listed tests), and reviews the result
  - [x] S3-0c `EMPLOYEE_ROLE_NAME` retired from the tests in favour of `APPLICANT_ROLE_NAME`, and the temporary alias removed. `test-engineer`
  - [x] S3-0e Comments and docstrings in the tests that name the role "Employee" as it is today say "Applicant" (Benjamin's ruling of 5 December 2026, which C-18 had left open). Comments and docstrings only, with nothing a test runs changed. These keep the word: fixture names, test function names and test titles; test constants such as `EMPLOYEE_ONLY`; people's names and sample content; quotations of the capstone's requirements; measurement labels and accounts of what happened before the rename; the frozen migrations' name; and the rename's own tests. Server tests by `test-engineer`; front-end tests by Gemini
  - [x] S3-0d Benjamin's own account is an Applicant, not an Administrator (his ruling; design by `security-reviewer`, approved by Benjamin on 5 December 2026, C-19). A new permission, `delete_own_documents`, held by Applicant and Administrator and seeded by its own migration after the rename: the document delete route and `can_delete` allow the uploader, and ownership never gets around the scope's `404`. No tag permission is added: tag edits on a readable document are already open to both roles, and the shared vocabulary stays Administrator-only. An Applicant cannot delete a meeting; S6-4 decides that. Dated notes on C-14's rulings 3 and 5. Tests from both roles and for an Applicant acting on another Applicant's upload. `security-reviewer` on the result. Built after S3-0b and before S3-4a
- [x] S3-1 CR-07: `docs-researcher` prices the hosting choice in C-03 against the managed alternative; decision recorded
- [x] S3-2a CR-07: Linux container for Django with a production WSGI server; Compose file for server, database and HTTPS proxy; settings for hosts, CSRF origins, secure cookies and the proxy count, with a start-up check that refuses an unsafe hosted configuration. Only the proxy's port is published, never Django's own (C-03). The WSGI server's worker count is chosen and recorded with the per-process rate-limit counters in mind (C-13). HTTPS only, from the proxy's own local authority on this machine; the local proxy sends no HSTS header; the authority's key and certificates are never committed. The image holds no demo data; S3-2a confirms what the one-off load command needs, the provider keys and embedding credit included. Run and smoke-checked on this machine (C-21)
- [x] S3-2b CR-06, CR-07: one sync in flight per user and a cap for the whole server, each refused with 429, Retry-After and its own named code, defined as server constants; the whole-server figure is set after the sync reply is measured at the account limits in the container (C-12). On the device sign-in, the self-revoke and sync, the routes that never load the session, a request whose session cookie names no live session writes no session row (C-02), with a test for each. Carries C-21's items for this ticket
- [x] S3-2c The faults C-13 found across the platform: a deeply nested JSON body, an OPTIONS request that returns a view's docstring, and a lone surrogate in a choice field. None answers 500, and OPTIONS discloses no docstring. Also: a NUL byte in a query parameter, path segment, JSON string or header answers no 500 (C-21, S3-5 item 12), and the intermittent socket warning in S3-2a's Waitress test is fixed in the test. Also, from the same search: a Content-Type whose charset cannot be read or is not UTF-8, an Accept header that cannot be read, and a multipart part whose header names an unknown encoding each answer 400. Both headers are refused when longer than 2,048 characters or when a parameter cannot be encoded as UTF-8
- [x] S3-3 CR-07: registration switch (C-06) with tests proving `/api/auth/register` refuses when closed. Carries C-21's items for this ticket
- [x] S3-4a CR-07: deploy runbook in `docs/deployment.md`; the Compose setup run on this machine; create the two accounts, both Benjamin's: an Administrator, then an Applicant whose role is set on the role-management page (C-19; the Administrator account owns no applications, uploads nothing and signs no phone in); a local database and media backup job, with one restore proved. The runbook records how the phone reaches the local server (emulator, USB, home Wi-Fi) and over what transport, and `security-reviewer` looks at a device token crossing home Wi-Fi. The runbook's step that restores a backup onto a server checks first that the server has the same AI provider and embedding model as the instance the backup came from (D-131; S3-6). Not before S3-0b and S3-0d. Where the S3-0 lines say S3-4, they mean this ticket. Carries C-21's items for this ticket
- [x] S3-4d `security-reviewer` checks the local setup: where the database volume, the backups, the media and the keys live; that registration is switched off; that nothing is reachable beyond this machine and Benjamin's home network. Only then may Benjamin load his real resume, job ads and contacts into the local instance. Nothing real goes in the repo. Its place is here, after S3-4a and before go-live, whatever its letter. Carries C-21's items for this ticket
- Go-live. These wait for Benjamin's word; no provider is chosen and nothing is provisioned until then (C-03, "Addition, S3-1"):
  - [ ] S3-4b `docs-researcher`, with current prices: whether a VM smaller than 4 GB is enough once sync is capped at one in flight per user, and what it costs in Sydney or Melbourne; the flat-rate VM's backup and firewall details; whether a private link between the phone and Benjamin's own machine could replace a public server for syncing, and what that would mean for CR-07. Benjamin then chooses. Carries C-21's items for this ticket
  - [ ] S3-4c CR-07: deploy from the runbook to the chosen provider, empty or with the synthetic demo set; backups to storage off the server, with one restore from them proved. No real data yet. The demo set is loaded by the runbook's one-off command, into one of the two accounts and never a further one, and only before S3-6. Carries C-21's items for this ticket
  - [ ] S3-5 `security-reviewer`: full pass on the internet-facing deployment. Must-fix items block real data on the hosted instance. Carries C-21's items for this ticket
  - [ ] S3-6 After go-live, and only once S3-5 reports no must-fix item: the local database and media are restored onto the server from the local backup, unless Benjamin chooses to start empty and load through the web app. That restore is the proof of the local backup. The hosted server must be set up with the same AI provider and embedding model as the local instance the backup came from (D-131), and the restore step checks that before it runs; if they differ, the choice is to re-ingest on the server instead of restoring, and that needs Benjamin's word. Every device token is deleted after the restore (C-02). Nothing real goes in the repo

## Stage 4 — Android tracker and sync

- [x] S4-1 CR-06: adapt the existing Room schema to the cache-and-outbox design in the S1-10 note; update DAO tests
- [ ] S4-2 CR-06: Retrofit client against the API contract, token sign-in screen, encrypted token storage. Release builds trust no local certificate authority. Before the debug build relies on a locally issued certificate, `docs-researcher` confirms certificate transparency on Android 17 (C-21). Carries C-21's items for this ticket
- [ ] S4-3 CR-06: sync on open and on a periodic background job; outbox retry. A sync refused with 429, for either named code, is retried later and is never treated as a sign-out (C-12)
- [ ] S4-4 CR-01: applications list and detail screens (read-only is enough for v0.1; editing happens on the web app)
- [ ] S4-5 Demo mode on the phone from the S1-5 demo data

## Stage 5 — Caller alert

- [x] S5-1 CR-03: `docs-researcher` answers the verification items in SPEC section 6
- [ ] S5-2 CR-03: role request flow, explanation screen, notification permission
- [ ] S5-3 CR-03: `CallScreeningService`: allow first, local lookup with the existing matcher, notification for the four cases
- [ ] S5-4 CR-03: emulator tests with simulated calls, then the real phone with mobile data and Wi-Fi off, with a saved, an unknown and a withheld number
- [ ] S5-5 CR-03: "Not a job call" action. `security-reviewer` confirms no network on the call path

## Stage 6 — Prep cards and call capture

- [ ] S6-1 CR-04: prep-card operation on the provider interface (C-04): schema, prompt, stub-provider tests, provider contract doc updated
- [ ] S6-2 CR-04: generate and fetch routes; stored per application; included in sync
- [ ] S6-3 CR-04: Android prep-card screen, full and compact layouts; notification deep link
- [ ] S6-4 CR-05: after-call form, outbox, call record created as a Meeting on the application (C-05)
- [ ] S6-4b Before the after-call form is used on the real phone, a schema change must not wipe unsent notes in the outbox: a tested Room migration for the outbox table, or the destructive fallback turned off (C-12)
- [ ] S6-5 Tune the prep-card prompt on three real ads on the hosted instance; record before and after

## Stage 7 — Web app and ship

- S7-1 CR-08: applications list and detail pages in React, with front-end tests; navigation and wording changed to CallReady's. Built as four slices, S7-1a to S7-1d, by Gemini in Antigravity, ahead of their place in this order (`CLAUDE.md`, "Gemini builds the front end"). The S7-1 rows in C-13, C-14 and C-15, and the S7-1d line in C-12's "Addition, S2-5", apply to them
  - [x] S7-1a CR-08: navigation and wording changed to CallReady's, from a wording table Benjamin approves; front-end tests updated
  - [x] S7-1b CR-08: applications list page, with creating an application; front-end tests
  - [x] S7-1c CR-08: application detail page: editing fields, changing status with its history, contacts and phone numbers, deleting; front-end tests
  - [x] S7-1d CR-08, CR-02: linking documents and meetings to an application and marking it Applied, in the web app; front-end tests. Not started before S2-3 is committed
  - [x] S7-1e CR-08: the server's own wording, built by `django-backend`, not by Gemini. (1) The password-reset email names CallReady instead of the Organisational Knowledge Platform (`PLATFORM_NAME` in `backend/apps/accounts/password_reset.py`), with its test and the API contract updated where they quote the text. (2) The no-answer message no longer says "knowledge base" (`NO_ANSWER_MESSAGE` in `backend/apps/core/constants.py`), in words Benjamin approves first. The front-end suite holds the front end's copy (`TEXT.noAnswerFallback`) equal to it, so Gemini makes that one-line change in its folder and the orchestrator takes both into `main` in one commit. Done with or after S7-1a, so the web app, the email and the message agree
  - [x] S7-1f CR-06: a devices page in the web app that lists the account's signed-in devices and revokes one, against `GET /api/devices` and `DELETE /api/devices/{id}` (C-02). Until it is built, changing the password ends every device token. Built by Gemini, after S7-1d (Benjamin's ruling of 2 December 2026; `CLAUDE.md`, "Gemini builds the front end")
  - [x] S7-1g CR-07: the web app's half of the registration switch (C-06, S3-3). While the server has registration closed, the register page says so and offers no form, and the three links to it (navigation, home page, sign-in page) are not shown. The page reads the server's `registration_closed` code, never its sentence. It learns that registration is closed from the `registration_open` field of `GET /api/auth/lockout-policy`. Front-end tests. Built by `react-frontend`, after S3-3 and before S3-4c
- [ ] S7-2 Run the SPEC section 9 checklist on the real phone; fix what fails
- [ ] S7-3 `requirements-auditor` and `security-reviewer` final pass
- [ ] S7-4 README: the story, a screenshot of the alert, architecture diagram, how to run the demo. Tag `v0.1`, record a 60 to 90 second demo

## Pro phase — one ticket per session

- [ ] P-1 CR-09: ask scoped to one application
- [ ] P-2 CR-10: skill match from stored embeddings, skill-gap list
- [ ] P-3 CR-10: TF-IDF baseline and comparison notebook
- [ ] P-4 CR-11: status timeline view (web, then phone)
- [ ] P-5 CR-11: follow-up reminders
- [ ] P-6 CR-11: tags and custom fields for applications in the web app
- [ ] P-7 CR-12: analytics on the dashboard, with sample-size warnings
- [ ] P-8 CR-05: call summaries and action items surfaced on the phone
- [ ] P-9 CR-14: cover-letter draft and job summary
- [ ] P-10 CR-14: LinkedIn headline and summary
- [ ] P-11 Knowledge-gap log renamed and surfaced as "what to prepare"
- [ ] P-12 Hosting upgrade to Cloud Run + Cloud SQL + object storage, if wanted for the portfolio
- [ ] P-13 Add CallReady to resume, LinkedIn and Seek profile
- [ ] P-14 (v2): Hiring-panel access. Per-employer role, expiring invitations, a published subset of documents, grounded Q&A over that subset only, and a log of panel questions visible to the applicant. Needs a `security-reviewer` design pass before any build. Not to be built now (C-15). The design pass reopens C-14's ruling 5, which holds only while the applicant holds every account that can sign in and only one account owns applications (C-14's note of 5 December 2026, C-19). Hiring-panel accounts must never be able to own an application or change the visibility of the applicant's documents. The design also settles what an uploader's delete does to another owner's application that links the document: today it removes that link too (C-19, item 12's note). The role is to be named "Recruiter" (Benjamin's ruling, recorded 5 December 2026); it is not seeded before this ticket's design pass, because a third name in `ROLE_NAMES` would at once be stamped on new uploads and be assignable. The default name of an application's contact stays "Hiring Panel"
