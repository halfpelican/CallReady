# C-12: the phone's Room database becomes a read cache plus an outbox

Date: 2026-11-30
Decided by: Benjamin (seven rulings on 2026-11-30, listed below)
Status: Settled on 2026-11-30. Benjamin gave the seven rulings below and chose to settle the note once `requirements-auditor` passed it, which it did on its third round. S2-1 and S2-5 are the first tickets to build from it
Affects: CR-03, CR-04, CR-05, CR-06; S2-1, S2-2, S2-4, S2-5, S2-6, S4-1 to S4-5, S5-3, S6-3, S6-4, S6-4b (new), S7-2, P-8, S3-2b, S3-4b; `docs/SPEC.md`, `docs/BACKLOG.md` and the root `CLAUDE.md`; on the phone `data/local`, `data/demo`, `data/caller` and `di/`

No code changes with this note. S4-1 makes the schema change.

In this note "the first spec" means version 0.1 of `docs/SPEC.md`, and "the first release" means the build that will be tagged `v0.1`.

## Starting point

The Room schema from S1-2 was built for the first spec, where the phone was the only store. It has seven tables at version 1: `application`, `snapshot`, `contact`, `phone_number`, `prep_card`, `call_log` and `match_score`. Every row has a local id: a number the phone generates, or its application's number.

SPEC v0.2 section 7 reverses that. The server is the source of truth. The phone holds a read cache and an outbox, pulls on app open and on a periodic job, and the server wins. Before this note, section 7 also said "The Room schema already built becomes that cache; its CallLog table becomes the outbox", and that "the outbox retries until accepted". Both sentences are reworded with this note; see "Where this changes the spec".

## Decision

| Entity (table) | Becomes | What changes |
|---|---|---|
| Application (`application`) | Cache | Key is the server's id. Gains the server's creation time. Written by sync, sign-out and the demo loader only |
| Contact (`contact`) | Cache | Key and `applicationId` are server ids. Otherwise as built |
| PhoneNumber (`phone_number`) | Cache | Key and `contactId` are server ids. `e164` and its index as built |
| PrepCard (`prep_card`) | Cache | Keyed by the server's application id. Contents as built |
| CallLog (`call_log`) | Outbox | Holds unsent after-call notes only. Its key becomes a random UUID, it gains delivery state, and it loses its foreign key |
| Snapshot (`snapshot`) | Removed | The frozen copy is on the server (CR-02) |
| MatchScore (`match_score`) | Removed | The score is server-side work in the Pro phase (CR-10) |
| Sync state (new) | New | One row: when the last sync succeeded |

[Changed on 1 December 2026: the cache gains two tables, for the titles of linked documents and of linked meetings. See "Addition, S2-5", ruling 2.]

## Benjamin's rulings

Before the note was written:

1. **The sync puts every application on the phone,** with its contacts and numbers, and the prep cards of live applications only. CR-06 said "live applications". That could not hold together with the ruling of 2026-11-29 that a call from a saved contact alerts whatever the application's status (`2026-11-29-match-on-non-live-application.md`): a contact on a Rejected application would never have reached the phone. The wording of CR-06 in `docs/SPEC.md` and of S2-5 in `docs/BACKLOG.md` is changed with this note.
2. **A cached row is identified by the server's id,** stored as text. Every cache row that is not a demo row comes from the server, so one id serves the API, the notification's link and the outbox, and "server wins" is an upsert by key.
3. **The Snapshot and MatchScore tables are removed from the phone.**
4. **An after-call note is deleted from the phone once the server has accepted it.** The outbox holds unsent notes only.

After the first audit of this note, on the same day, Benjamin also ruled:

5. **The three fixes the audit asked for are accepted:** the outbox row's key is a random UUID, "most recent" comes from the server's creation time, and the caller lookup runs in one read transaction. Each is explained below.
6. **`docs/SPEC.md` is edited where this note departs from it,** with the wording in the next section.
7. **A ticket, S6-4b, is added** to protect unsent notes from a schema change.

## Where this changes the spec

Three sentences of `docs/SPEC.md` were no longer exactly true under this note. Benjamin approved this wording on 2026-11-30, and the spec is changed with the note.

| Where | It said | It now says |
|---|---|---|
| The opening paragraph | "All of it carries over." | "All of it carries over, except two Room tables that the server now replaces (C-12)." |
| Section 7 | "The Room schema already built becomes that cache; its CallLog table becomes the outbox." | "The Room schema already built becomes that cache, less its Snapshot and MatchScore tables; its CallLog table becomes the outbox (C-12)." |
| Section 7 | "the outbox retries until accepted." | "the outbox retries until the server accepts a note or refuses it for good (C-12)." |

With CR-06 and the S2-5 ticket (ruling 1), that is every edit to the spec and the backlog's existing lines.

One sentence is left as written and not yet met. Section 6 says a tap on the saved-contact alert "opens that prep card". Under ruling 1 a non-live application has no cached card, so the tap needs another target there. S5-3 and S6-3 decide it; see "The cache".

## The cache

Four tables: `application`, `contact`, `phone_number` and `prep_card`. [Six since 1 December 2026: two more hold the titles of linked documents and of linked meetings. See "Addition, S2-5", ruling 2.]

- **Only sync, sign-out and the demo loader write to it.** No screen writes to a cache table. This is this note's rule; it rests on S4-4, which needs no editing on the phone for the first release, because editing happens in the web app.
- **Each sync replaces the cache in one write transaction.** Rows the server no longer returns are deleted, the rest are upserted, and the sync-state row is updated, all together. So every query sees a whole state: the one before the sync or the one after it, never a half-written or empty cache.
- **The caller lookup runs its two queries in one read transaction.** Today `LocalCallerMatcher` runs them one after the other with nothing around them. A sync could then commit between them, and the lookup would combine an old answer with a new one. Example: before the sync the number is not saved and three applications are live; after it the number is saved and none is live. Either state alone gives an alert. The mix gives silence. One read transaction around both queries removes the case. It is still local, still at most two queries, and the step-by-step fallback inside the matcher stays as it is. Beginning or ending the transaction can itself fail, outside the matcher's per-step handling; S4-1 decides what that gives, and the matcher's promise never to throw stands.
- **A failed sync changes nothing.** The cache stays as it was and keeps serving alerts, which is what SPEC section 6 means by the alert working with no signal once the phone has synced. That includes a sync refused because the token was revoked: the phone then still holds every application and contact. Whether a refused token should clear the cache is a question for S2-4 and `security-reviewer`; S4-2 builds whatever they decide on the phone. [Settled on 1 December 2026: the cache is kept. See C-02, "Addition, S2-4", ruling 8.]
- **Upsert, never `REPLACE`.** The existing rule stands: SQLite's `REPLACE` deletes the row first, which would cascade to its children.
- **Ids.** The platform's models take UUID keys (`uuid_primary_key` in `backend/apps/core/models.py`), and S2-1 is expected to follow it. The phone treats a server id as opaque text, with one exception: demo ids, below, rely on a server id never containing a colon. That holds for the hyphenated form the API sends by default, and S2-5 keeps that form.
- **"Most recent" no longer comes from the id.** Three orderings break ties with `id DESC`, on the assumption that a larger id is a newer row.
  - **The application lists, and the caller lookup's choice among several matches** ("live first, then the most recent"). A server UUID is random, so that order would be arbitrary whenever two applications share an applied date or have none. The sync response therefore carries each application's creation time, the cache stores it, and it replaces the id in both orderings. The id stays as the last tie-break, where a stable arbitrary order is enough. The lookup's final tie-break on the contact's id is the same: stable, and arbitrary by design.
  - **The outbox's list,** newest call first. Its key becomes a random UUID too, so two notes for calls that started at the same instant fall in an arbitrary order. That is left as it is.
  - Separately, a contact's numbers are listed by id, which today is the order they were added. With server ids that order becomes arbitrary but stable. Nothing in the app depends on it; one DAO test checks it, and S4-1 rewrites that test.
  - Demo applications have no server creation time, and `demo-set.json` carries none. S4-1 gives them one when it changes the loader.
- **Phone numbers are compared as exact text.** The server normalises a number to E.164 when it is saved (S2-1). The phone stores what it receives and normalises only the incoming number (SPEC section 6). If the two normalisers ever disagreed about one number, that contact would silently stop matching. So the server's `pytest` suite and the Android unit tests read one file of cases: mobile, landline, `+61`, `0`-prefixed, with spaces, and none. S2-1 creates the file and the server's test of it, with numbers from the fiction-number allow-list the phone's tests already use. S4-1 makes the Android normaliser tests read the same file.
- **Prep cards are cached for live applications only** (ruling 1). A non-live application has no cached card, and neither has a live one whose card is not generated yet. S5-3 and S6-3 decide what the alert's tap opens then; the application's detail screen is the obvious answer.

## The outbox

The `call_log` table becomes the outbox for CR-05's after-call notes. Its form fields stay as built: the application, the number, when the call started, the call type, who called, the questions asked, the outcome, the next step and its date.

- **The row's key becomes a random UUID, fixed when the note is saved, and it is sent with every attempt.** The outbox retries, so a post that succeeded but whose response was lost is sent again; the server treats a repeated id as the same record (S6-4). The key the table has today cannot do this job. It is a counter that starts again from 1 after a reinstall, after the app's data is cleared, or after a destructive migration, so a new note could repeat an old note's number. The server would then call it a repeat, the phone would delete it as accepted, and the note would be lost.
- **No foreign key to `application`.** The row keeps the application's server id as plain text, and it may be empty. With a foreign key, a sync that removed the application from the cache would detach or delete a note the user has written and not yet sent.
- **Delivery state.** The row records how many attempts were made, when the last one was, and whether the server has refused it.
  - A failure that can succeed later is retried: no network, a server error, a rate limit, or a token that needs signing in again.
  - A refusal that cannot succeed on retry stops the retries. The row is kept and shown to the user. A note is never dropped silently.
  - Nothing written in a note is logged.
- **Deleted on acceptance** (ruling 4). Call history lives on the server. The phone shows past calls again only if a later ticket brings them back; P-8 surfaces call summaries and action items.
- **One typed table, not a general queue.** The first release has exactly one write made offline. "Not a job call" records nothing (SPEC section 6). A second kind of offline write would get its own decision.
- **Nothing from demo mode enters the outbox.** The demo set's call logs are no longer loaded onto the phone: they belonged to the on-phone history this note removes. `deleteCallLogsOfDemoApplications`, and the rule that it must run first, go with them.

S6-4 owns the outbox's screens and its server route. This note hands it these cases. The first three are undecided; the last two each carry one decision of this note:

- **A note with no application, or one the server no longer has.** CR-05 and C-05 both say a call record is linked to the application. S6-4 decides whether the form allows an unlinked note, and what the route answers for an empty or unknown application id: accept it unlinked, or refuse it with a named code. That choice decides whether such a note becomes a refused one.
- **Showing unsent and refused notes,** and what the user can do with one: edit and send again, or delete. If an unsent note can be edited, an edit made after an earlier attempt had in fact succeeded must not be lost.
- **Showing a note whose application is no longer in the cache.**
- **Short notes.** `POST /api/meetings` answers 400 and stores nothing for a transcript under `MINIMUM_CONTENT_LENGTH` (50 tokens), and the ingestion function behind it refuses the same. A 30-second note is often shorter. Sent that way unchanged, such a note would be refused on every attempt. This note's decision is that the constant is not lowered to make the feature fit. D-31 set it at 50 tokens, and `backend/apps/core/constants.py` gives the reason: a fragment's vector matches unpredictably and pollutes every later search. So a short note can only be stored without being embedded, and C-05's "chunked, embedded and answerable" will not hold for it. C-05 already records the 200-token minimum for summaries; this limit comes earlier and is harder.
- **The date.** A meeting's date may not be in the future, judged in the server's configured `TIME_ZONE` (Australia/Melbourne). The phone sends the moment the call started, and the server derives the date.

## Sync state

A new table with a single row: when the last sync succeeded.

- The screens can say how old the cache is.
- "Never synced" can be told apart from "synced, and there are no applications".

The device token is not in Room. It is kept in encrypted storage and never logged (C-02).

Signing out clears the synced rows of the cache and the sync-state row. Demo rows are not touched. Unsent notes are kept and shown; S4-2 decides what the screen says. A deployment has one account (C-06), so the outbox needs no account column. [5 December 2026, C-19: a deployment now has two accounts, both Benjamin's, and C-06 carries a note saying so. Only the Applicant account signs a phone in (C-19, item 14), a procedure that code does not enforce. The outbox needs no account column only while that holds: unsent notes are kept through sign-out, so they would be sent as whichever account signs in next. It is a point for S6-4b, and for P-14's design.]

## What does not change

- **The call path stays local.** `ContactDao.findByE164`, then `ApplicationDao.countLive` when no saved contact matched: at most two local queries and no network. The three `CallerMatch` outcomes and the matcher's fallback order stay as built. What changes is listed above: the id types, the tie-break, and the read transaction around the two queries.
- **The status list.** Eight values, with Applied, Contacted and Interview live (CR-01). S2-1 matches it.
- **`isDemo`.** Demo rows stay local. Sync reads and writes only rows that are not demo rows, and the demo loader only rows that are.
  - A demo id starts with `demo:`. A server id has no colon in it, so a demo id can never equal one.
  - The rest of a demo application's id is its key in `demo-set.json`. Contacts and numbers have no keys of their own there. A contact's id is the application's key plus the contact's position, and a number's adds its position within that contact.
- **The converters.** The enum and time converters, and the string-list converter, which the outbox still needs for the questions asked.
- The `e164` index, and the two relation models used by the lookup and the detail screen.

## What the earlier data-model note becomes

`2026-11-29-data-model-decisions-after-s1-2.md` settled four things under the first spec.

1. **Destructive migration.** That decision limited the wipe-on-schema-change fallback to debug builds before real data reached the phone. It is replaced. The cache is now disposable, because the next sync pulls it again, so the only real data a wipe can destroy is unsent notes in the outbox. The tickets the decision names (S7-1b, S7-2, P-5) are numbers from the first backlog, and no ticket in the v0.2 backlog carried the work. S6-4b now does; see "Closed with this note".
2. **`nextStepDue` on a call record** stays, as a field of the outbox row. Its open question, whether saving the form also sets the application's own next-step date, is now a server question for S6-4, because the phone no longer writes applications.
3. **Match score as a whole number** is no longer a phone matter. The ticket that builds CR-10 decides its shape.
4. **A contact named "Hiring Panel".** That rule was for the phone's add-a-number form, which the first release no longer has. Whether the default applies where contacts are created is for S2-2. (S2-2 settled it on 2026-12-01: it applies on the server; see C-13.)

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-1 | UUID ids. The eight statuses. E.164 normalisation that agrees with the phone's, proved on one file of cases both suites read. The shape of `source`, which the phone holds as a fixed list of four today |
| S2-2 | Whether a contact saved without a name gets the "Hiring Panel" default |
| S2-4 | With `security-reviewer`: what the phone does with its cache when its token is refused. [Settled on 1 December 2026: the cache is kept. See C-02, "Addition, S2-4", ruling 8.] |
| S2-5 | Every application with its contacts and numbers, and prep-card state for the live ones. Each application's creation time. The response is a complete state, so the phone can replace its cache from it |
| S4-1 | Schema version 2 as in the table above, with the creation-time tie-break and the read transaction around the caller lookup. Destructive migration is acceptable: nothing real is on any phone. The DAO, cascade and demo tests change with it, and the two removed DAOs leave `di/`. The demo reader keeps reading the snapshot, match-score and call-log sections of `demo-set.json`, because it rejects keys it does not know, and S2-6 still needs the snapshot and call-log sections; only the loader stops inserting them. Demo applications get a creation time. The Android normaliser tests read S2-1's file of number cases. What a failure of the lookup's read transaction gives. Comments in the Android sources still name tickets from the first backlog and are corrected as files are touched |
| S4-2 | What the screen says about unsent notes at sign-out. What S2-4 decides about the cache when the token is refused |
| S4-3 | Replacement in one transaction. The retry and refusal rules for the outbox |
| S4-5 | Demo mode beside a signed-in account: that the live count today includes demo applications (`2026-11-29-demo-data-format.md`), and what the after-call form does after a call matched to a demo contact |
| S5-3, S6-3 | What the alert's tap opens when there is no cached card |
| S6-4 | The cases listed under "The outbox", the same record for a repeated id, and the application's next-step date |
| S6-4b (new) | A schema change must not wipe unsent notes once the form is used on the real phone |

The files in `demo-data/` are not changed by this note. The job ads, resume and call notes there are still the source for the server-side demo corpus (S2-6).

## Still open

- **What the phone does with a status or a `source` value it does not know.** Today reading such a row fails, and the caller matcher falls back to the live count. With the server as the source, a newer server could send one. S4-1 decides, with one constraint: an unknown value must not make a contact unreadable on the call path. [Closed by S4-1 on 8 December 2026: see "Addition, S4-1" at the end of this note.]

## Closed with this note

- **Protecting unsent notes from a schema change.** `CLAUDE.md` allows destructive migration until `v0.1` is tagged. From the first real note written on the real phone, a schema change would wipe whatever is still waiting in the outbox. That moment is S6-4, earlier than S7-2, and no v0.2 ticket covered it. Ticket S6-4b is added to `docs/BACKLOG.md` (ruling 7): before the form is used on the real phone, either the outbox table has a tested migration or the destructive fallback is turned off. The migration rule in the root `CLAUDE.md` gains one sentence pointing to it, which Benjamin approved on the same day.

## Addition, S2-5: the sync route (1 December 2026)

Benjamin ruled on two points before the build.

1. **One response.** The route returns every application of the signed-in user, with its contacts and numbers, in a single reply. That matches the all-or-nothing replace above. The alternative was pages with a cursor, which lets an application edited between two pages give the phone a mixed picture. At the server's limits one reply can be tens of megabytes, so the route has its own rate limit and Stage 3 sizes the server for it (C-13). [Corrected on 2 December 2026: "tens of megabytes" was too low by about ten times. The figures are under "Known and accepted" below, and the ruling was put to Benjamin again with them: see "Ruled after the reviews".]
2. **Sync sends the titles of linked documents and meetings.** For each application it sends the title and kind of each linked document and the title and date of each linked meeting, so the phone can show what was sent. It never sends their text or files. The frozen copy itself stays on the server (C-14). This changes the table at the top of this note: the phone's cache gains two tables for these titles, which S4-1 adds.

Decided within the plan:

- **The route accepts a device token and no session** (C-02, rulings 2 and 3), and returns only what its user owns (C-13, C-15).
- **Linked titles are read as the application's detail route reads them:** only those whose document or meeting the user's role can read now (C-14, C-15).
- **A blank text field is sent as null,** never as an empty string, and above all `source` (C-13).
- **Prep-card state is sent as null for every application until S6-2,** which fills it for live applications. The field is in the reply from the start so the phone's reader does not change.
- **Status history is not sent.** The phone has no table for it in the first release (CR-11 is later).

Decided in the build (2 December 2026):

- **The route is `GET /api/sync`, and the reply is a plain JSON list of applications,** newest first by `created_at`, then by id. An account with no applications gets an empty list. Nothing wraps the list, so adding a server time or a version number later would change the reply's shape and the phone's reader with it.
- **Names are the detail route's.** Each application carries the detail route's fields under the detail route's names, then `contacts` (each with its `phone_numbers`), `documents`, `meetings` and `prep_card`. A linked document is `document_id`, `title` and `kind`. A linked meeting is `meeting_id`, `title` and `meeting_date`. The orders under an application are the detail route's as well. `backend/docs/api-contract.md` lists every field.
- **`updated_at` is sent. A number's `valid` flag is not:** the phone does not store it, and working it out means parsing every number in the reply.
- **One state of the data.** The reply's reads run in one read-only database transaction at REPEATABLE READ. A write that commits while a sync is being read is either wholly in the reply or wholly absent from it. The reads take no row locks, so a sync and a write of data never wait for each other. This relies on the request not already being inside a transaction. If `ATOMIC_REQUESTS` were ever turned on, the route would fail with a 500 instead of quietly losing the guarantee, and a test pins that.
- **A fixed number of queries,** whatever the size of the account.
- **Only GET.** Every other method is refused with 405, HEAD and OPTIONS included.
- **The rate limit is 10 a minute for each user,** in its own scope, `sync`. The phone syncs when the app opens and on a periodic background job (SPEC section 7), so it needs far fewer. S4-3, which builds that job, may lower the figure once `docs-researcher` has confirmed the shortest period Android allows for it.
- **Only the empty string counts as blank.** The routes trim text before they store it, so a text of spaces alone is never stored.

Ruled after the reviews (2 December 2026). `security-reviewer` passed the build and `requirements-auditor` failed it on the record and on tests. Two points went to Benjamin:

- **One response stands, with the size corrected.** Benjamin had ruled on a figure of tens of megabytes, which the orchestrator gave him and which was wrong. With the corrected figures below in front of him he kept one response. Stage 3 measures the reply and limits it.
- **A linked document whose kind is blank or not one of the four is tolerated.** Before this ruling such a link made the whole sync, and the application's detail route, fail with a 500. The routes refuse such a kind. The model and the linking module (`backend/apps/applications/links.py`) do not check it, so it can exist only through a write that does not go through a route, and no code makes one. Now it sorts after the known kinds on both routes, and sync sends its kind as stored, null when blank. One bad row no longer stops the phone syncing. The ruling includes the phone's side: it reads such a kind as `other` (S4-1).

Known and accepted:

- **The whole reply is built in memory before it is sent, and at the limits it is large.** It has not been measured at the limits. By arithmetic, the limits allow 1,000,000 phone numbers (2,000 applications, 50 contacts each, 10 numbers each). At 93 bytes or more each, for a number of 12 characters with no label, and with 100,000 contacts on top, the floor is about 110 MB of JSON when every optional text is empty and nothing is linked. `security-reviewer` ran a script outside the server that put the memory for the numbers alone at about 0.74 GB, so one request at the limits needs more than 1 GB. By the same arithmetic an account of 200 applications, each with three contacts and two numbers a contact, is under 1 MB unless its notes are long. Only the account's owner, signed in with a session, can fill an account; a token cannot add an application, a contact or a number. The rate limit does not protect the server here, because ten syncs can be in flight at once. [6 December 2026: no longer. S3-2b measured the reply and allows one sync in flight for each user and one for the whole server; see "Addition, S3-2b" and "What S3-2b built" below.]
- **A token revoked while a sync is being read does not stop that sync** (C-02: a revoke takes effect on the next request). In the same way, a document or meeting narrowed while a sync is being read can still be in that reply, which is the state at the moment its reads began.
- **A refused method counts toward the rate limit.** The 405 comes after the limit is checked.

For later tickets:

- S3-2 and S3-5 measure the reply at the limits. They allow one sync in flight for each user and a cap for the whole server, as `backend/apps/api/ask_slot.py` and `transcription_slot.py` do for their routes. If the server cannot hold a reply at the limits, the limits are lowered or the reply is streamed. The proxy's buffering and timeouts are set with a large reply in mind. [6 December 2026: S3-2b measured the reply at the limits and built both caps, one sync in flight for each user and one for the whole server; see "Addition, S3-2b" and "What S3-2b built" below. The limits stay as they are for now and are decided at S3-4b (Benjamin's ruling 3 on the measurement).]
- S3-2's fix for the empty session row (C-02) covers this route, with a test. [6 December 2026, S3-2b: done, on every route; the sync's tests are in `backend/apps/api/tests/test_dead_session_cookie.py`.]
- [6 December 2026: S3-2 is now three tickets (C-21, ruling 1). In the two lines above, "S3-2" means S3-2b: the sync caps, the measurement of the reply, which C-21 asks to be taken through the proxy ("For later tickets", a reviewer's proposal), and the session-row fix. S3-2a left the proxy's buffering and timeouts at Caddy's defaults, none of which cuts a long reply (C-21, finding 1).]
- If Stage 3 adds error reporting that captures local variables, it is turned off for this route. Its variables hold the whole reply: names, emails, numbers and notes.
- S2-6's loader links through the linking module, which does not check the kind. The loader passes one of the four.
- S4-1 reads `prep_card` as an object that may be null, adds the two tables for linked titles, and reads a kind that is null or unknown as `other`, as ruled above.
- S7-1d's detail page can receive a link whose kind is an empty string or unknown (the contract's CR-02 section), and does not fail on it.
- S4-3 never treats a failed sync as an empty list: not a 500, a timeout or a reply it cannot read. Otherwise one bad reply would wipe the cache.
- S6-2 decides what `prep_card` holds and fills it for live applications. A stored card is checked again, or thrown away, when a source it was made from is narrowed, unlinked or deleted, so that sync never carries its content after access has ended.

## Addition, S3-2b: the sync reply measured (6 December 2026)

Measured by `django-backend` for S3-2b, step 1, as "For later tickets" above and C-21 ("For later tickets", S3-2b) ask. No code changed. Only what was measured is here. Where a figure is sampled, differenced or inferred, it says so. The logs and scripts are in the session's scratch folder, outside the repository. MB here is 1,000,000 bytes.

**The machine.** A Lenovo ThinkPad 21QR: AMD Ryzen AI 7 PRO 350, 8 cores and 16 threads, 23.65 GB of memory as Windows 11 reports it. Docker Desktop 29.9.3 and Compose 5.7.0 on WSL2, kernel 6.18, cgroup v2. Docker's VM had 11.5 GiB (12,351,856,640 bytes). There is no `.wslconfig`, so that is WSL2's default of half the memory. The figures are from this machine, not from a VM of the size the server will run on.

**Method.**

- **The stack.** S3-2a's image, not rebuilt, in a new `callready-hosted` stack with a new database and a throwaway `deploy/.env` whose provider keys were empty. The image's copy of every module the sync uses hashed the same as the tree.
- **The memory limit.** The server container was limited to 3 GiB with no swap (`docker update --memory 3g --memory-swap 3g`), at run time and not in the Compose file. One run used 1 GiB. The database and the proxy had no limit.
- **The limits,** read from `apps/core/constants.py`: 2,000 applications per owner, 50 contacts per application, 10 numbers per contact.
- **Two synthetic Applicant accounts** on `@example.test` addresses, filled by a script in a one-off container with `bulk_create`. Each application got its first status event, as the routes write it. The counts below were read from the database after the fill.
  - **Account L, at the limits:** 2,000 applications, 100,000 contacts and 1,000,000 numbers, every application at 50 contacts and every contact at 10 numbers. This is this note's floor case: every optional text empty, every date null, nothing linked. A contact's name is "Hiring Panel", which is what a contact saved with no name is stored as. Every number is one of the 12 ACMA fiction mobiles, 12 characters in E.164, with no label. The database then held 187 MB for `phone_numbers` and 13 MB for `contacts`.
  - **Account E, everyday:** 200 applications, 600 contacts and 1,200 numbers, with short notes, a name, organisation, role and email on each contact, and a label on each number.
- `VACUUM (ANALYZE)` ran on the four tables after the fill, as autovacuum would after a bulk load.
- **The calls.** Each account's device token came from the real sign-in route, through the proxy. Each sync was `curl.exe` through the proxy, at `https://callready.localhost:8443/api/sync`, with the token and with `Accept-Encoding: gzip`, as the phone's HTTP client sends. Runs were at least 10 s apart, within the `sync` rate.
- **Memory, read three ways.**
  - The cgroup's `memory.peak`, inside the server container. It is exact, but only since the container last started: the cgroup mount is read-only, so it cannot be reset.
  - Waitress's own peak RSS (`VmHWM` of process 1), reset before each run through `/proc/1/clear_refs`. Exact for each run.
  - The cgroup's memory sampled every 0.1 s from inside the container, and `docker stats` sampled about every 2 s for all three containers. The sampler, about 10 MB, ran inside the server's cgroup and is in every container figure.
- **Times** are curl's, counted from the moment the request was sent (`time_pretransfer`), so the TLS handshake is left out.
- **Statements.** PostgreSQL logged every statement with its duration during the runs (`log_min_duration_statement = 0`, set by `ALTER SYSTEM` and reset afterwards).
- **The order.** The three containers were restarted before account E. L1 to L3 followed on that one server process. L4 to L6 were added to the brief's three, to see whether the memory left after each sync levelled off. The server was restarted before the run of two at once, and again before the timing script below. The 1 GiB run followed the script on that process, which had served no request.

**The runs.** "At rest" is the container's memory before the request. "Waitress peak" is process 1's peak RSS in that run. "Container peak" is the cgroup's. "Left after" is the container's anonymous memory 5 to 10 s after the last byte.

| Run | Limit | Status | Reply bytes | First byte | Last byte | At rest | Waitress peak | Container peak | Left after |
|---|---|---|---|---|---|---|---|---|---|
| E | 3 GiB | 200 | 359,497 | 0.08 s | 0.08 s | 119 MB | 102 MB | 129 MB, sampled | 85 MB |
| L1 | 3 GiB | 200 | 108,814,001 | 12.2 s | 13.0 s | 123 MB | 1,135 MB | 1,272 MB | 1,010 MB |
| L2 | 3 GiB | 200 | 108,814,001 | 13.2 s | 13.9 s | 1,163 MB | 1,315 MB | 1,451 MB | 1,190 MB |
| L3 | 3 GiB | 200 | 108,814,001 | 13.7 s | 14.4 s | 1,343 MB | 1,489 MB | 1,626 MB | 1,363 MB |
| L4, added | 3 GiB | 200 | 108,814,001 | 13.4 s | 14.0 s | 1,405 MB | 1,661 MB | 1,798 MB | 1,536 MB |
| L5, added | 3 GiB | 200 | 108,814,001 | 14.1 s | 14.8 s | 1,689 MB | 1,833 MB | 1,971 MB | 1,708 MB |
| L6, added | 3 GiB | 200 | 108,814,001 | 14.2 s | 14.9 s | 1,862 MB | 2,004 MB | 2,142 MB | 1,879 MB |
| L, two at once, one token, new process | 3 GiB | 200 and 200 | 108,814,001 each | 26.4 s and 24.3 s | 27.4 s and 27.2 s | 54 MB | 1,919 MB | 2,133 MB | 1,794 MB |
| L, new process | 1 GiB | 502, from the proxy | 0 | 11.5 s | 11.5 s | 54 MB | 1,055 MB or more when killed, sampled | 1,074 MB, the limit | killed |

- Every container peak for L1 to L6 and for the run of two at once is exact: each run passed every peak since the start. E's peak since the start was the server's own start-up, so E's figure is sampled.
- Every reply at the limits held 2,000 applications, 100,000 contacts and 1,000,000 numbers. All eight were byte for byte the same. Account E's reply parsed as JSON with 200, 600 and 1,200.
- **Statements.** Every sync, E and L alike, sent 11 statements. The first requests after a server start sent up to two more, Django's type lookups. The 11 are setting the time zone on a new connection, the token lookup, `BEGIN`, the `SET TRANSACTION`, the role, the five reads and `COMMIT`. Run alone, the numbers read took 745 to 905 ms and the contacts read 73 to 112 ms. Everything else took under 15 ms together. In the run of two at once the numbers reads took 1,389 and 3,231 ms.
- **Where the time goes.** A timing script, outside Waitress and outside the repository, ran in the server container. In it, `one_snapshot()` with `sync_reply()` took 9.9 s, of which about 0.9 s was the statements. DRF's `JSONRenderer` took 1.0 s for the 108,814,001 bytes. The whole DRF view took 10.4 s and 11.9 s on two calls, plus 1.0 s each to render. By difference, L1's 12.2 s to first byte is about 1 s of database, about 9 s of Python building the reply, about 1 s of rendering, and the rest Waitress and the proxy.
- **How long a slot would be held.** From the request sent to the last byte delivered: 13.0 to 14.9 s for one sync alone, and 27.2 and 27.4 s for two at once. The view alone took 10 to 12 s in the timing script. How long Waitress's thread stays held after the view, while the proxy reads the reply, was not measured. [6 December 2026, the build: a slot is not held to the last byte. It is released when Waitress has taken the reply into its own buffer, which Waitress's source shows comes before the client has read it. Measured, the server's slot was free again 9.7 to 14.5 s after a sync's request in three runs on the working tree's code, also when the client's last byte came at 63.9 s, and 26.3 to 31.7 s after it in one run on the rebuilt image with the laptop on battery. See "What S3-2b built".]
- **The database and the proxy stayed small.** The database container's peak since its restart rose from 49 MB to 81 MB across every run. Its anonymous memory stayed at 8 to 10 MB, and the rest was page cache. The proxy's peak rose 12.6 MB during L1, to 40.0 MB, and was 43.5 MB at most. `docker stats` sampled the database at 57 MB or less and the proxy at 20 MB or less.
- **Logs.** No run wrote a line to `waitress.log` or `errors.log`, the 1 GiB run included. The proxy's error log recorded that run's 502, with `Authorization` shown as `REDACTED`.

**What the figures show.**

1. **One sync at the limits needs about 1 GB.** On a newly started process, Waitress's peak was 1,135 MB, up 1,034 MB from 102 MB at rest. The container's peak was 1,272 MB, which includes 108.8 MB of page cache for the spool file (point 3). Memory rose steadily for the 12 s of building and rendering.
2. **The reply is not compressed.** The proxy has no `encode` directive and Django has no compression middleware. With `Accept-Encoding: gzip` sent, every reply came back with no `Content-Encoding`, and with `Content-Length: 108814001`.
3. **Waitress wrote the whole reply to a file as well.**
   - Waitress held an unlinked file in `/tmp` of exactly 108,814,001 bytes. It was seen through `/proc/1/fd`; `ls` and `du` do not show it.
   - It stayed open after the last byte, beside the proxy's kept-alive connection. It was released 59.4 to 60.4 s after the last byte, which is the proxy's `keepalive 60s`.
   - A sync within those 60 s, on the same connection, reused the file. Two syncs at once held two files, 217.6 MB.
   - Its pages count as file memory in the server's cgroup. Account E's reply, 0.36 MB, made no such file.
4. **The memory is not given back, and it grows with each sync.**
   - Over six syncs in a row on one process, the anonymous memory left after each was 1,010, 1,190, 1,363, 1,536, 1,708 and 1,879 MB: about 174 MB more each time.
   - Waitress's peak rose in step: 1,135, 1,315, 1,489, 1,661, 1,833 and 2,004 MB. It had not levelled off after six.
   - With no request for 150 s (36 to 186 s after L3's last byte), anonymous memory did not fall at all.
   - The only release seen came at the start of the next sync. In L2 to L6, anonymous memory fell by 598 to 640 MB within 1.4 to 2.3 s of the request (sampled), before the new reply grew.
5. **Part of a reply outlives its request.**
   - In the timing script, deleting the DRF response left the whole reply in memory: RSS stayed at 1,033 MB and the objects Python tracks did not change. Then a garbage collection found 208,034 unreachable objects, and RSS fell to 329 MB.
   - A plain list built by the same functions was freed as soon as it was deleted.
   - So the response is kept by a reference cycle, and lives until Python's cyclic collector runs. An idle server does not run it.
   - In the script, a second call in the same thread did not raise the peak (1,033 MB, then 1,038 MB): the collector freed the first reply during the second call.
   - Why Waitress's floor still rises by about 174 MB a sync was not established. One possible cause, not tested: each sync runs on another of Waitress's 24 threads, and memory freed by one thread is not reused by the next.
6. **Two syncs at once add memory, and are no faster.**
   - On a newly started process, Waitress's peak was 1,919 MB and the container's 2,133 MB. One sync on a new process (L1) gave 1,135 MB and 1,272 MB.
   - Both replies were complete. Each took 24 to 26 s to its first byte and about 27 s to its last, about twice one sync's time. Two at once took as long as two in a row. That fits Python running one thread's code at a time; it was not tested further.
7. **At 1 GiB the server is killed, and it comes back by itself.**
   - The kernel killed Waitress 11.5 s into the request. Docker's events show `oom`, then `die` with exit code 137 0.42 s later.
   - The client got `502 Bad Gateway` from the proxy, with an empty body, after 11.5 s.
   - Docker restarted the container 0.20 s after the `die` (`restart: unless-stopped`), and Waitress logged that it was serving 3.1 s after that. The next request through the proxy, about 5 s after the 502, got Django's answer.
   - Afterwards Docker's `OOMKilled` flag read `false`, because the restart had reset it. The kill shows only in Docker's events.
   - Inferred, not tested: any other request in the process at that moment would have been lost with it, and the restart empties the in-memory rate counters and slots (C-21, "The worker count").

**Against this note's arithmetic.**

- **"About 110 MB of JSON": right.** The reply was 108,814,001 bytes. One number's entry is 93 bytes and a comma, the figure in "Known and accepted".
- **"More than 1 GB" for one request: right.** Waitress rose by 1,034 MB on a new process, to 1,135 MB, and the container peaked at 1,272 MB. `security-reviewer`'s 0.74 GB for the numbers alone was not measured on its own. In the timing script, building the reply before rendering left RSS 815 MB above its start, with a peak 903 MB above it.
- **What the arithmetic did not foresee:**
  - the memory is not given back after a sync, and grows by about 174 MB with each one;
  - the reply is also written whole to a file, kept for 60 s after the last byte;
  - two syncs at once take about twice the memory of one, and twice the time each.

**Not measured.**

- A Linux VM, or fewer cores. The figures come from Docker Desktop on WSL2, with 16 threads.
- Whether the growth in point 4 ever levels off, for example once all 24 threads have served a sync. By arithmetic alone, at about 174 MB a sync, the 3 GiB limit would be reached after about 12 syncs from a fresh start. That was not run.
- A slow client. curl on loopback read each reply of a sync run alone in 0.6 to 0.8 s after its first byte. A phone on mobile data would keep the connection and the spool file open far longer.
- The session-row fix is the build step's, not this measurement's.

Benjamin sets the whole-server figure from these.

**Benjamin's rulings on the measurement (6 December 2026).** The orchestrator's record of the answers he gave the same day: three after the measurement, one after the build, one after the run on the rebuilt image and two after the reviews.

1. **The whole-server figure is 1.** One sync runs at a time on the whole server; a second is refused with 429 and the
   `sync_busy` code. Two at once gain no speed, and one at the limits is all a 2 GB machine holds from a fresh process.
2. **The memory kept after a sync is fixed in S3-2b.** A cap limits how many syncs run at once; it does not stop the growth
   in point 4. The build releases the reply once it is handed over, looks for the cause of the rest, and the six syncs in a
   row are measured again. If the growth cannot be stopped, that goes back to him before the commit.
3. **The account limits stay as they are for now, and are decided at S3-4b,** when the machine size is chosen, from these
   figures. C-21's "For later tickets" carries the item under S3-4b.
4. **The creep that remains is accepted, and recorded for S3-4b** (his fourth answer, after the build). The build
   stopped the growth in the peak. The memory left after a sync still rises under that peak, by about 12 to 18 MB a sync on average over the series measured (single steps ran from 5 to 35 MB), and
   whether it stops was not established ("What S3-2b built", below). C-21's S3-4b list carries a check of it on the
   chosen machine.
5. **`Retry-After` is 60 seconds on both refusals** (his fifth answer). The build first proposed 30, about twice the
   hold measured then. On the rebuilt image, with the laptop on battery, a sync at the limits held the server's slot
   for about as long as 30 s ("What S3-2b built", below), so a phone that waited the 30 s out could have been refused
   once more. A hosted machine with a shared core may be nearer the slow figure than the fast one.
6. **Two consequences of the one slot are accepted while one account syncs.** `sync_busy` tells a signed-in device
   that another account is syncing, and an account filled to the limits can keep the slot busy so that other
   accounts cannot sync. Neither can happen while one account syncs. They are revisited before a second syncing
   account exists (C-21, "For later tickets", S3-4b item 5).
7. **A failed sync's reply lingering in memory is recorded, not fixed here.** When the release middleware frees the
   slots after a failure, the reply stays until Python's collector runs ("What S3-2b built", below). C-21's S3-5
   list carries it.

The stack was stopped, not removed. The build step reuses its database.

## What S3-2b built (6 December 2026)

Recorded by `django-backend` for S3-2b, step 2. Only what was run or read is here. Unless a passage says "rebuilt image", each after-figure was measured with the working tree's code mounted read-only into a one-off server container of the same stack (`backend/apps` and `backend/config` over the image's copies), with the image's own command and a 3 GiB limit, through the proxy. The checks on the two rebuilt images are under "On the rebuilt image" and "On the second rebuilt image", below. The logs and scripts are in the session's scratch folder, outside the repository.

**The constants** (`backend/apps/core/constants.py`, each with its reason beside it):

| Constant | Value | Why |
|---|---|---|
| `MAXIMUM_SYNCS_IN_FLIGHT` | 1 | Benjamin's ruling 1 above |
| `SYNC_IN_FLIGHT_CODE` | `"sync_in_flight"` | This user's own sync is still running (C-21, ruling 5) |
| `SYNC_BUSY_CODE` | `"sync_busy"` | Another user's sync holds the server's slot |
| `SYNC_REFUSED_RETRY_SECONDS` | 60 | Benjamin's ruling 5 above. The server's slot was free again between 9.7 and 14.5 s after a sync's request in three runs on the working tree's code, and between 26.3 and 31.7 s in one run on the rebuilt image with the laptop on battery (below). Sixty is about twice the slow run's upper bound. The build first proposed 30 |
| `SYNC_SLOT_TIMEOUT_SECONDS` | 300 | Matters only if a release is missed (below, "What can still miss it"). About ten times the longest hold measured, the 26.3 to 31.7 s of the run on battery |

**The slots** (`backend/apps/api/application_sync_slot.py`). They are built as `transcription_slot.py`'s are: `cache.add` on the default cache, a fresh token for each take, and a release that deletes a key only while it still holds that token.

- **Why one process makes this sound.** `cache.add` is atomic because the default cache is a per-process `LocMemCache`, and the server runs one Waitress process (C-21, "The worker count").
- **What a second process would break.** Each process would hold its own slots, so a user could have one sync per process in flight, and the server one per process.
- **The order.** The token's 401, then the rate's 429, then the 405 for any method but GET. Then, for a GET, `sync_in_flight`, then `sync_busy`. A request refused with `sync_busy` gives its own user slot back at once.
- **What a refusal costs.** One request of the user's 10 a minute, as on the transcription route. It runs none of the five reads: its only queries are the authenticator's, the token's lookup and, at most once an hour, the write of the token's last use. The tests, with a new token, see the lookup alone.

**Where the slots are released: at the response's close.** `SyncView.get` returns a `SyncResponse` that holds the slots.

- **Why the close.** Waitress 3.0.2 copies the reply's one chunk into its own output buffer, which spills to a spool file above 1 MB. It then returns from the write and closes the response (`waitress/task.py`, `execute`; `channel.py`, `write_soon`). So the slot is free once Waitress holds the bytes, not when the client has them.
- **Measured** (`21-hold-normal.log`, `22-hold-slow.log`, `23-hold-disconnect.log`). Account L synced while account E tried every 3 to 4 s, and a second L request was sent at 2 s. The times below are from the start of L's request.
  - The second L request got `sync_in_flight`, and E got `sync_busy`, each with `Retry-After: 30`, the value then; ruling 5 made it 60.
  - With a normal client, L's last byte came at 12.3 s. E was refused at 9.7 s and got its 200 at 13.5 s.
  - With L limited to 2 MB/s, L's first byte came at 12.1 s and its last at 63.9 s. E was refused at 11.1 s and got its 200 at 14.5 s, about 50 s before L had read the reply.
  - With an L client that gave up after 3 s, E was still refused at 10.3 s and got its 200 at 14.0 s. A client that leaves does not end the work: the reply is still built, and the slot is freed after it.
- **Every path releases, once.**
  - On success, at the close, under Waitress and under Django's test client, which also closes a response once it has taken it.
  - On an exception while building, in `get` before it re-raises.
  - On an exception while rendering, in `SyncResponse.rendered_content`. Django then answers its own 500 and never closes that response.
  - When another response leaves in the sync's place, in `ReleaseSyncSlotsMiddleware` (`backend/apps/api/application_sync_slot.py`), directly below `NeverCacheApiMiddleware` in `MIDDLEWARE`. `get` also keeps its slots on Django's request. When the response coming back up is not the `SyncResponse` holding them, the middleware releases them. That covers a later middleware raising after the view, so that Django answers for the exception instead: a 500 for a database failure, and a 400 for Django's `SessionInterrupted`, which the session middleware raises from `process_response` when a live session's row is gone at the save. It also covers a middleware answering in the sync's place with a response of its own.
  - A second release does nothing, so a late close cannot free a later sync's slots.
- **Why the middleware is there** (`security-reviewer`, round 1). A session cookie holding a NUL, `sessionid="aaaaaaaa\000bbbbbbbb"`, sent with any live device token, made the session middleware's lookup fail after the view. psycopg refused the NUL with a `DataError`, Django answered 500, the sync's response was never closed, and both slots stayed held for the 300 s timeout. So one request from any account stopped every sync on the server for five minutes. The session fix below stops that cookie reaching the database; the middleware closes the class of failure, whatever the cause.
- **What can still miss the release:**
  - the process being killed or dying before the release runs;
  - a server that never closes the response it was handed;
  - `NeverCacheApiMiddleware`, the one middleware above the release middleware, raising after the view, where its only work is adding cache headers;
  - Django's WSGI handler failing after the middleware stack has returned the sync's response and before the server has it. Django 5.2's `BaseHandler.get_response` and `WSGIHandler.__call__` build the status line and the headers and call `start_response` with nothing around them, so such a failure leaves the response never handed over and never closed (read in the installed Django's `core/handlers/base.py` and `wsgi.py`).
  - A restart empties the slots in the first case, since they live in the process's own cache; the timeout covers the other three.
- **A known gap: a failed sync's reply lingers** (the reviewers' finding in round 2).
  - When `ReleaseSyncSlotsMiddleware` frees the slots, after a replaced response or an exception after the view, the `SyncResponse` is never closed. The same holds when `rendered_content` frees them after a render failure.
  - So its two reference cycles are not cut, and its reply stays in memory until Python's collector runs.
  - `security-reviewer` measured the server container's anonymous memory at 1,003 to 1,004 MB from just after a database failure after the view to 21 s later (its `probe6.log`). A first sync closed normally left 398 to 407 MB (configurations B, C and D, and the first rebuilt image, above).
  - The reviewer infers from runs A and B that the collector frees it early in the next sync; that was not tested.
  - Benjamin ruled that it is recorded, not fixed here, and carried to S3-5 (ruling 7 above; C-21, "For later tickets", S3-5 item 11).

**The memory kept after a sync.**

1. **The reply is let go at the close.** DRF's `rendered_content` stores the response in its own `renderer_context`, and that context holds the view, whose `response` is the response. `SyncResponse.close()` cuts both links. With the garbage collector off, a closed sync response is then freed by reference counting alone. That holds called as a view and through Django's WSGI handler, as Waitress calls it. With the same close minus the two cuts, it stays alive until a collection (tests below).
2. **That alone did not stop the climb** (configuration B below). The memory left after the first sync fell from 1,010 MB to 398 MB. But each later sync still raised the peak by 171 to 183 MB and the memory left after by 182 to 198 MB.
3. **The cause: memory kept per thread.** One change at a time, with six syncs in a row each time:
   - With Waitress on one thread and glibc's default allocator (configuration D), so every sync ran on the same thread, the peak stopped rising after the second sync.
   - With all 24 threads and at most two glibc malloc arenas (`MALLOC_ARENA_MAX=2`, configuration C), the peak stopped rising after the third.
   - So with the default, each sync that ran on another thread grew memory that the next thread did not reuse. glibc gives threads arenas of their own by default. That the arenas are the mechanism is inferred from these two results, not traced inside the process.
4. **The fix.** `MALLOC_ARENA_MAX: "2"` is written into the server's `environment` in `backend/deploy/compose.yml`, beside its reason. Every one-off command of the service shares it. No image change is needed.
   - Its cost: threads that call malloc at the same moment share two arena locks instead of having their own.
   - The sync took as long with it as without: first byte at 10.9 to 12.7 s with it (C and E below), and 11.2 to 12.3 s without (B), one client at a time.
   - Other routes' times under load with it were not measured.

Six syncs at the account limits in a row, one at a time, each figure in MB.

- **A** is S3-2b step 1's runs, before this ticket, on the image.
- **B** cuts the cycles only, with glibc's default allocator.
- **C** cuts the cycles and sets `MALLOC_ARENA_MAX=2`, passed with `-e` at run time; the second group of six ran on the same process.
- **D** is the diagnostic, not the fix: the cycles cut, the default allocator, Waitress with one thread.
- **E** is the final configuration, `compose.yml`'s own environment. Its process had already done three syncs at the limits (the hold runs above), so these are its 4th to 9th.

"Waitress peak" is process 1's peak RSS for that run, exact. "Container peak" is the cgroup's peak since the container started, exact. "Left after" is the container's anonymous memory 5 to 10 s after the last byte.

| Configuration | Waitress peak, runs 1 to 6 | Container peak, runs 1 to 6 | Left after, runs 1 to 6 |
|---|---|---|---|
| A, before (image) | 1,135, 1,315, 1,489, 1,661, 1,833, 2,004 | 1,272, 1,451, 1,626, 1,798, 1,971, 2,142 | 1,010, 1,190, 1,363, 1,536, 1,708, 1,879 |
| B, cycles cut | 1,133, 1,316, 1,487, 1,660, 1,832, 2,004 | 1,331, 1,514, 1,686, 1,858, 2,031, 2,203 | 398, 596, 789, 981, 1,171, 1,353 |
| C, cycles cut and two arenas | 1,130, 1,201, 1,318, 1,210, 1,319, 1,210 | 1,235, 1,309, 1,424, 1,424, 1,424, 1,424 | 398, 601, 636, 651, 665, 682 |
| C, the next six on the same process | 1,320, 1,211, 1,320, 1,212, 1,321, 1,320 | 1,425, 1,425, 1,426, 1,426, 1,426, 1,426 | 693, 707, 727, 732, 746, 764 |
| D, one thread, default allocator (diagnostic) | 1,131, 1,148, 1,147, 1,148, 1,147, 1,148 | 1,234, 1,251, 1,251, 1,251, 1,251, 1,251 | 404, 438, 452, 465, 470, 476 |
| E, final, the 4th to 9th syncs of its process | 1,321, 1,322, 1,322, 1,322, 1,322, 1,322 | 1,426, 1,427, 1,427, 1,427, 1,427, 1,427 | 710, 736, 741, 750, 765, 772 |

- Every one of these runs answered 200 with 108,814,001 bytes holding 2,000 applications, 100,000 contacts and 1,000,000 numbers. None wrote a line to `waitress.log` or `errors.log`.
- **What stays open.** With two arenas, the memory left after still rose under a peak that did not rise over C's twelve syncs or E's six. Per series, from the table's figures before rounding: over C's runs 3 to 12, 14.2 MB a sync on average, single steps 5.1 to 19.3 MB; over E's six, 12.4 MB on average, steps 5.0 to 26.4 MB; over the rebuilt image's runs 3 to 6, below, 18.1 MB on average, steps 7.7 to 23.9 MB. The steps into C's and the rebuilt image's third runs were 34.4 and 23.8 MB, and their first steps 203.8 and 197.6 MB. E's six began on a process that had already done three syncs at the limits.
  - Resident memory at rest cannot exceed the process's peak, so that creep stayed within memory the process already reached. That is inferred from the flat peak.
  - Whether the creep stops was not established.
  - Returning freed memory to the system after each sync (`malloc_trim`) was not tried.

**On the rebuilt image** (6 December 2026, after every file edit of this ticket's first round that reaches the image).

- **The image.** Built once (`30-build.log`). All 176 files under `config/`, `apps/`, `scripts/`, `deploy/` and `manage.py` in it have the same SHA-256 as the working tree, and it holds no test file (`31-hash-compare.log`). S3-2a counted 175; the one more is `application_sync_slot.py`.
- **The stack.** Its three containers were recreated from it on the existing volumes, so the filled database stayed: 2,200 applications, 100,600 contacts, 1,001,200 numbers. The server was given its 3 GiB limit again. Waitress's own process environment held `MALLOC_ARENA_MAX=2` (`32-recreate-and-env.log`).
- **On battery.** During these runs the laptop ran on battery, at 12% charge and discharging, on the Balanced plan. That is my observation at the time, read with PowerShell (`Win32_Battery`, `Win32_Processor` and `powercfg /getactivescheme`) after the six runs, and not saved to a log. The power state during the earlier runs was not recorded. In each sync the server used one core fully, as in the earlier runs, but built the reply about half as fast. So this table's times are not comparable with the earlier ones. Its memory figures are.

Six syncs at the account limits in a row on the rebuilt image (`33-series-rebuilt.log`), each figure in MB unless it is a time:

| Run | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Status and bytes | 200, 108,814,001 | 200, same | 200, same | 200, same | 200, same | 200, same |
| Waitress peak | 1,023 | 1,310 | 1,210 | 1,319 | 1,210 | 1,319 |
| Container peak | 1,210 | 1,497 | 1,497 | 1,505 | 1,505 | 1,505 |
| Left after | 407 | 604 | 628 | 652 | 660 | 682 |
| First and last byte, on battery | 27.3 s, 30.1 s | 27.5 s, 30.3 s | 28.1 s, 30.7 s | 26.9 s, 29.6 s | 27.2 s, 30.0 s | 28.0 s, 30.8 s |

- **The peak held.** From the second sync on, Waitress's peak stayed between 1,210 and 1,319 MB and the container's between 1,497 and 1,505 MB, as in configurations C and E. The memory left after rose over runs 3 to 6 by 18.1 MB a sync on average, single steps 7.7 to 23.9 MB.
- **Both refusals** (`34-refusals-rebuilt.log`).
  - A second request from L's token 2 s into L's sync got 429 `sync_in_flight` with `Retry-After: 30`, the value then.
  - Account E's requests during it got 429 `sync_busy` with `Retry-After: 30`, the value then, the last at 26.3 s.
  - E's next request, at 31.7 s, got its 200. L's next sync, sent after that, got its 200.
  - So the server's slot was free again between 26.3 and 31.7 s after L's request, against 9.7 to 14.5 s in the earlier runs, because the sync took longer.
- **A dead session cookie** (`35-session-rebuilt.log`), sent to five routes.
  - The routes: the device sign-in (a throwaway device for account E, 201), the self-revoke of that device (204), sync (200), the page route `/devices` (200) and `/api/no-such-route` (404).
  - Each reply cleared the cookie: `sessionid=""` with `Max-Age=0`.
  - The session table held 0 rows before and after, and the device tokens were back to 2.
- **The start-up check.** A one-off server container given `DEBUG=True` was refused with hosted.E001 and exited 1 (`36-startup-check-rebuilt.log`).
- **Afterwards.** The stack was stopped, not removed, with the server's 3 GiB limit on its container (`37-stop-rebuilt.log`).

**On the second rebuilt image** (6 December 2026, after round 1 of both reviews; after every edit of that round to a file the image holds).

- **On mains power** (`41-power-before-rebuild.log`: `Win32_Battery` status 2, charge 58%, Balanced plan).
- **The image.** Built once (`42-build-round2.log`). All 176 server files in it have the same SHA-256 as the working tree, and it holds no test file (`43-hash-compare-round2.log`).
- **The stack.** Its three containers were recreated from it on the existing volumes, and the server was given its 3 GiB limit again. Waitress's process environment held `MALLOC_ARENA_MAX=2` (`44-recreate-round2.log`).
- **`security-reviewer`'s request** (`45-nul-cookie-rebuilt.log`).
  - Account E's sync with `Cookie: sessionid="aaaaaaaa\000bbbbbbbb"` answered 200 with 359,497 bytes, and the reply cleared the cookie.
  - E's next sync, sent straight after, answered 200.
  - The same cookie with no credentials answered 404 on `/api/no-such-route` and 200 on `/devices`, each clearing the cookie.
  - `errors.log` had as many lines after as before, and the session table held 0 rows before and after.
- **Both refusals** (`46-refusals-round2.log`).
  - A second request from L's token 2 s into L's sync got 429 `sync_in_flight` with `Retry-After: 60`.
  - Account E's requests got 429 `sync_busy` with `Retry-After: 60`, the last at 10.2 s. E's next, at 13.7 s, got its 200.
  - L's sync answered 200, its first byte at 11.4 s.
- **One sync at the limits** (`47-one-sync-round2.log`).
  - 200, with 108,814,001 bytes holding the full counts.
  - First byte at 12.5 s and last at 13.7 s.
  - Waitress's peak for the run was 1,311 MB. The container's peak since it started was 1,420 MB, and that start includes the refusal run's sync.
  - Nothing was written to `waitress.log` or `errors.log`.
- **Afterwards.** The stack was stopped, not removed, with the server's 3 GiB limit on its container (`48-stop-round2.log`).
- **One more build, for a docstring.** After the checks above, one sentence in the docstrings of `application_sync.py` and `application_sync_slot.py` was made exact, about what a restart and the timeout each cover. No code changed. The image was then built again on mains power (`51-power-round2b.log`, `52-build-round2b.log`): `055e734c3cb7`. All 176 server files in it have the same SHA-256 as the working tree, with no test file (`53-hash-compare-round2b.log`). Its containers were recreated on the existing volumes with the 3 GiB limit, account E's sync answered 200 through the proxy, and the stack was stopped, not removed (`54-recreate-e-sync-stop-round2b.log`).
- **The final build** (after the last fix list, every edit to a file the image holds made first; on mains power, `56-power-and-build-round3.log`). The image is `4bec7503919f`. All 176 server files in it have the same SHA-256 as the working tree, with no test file (`57-hash-compare-round3.log`). Its containers were recreated on the existing volumes with the 3 GiB limit, and Waitress's environment held `MALLOC_ARENA_MAX=2`. Through the proxy, in one log (`58-final-checks-round3.log`):
  - account E's sync answered 200;
  - E's sync with `security-reviewer`'s NUL cookie answered 200 and cleared the cookie, and E's sync straight after answered 200;
  - during one sync of account L, which answered 200, a second request from L's token got 429 `sync_in_flight` with `Retry-After: 60`, and E's requests got 429 `sync_busy` with `Retry-After: 60` until E's next, at 13.8 s, got its 200;
  - the stack was then stopped, not removed, with the server's 3 GiB limit on its container.

**The session row: one fix for every route** (C-02, the S3-2 row).

- **Where.** `backend/config/middleware.py` holds a subclass of Django's session middleware, in `MIDDLEWARE` in place of Django's own. It makes two changes.
- **A cookie that cannot be a key is no session** (added after `security-reviewer`'s round 1). A value without the shape of the keys the database engine makes is treated as no cookie: it is deleted and costs no query. The shape is 32 characters, each a lower-case ASCII letter or a digit, read from Django 5.2's `SessionBase._get_new_session_key`, which is `get_random_string(32, VALID_KEY_CHARS)`. A test pins `SESSION_ENGINE` to the database engine and checks keys it makes against the shape. Before this, a value holding a NUL reached the lookup and answered 500 with a traceback in the error log, on any route and with no credentials. On sync it also held both slots (above).
- **A cookie naming no live session writes no row.** Before Django's own `process_response` decides whether to save, the middleware loads the session a well-shaped cookie names, whatever route answered. A cookie naming no live session then leaves the session empty with no key, so Django deletes the cookie and writes nothing. Every session-authenticated route already did that.
- **What does not change.** A request with no cookie is not touched and costs no query. A 5xx reply is left to Django, which saves nothing on one: no row is written, and a well-shaped cookie naming no live session is left as it was, not deleted.
- **Why the old row was written.** On a route that never loaded the session, Django's own `process_response` judged it not empty by its key alone, then loaded it to read its expiry. It found no row and dropped the key, and the save created a new empty row under a new key.
- **What a cookie costs the session middleware now.** None, or one that cannot be a key: no query. A well-shaped one naming no live session: one query, the read of the row it names. Before, that last cost the read, a second read to check a new key was unused, and the insert. The tests count each.
- **Live, through the proxy** (`24-live-session-check.log`). A made-up session cookie on the sync, the page route `/devices`, an unmatched `/api/` path and the device sign-in each got `Set-Cookie: sessionid=""` with `Max-Age=0`. The session table held 0 rows before and after.

**Tests** (each test file created or changed in this ticket, run in one pytest process after the last edit of the ticket; 347 passed, `59-pytest-final.log`).

Earlier runs, as they were: 246 passed in five files after the first round (`38-pytest-final.log`); 342 in six files after round 2's code edits (`49-pytest-round2-final.log`); then, after a docstring edit to the two sync modules, `test_cr06_sync_slots.py` alone, 42 (`50-pytest-slots-round2b.log`); and 347 in six files before the final build (`55-pytest-round3-gate.log`).

- `backend/apps/api/tests/test_cr06_sync_slots.py`, 46, new:
  - from both roles, `sync_in_flight` and `sync_busy` with `Retry-After` and no read, and neither refusal cached;
  - the codes and the 60 seconds pinned as the contract states them;
  - the rate's 429 first, a slot's 429 spending the rate, and a POST or a HEAD the 405 with the held slot untouched;
  - the slots still held after the view returns and after rendering, and free at the close;
  - free after a close with no content taken, after an exception while building, after the snapshot's refusal inside another transaction, and after an exception while rendering;
  - a late second close freeing nothing;
  - free when a middleware below every other raises after the view (500), when one answers in its place (503), and when the session middleware raises Django's `SessionInterrupted` (400); without the release middleware each of the three leaves both held;
  - `security-reviewer`'s NUL cookie on the sync: 200, the cookie cleared, no slot held, and the next sync 200;
  - the release middleware second in `MIDDLEWARE`;
  - the closed response freed by reference counting with the collector off, as a view and through Django's WSGI handler, and the same close without the two cuts leaving it alive.
- `backend/apps/api/tests/test_dead_session_cookie.py`, 58, new:
  - the device sign-in, the self-revoke, sync, the page route and an unmatched path, each from both roles with a made-up, an expired and a signed-out cookie: no new row, the cookie deleted, nobody signed in;
  - a live session still sliding its expiry under the same key on all five;
  - no query without a cookie, and one query with a dead one;
  - `SESSION_ENGINE` pinned to the database engine, and its keys checked against the shape;
  - five values that cannot be a key (over-long, upper case, not ASCII, 31 characters, a punctuation mark): no query, no row, the cookie deleted;
  - the NUL cookie on an unmatched path: 404, no query, nothing in the error log;
  - a 5xx reply with a dead cookie writing no row and leaving the cookie;
  - the web sign-in with a dead cookie making one new row under a new key;
  - with Django's own middleware in its place, the row written and its three queries counted, so the tests fail without the fix.
- `backend/apps/api/tests/test_cr06_device_sign_in.py`, 80: the test that pinned the old row now asserts the deletion, and a new one holds `MADE_UP_SESSION_KEY` to the shape the session middleware reads, so the dead-cookie tests still exercise the read of a row.
- `backend/apps/api/tests/test_single_origin.py`, 53: looks the session middleware up by its new path.
- `backend/apps/core/tests/test_hosted_deployment_files.py`, 41: pins `MALLOC_ARENA_MAX` at `"2"`.
- `backend/apps/applications/tests/test_links.py`, 69: the role-name scan's coverage set names `api/application_sync_slot.py`.

**Known: accepted or carried** (`security-reviewer`'s findings in round 1, each checked against the code).

- **`sync_busy` tells a signed-in device that another account is syncing.** By trying again, the device can also learn roughly how long that sync takes, a coarse sign of that account's size. It is by design (C-21, Benjamin's ruling 5): `take_sync_slots` answers `sync_busy` only when the server's slot is held by another user's sync, and a second sync of the same user meets `sync_in_flight` first. So while only one account syncs it never happens. Benjamin accepted this on 6 December 2026 while one account syncs (ruling 6 above).
- **The cap does not bound Waitress's spool files.** A slot is freed when Waitress has copied the reply into its own buffer, before the client has read it. A new sync can then start while the earlier reply still sits in its unlinked file in `/tmp`, 108.8 MB at the limits in the floor case. The file stays until Waitress's connection to the proxy closes: at least until the client has read it, and in S3-2b's one measurement 59.4 to 60.4 s after the last byte, the proxy's 60 s keepalive. The reviewer held two at once. Known, and accepted by no one: C-21's "For later tickets", S3-5 item 9, carries it.
- **One account at the limits can keep the server's slot busy within its own rate.** Ten syncs a minute, each holding the slot 9.7 to 14.5 s in the runs on the working tree's code, add up to more than a minute. So one account can keep every other account from syncing. Benjamin accepted this on 6 December 2026 while one account syncs (ruling 6 above); C-21's "For later tickets", S3-4b item 5, carries it.
- **The figures here are the floor case.** Every optional text was empty and nothing was linked. With every text at its longest the reply is about 490 MB by arithmetic, not measured:
  - 108.8 MB as measured;
  - a label of 255 characters on each of the 1,000,000 numbers, about 253 MB;
  - each of the 100,000 contacts' name, organisation and role at 255 characters and its email at 254, about 100 MB;
  - each application's texts at their limits (notes 10,000, next step 1,000, the job ad's address 2,048, the other texts 255), about 28 MB.
  - That counts one byte a character and nothing linked; links, and characters of more than one byte, would add to it.
  - Known, and accepted by no one: C-21's "For later tickets", S3-4b item 1, carries it.

**Not done in this step.**

- Six syncs in a row on the second rebuilt image. One was run, on mains power, above.
- The full suite. Only the files above were run, as the brief asked.
- Other routes' times with two arenas.
- A Linux VM.
- `malloc_trim`.
- The phone's copy of the two codes, and the agreement test that pins it, are S4-3's.

**For S4-3.**

1. The phone's copy of the two codes, `sync_in_flight` and `sync_busy`, and an agreement case that pins it against `SYNC_IN_FLIGHT_CODE` and `SYNC_BUSY_CODE` in `backend/apps/core/constants.py`, as `backend/apps/applications/tests/test_phone_agreement.py` pins the statuses and the sources.
2. With this ticket's code, a sync at the account limits took 10.9 to 12.7 s to its first byte in the runs on the working tree's code and on the second rebuilt image, and 26.9 to 28.9 s on the first rebuilt image with the laptop on battery. `docs-researcher` confirms the phone HTTP client's default read timeout before S4-3 relies on it.
3. Neither refusal is a sign-out (C-21, Benjamin's ruling 5). The phone keeps its cache and its token, waits out `Retry-After`, 60 seconds (Benjamin's ruling 5 above), and tries again later.

## Addition, S4-1: the open item closed, and what was built (8 December 2026)

S4-1 built this note's schema as version 2. This addition closes "Still open" and records what the build chose where this note was silent.

### An unknown status or source from a newer server

- **Benjamin's ruling of 8 December 2026: an application whose status the phone does not know counts as not live.** He answered "Not live" to the question "If a newer server sends a status the phone does not know, should that application count as live?"
- **A source the phone does not know reads as `other`.** This was built in S4-1 and stated to Benjamin with the question above. He did not rule on it then. [Later on 8 December 2026 he ruled, by dialog: keep `other`.]
- **The phone now holds the server's five sources,** `other` included. Before S4-1 it held four.
- **A null or empty status reads as an unknown one. A null or empty source reads as not recorded.**

Each choice is one constant, in `android/app/src/main/java/au/com/callready/data/local/entity/`:

| Constant | Value | Effect |
|---|---|---|
| `ApplicationStatus.UNKNOWN_READS_AS` | `null` | The application is cached with no status the phone can name. The live queries test `status IN ('Applied', 'Contacted', 'Interview')`, which a null status never satisfies, so it is not live |
| `ApplicationSource.UNKNOWN_READS_AS` | `OTHER` | The application is cached with the source `other` |

The constraint in "Still open" holds: a saved contact on an application with an unknown status, or an unknown source, still gets the saved-contact alert. `LocalCallerMatcherTest` has a test for each.

`backend/apps/applications/tests/test_phone_agreement.py` changed with it. It used to assert that the phone held four sources and the server those four plus `other`. It now asserts that the phone's sources equal the server's `APPLICATION_SOURCE_VALUES`, in the same order. It also gained a test that holds the phone's document kinds (`DocumentKind.kt`, new in S4-1) equal to the server's `APPLICATION_DOCUMENT_KINDS`, in the same order.

### What the build chose where this note was silent

None of these was ruled on when S4-1 was committed. Each is recorded so that Benjamin, or the ticket named, can change it. [Later on 8 December 2026 he ruled on item 1, by dialog: it stays as built. Items 2 to 5 are not ruled.]

1. **If the read transaction around the caller lookup cannot begin, the two queries run once without it.** A rare mixed read was judged better than certain silence. If the transaction fails only when it ends, after the lookup ran, its answer stands. The matcher still never throws and still runs at most two queries.
2. **Whether a caller lookup waits behind a sync depends on the phone.** This is `security-reviewer`'s reading of the sources of Room 3.0.3 and of the Android framework, which the builder then read for itself. None of it was run on a phone.
   - **On most phones the lookup does not wait.** Room uses write-ahead logging unless the device is a low-memory one. There the lookup's read transaction takes a reader connection, does not wait for a sync's write transaction, and sees the state from before the sync's commit in both of its queries.
   - **On a low-memory phone it waits.** Room uses the TRUNCATE journal mode there, with a single connection, so the lookup waits for the sync to commit. The same holds if the driver cannot begin a read-only transaction and falls back to an exclusive one.
   - **Where it waits, the wait has no limit.** Cancelling the lookup, or putting a timeout around it, does not cut it short.
   - **Two test classes cover the two cases, under Robolectric.** `LocalCallerMatcherTransactionTest` uses an in-memory database, which has one connection: there the sync waits for the lookup. `LocalCallerMatcherWalTransactionTest`, added after the review, uses a file database built as the app builds it, which is in write-ahead-logging mode: there the sync commits while the lookup's transaction is open, and the lookup still sees the state from before it.

   The call has already been allowed in every case, so the cost is a later notification, or none if the service S5-3 builds has gone before the lookup returns. **For S4-3:** parse the whole sync reply before opening the write transaction, so the transaction is as short as it can be. The build first recorded that Room runs every transaction one at a time. The security review found that untrue, and the comments that said so were corrected in this ticket.
3. **The outbox records a refusal as true or false, with no reason.** S6-4 decides whether a reason is stored to show the user.
4. **Times are stored to the millisecond.** Anything finer in a time the server sends is dropped.
5. **S4-1 added the write methods a sync needs,** which are upserts, the ids of the synced rows and deletion by id, and one that deletes every synced row, for sign-out. How a sync uses them in one transaction is S4-3's.

### What the security review raised for later tickets

`security-reviewer` reviewed S4-1 because it changes the caller lookup. These are its points for later tickets. None is ruled.

| Ticket | Point |
|---|---|
| S4-2 | Sign-out needs two DAO calls, `ApplicationDao.deleteAllSynced` and `SyncStateDao.clear`. Run them in one write transaction |
| S4-2 | The manifest has `android:allowBackup="true"`, and by the review's reading its backup rules include the database, which holds the cache and the outbox, in cloud backup and device transfer. Decide this when S4-2 edits the backup rules for the token |
| S4-3 | Inside the sync's write transaction, never wait on database work running in another coroutine. With one connection that never ends |
| S4-3 | Refuse a server id that is not shaped like a UUID, or at least one that starts with `demo:`. An upsert of such a row would take over a demo row |
| S4-3 | Keep the text in one row far below the 2 MB a cursor window holds, or the row cannot be read |
| S5-3 | A timeout around `match()` does not bound it while it waits for a connection. If a bound matters, stop waiting for the lookup instead of cancelling it |
| S5-3 | `ContactDao.findByE164` has no `LIMIT` and returns every match, though the matcher uses the first row |
| S6-4 | `CallLogDao.update` writes the delivery columns from the caller's copy of the note, so an edit made from a stale copy can reset them |
| S6-4 | Editing a note after a send that in fact succeeded needs a version column. It is cheapest to add before S6-4b |
| S6-4 | On the server, check a repeated id against the owner and the id together, check the id's shape, and return no stored content on a repeat |
| S6-4b | The cache and the outbox share one database file and one version number, so destructive migration drops the outbox with the cache |
| S6-4b | By the review's reading of the Android framework's sources, the app opens its database with no error handler of its own, so the framework's default one applies, and that one deletes the database file when it finds it corrupt. The outbox is in that file |
| S4-3, S6-4 | Log an exception's class name only, as the caller matcher does. By the review's reading, an exception from `StringListConverter` can carry part of the questions asked in its message, and the entities are data classes whose `toString()` prints their fields |

### What S4-1 did not do

It wrote no migration from version 1. The database is still built with destructive migration, which this note's S4-1 row allows while nothing real is on any phone. S6-4b still protects the outbox before the after-call form is used on the real phone.

---

## Addition, S4-3: what was built (13 December 2026)

S4-3 built CR-06 (sync on app open, periodic background sync, outbox retry engine, `429` retry/backoff without sign-out, server-phone sync code agreement tests, and closing the `DeviceSessionCoordinator` startup concurrency window carried from S4-2), alongside `docs/decisions/2026-12-09-C-26-workmanager-background-sync.md`.

### Confirmed choices for S4-3 (9 December 2026)

1. **Periodic background sync interval:** 1 hour (`PERIODIC_SYNC_INTERVAL_HOURS = 1L` in `SyncWorkScheduler.kt`).
2. **S4-3 / S6-4 outbox boundary:** Built the full outbox retry engine (`OutboxRetryRunner` / `DefaultOutboxRetryRunner`) behind injectable `OutboxNoteSender`, bound in `SyncModule` to no-op `UnconfiguredOutboxNoteSender` (returning `OutboxSendResult.RouteNotConfigured`) until S6-4 adds the after-call route and phone form. `SyncCoordinator` continues pulling `GET /api/sync` when the outbox returns `Empty`, `AllProcessed`, `RouteNotConfigured`, or `TransientFailure`, and skips pulling when `Unauthorized`, `SignedOut`, `NotConfigured`, or `RateLimited`.
3. **Signed-in UI:** Added a **"Sync now"** button and brief non-alarming sync status line alongside `Last sync` on `SignedInScreen` (`AuthUiState.SignedIn`, `AuthViewModel`, `AuthRootScreen`).
4. **Server sync throttle:** Kept `SYNC_THROTTLE_RATE = "10/min"` in `backend/apps/core/constants.py` unchanged.

### What was built and S4-1 security points closed

1. **Closing S4-2's `DeviceSessionCoordinator` concurrency window:** Unified session state transitions under `stateLock` with `DeviceTokenStore` blocking reads/writes (`readBlocking`, `writeBlocking`, `clearBlocking`, `readIfUninitializedBlocking`, `clearIfTokenMatchesBlocking`) running under `stateLock` on `@IoDispatcher` from `suspend` methods and directly on OkHttp's caller thread from `currentTokenBlocking()` / `onTokenRejected()`, paired with a monotonic `sessionGeneration` counter and redacted `ActiveSessionSnapshot`.
2. **Pull pipeline, concurrency safety, and S4-1 review guards:**
   - Single-flight sync coordination outside SQLite transactions in `SyncCoordinator`, with `scheduleMutex` (never nested with leaf `passMutex`, and calling `SyncWorkScheduler` outside SQLite transactions) verifying `isSessionStillActive(snapshot)` / session generation before any WorkManager scheduling, cooldown update, or `_syncUiStatus` write, plus `SyncSessionLifecycle.onSignedOut()` invoked from `DefaultAuthRepository.signOut()` right after `clearTokenOnly()` to prevent post-sign-out retries or prior-session state leakage. `CacheWriteCoordinator` serializes whole-cache mutations (`SyncRepository` replacement and sign-out cleanup) strictly outside `WriteTransactionRunner.inWriteTransaction`.
   - Full validation of the `GET /api/sync` payload before opening the Room write transaction (`SyncPayloadValidator`): enforces `CANONICAL_UUID_REGEX` (rejecting non-UUID and `demo:`/`:` IDs), rejects duplicate IDs and invalid or `Long`-millisecond-overflowing timestamps/dates (`DateTimeException`, `ArithmeticException`), maps statuses/sources/document kinds via each enum's `fromStoredValue`, and caps per-row UTF-8 text at `MAX_ROW_TEXT_UTF8_BYTES = 256 * 1024` well below SQLite's 2 MB cursor window.
   - Replaces synced rows and updates `SyncStateDao` in one write transaction without touching demo rows or `call_log`. Wraps DAO/`StringListConverter` calls in `DefaultOutboxRetryRunner` and `DefaultSyncRepository.replaceCacheAtomically()`, wraps `SyncCoordinator` entrypoints and `CallReadyApplication`'s foreground launch, and attaches `CoroutineExceptionHandler`s to `coordinatorScope` and `@ApplicationScope` logging `${e::class.java.simpleName}` only, while `ResponseBody.readBoundedUtf8()` caps error-body reads at `65_536` bytes.
3. **`429` handling and server-phone agreement:**
   - `ApiErrorParser` defines `CODE_SYNC_IN_FLIGHT = "sync_in_flight"`, `CODE_SYNC_BUSY = "sync_busy"`, and `DEFAULT_SYNC_RETRY_AFTER_SECONDS = 60L` (`DefaultSyncRepository` bounds `Retry-After` at `MAX_RETRY_AFTER_SECONDS = 3_600L`).
   - Any `429` (`SyncInFlight`, `SyncBusy`, `RateLimit`) preserves the token and cached data, never triggers sign-out, and schedules delayed retry work via `WorkManagerSyncScheduler` (`MAX_RATE_LIMIT_RETRY_ATTEMPTS = 5`, `MAX_TRANSIENT_WORKER_RETRIES = 3`) using alternating unique work names (`RETRY_SYNC_WORK_NAME` / `RETRY_SYNC_ALT_WORK_NAME`) and coalesced `highestRetryAttempt` tracking so `ExistingWorkPolicy.REPLACE` never cancels the running retry worker or resets its retry attempt counter.
   - `backend/apps/applications/tests/test_phone_agreement.py` pins `SYNC_IN_FLIGHT_CODE`, `SYNC_BUSY_CODE`, and `SYNC_REFUSED_RETRY_SECONDS` against `ApiErrorParser.kt`, and `.github/workflows/backend.yml` includes `android/app/src/main/java/au/com/callready/data/remote/ApiErrorParser.kt` in the workflow `push.paths` and `pull_request.paths` filters.

### Verification before Round-2 reviews

- Android build (`android/`): `.\gradlew.bat clean assembleDebug --console=plain` succeeded (`44 actionable tasks: 44 executed`).
- Android unit tests (`android/`): `.\gradlew.bat testDebugUnitTest --console=plain` passed (`49` suites, `510` tests, `0` failures, `0` errors, `0` skipped), covering `DeviceSessionCoordinatorTest`, `SyncPayloadValidatorTest`, `SyncRepositoryTest`, `OutboxRetryRunnerTest`, `SyncWorkerAndSchedulerTest`, `BackupAndNetworkConfigTest`, `AuthRepositoryTest`, and `AuthViewModelTest`.
- Android lint (`android/`): `.\gradlew.bat lint --console=plain` passed (`0 errors, 21 warnings`).
- Backend agreement suite (`backend/`): `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider apps/applications/tests/test_phone_agreement.py` passed (`9 passed in 2.62s`).
- Not run / deferred: real-device testing on Benjamin's Android 16 phone over `adb reverse tcp:8443 tcp:8443` (C-26 open item 4), full `backend/` pytest suite, React front-end `npm test`, and live outbox HTTP `POST` wiring (S6-4).
