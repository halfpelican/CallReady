# C-18: the role "Employee" becomes "Applicant"

Date: 2026-12-05
Decided by: Benjamin (rulings of 3 December 2026; plan approved 5 December 2026)
Status: Decided. S3-0a built (`90d941d`). S3-0b built on 5 December 2026, its server half by `django-backend` and its front-end half by Gemini, for one commit ("Built and measured, S3-0b", below). S3-0c built on 5 December 2026 by `test-engineer` ("Built, S3-0c", at the end). S3-0e, added that day, built that day, its server half by `test-engineer` and its front-end half by Gemini ("Built, S3-0e", at the end). (Until S3-0b this line said S3-0a was being built and S3-0b was not; until S3-0c it said S3-0c was not built; until S3-0e it said S3-0e was not built.)
Affects: CR-01, CR-06, CR-07; S3-0a, S3-0b, S3-0c, S3-0e, S3-3, S3-4, P-14; `ROLE_NAMES` and `EFFECTIVE_ROLES` in `backend/apps/core/constants.py`; the `roles` table and the `visible_to_roles` columns of `documents`, `content_chunks` and `meetings`; two new migrations; the API's role values; the front end's `ROLES`; C-15's line "No role is renamed", which this replaces; C-17's note that `GET /api/roles` returns the description "Can view and search the knowledge base", which `applications 0004` replaces where it is unedited

## Decision

1. **There is no "Employee" role. Its equivalent is "Applicant".** The stored role name changes, with the constant, the API's replies, the web app's text and the living documents. It is a real rename, not a label: a label map in the web app would leave the API and the stored data saying "Employee", and would be role-name logic in the client, which C-15 rules out.
2. **"Administrator" keeps its name.**
3. **The third role, when P-14 is built, is named "Recruiter". It is not seeded now.** Role names live in one list, `ROLE_NAMES`, that the whole server reads. A third name there would at once be stamped on new uploads by default, be assignable by an Administrator, and let its holder own applications and sign a phone in. P-14 forbids the last of those and needs its security design pass first (C-15).
4. **The default name of an application's contact stays "Hiring Panel"** (`DEFAULT_CONTACT_NAME`). It is a contact's name, not a role, and no code compares the two.
5. **Test fixture names and test function names keep "employee"** (`employee`, `employee_client`, `employee_role`, "Erin Employee"). Renaming them would touch about 3,200 lines in 141 files and break test names that decision records cite.

## What changes and what is left

- **Changes:** the stored value; the constant, as `APPLICANT_ROLE_NAME` with a temporary `EMPLOYEE_ROLE_NAME` alias that S3-0c removes; API replies; user-facing text; the front end's role value; the Applicant role's description, which becomes "Can keep applications and add, search and ask about documents and calls"; the role values in `backend/scripts/citation_questions.json`; living documents, the API contract and the agent files.
- **Left as written:** applied migrations, which are never edited and keep the literal "Employee"; `backend/docs/decisions.md`; dated notes in this folder; ticked backlog lines; quotations of the capstone's requirements; the word "employee" as English in test content, such as "Employee Leave Policy"; old lines of the role-change audit log, which name the same role "Employee".
  - *Added with S3-0b, 5 December 2026, from searches of the tree on that day.* Each item says how it was found.
  - **The capstone's records, kept as history.** A case-sensitive search for the word "Employee" or "Employees" in every `.md`, `.txt`, `.json`, `.ps1`, `.yml`, `.toml`, `.cfg` and `.ini` file of the repository, outside `node_modules`, `.venv` and `.git`, finds these files, besides the ones S3-0b changed, `backend/docs/decisions.md`, this folder's dated notes, `docs/BACKLOG.md` (the ticked S2-3b line and the S3-0 line), `backend/CLAUDE.md` (its correction dated 25 September 2026 and its C-18 line) and a test fixture's text (`backend/apps/ingestion/tests/fixtures/sample.txt`). The count of matching lines is in brackets: `backend/M6-BUILD-PROMPT.md` (8); and in `backend/docs/`: `stage-4-clause-audit.md` (2), `stage-4-open-items.md` (2), `stage-5-clause-audit.md` (9), `stage-5-front-end-clauses.md` (11), `stage-5-item-9a.md` (9), `usability-findings.md` (1), `measurement-runbook.md` (9) and `alpha-deployment.md` (4). `flm-baseline.md`'s one match is a document's title, "the Employee Handbook", not the role. Tests read two of these files by path (others are only named in tests' comments), `alpha-deployment.md` (`apps/api/tests/test_request_body_bound.py`, `apps/meetings/tests/test_summary_commands.py`, `apps/retrieval/tests/test_knowledge_gap_schedule.py`) and `measurement-runbook.md` (`test_request_body_bound.py`).
  - **Two steps of `backend/docs/alpha-deployment.md` are unsafe for this rename** and are not to be followed for it. Its "Redeploying" steps stop the server but not the two scheduled tasks (the knowledge-gap aggregation and the meeting-summary retry), which condition 4 requires stopped. Its "Building it again after FR-10's department list" runs `migrate documents 0014` and then `migrate` with the server up, which now reverses the rename and applies it again while the server runs. `backend/README.md`'s "After a pull" carries the warning instead.
  - **The prose around the test fixtures and test functions, in the tests.** Decision 5 keeps fixture and function names, and the docstrings and comments around them are left with them, to be looked at in S3-0c. [5 December 2026, after S3-0c: S3-0c left them as they were. Benjamin then ruled that the comments and docstrings among them are rewritten to say "Applicant", which is ticket S3-0e; the counts below are of the tree before that ticket.] Counted on 5 December 2026, lines naming the role or the word with a case-sensitive `\bEmployee`:
    - *Server tests,* every `.py` file under a `tests` folder in `backend/apps/` (which includes `apps/api/tests/dual_role_matrix.py`, 2 lines) and `backend/conftest.py` (3 lines): 421 lines in 113 files. Read with Python's own parser: 320 lines inside docstrings, 67 inside comments, and 34 in other strings. Those 34 are content or names: a fixture user's name, "Erin Employee"; a document titled "Employee handbook"; texts such as "Employees may request annual leave"; addresses such as "Employee@Example.com" in the email-case tests; and the old name pinned on purpose in `test_migration_0004_role_rename.py`.
    - *Front-end tests,* every `.js` and `.jsx` file under `backend/frontend/tests/`: 85 lines in 39 files. 41 give a fixture user's name, "Erin Employee"; 26 are comments; 10 are test titles written out as text, such as `accessDenied.test.jsx`'s "offers an Employee no Role management link"; and 8 are content, such as "Employees may request annual leave" and the title "Employee Leave Policy 2026".
  - **The header comments of three applied migrations, which are now incomplete and cannot be edited.** `applications 0001_initial` says `migrate applications zero` "drops the four and nothing else", `applications 0002_snapshot_links` says `migrate applications 0001` "drops the two and nothing else", and `applications 0003_device_tokens` says `migrate applications 0002` "drops it and nothing else". Each of those moves now also reverses the rename first, since `applications 0004` depends on 0003. The first is the command someone removing CallReady's tables would run. `backend/README.md`'s "After a pull" names every move that reverses it.
  - **In the server's production modules,** the lines that keep the word, listed under "What was built", below.

## The tickets

- **S3-0a:** the tests stop depending on the role's spelling. No value changes.
- **S3-0b:** the rename, in one commit, server and front end together, so that no commit on `main` has the two disagreeing.
- **S3-0c:** `EMPLOYEE_ROLE_NAME` retired from the tests and the alias removed.
- **S3-0e,** added on 5 December 2026 by Benjamin's ruling: comments and docstrings in the tests that name the role "Employee" as it is today say "Applicant". It changes nothing a test runs, and it has no place in the order below.
- **Order:** all three before S3-3 and S3-4. S3-3 writes tests that name the default role, and S3-4 creates the first hosted accounts. No hosted database exists, so the rename only ever runs over local, synthetic data.

## The migration, as designed

`security-reviewer` passed this design on 5 December 2026, on the conditions below. It read the code and simulated the migration order; nothing was run against a database.

- **Two migrations.** `accounts 0013` changes migration state only: the choices on the role name. `applications 0004` does the data work in one reversible `RunPython`, in one transaction. It depends on `applications 0003`, `accounts 0013`, `documents 0015_departments` and `meetings 0002_visible_to_roles`.
- **Why `documents 0015` and not an earlier migration.** `documents 0011` and `0015` hold the literal "Employee". Depending on 0015 guarantees the rename runs after them on a fresh database, and that any roll-back below 0015 rolls the rename back first, so that frozen code never runs over renamed data. It leaves the platform's pinned migration order unchanged apart from the one new `accounts` line.
- **A single `accounts` migration was rejected.** Reversed on a populated database, it could not see the document models, so it would rename the role back and leave every list saying "Applicant".
- **What the forward step does.** It renames the `roles` row in place, keeping its id; rewrites the row's description only where it still equals the seed's text; and replaces the old name with the new, element by element, in `visible_to_roles` on `documents`, `meetings` and `content_chunks`. Summary passages are `content_chunks` rows, so they are covered. Element-wise replacement keeps order and length, so a chunk equal to its source stays equal.
- **This is the first write to `visible_to_roles` outside the cascade** that keeps a source and its chunks in step (invariant 2). The migration therefore writes the chunks itself, and `backend/CLAUDE.md`'s sentence that nothing in the repository writes that column outside the cascade gains a dated line with S3-0b.
- **Every name in the migration is a frozen literal,** as the seed migrations' are. Nothing is imported from the constants.

### Conditions of the pass

1. **Refuse before writing anything** if: `roles` does not hold "Employee" without "Applicant"; any row of the three tables already carries "Applicant"; or any chunk whose source exists differs from its source's list. The second is the one way the rename could widen access, because nobody reads the name "Applicant" today. The third stops a fault that already exists being carried forward unseen. A refusal's message gives counts only.
2. **Check again after the writes, before commit:** no row holds "Employee"; `roles` holds exactly the new pair; still no chunk differs from its source.
3. **The reverse is the exact inverse,** with the same refusals, names swapped.
4. **The server is stopped while it runs,** with both scheduled tasks. Old code left running would write the old name into new rows and strand them, and two routes would answer 500. The migration should take a table lock first, so writers in flight finish before it starts.
5. **Its test proves:** the row renamed in place with its permissions untouched; both description branches; a list holding the old name twice; Administrator-only rows untouched; meetings and summary passages included; each refusal writing nothing; forward then reverse restoring the start exactly, through the migration executor; that every role reads the same rows before and after; that an Applicant session and an Administrator session list, search and ask over the same ids; the migration order; and that `makemigrations --check` is clean.

## What it does not change

- **Who reads what.** `EFFECTIVE_ROLES` is built from the constants, so an Administrator still reads everything marked for the renamed role. Once code and database agree, every role reads exactly what it read before.
- **Sessions and device tokens.** The role is read again on every request and no role name is stored with either, so nobody is signed out.
- **C-14 and C-15's rules.** A link still narrows a document or meeting to the owner's role. C-15's line "No role is renamed" is replaced by this note; nothing else in C-15 moves.

## What follows from it

Benjamin also ruled that his own account is to be an Applicant, with the right to delete documents it uploaded. That is C-19 and ticket S3-0d, and it is built after the rename.

## Built and measured, S3-0b (5 December 2026)

The server half was built by `django-backend` and the front-end half by Gemini, for one commit. The headings below say which half each part is. Nothing here was run against the development database `callready`; Benjamin migrates that himself with the server and both scheduled tasks stopped (condition 4, and `backend/README.md`'s "After a pull").

### What was built: the server

- **The constant.** `ROLE_NAMES = ("Applicant", "Administrator")`, with `APPLICANT_ROLE_NAME` and the temporary alias `EMPLOYEE_ROLE_NAME = APPLICANT_ROLE_NAME`, commented as S3-0c's to remove. `EFFECTIVE_ROLES` reads Applicant → Applicant, Administrator → Administrator and Applicant. In production code, `APPLICANT_ROLE_NAME` is used by `apps/accounts/models.py`'s registration default and by `scripts/citation_harness.py`, and the alias by nothing.
- **The words in the server's production modules.** Every comment and docstring in `backend/apps/`, `backend/config/` and `backend/scripts/` that describes current behaviour says "Applicant". A case-sensitive search for `Employee` or `employee` in their Python files, tests and migrations excluded, finds 33 lines that keep the word, each for one of these reasons (line numbers as of 5 December 2026):
  - *history or a measurement* (15): `apps/ai/prompting.py` 393, a review's measured run; `apps/api/serializers.py` 145 and `apps/api/views.py` 1269 and 1272, the Stage 3 audit's finding 4; `apps/core/constants.py` 181, 322 and 328, runs and medians measured on the capstone corpus; `apps/core/visibility.py` 17, the Stage 4 defect; `apps/documents/classification.py` 269, 270 and 1116, the security reviews' findings; `apps/retrieval/gaps.py` 33, D-112's HTTP check; `apps/retrieval/scoping.py` 44 and 46, what that docstring said until 5 October 2026; `scripts/citation_harness.py` 426, the harness before D-66;
  - *a quotation* (2): `apps/accounts/models.py` 73, FR-01's "defaults to Employee on registration"; `apps/core/constants.py` 786, the proposal's role model, "Employee <|-- Admin";
  - *a document's title* (1): `apps/retrieval/search.py` 76, "Employee Handbook";
  - *the rename itself* (11): `apps/core/constants.py` 774 and 776; `apps/core/visibility.py` 177 and 178; `apps/retrieval/scoping.py` 39; `scripts/citation_harness.py` 215; `scripts/question_set.py` 16 and 19; `scripts/thread_set.py` 11, 14 and 67;
  - *an identifier* (4): `scripts/thread_set.py` 227, 228, 231 and 236, a local variable named `employee` that holds the second role name passed in.
  - `scripts/citation_questions.json` keeps the word twice, as content: the corpus's "Employee Handbook" and a question about "new employees".
- **`accounts 0013_role_name_choices`.** The `AlterField` for the choices, state only. `sqlmigrate accounts 0013` prints `(no-op)` forwards and backwards, and `makemigrations --check --dry-run` reports "No changes detected" for every app.
- **`applications 0004_rename_employee_to_applicant`.** One `RunPython`, atomic by default, with the four dependencies above. Forward: `LOCK TABLE roles, documents, meetings, content_chunks IN SHARE ROW EXCLUSIVE MODE`; the three refusals; the `roles` row renamed in place; its description rewritten only where it equals accounts 0002's; `array_replace` on the three tables, each filtered to rows containing the old name; the three checks. A refusal or a failed check raises `RoleRenameRefused` with counts and role names only, and names `restamp_chunks` or `manage.py reindex` for a chunk that differs from its source. Reverse: the same function with the names and the descriptions swapped. Every name is a frozen literal, and it imports only `django.db`; a test reads its imports to hold that.
- **The cast, measured.** On PostgreSQL 16 in `callready-db-1`, with a temporary table of `varchar(32)[]`, and again through the migration under Django's client-side binding: `array_replace(visible_to_roles, %s, %s)` resolves with the values untyped and with them typed `text`, returns `character varying[]`, and is written back into the column with **no cast**. `%s = ANY(visible_to_roles)` needs none either. Only `@>` would (`character varying[] @> text[]` has no operator), so the migration does not use it. The design's "with the casts the columns need" comes to none.
- **The tests' map and helpers.** `RENAMED_SINCE_FROZEN` in `apps/core/tests/frozen_role_names.py` is filled from the migration's own `RENAMED_FROM` and `RENAMED_TO`. The fourteen copies of the executor helper in the documents and accounts migration tests (eight and six) became one, `apps/core/tests/migration_executor.py::migrate_app_to`: the node alone is the target unless it is a leaf of its app. It returns the historical registry for what is applied, not for "every other app at its leaf", which between leaves is no longer what the database holds. It asserts that it runs inside the test's transaction, so a test marked `transaction=True` cannot commit a half-applied rename into the test database. Every executor test that moves `accounts` below 0013 or `documents` below 0015 now runs the rename's reverse; none writes a chunk.
- **Every file the server half changed,** 44 in all:
  - *new* (4): `apps/accounts/migrations/0013_role_name_choices.py`, `apps/applications/migrations/0004_rename_employee_to_applicant.py`, `apps/applications/tests/test_migration_0004_role_rename.py`, `apps/core/tests/migration_executor.py`;
  - *production code* (3): `apps/accounts/models.py`, `apps/core/constants.py` and `scripts/citation_harness.py`;
  - *production comments and docstrings only* (10): `apps/api/application_views.py`, `apps/api/serializers.py`, `apps/api/views.py`, `apps/applications/links.py`, `apps/core/visibility.py` (with a dated paragraph naming this migration as the first write to `visible_to_roles` outside the cascade in application code or a migration, since a test already writes a chunk's list directly), `apps/documents/classification.py`, `apps/retrieval/scoping.py`, `apps/retrieval/search.py`, `scripts/question_set.py` and `scripts/thread_set.py`;
  - *data* (1): `scripts/citation_questions.json`, its 42 role values and one sentence that said "asked as Employee";
  - *tests* (19): in `apps/core/tests/`, `frozen_role_names.py`, `test_constants.py`, `test_role_spelling.py`, `test_schema.py` (the one `SECTION_5_PLAN` line) and `test_visibility_cascade.py` (two docstrings); the documents migration tests for 0008, 0009, 0010, 0011, 0012 (proposed tags), 0013, 0015 and 0016; and the accounts tests `test_manage_meetings_seed.py`, `test_manage_tags_seed.py`, `test_release_account_locks_seed.py`, `test_review_knowledge_gaps_seed.py`, `test_user_picture_migration.py` and `test_view_knowledge_map_seed.py`;
  - *documents* (7): `backend/README.md`; in `backend/docs/`, `api-contract.md` (a dated note and 37 lines), `schema-v1.md` and `accessibility.md` (with a dated note; its token and key names kept); and in this folder, C-15's and C-17's dated pointers and this note.

### What was built: the front end

In `backend/frontend/`, what the web app shows and what its tests check:

- `src/constants.js`: `ROLES.employee` is now "Applicant", and `TEXT.visibilityEveryone` is "Everyone (Applicants and Administrators)".
- `src/pages/Register.jsx`: "New accounts start with the Applicant role. An Administrator can change it later."
- `src/components/ComponentSheet.jsx`: its example strings, the role-change dialog's sentence ("… currently has the Applicant role …") and the two role selects' option and default values.
- `src/components/contrastPairs.js`: the contrast row's label, "Profile role badge: Applicant".
- Six test files, at the eight places that wrote the role's name. Six are quoted "Employee" values: in the `visible_to_roles` of five fixtures, each beside a quoted "Administrator" (`documentClassification.test.jsx`, `documentRepository.test.jsx` twice, `documentSummary.test.jsx`, `statusBadges.test.jsx`), and in the `role` of `register.test.jsx`'s 201 reply. Two are assertions of rendered text: `documentRepository.test.jsx`'s "Visible to" value and `roleManagement.test.jsx`'s dialog heading. All eight are now taken from `ROLES`.
- Front-end test titles built from a `ROLES` value changed with it. For example, `profileCard.test.jsx` about line 69, `it.each(BOTH_ROLES)('as an $role, …')`, now reads "as an Applicant, …".
- Comments in the source that said what the code does today with the role's old name: fifteen lines in twelve files now say "Applicant", with no code changed. They are `src/api/users.js` (three lines), `src/auth/RequireRole.jsx`, `src/components/ComponentSheet.jsx`, `src/components/contrastPairs.js`, `src/constants.js`, `src/pages/Dashboard.jsx`, `src/pages/Meetings.jsx` (two lines), `src/pages/Profile.css`, `src/pages/RoleManagement.jsx`, `src/pages/Upload.jsx`, `src/styles/tokens.css` and `src/utils/visibility.js`. Three comments in the source keep the word: the quotations of FR-02 in `src/constants.js` and `src/pages/Login.jsx`, and a past-tense account of an earlier defect in `src/pages/Upload.jsx`. Comments in the front end's tests were not changed; they are counted under "Left as written", above.
- Kept as they were: the key `ROLES.employee`; the CSS class `profile-role--employee` and the token `--color-role-employee-surface`; people's names in fixtures and on the component sheet ("Erin Employee"); and sample content, such as "Leave is approved by the employee’s manager.".

### What the orchestrator changed, on Benjamin's word

- `backend/CLAUDE.md`: the dated line under invariant 2's D-144 note, in the words Benjamin approved on 5 December 2026; and one word in the definition of done, which now says the server side is tested from both an Applicant and an Administrator session. Its correction dated 25 September 2026 keeps "Employee".
- `.claude/agents/django-backend.md` (three occurrences, in two places), `.claude/agents/security-reviewer.md` and `.claude/agents/test-engineer.md` (one each): the word "Employee" became "Applicant" where the file names the role as it is today.
- `docs/BACKLOG.md`: the S3-0b line's wording, and its tick.

### The plan order, confirmed

A script that parses the migration graph with no database, and `showmigrations --plan` on the throwaway database: on a clean start `applications 0004` runs 37th of the project's 42, after `documents 0011` (28th), `documents 0015` (33rd), `accounts 0013` (14th) and `meetings 0002` (17th), and just before `documents 0016`. The pinned apps' plan, compared line by line with `HEAD`'s, differs only by `accounts 0013`, right after `accounts 0012`, which is the one line added to `SECTION_5_PLAN`. The rename's highest ancestor in each app, read from the same graph, says which moves reverse it: `applications` below 0004, `accounts` below 0013, `documents` below 0015, `meetings` below 0002, and `retrieval` or `core` to zero. A test moves `documents` and `accounts` below theirs and back to show it on data.

### The test

`backend/apps/applications/tests/test_migration_0004_role_rename.py`, 31 collected test ids from 13 test functions, six of which run more than once, through `parametrize` or the two-role `session_client` fixture, all through `MigrationExecutor` where the database moves:

- forward then reverse then forward on a corpus whose lists name the base role alone, beside the Administrator in both orders, twice, only the Administrator, and nothing; meetings with transcript chunks and summary passages; and chunks whose source is gone. The row keeps its id, its two permission codes and its users; every list is renamed element by element with order and length kept; Administrator-only rows and the empty list are untouched; counts are unchanged; the reverse restores the start exactly, descriptions included;
- the edited-description branch, both ways;
- each refusal in each table and each direction (7 × 2), each writing nothing, recording nothing, its message carrying the expected count and no title, text or identifier, and the step running once the condition is put right; the check after the writes rolling them back, both ways, reached by a third row in `roles`, which passes every refusal;
- every role reading the same documents, meetings and chunks, "before" by the mapping as `documents 0015` froze it and "after" by the live `scoped_documents`, `scoped_meetings` and `scoped_chunks`;
- an Applicant session and an Administrator session listing documents and meetings, searching, and asking on a stub provider, each over exactly the ids its role read before the rename;
- the dependencies, the clean-start order, and a move to `documents 0014` or `accounts 0012` reversing it and the leaf applying it again;
- after the rename: an upload naming no visibility is stamped `["Applicant", "Administrator"]`, chunks included; an upload whose list leaves out the uploader's own role is `403` from each role; a link from an Applicant session narrows a document, a meeting and their chunks to `["Applicant"]` with neither delete permission;
- `makemigrations --check` clean.

Six deliberate faults were put into the migration one at a time, and none survived. Five failed a test by name: the description rewritten unconditionally, the chunks left out, the chunk refusal removed, the whole list replaced instead of the element, and the new-name refusal removed. The sixth, the role row given a new id, stopped the test database from being created, since `role_permissions` still pointed at the old one.

### The throwaway database

`callready_s3_0b_rename_scratch` on `callready-db-1`: migrated by `HEAD`'s code, the demo set loaded by `HEAD`'s loader (stub provider, no network) into a fresh synthetic account, then the working tree's forward, `migrate accounts 0012` (which unapplied the rename and then 0013), and forward again. Then dropped.

| State | Base role, description | Documents / meetings / chunks carrying the old name | carrying the new name | Chunks differing from source | Role ids |
|---|---|---|---|---|---|
| Loaded under `HEAD` | Employee, the seed's | 6 / 6 / 12 | 0 / 0 / 0 | 0 | — |
| After the forward | Applicant, the new text | 0 / 0 / 0 | 6 / 6 / 12 | 0 | unchanged |
| After the reverse | Employee, the seed's | 6 / 6 / 12 | 0 / 0 / 0 | 0 | unchanged |
| After the forward again | Applicant, the new text | 0 / 0 / 0 | 6 / 6 / 12 | 0 | unchanged |

In every state: 1 user on the base role, which holds 2 permissions to the Administrator's 8; 9 applications, 10 document links, 6 meeting links, 7 contacts, 6 phone numbers, 6 extracted texts. The demo set marks everything for the owner's role alone and holds no summary passages, so mixed lists and summaries are covered by the test, not by this run.

### The server half's test runs

Run by the builder on this machine from `backend/`, with `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`, on files chosen for what S3-0b touched; the full suites are the orchestrator's.

- The migration, schema and role files: 259 passed.
- The touched and affected files together (`apps/core`, `apps/accounts`, `apps/applications`, the documents and retrieval migration tests, the measurement-script tests, throttles, roles, upload, C-15, demo data, scoping, meeting owners and the front-end agreement), before the front end's half was in the tree: 1499 passed and 1 failed, `test_front_end_constants_agreement.py::test_the_clients_copy_of_each_vocabulary_lists_every_server_value_once[ROLES]`, which holds the web app's `ROLES` equal to `ROLE_NAMES`. The harness's subprocess tests in `test_fr13_measurement_scripts.py` passed.
- The new test file with `test_role_spelling.py`, `test_constants.py`, `test_schema.py` and `test_visibility_cascade.py`: 345 passed. After the helper's assertion was added, the tests that use the helper and the new test file: 90 passed.
- Collected ids: the new test file has 31 and `apps/core/tests/test_role_spelling.py` has 10, one of them new in S3-0b. Until a second review counted them from the source, this section said 32 for the new file, which was the builder's miscount.

### The full suites, on the tree with both halves

Run by the orchestrator on 5 December 2026, on the tree with the server half, the front end's half squashed in, and every correction made after the first audit round. After that run, the second audit round's two corrections were made: text in this note, and one paragraph of `backend/scripts/thread_set.py`'s docstring, reworded with its line count unchanged. Apart from the backlog's tick, that is the only difference between the tree these suites ran on and the tree as committed. The two test files that cover the measurement scripts, `apps/ai/tests/test_fr13_measurement_scripts.py` and `apps/ai/tests/test_measurement_scripts.py`, were then run again: 164 passed.

- Front end, in `backend/frontend/`: `npm run lint` and `npm run build` clean; `npm test` 1381 passed in 71 files, the same count as before the ticket.
- Server, from `backend/`: `pytest` 7574 passed. Before the ticket it was 7542; the 32 more are the new test file's 31 and the one test added to `test_role_spelling.py`.
- Dual-role coverage: 71 of 71 protected endpoints, which the summary line now words as exercised "from both Applicant and Administrator sessions", because the matrix takes its labels from `ROLE_NAMES`.

**Server test ids that changed**, because they are built from the role's value: 23, in five files. `test_throttles.py` (4, `[Employee]` → `[Applicant]`), `applications/tests/test_links.py` (6, `[Employee-…]` → `[Applicant-…]`), `meetings/tests/test_owners.py` (4), `retrieval/tests/test_scoping.py` (8), and `test_fr13_measurement_scripts.py` (1, `not readable by Employee` → `not readable by Applicant`). Ids built from fixture names, `[employee]` and `[administrator]`, did not change.

### What the build showed the note had not said, or said loosely

- **The status line** was out of date and is corrected above.
- **`backend/CLAUDE.md`'s sentence.** This note says the sentence "that nothing in the repository writes that column outside the cascade" gains a dated line. The sentence reads "Nothing in the repository uses any of these on a source", and "these" are the five routes it lists; raw SQL is in the sentence before, as outside the cascade by design. This migration writes by raw SQL, so the line belongs to the pair, and a dated C-18 line now follows it there. The builder did not write it.
- **Condition 2's "still no chunk differs from its source"** is built as condition 1's comparison: chunks whose source exists, compared in order with the source's list. A chunk whose source is gone has no list to differ from; the rename renames it with the rest.
- **Condition 2 is reachable only through a state the refusals do not cover,** such as a third role; the test uses that one.
- **Decision 5's figure,** about 3,200 lines in 141 files, was measured before S3-0a and S3-0b added tests. On this tree a case-sensitive search for lower-case `employee`, in every `.py` file under a `tests` folder in `backend/apps/` and in `backend/conftest.py`, finds 3,315 lines in 147 files. The front-end tests are not in that figure; there the same search finds 110 lines in 42 files.
- **Three consequences the note does not list.**
  - A request that names "Employee" in `visible_to_roles` is now the `400` any unknown role name gets.
  - The capstone's thirty-question set, in history at `08e8552` (`backend/corpus/objective-02/questions.json`), names the base role "Employee" as the `"role"` of its one-role questions and as an `expected_by_role` key. Checked with read-only git and `scripts/question_set.py`'s `problems`: none under the old names, 27 under the new.
  - The capstone's thread set at `08e8552` (`backend/corpus/objective-02/threads.json`) names it as the `"role"` of seven of its nine threads and of two `http_check` entries, and as an `expected_by_role` key in the two threads asked by both roles. With `scripts/thread_set.py`'s `problems`, in the harness's role order, nine problems name a role under the new names and none under the old. The check passed no manifest, so its other problems, about manifest items, are the check's own and are not counted.
  - Both scripts' docstrings now say so.
- **Nothing in the design had to change to be built.**

## Built, S3-0c (5 December 2026)

Built by `test-engineer`. One identifier changed and nothing a test does.

- **What changed.** 112 Python files under `backend/`, 569 lines added and 575 removed. In 110 of them the identifier `EMPLOYEE_ROLE_NAME` became `APPLICANT_ROLE_NAME`, on 569 lines; `backend/conftest.py` is one of the 110, with four of those lines, and the fixture name it maps the role to is still `employee`. In 57 of the 110 the name also moved within its import, to keep the order each file already had: its line moved in 56 multi-line lists, and in `apps/meetings/tests/test_models.py` it moved within a one-line import. `backend/apps/core/constants.py` lost the alias and its comment (four lines), and `backend/apps/core/tests/test_constants.py` lost the alias's assertion and its comment (two lines); the check of `APPLICANT_ROLE_NAME` stays.
- **What did not.** No migration, no document, nothing under `backend/frontend/`, no value and no production behaviour. No test was added, removed or renamed. `test_migration_0004_role_rename.py` and `frozen_role_names.py`, which hold the old name on purpose, are not in the change.
- **The old identifier is gone from the code.** No tracked file under `backend/` contains `EMPLOYEE_ROLE_NAME`. It remains in this note and in the S3-0b and S3-0c lines of `docs/BACKLOG.md`, as the record of the alias.
- **The test ids are the same.** The suite collected 7574 ids before and 7574 after. The two sets are equal apart from two ids in `apps/api/tests/test_single_origin.py`, which this ticket does not touch: that file puts a random UUID into a parametrised id, so those two differ on every collection.
- **The suite.** The full server `pytest`, run by the orchestrator on the tree as committed apart from this note and the backlog: 7574 passed, with dual-role coverage 71 of 71. The front-end suite was not run. No front-end file changed, and although several front-end tests read `backend/apps/core/constants.py`, each reads a constant by name and none reads the four lines this ticket removed, so no front-end result can differ.
- **Left as they were.** Fixture names, test function names and test ids (decision 5). Four test constants that have the word in their names, defined in eight places. Two hold a list of today's role name: `EMPLOYEE_ONLY` in `test_dashboard.py`, `test_document_browse.py`, `test_visibility_cascade.py` and `test_summary_index.py`, and `EMPLOYEE_SCOPE` in `test_cr06_sync.py`. The other two do not hold the name: `EMPLOYEE_BODIES` in `test_fr10_departments.py` and `test_fr10_tag_create.py` holds request bodies, and `EARLIER_EMPLOYEE_CODES` in `test_view_knowledge_map_seed.py` holds a set of permission codes. The prose in the tests' comments and docstrings, which is S3-0e's. No test stops the alias from being added back.

## Built, S3-0e (5 December 2026)

Benjamin's ruling: comments and docstrings in the tests that name the role "Employee" as it is today say "Applicant". Nothing a test runs changed. The server half was built by `test-engineer`, with four lines changed by the orchestrator; the front-end half by Gemini.

- **Server tests.** 97 Python files, 355 lines, each replaced by one line: every `.py` file under a `tests` folder in `backend/apps/` was in scope, with `backend/conftest.py`. The builder changed 351 lines. The orchestrator changed four more, which the builder had listed as unsure: the clause "D-66 made Administrator generalise …" in `apps/api/tests/test_document_detail.py`, `apps/api/tests/test_fr11_scoping.py`, `apps/retrieval/tests/test_ranking.py` and `apps/retrieval/tests/scopes.py`, which states today's rule and, in the first three, follows a line that already said "Applicant".
- **The proof that only comments and docstrings changed.** A script using Python's `tokenize` and `ast` compared each changed file with `HEAD`: the same line count and line endings; every token that is not a comment and not a docstring identical, in type, text and position; docstrings on the same rows; every changed character inside a comment or a docstring; and the syntax tree with docstrings blanked identical. It passed on all 97 files, and was run again after the orchestrator's four lines. The builder showed that it can fail, by briefly altering a string literal and the code before an end-of-line comment.
- **Not touched at all:** `apps/applications/tests/test_migration_0004_role_rename.py`, `apps/core/tests/frozen_role_names.py` and `apps/core/tests/test_role_spelling.py`, which are about the rename.
- **Front-end tests.** 24 comment lines in ten files under `backend/frontend/tests/`. Every changed line is a comment line; no test title, fixture or variable name, person's name or sample content changed, and nothing under `src/`.

### What still says "Employee" in the tests, counted after S3-0e

The counts in "Left as written", above, are of the tree before this ticket. By the same method, on the tree as committed:

- **Server tests:** 67 lines in 40 files, where there were 421 in 113. 34 are in strings other than docstrings, the same 34 lines as before: names, sample content and the old name pinned on purpose. 25 are in docstrings and 8 in comments, and each of those 33 keeps the word for one of these reasons (line numbers as of 5 December 2026):
  - *the opening docstrings of the three files not touched* (3): `test_migration_0004_role_rename.py` 1, `frozen_role_names.py` 30 and `test_role_spelling.py` 10;
  - *a quotation* (5): `apps/accounts/tests/test_contribute_content_seed.py` 51 and `test_view_knowledge_map_seed.py` 98, FR-05's "Administrator generalises Employee"; `test_permissions_seed.py` 3; `apps/api/tests/test_knowledge_map.py` 1513; `apps/api/tests/test_user_directory.py` 7, the Stage 3 audit's finding;
  - *history, what a review or a defect was before the rename* (14): `apps/api/tests/test_c15_owner_only.py` 544; `test_fr10_reactivation_scope.py` 13; `test_fr10_tag_vocabulary.py` 5, 9, 14, 16 and 25; `test_fr11_scoping.py` 1267; `test_fr11_thread_scope.py` 4; `test_user_directory.py` 14; `apps/documents/tests/test_classification_scheme.py` 188; `apps/retrieval/tests/test_scoping.py` 126 and 143; `apps/retrieval/tests/test_search.py` 317;
  - *a measurement or run label* (3): `apps/core/tests/test_constants.py` 236; `apps/retrieval/tests/test_pipeline.py` 80 and 1410;
  - *the rename itself* (4): `apps/accounts/tests/test_manage_meetings_seed.py` 123, `test_release_account_locks_seed.py` 139 and `test_view_knowledge_map_seed.py` 141, which say what the roles row is called while a test stands below the rename; `apps/core/tests/migration_executor.py` 23;
  - *the name the frozen migrations read* (3): `apps/documents/tests/test_migration_0011_grown_backfill.py` 120; `test_migration_0015_departments.py` 9 and 106;
  - *a dated decision, in the past tense* (1): `apps/accounts/tests/test_view_knowledge_map_seed.py` 5.
  One of the 355 changed lines still holds the word: `test_view_knowledge_map_seed.py` 98, where the present-tense part changed and the FR-05 quotation beside it stayed.
- **Front-end tests:** 61 lines in 37 files, where there were 85 in 39. 41 give the fixture user's name, "Erin Employee"; 10 are test titles; 8 are sample content; and 2 are comments, one quoting a document's title (`knowledgeMap.test.jsx`) and one describing an earlier design in the past tense (`profileCard.test.jsx`).

### The checks

- The server suite collected 7574 test ids before and after the builder's change, the same set once the two random ids in `apps/api/tests/test_single_origin.py` are masked.
- Run by the orchestrator on the tree as committed, apart from this note and the backlog's tick: `npm run lint` and `npm run build` clean; `npm test` 1381 passed in 71 files; the full server `pytest` 7574 passed, with dual-role coverage 71 of 71.
