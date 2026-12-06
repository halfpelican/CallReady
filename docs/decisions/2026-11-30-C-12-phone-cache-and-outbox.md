# C-12: the phone's Room database becomes a read cache plus an outbox

Date: 2026-11-30
Decided by: Benjamin (seven rulings on 2026-11-30, listed below)
Status: Settled on 2026-11-30. Benjamin gave the seven rulings below and chose to settle the note once `requirements-auditor` passed it, which it did on its third round. S2-1 and S2-5 are the first tickets to build from it
Affects: CR-03, CR-04, CR-05, CR-06; S2-1, S2-2, S2-4, S2-5, S2-6, S4-1 to S4-5, S5-3, S6-3, S6-4, S6-4b (new), S7-2, P-8; `docs/SPEC.md`, `docs/BACKLOG.md` and the root `CLAUDE.md`; on the phone `data/local`, `data/demo`, `data/caller` and `di/`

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

- **What the phone does with a status or a `source` value it does not know.** Today reading such a row fails, and the caller matcher falls back to the live count. With the server as the source, a newer server could send one. S4-1 decides, with one constraint: an unknown value must not make a contact unreadable on the call path.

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

- **The whole reply is built in memory before it is sent, and at the limits it is large.** It has not been measured at the limits. By arithmetic, the limits allow 1,000,000 phone numbers (2,000 applications, 50 contacts each, 10 numbers each). At 93 bytes or more each, for a number of 12 characters with no label, and with 100,000 contacts on top, the floor is about 110 MB of JSON when every optional text is empty and nothing is linked. `security-reviewer` ran a script outside the server that put the memory for the numbers alone at about 0.74 GB, so one request at the limits needs more than 1 GB. By the same arithmetic an account of 200 applications, each with three contacts and two numbers a contact, is under 1 MB unless its notes are long. Only the account's owner, signed in with a session, can fill an account; a token cannot add an application, a contact or a number. The rate limit does not protect the server here, because ten syncs can be in flight at once.
- **A token revoked while a sync is being read does not stop that sync** (C-02: a revoke takes effect on the next request). In the same way, a document or meeting narrowed while a sync is being read can still be in that reply, which is the state at the moment its reads began.
- **A refused method counts toward the rate limit.** The 405 comes after the limit is checked.

For later tickets:

- S3-2 and S3-5 measure the reply at the limits. They allow one sync in flight for each user and a cap for the whole server, as `backend/apps/api/ask_slot.py` and `transcription_slot.py` do for their routes. If the server cannot hold a reply at the limits, the limits are lowered or the reply is streamed. The proxy's buffering and timeouts are set with a large reply in mind.
- S3-2's fix for the empty session row (C-02) covers this route, with a test.
- [6 December 2026: S3-2 is now three tickets (C-21, ruling 1). In the two lines above, "S3-2" means S3-2b: the sync caps, the measurement of the reply, which C-21 asks to be taken through the proxy ("For later tickets", a reviewer's proposal), and the session-row fix. S3-2a left the proxy's buffering and timeouts at Caddy's defaults, none of which cuts a long reply (C-21, finding 1).]
- If Stage 3 adds error reporting that captures local variables, it is turned off for this route. Its variables hold the whole reply: names, emails, numbers and notes.
- S2-6's loader links through the linking module, which does not check the kind. The loader passes one of the four.
- S4-1 reads `prep_card` as an object that may be null, adds the two tables for linked titles, and reads a kind that is null or unknown as `other`, as ruled above.
- S7-1d's detail page can receive a link whose kind is an empty string or unknown (the contract's CR-02 section), and does not fail on it.
- S4-3 never treats a failed sync as an empty list: not a 500, a timeout or a reply it cannot read. Otherwise one bad reply would wipe the cache.
- S6-2 decides what `prep_card` holds and fills it for live applications. A stored card is checked again, or thrown away, when a source it was made from is narrowed, unlinked or deleted, so that sync never carries its content after access has ended.
