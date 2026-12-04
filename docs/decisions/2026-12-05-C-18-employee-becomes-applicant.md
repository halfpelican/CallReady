# C-18: the role "Employee" becomes "Applicant"

Date: 2026-12-05
Decided by: Benjamin (rulings of 3 December 2026; plan approved 5 December 2026)
Status: Decided. S3-0a is being built; S3-0b, the rename itself, is not built. S3-0b completes this note with what was built and measured
Affects: CR-01, CR-06, CR-07; S3-0a, S3-0b, S3-0c, S3-3, S3-4, P-14; `ROLE_NAMES` and `EFFECTIVE_ROLES` in `backend/apps/core/constants.py`; the `roles` table and the `visible_to_roles` columns of `documents`, `content_chunks` and `meetings`; two new migrations; the API's role values; the front end's `ROLES`; C-15's line "No role is renamed", which this replaces

## Decision

1. **There is no "Employee" role. Its equivalent is "Applicant".** The stored role name changes, with the constant, the API's replies, the web app's text and the living documents. It is a real rename, not a label: a label map in the web app would leave the API and the stored data saying "Employee", and would be role-name logic in the client, which C-15 rules out.
2. **"Administrator" keeps its name.**
3. **The third role, when P-14 is built, is named "Recruiter". It is not seeded now.** Role names live in one list, `ROLE_NAMES`, that the whole server reads. A third name there would at once be stamped on new uploads by default, be assignable by an Administrator, and let its holder own applications and sign a phone in. P-14 forbids the last of those and needs its security design pass first (C-15).
4. **The default name of an application's contact stays "Hiring Panel"** (`DEFAULT_CONTACT_NAME`). It is a contact's name, not a role, and no code compares the two.
5. **Test fixture names and test function names keep "employee"** (`employee`, `employee_client`, `employee_role`, "Erin Employee"). Renaming them would touch about 3,200 lines in 141 files and break test names that decision records cite.

## What changes and what is left

- **Changes:** the stored value; the constant, as `APPLICANT_ROLE_NAME` with a temporary `EMPLOYEE_ROLE_NAME` alias that S3-0c removes; API replies; user-facing text; the front end's role value; the Applicant role's description, which becomes "Can keep applications and add, search and ask about documents and calls"; the role values in `backend/scripts/citation_questions.json`; living documents, the API contract and the agent files.
- **Left as written:** applied migrations, which are never edited and keep the literal "Employee"; `backend/docs/decisions.md`; dated notes in this folder; ticked backlog lines; quotations of the capstone's requirements; the word "employee" as English in test content, such as "Employee Leave Policy"; old lines of the role-change audit log, which name the same role "Employee".

## The tickets

- **S3-0a:** the tests stop depending on the role's spelling. No value changes.
- **S3-0b:** the rename, in one commit, server and front end together, so that no commit on `main` has the two disagreeing.
- **S3-0c:** `EMPLOYEE_ROLE_NAME` retired from the tests and the alias removed.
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
