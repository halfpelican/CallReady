# C-13: the applications data model on the server

Date: 2026-12-01
Decided by: Benjamin (three rulings, below); the rest was in the S2-1 plan he approved
Status: Settled
Affects: CR-01, CR-02, CR-06, CR-11; S2-1 (built with this note), S2-2, S2-3, S2-5, S2-6, S4-1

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
- **Letters typed after a number are read as digits,** on both sides, as on a phone keypad. "0491 570 156 mob" is stored with three extra digits. The stored number is then wrong and will never match a call. This is open: S2-2's plan must put to Benjamin whether the server refuses letters other than an extension marker, or only warns. A refusal on the server alone changes nothing for an incoming call, whose number never has letters.
- **The fixed lists are not enforced by the database,** which is the platform's convention. A status or source outside its list, written through the model without validation, is stored, and the phone fails on a value it does not know. S2-2's serializers and S2-6's loader validate both.

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-2 | Routes enforce the owner rule. A status changes only through `change_status()`; other edits are saved with `update_fields` that leave `status` out. The phone-number field is declared by hand, so a typed number longer than its E.164 form is not refused for its length before it is normalised. The serializer normalises the number and checks the status itself: a validation error raised inside `save()` or `change_status()` would otherwise reach the client as a 500, and a lookup by a number typed a second way would miss. A user who does not own an application gets 404, not 403, and the routes still name the permission they require (invariant 4). The letters question above, and whether a number that is possible but not valid gets a warning. A view takes the application's row lock before any other lock, so two requests cannot deadlock |
| S2-3 | Documents and meetings are scoped by role; an application is scoped by owner. Linking them needs a rule for which wins. CR-02's rule for Applied must hold on every path to that status: `change_status()`, an application created as Applied, and S2-6's loader |
| S2-5 | Send null, not an empty string, for a blank text field, and above all for `source`: the phone fails to read an empty source |
| S2-6 | The loader creates applications through the model (`create()` and `change_status()`), never through `bulk_create` or `loaddata`, which write no events and normalise no numbers. It validates status and source values. The fiction-number guard covers only `demo-data/`, so the loader's numbers stay there or the guard is extended |
| S4-1 | The phone must read the source `other`; today it fails on any value it does not know (C-12, "Still open"). The Android tests read `shared/phone-number-cases.json` and check each expected number against the allow-list. The shared file has no percent-encoded cases, because only the phone decodes them, so the phone's own tests keep covering that step |
| S2-5, CR-11 | Status events are ordered by `sequence`, never by `changed_at` |
