# C-13: the applications data model on the server

Date: 2026-12-01
Decided by: Benjamin (three rulings for S2-1 and six for S2-2, below); the rest was in the plans he approved
Status: Settled
Affects: CR-01, CR-02, CR-06, CR-11; S2-1 and S2-2 (built with this note), S2-3, S2-4, S2-5, S2-6, S3-2, S3-5, S4-1, S6-4, S7-1

S2-1 adds `backend/apps/applications/` with four tables: `applications`, `contacts`, `phone_numbers` and `status_events`. `backend/docs/schema-v1.md` has the columns. This note records the choices behind them and what later tickets must pick up.

## Benjamin's rulings

1. **Owner only.** An application belongs to the user who created it, and only that user sees it, from either role. It is not scoped by role and has no `visible_to_roles`. The platform scopes documents and meetings by role; it records who uploaded a document but does not scope by it. Applications differ because they hold recruiters' phone numbers and S2-5 syncs "for the signed-in user". The owner cannot be deleted while they own applications.
2. **Source is a fixed list of five:** the phone's four stored values, spelled as the phone stores them (`Seek`, `LinkedIn`, `direct`, `uni`), plus `other`. Blank means not recorded.
3. **Each status event has a sequence number,** counting up per application from 1 and unique within it. A timeline orders by it. The timestamp alone could tie: on Windows the clock moves in steps of about 15 ms, and a loader that walks an application through its statuses can make two events inside one step.

## Decided within the approved plan

- **Statuses** are the phone's eight values, spelled identically, with Applied, Contacted and Interview live. Any status may change to any other. CR-02's rule for Applied is S2-3's.
- **A status change and its event are one write.** Creating an application writes its first event. A change goes through `Application.change_status()`, which locks the row and writes the status and the event in one transaction. A "change" to the status already stored writes nothing.
- **Some write paths go around that, and are named, not closed:** an ordinary `save()` of an edited status, `update()`, the bulk operations, `loaddata` and raw SQL. `backend/apps/applications/models.py` lists each one. Tests pin three of them: a `save()` of an edited status, `update()`, and a `bulk_create` that writes no first event. The history is a record for the user; no permission depends on it.
- **A number is normalised to E.164 when saved,** with the Python port of libphonenumber (`phonenumbers`), default region AU, and the same three refusals as the phone's normaliser. A number that cannot be normalised is refused. Only the E.164 form is stored. The same number may be on several applications but not twice on one contact. The write paths that skip `save()` skip normalisation too (`update()`, the bulk operations, `loaddata`, raw SQL); the models file names them, and a test pins `update()`.
- **The server's `phonenumbers` version is pinned to the phone's libphonenumber version** (9.0.44), so both read the same numbering data. A test fails when the two differ.
- **One file of number cases, `shared/phone-number-cases.json`,** is read by the server's suite now and by the Android suite from S4-1 (C-12). Every expected number in it is on the phone's fiction-number allow-list, and a test checks that. The refused inputs are broken forms of those numbers, or no number at all. Both CI workflows run when it changes.
- **The server's suite reads five phone files** to check that the two sides agree: the status list, the source list, the normaliser's default region, the library version and the fiction-number allow-list. The Backend workflow runs when any of them changes.

## Known and accepted

- **A number that is possible but not valid is accepted,** on the server and on the phone alike. A mobile typed three digits short is stored in that short form. The phone's normaliser checks only that a number is possible, and the server must give the same answers. S2-2 may warn about such a number in the web app without refusing it.
- **Letters typed after a number are read as digits,** on both sides, as on a phone keypad. "0491 570 156 mob" is stored with three extra digits. The stored number is then wrong and will never match a call. That was how S2-1 left it. S2-2 closed it on the server, which now refuses such a number: see "Addition, S2-2" below. The phone's normaliser is unchanged.
- **The fixed lists are not enforced by the database,** which is the platform's convention. A status or source outside its list, written through the model without validation, is stored, and the phone fails on a value it does not know. S2-2's serializers and S2-6's loader validate both.

## Addition, S2-2: the routes

S2-2 adds the routes for applications, contacts and status changes. `backend/docs/api-contract.md` has them. Benjamin ruled on six points on 2026-12-01. Rulings 2 and 3 close the two questions this note left open above, about letters and about a number that is possible but not valid. Ruling 4 closes the "Hiring Panel" question C-12 handed to S2-2.

1. **Access is owner only, for any signed-in user of either role,** with no new permission code. This follows the platform's conversations routes. Another user's application answers 404, never 403, with the same reply as an id that names nothing. An Administrator sees no more than anyone else.
2. **A typed number in which a letter would be read as a digit is refused.** This closes the letters question under "Known and accepted". The rule is in the server's normaliser, so every path that normalises gets it. Extension markers such as "ext. 23" are still accepted and dropped. Text the library drops without turning it into digits is accepted too: a label before the number, or one or two letters after it, and the stored number is then right. One or two letters typed inside a number are dropped as well, which leaves the number short. What remains is then judged like any other number: usually it is no longer a possible number and is refused; if it still is one, it is stored with its `valid` flag false. The phone's normaliser has no such rule, and needs none: an incoming call's number has no letters.
3. **Each number in a response carries a `valid` flag,** true when libphonenumber considers the stored number a valid number and not merely a possible one. Nothing is refused on that ground, and nothing is stored: the flag is worked out when the response is built. Every number on the phone's fiction-number allow-list comes out valid, so demo data is not flagged. The web page (S7-1) can warn from it.
4. **A contact saved without a name is named "Hiring Panel",** as decided for the phone on 2026-11-29. "Without a name" covers a missing, null, blank or spaces-only name. The model applies it, so a loader gets it too.
5. **The routes have size limits,** ruled after `security-reviewer` found none: notes up to 10,000 characters, next step up to 1,000, at most 50 contacts on an application and 2,000 applications for one owner. Without them a signed-in account could fill the disk and exhaust the server's memory through the list. The list is not paginated; the limits are what bound it. A text over its length is refused as any bad field is. A request over a count limit answers 409 with a named code (`too_many_contacts`, `too_many_applications`), as the platform answers a 201st action item on a meeting. The count of an owner's applications takes no lock, so creates sent at the same moment can pass the limit by a few: one for each extra create.
6. **An application's status history holds at most 200 events,** ruled after the second security review found it was the one list in a reply that nothing bounded. A status change past that answers 409 with the code `too_many_status_changes`. The first event, written when the application is created, counts. Once the history is full the route refuses every request, including one for the status already stored, because it checks the count before it reads the body. The limit is the route's; the model's `change_status()` has none. A real application has well under 20 changes. An application with a full history stays at the status it has, which may be a live one the phone keeps matching; it can still be read, edited and deleted, and the only way to change its status again is to delete it and create it anew.

Decided in the build, within the approved plan:

- **Numbers travel inside their contact.** There are no phone-number routes. A `phone_numbers` list in a contact's edit replaces that contact's numbers; leaving the key out leaves them alone. The routes allow a contact at most 10 numbers.
- **A status changes only through its own route,** `POST /api/applications/{id}/status`. An edit that carries a status is refused with the code `use_status_route`.
- **Writes share one rate limit** of 30 a minute per user. Reads are not limited.
- **Errors keep the platform's shape.** A refused field is reported under its name with a message, as everywhere else in the API. The contract lists the internal code of each number refusal, but the reply does not carry it.
- **Replies never carry the owner, or who changed a status.** Through these routes both are always the caller.

What later tickets pick up from the routes and their two reviews:

| Ticket | From S2-2 |
|---|---|
| S2-3 | Both the create route and the status route accept Applied with no ad text today. If CR-02's rule goes into `change_status()`, the status serializer checks it first, or the refusal reaches the client as a 500. A protected link onto an application would make its delete route a 500. A link route checks the application's owner and the document's role scope, and answers one 404 for either failure |
| S2-4 | These routes take the default authentication. If device tokens join the defaults, they reach these routes, and CSRF does not apply to a token. The token travels in a header only and is never logged; session CSRF stays enforced, and one test here pins it |
| S2-5 | These serializers send an empty string for blank text and for a blank `source`. The phone needs null, so sync does not reuse them. The size limits bound the sync response, but not tightly: at the limits, the list reply measured 29 MB for plain text and about 150 MB in the worst case. Sync decides whether it pages, and whether reads get a rate limit |
| S2-6 | A loader's numbers are digits only, because the normaliser now refuses letters. The model applies "Hiring Panel" |
| S2-3, S2-6, S6-4 | The 200-event limit is the status route's, not `change_status()`'s. Any new caller of `change_status()` counts the events under the row lock as that route does, or stays well under 200, or the detail reply is unbounded again. Anything that replays a status change expects the 409 `too_many_status_changes` |
| S3-2, S3-5 | Found across the platform, not caused by S2-2: a deeply nested JSON body is a 500 on every JSON route, signed out included; an OPTIONS request returns each view's docstring; rate-limit counters live in each process's own memory; the platform's own choice fields repeat the input in their error, so a lone surrogate there may be a 500 as it was here; secure-cookie and allowed-host settings default to loopback values. The host's memory is sized for the worst-case list reply above, or the list is paged or rate-limited first. [6 December 2026, C-21: S3-2a settled the per-process counters by running one Waitress process, which stays one until a shared cache exists. With `CALLREADY_HOSTED` on, hosted.E002 refuses either cookie without `Secure`, and hosted.E004 refuses an `ALLOWED_HOSTS` that is empty or holds `*`; the hosted stack sets the site's name there. The nested JSON body, the OPTIONS docstring and the lone surrogate are S3-2c's. S3-2b measures the sync reply, not this row's list reply; the host's memory for the list reply stays with S3-5, as this row says, and S3-5 reviews the rest.] |
| S6-4 | If the outbox writes through these routes: null for a text field is a 400, a status in an edit is a 400, writes share 30 a minute, and the limits above apply |
| S7-1 | Warn from `valid`. Link `source_url` only when it is http or https, with `rel="noopener noreferrer"`, and render names and notes as text. Errors for `phone_numbers` come in three shapes, which the contract lists. `use_status_route` arrives as a detail-and-code body |

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-2 | Routes enforce the owner rule. A status changes only through `change_status()`; other edits are saved with `update_fields` that leave `status` out. The phone-number field is declared by hand, so a typed number longer than its E.164 form is not refused for its length before it is normalised. The serializer normalises the number and checks the status itself: a validation error raised inside `save()` or `change_status()` would otherwise reach the client as a 500, and a lookup by a number typed a second way would miss. A user who does not own an application gets 404, not 403, and the routes still name the permission they require (invariant 4). The letters question above, and whether a number that is possible but not valid gets a warning. A view takes the application's row lock before any other lock, so two requests cannot deadlock |
| S2-3 | Documents and meetings are scoped by role; an application is scoped by owner. Linking them needs a rule for which wins. CR-02's rule for Applied must hold on every path to that status: `change_status()`, an application created as Applied, and S2-6's loader |
| S2-5 | Send null, not an empty string, for a blank text field, and above all for `source`: the phone fails to read an empty source |
| S2-6 | The loader creates applications through the model (`create()` and `change_status()`), never through `bulk_create` or `loaddata`, which write no events and normalise no numbers. It validates status and source values. The fiction-number guard covers only `demo-data/`, so the loader's numbers stay there or the guard is extended |
| S4-1 | The phone must read the source `other`; today it fails on any value it does not know (C-12, "Still open"). The Android tests read `shared/phone-number-cases.json` and check each expected number against the allow-list. The shared file has no percent-encoded cases, because only the phone decodes them, so the phone's own tests keep covering that step |
| S2-5, CR-11 | Status events are ordered by `sequence`, never by `changed_at` |
