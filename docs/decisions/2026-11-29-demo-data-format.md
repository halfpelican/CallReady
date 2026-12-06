# Demo data: format and conventions chosen in S1-5

Date: 2026-11-29
Decided by: the S1-5 builder, accepted by the reviewer. Benjamin to confirm the prep-card story shape (see below).
Affects: `demo-data/`, the Android demo loader, and any later ticket that defines the prep-card response or reads the demo files

## What was chosen

1. **One source, outside the app.** The demo set lives in `demo-data/` at the repository root. The Android build copies its `.json` and `.txt` files into the app's assets for every build variant; no second copy is committed under `android/`. The README in that folder is not bundled.
2. **One index file.** `demo-data/demo-set.json` lists the applications, with contacts, phone numbers, snapshot, prep card, match score and call logs nested under each one. A demo call log or contact therefore cannot exist without an application, which matters because only Application carries `isDemo`.
3. **Relative dates.** A calendar date is `{"day": N}` and a moment is `{"day": N, "time": "HH:mm"}`, relative to the day the set is loaded. The loader resolves them against an injected clock. Every moment in the set is at least a day in the past.
4. **Prep-card story shape.** The v0.1 spec did not say what a story contains. The demo cards use `{requirement, example, star: {situation, task, action, result}}`. Whichever ticket defines the real prep-card schema must either match this shape or update the two demo cards in the same change. Under the v0.2 plan that is the prep-card operation on the provider interface.
5. **Marker values.** Demo prep cards and match scores carry `demo-handwritten` as their model or method, so they can never be mistaken for generated output. The three demo match scores are placeholders, not ground truth for any scorer evaluation.
6. **Naming rule, enforced by a test.** Every employer and organisation starts with "Example ". Every person has the surname Example, Sample, Demo, Placeholder or Mockup, or is a "... Team". The persona is "Jordan Sample".
7. **Phone numbers.** Only numbers ACMA reserves for fiction, all held in one allow-list in the Android test sources and checked against libphonenumber by the canary test. Two specific landlines were added from inside the reserved (03) 7010 and (02) 5550 blocks. No 1300 numbers.
8. **Guard test.** A test scans every file in `demo-data/`, including the README. It fails on any phone-like digit run outside the allow-list, any email not at `example.com`, any URL or bare domain other than `example.com` or `example.org`, and any non-ASCII character. Snapshot file paths stay null until the ticket that copies files into app storage.

## Still open

- ACMA list: checked. Benjamin read the ACMA page (https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works) in a browser on 2026-11-29, before the S1-5 commit, and reported "I checked the ACMA, blocks checked." Automated fetches of that page had timed out for the researcher and the reviewer, so until then the list was known only through search excerpts. The numbers the demo set uses are the mobiles 0491 570 006, 156, 157, 158 and 313 and landlines inside the (02) 5550 and (03) 7010 blocks.
- Demo resume: confirmed fictional. The S1-5 review asked Benjamin to check that the persona's resume and call notes do not echo his own history; he confirmed on 2026-11-29 that the demo resume is fictional.
- Comments in the demo loader and `demo-data/README.md` name v0.1 ticket numbers for later work (demo switch, snapshot file copy, scorer notebook). They need renumbering when the v0.2 backlog is adopted. [S2-6, 2 December 2026: `demo-data/README.md` is renumbered. The Android loader's comments are not; see the last line of "Addition, S2-6".]
- The live-application count includes demo applications. The ticket that builds demo mode on the phone must decide what that means for the caller alert on real calls.

## Addition, S2-6: the server's loader (2 December 2026)

S2-6 (CR-13) adds a management command, `load_demo_data --owner <email>`, that loads this folder into the server. The logic is `backend/apps/applications/demo_data.py`. The folder stays the one copy: the phone and the server read the same files (C-12).

Benjamin ruled on one point for the loader:

- **Call notes are loaded now, as Meetings** (C-05), without waiting for S6-4. The platform refuses a transcript under 50 words, so the text of four call logs in `demo-set.json` was lengthened: both of `freight-data-intern`'s, the second of `software-grad-dev`'s and `insurance-data-grad`'s. That second `software-grad-dev` call gained a `questionsAsked` list, a key the format already had. No other key, and no number or date, changed. S6-4 may change the layout of a note's text.

His other ruling of that day, that the capstone corpus is removed, is ticket S2-6b, whose note is C-16.

Decided within the plan:

- **The loader never creates a user.** `--owner` names an existing account that is not retired: one whose password is unusable is refused. Everything it creates belongs to that account and is visible to that account's role only (C-15). The account's role must hold the permission the upload route asks for.
- **It loads only into an account that shows no sign of use.** It refuses, before writing anything and again once the account's row is locked, if the owner has an application, a device token, or an uploaded document that the owner's role can read now. `security-reviewer` asked for the last two: an account with real documents and a paired phone but no application yet would otherwise have received nine fake applications on the real phone. The server has no marker for demo rows, so they could only be removed one at a time. The check cannot see a phone that signed out or whose token was revoked, a document narrowed out of the owner's role, or any meeting.
- **The demo set is for a local database or an instance of its own.** The loader cannot see whether a database holds someone else's real material. A second account made on a hosted server with `createsuperuser` would be an Administrator and would read every document and meeting there. The real account, which is the Administrator, would find the demo material in its searches whatever the second account's role. `backend/README.md` says so. [5 December 2026, C-19: the real accounts are now two, both Benjamin's: an Administrator, and an Applicant for daily use. The Administrator account would find the demo material whatever the further account's role. The Applicant account would find it only if the further account were an Applicant, because material loaded into an Administrator account is visible to Administrators alone (C-15). The rule is unchanged: no further account on a hosted server.]
- **All or nothing.** One database transaction. If anything fails no row remains, and the files the load had stored are then deleted as far as they can be: one that cannot be deleted is left and named in the log.
- **Indexing is strict by default.** The loader first checks that the AI provider answers. With the Anthropic provider that check reaches Claude and not Voyage, so an embedding outage is found at the first document instead. If a document or a call note then does not end indexed, the load fails and says the provider must be reachable. `--allow-unindexed` skips the check, loads anyway and reports each item's status. A failed classification never fails the load (invariant 8).
- **Through the model and the platform's ingestion.** Applications, contacts and numbers are created through the model, with statuses and sources checked against their lists first (C-13). Ads and the resume go through the platform's ingestion with those of the upload route's checks that are functions: the file's signature, its size, the route's serializer and the rule that an uploader stays able to read the upload. The route's duplicate lookup, rate limit and in-flight slot are not applied; a duplicate is refused by the database's unique index instead. In a strict load each ad and the resume then has extracted text and chunks (C-14); with `--allow-unindexed` an item can be stored without them. Links go through the linking module, which narrows (C-15); the loader never creates a link row itself.
- **Status path.** Every application is created as Draft. With an ad: the ad is linked, then Draft to Applied, then to its own status. Without an ad: Draft to its own status directly. An entry that says Applied with no ad is refused. The owner is recorded as the one who changed each status.
- **A call note's text** is composed from the call log's fields in a fixed plain layout, with no phone number in it. The meeting's date is the call's local date, and it has no attendees.
- **A margin on note length.** The platform needs 50 words. The demo set keeps every composed note at 60 or more, and tests hold it to that, so a small edit to the layout does not push a note under the limit. This margin is the plan's, not a ruling.
- **Titles.** `Job ad: <role>, <employer>`; `Resume: demo-resume`, one document linked to the five applications that name it; `<kind of call>: <role>, <employer>` for a call.
- **Department is not set by the loader,** as the upload route does not set it. The platform's classifier may fill it.
- **Dates are resolved when the set is loaded,** in the server's time zone. Status changes and uploads carry the time of the load. A snapshot's `capturedAt` is checked and not stored.
- **Prep cards and match scores are not loaded.** The server has no place for them until S6-2 and the Pro phase. The loader checks only that those sections are JSON objects, never opens the prep-card files, and its output says they were not loaded.
- **The linking module's narrowed-visibility parameter is keyword-only** and named `owner_scope_just_read` (C-15's row for S2-6). The loader never passes it.
- **The owner's row is locked for the length of a load,** with a lock that does not block rows being added for that user, so two loads into one account run one after the other. Any sign-in attempt naming that account, a failed one included, waits for the load, and so does a change of its password or role. When the owner is an Administrator, a change of any account's role, or the release of any account's lockout, waits too. On a server reachable from the internet those waiting requests would occupy its worker threads until the load ended, one more reason the demo loads only into a local database or an instance of its own. The provider check runs before the lock is taken, so a provider that does not answer its health check does not hold it.
- **The command takes no folder option.** It reads the repository's `demo-data/` only. A command that loaded any folder would be a general importer outside the fiction-number guard.
- **The loader's module imports from `apps.api`** (the upload and meeting routes' serializers and the permission check), so that it applies the routes' own checks. No production module in `apps.api` imports the loader.
- **The backend's CI now also runs when `demo-data/` changes,** because server tests read it.

Known and accepted:

- **Demo documents and meetings are readable by the owner's whole role** (C-15, as for any narrowed item), and by an Administrator when the owner is an Employee. Their titles and text carry an application's facts: employer, role, outcome. With a second account of the same role those facts are readable although the applications are not. Real call notes (S6-4) inherit this.
- **The check for signs of use runs when the lock is taken, not throughout the load.** The lock does not block rows being added for the owner, so a web session the owner already has open can add an application or upload a document while a load runs, and it lands beside the demo set. A phone cannot sign in during a load, because sign-in waits.
- **An interrupted load can leave a stored file behind.** A load that fails cleans up. One stopped from outside (Ctrl-C while a file is being ingested, a killed process) can leave a file with no row pointing to it. It is never served.
- **A second load needs the first one's documents deleted.** Deleting the account's applications leaves the demo documents stored, and the platform keeps one copy of a document's bytes, so a later load into any account is refused until they are deleted. The exception is a document whose ingestion failed outright, which the platform stores without its bytes' fingerprint.
- **No demo call note is long enough to be summarised.** The platform summarises a transcript of 200 words or more, and the longest note is about 100.
- **The loader runs against a database named `callready`,** unlike the measurement scripts, which refuse it (C-10). Loading the demo into the local database is its purpose.

For later tickets:

- S3-2 and S3-5: decide whether the hosted server can load the demo at all. `security-reviewer` suggests an environment setting the loader requires, left unset on the hosted server as C-06 does for registration. A backend-only image will not contain `demo-data/`. [6 December 2026, C-21: Benjamin's ruling 6 decided that the demo set is not in the image; a one-off command mounts it read-only (`backend/deploy/README.md`). The environment setting `security-reviewer` suggested was not built. C-21's "For later tickets", S3-4c item 2, carries the question of a guard before the demo set is loaded on the server.]
- S6-2 extends the loader to the two demo prep cards, once the server stores prep cards. Passages stay delimited as data, and a prep card's text is displayed as text.
- S6-4 decides what happens to a short after-call note (C-05, addition of this date), and may reuse the loader's function that composes a note's text. If the call record stores a call type, the list of types moves to `backend/apps/core/constants.py`.
- S7-4's README says how to run the demo.
- The Android reader's comments still name tickets from the first backlog (`DemoDataReader.kt` says S3-3). They are corrected when an Android ticket touches the file.
