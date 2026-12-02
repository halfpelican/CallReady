# C-14: the snapshot is links from an application to documents and meetings

Date: 2026-12-01
Decided by: Benjamin (four rulings before the build and a fifth on the security review, below); the rest was in the plan he approved or decided in the build
Status: Settled
Affects: CR-02, CR-04, CR-05, CR-08, CR-13; S2-3 (built with this note), S2-5, S2-6, S6-1, S6-2, S6-4, S7-1

S2-3 builds CR-02: "Documents and Meetings can be linked to an Application. Marking an application Applied requires the job ad text and records which resume and cover letter were sent." It adds two tables to `backend/apps/applications/`, `application_documents` and `application_meetings`, and four routes. `backend/docs/schema-v1.md` has the columns and `backend/docs/api-contract.md` has the routes. This note records the choices and what later tickets must pick up.

## Benjamin's rulings

1. **The job ad is a linked document.** The application has no ad-text field. An application "has the job ad text" when it links a document of kind `job_ad` and that document has stored extracted text that is not blank. The ad is then chunked and searchable like any document, and the prep card (CR-04) can cite its passages. The alternatives were a text field on the application, as the phone's old Snapshot table held it, or both.
2. **The record of what was sent is locked outside Draft.** A link of kind `job_ad`, `resume` or `cover_letter` cannot be removed unless the application is in Draft. A missing resume or cover letter can still be added at any status. To correct a mistake the user moves the application back to Draft, fixes the link and marks it Applied again; the status history shows that. A link of kind `other`, and a meeting link, can be removed at any status.
3. **Deleting a document or meeting removes its links.** The platform's delete routes work as before, their replies say nothing about applications, and the application keeps its status. The alternative, refusing the delete, needed changes to the platform's delete code and would have told an Administrator that someone's application links the item.
4. **Only Applied requires the ad.** Any other status can be reached without one, so a recruiter who rings before the user applies can be tracked as Contacted. Such an application has no ad for a prep card until one is linked.
5. **One disclosure to the owner is accepted, with a condition for reopening it** (ruled on 1 December 2026, after `security-reviewer` and `requirements-auditor` both asked for an explicit ruling; no code changed).
   - **What it is.** Outside Draft, a link of kind `job_ad`, `resume` or `cover_letter` that the owner can no longer read still holds its kind's one place. The application's detail shows no such link, yet linking a second document of that kind is refused as "already linked", where an application that held none would accept it. The owner can tell that the document was hidden from their role and not deleted, and can ask again as often as the rate limit allows. This is an exception to invariant 1, which forbids telling "not permitted" from "not found".
   - **Benjamin's reasoning.** The leak only reaches an application's owner, about a document they linked themselves, and it needs an administrator other than that owner to hide it. In CallReady the Administrator role is the applicant, who owns every application, and a deployment has exactly one (C-06, registration closed). So no second party exists who could hide the owner's documents. The one-per-kind rule stays enforced by the database.
   - **Reopen this ruling** if a deployment ever has more than one account that can own applications, or an administrator who is not the applicant. For P-14 (hiring-panel access, a Pro-phase ticket Benjamin asked on the same day to be added to the backlog after this ticket), hiring-panel accounts must never be able to own an application or change the visibility of the applicant's documents.
   - **The alternative, not taken:** drop the database constraint and enforce one per kind in the route among the links the caller can read. A replacement would then be accepted beside the hidden, locked link, and an application could show two job ads if the hidden one became readable again.

## Decided within the approved plan

- **The links are two tables of CallReady's own.** No column is added to the platform's `documents` or `meetings` tables and no migration is added to those apps, so a later merge of the platform does not meet a second migration in its own apps.
- **A document link has a kind:** `job_ad`, `resume`, `cover_letter` or `other`. An application holds at most one of each of the first three and any number of `other`. One document is linked to an application once. The same document may be linked to many applications, so one resume file serves every application it was sent with.
- **A meeting may be linked to more than one application.** A rule of one application per meeting would refuse a second owner's link and so tell them of the first owner's application.
- **The resume and the cover letter are recorded, not required.** They are recorded by linking them. Not every application has a cover letter.
- **The rule for Applied is on the model,** so every caller gets it: `Application.change_status()` refuses a change to Applied without the ad, and an application cannot be created as Applied, because a new application links nothing yet. A "change" to Applied when Applied is already stored writes nothing and is not refused.
- **The rule holds when the status is written, not afterwards.** An Applied application keeps its status if its ad is later deleted, or reprocessed and left without text.
- **Some write paths go around the rule, and are named, not closed:** the same ones that go around the status history (C-13), such as a `save()` of an edited status, `update()` and the bulk operations. `backend/apps/applications/models.py` lists them. The rule keeps the user's record honest; no permission depends on it.
- **The lock in ruling 2 is the routes' rule.** The model does not refuse a delete, because the cascades in ruling 3 must go through. The models file names what goes around it.
- **Limits:** 50 documents and 100 meetings on one application. A request over a limit answers 409 with a named code, as S2-2's limits do.
- **The migration's dependencies were narrowed before it was committed.** Django wrote them as the latest `documents` and `meetings` migrations, which moved the platform's own migrations in the order a clean database applies them, an order a platform test pins. The two foreign keys need only the tables to exist, so the migration depends on the two that create them. It had been applied nowhere but this machine's test database.

## The owner rule meets the role rule

An application is its owner's alone (C-13). A document or meeting is scoped by role, never by owner or attendance (invariants 1 and 3; C-05). S2-3 is the first place the two meet, and the rule is: **a link is a relation, never a second access rule.** It neither widens nor narrows who can read a document or meeting. [Replaced in part on 1 December 2026 by S2-3b: linking now narrows the document or meeting to the owner's role. See C-15, "Addition, S2-3b". A link still never widens. The rest of this section stands, with one more change: a platform reply about a linked document or meeting now shows its narrowed visibility, though still nothing about the application.]

- **Linking needs both rules.** The caller must own the application, and the document or meeting must be in the caller's role scope at that moment. Either failure is one 404 with one body, the same as for an application id that names nothing.
- **A link whose target the caller's role cannot read is, to that caller, not there.** It is left out of the application's detail, with no stub and no count. It is not counted against the limits. It does not satisfy the rule for Applied. Removing it answers the same 404 as removing a link that does not exist, and the link stays: a success there would tell the caller the document still exists.
- **The Applied rule reads the ad as the application's owner reads it.** Through the routes the owner is always the caller. A loader may pass no user, and the owner is always set.
- **Nothing reaches a platform reply.** No document or meeting reply carries an application, and nothing reached from a document or meeting leads to one.
- **Adding a link takes the application's row lock first, then the document's or meeting's.** The platform's deletes lock the document or meeting first and never an application, so the two cannot deadlock, and a link added while its document is being deleted is a 404, not a 500. Removing a link takes the application's row lock, then the link's own row, and never the document's or meeting's.

## Known and accepted

- **In a Draft, a hidden link is replaced for good.** Ruling 5's disclosure does not arise in a Draft: linking a document of a kind whose place is held by a link the owner cannot read removes that hidden link and adds the new one, with the reply an application that held none would get. The removed link does not come back if its document becomes readable again.
- **The lock is only as firm as the status.** Any status may change to Draft (C-13). The history records the change.
- **Ruling 3 can empty a locked record.** Whoever can delete a document through the platform's route removes it from every application's record of what was sent.
- **A very short ad cannot be used.** The platform stores no extracted text for a document under its minimum content length (50 words), so such a document does not satisfy the rule for Applied.
- **The limits count only the links the caller can read.** An application can hold more stored links than a limit if some were hidden and later became readable again.
- **A linked document keeps the visibility it was uploaded with.** The platform's upload default is every role, so a resume uploaded with the default is readable by every account. On 1 December 2026, while this ticket was being built, Benjamin decided that CallReady's material is visible to the owner's role only by default. That decision will be recorded in its own note after this ticket, and this ticket's work will be checked against it then. [It is C-15, and S2-3b changed this: a linked document is narrowed to the owner's role when it is linked.]

## Open question for the design pass of P-14

**An Employee session can create and own an application today.** S2-2's routes need a session and nothing more, from either role (C-13, "Addition, S2-2", ruling 1), and S2-3's routes are the same. Ruling 5 rests on the applicant being the deployment's one Administrator. If hiring-panel accounts are ever added, the design pass decides which permission owning an application requires, so that a panel account cannot own one.

**Ruling 5's premise is not yet enforced by code.** "A deployment has exactly one" account rests on registration being closed (C-06). The registration switch is S3-3's and is not built: `POST /api/auth/register` is open in the code today, and anyone who registers becomes an Employee who can own applications. Until S3-3 ships, the premise holds only because no deployment is reachable from the internet.

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-5 | Sync decides whether it sends an application's links. The phone's Snapshot table is removed (C-12), and the frozen copy stays on the server. If links are sent, they are read through the caller's role scope, as the detail reads them |
| S2-6 | The loader creates each application in a status other than Applied, puts the ad in through the platform's own ingestion so that it has extracted text and chunks, links it as `job_ad`, and then calls `change_status()`. A demo ad is at least 50 words. Links are created through the model; the loader checks the one-per-kind rule itself or relies on the database constraint. [Replaced by C-15's row for S2-6: since S2-3b the loader links through `backend/apps/applications/links.py`, which narrows, and never creates a link directly through the model.] It links only documents and meetings the application's owner can read, or ruling 5's refusal and the rule for Applied start to describe documents the owner never saw |
| S6-1, S6-2 | The prep card reads the job ad from the link of kind `job_ad` and the resume from the link of kind `resume`, through the scoped queries. An application with no ad has no prep card, and the route says so plainly |
| S6-4 | An after-call record is a meeting created and then linked to the application (C-05). It keeps to the limit of 100 meetings, or answers the 409 `too_many_meetings`. A note shorter than the platform's minimum transcript length is refused by the platform's meeting route today, so S6-4 decides how a short note is stored |
| S7-1 | The web page can offer a paste box for the ad that uploads the text as a TXT file through the existing upload route and then links it. "Mark as applied" is three calls in order: upload or pick the ad, link it, change the status. The page handles the codes `job_ad_required`, `snapshot_locked`, the three `<kind>_already_linked` codes, `document_already_linked`, `meeting_already_linked` and the two limit codes. [Stage 2 audit, 2 December 2026.] A web copy of a code uses the server's name for it. `JOB_AD_REQUIRED_CODE` is defined in `backend/apps/applications/models.py`, which `backend/apps/api/tests/test_in_flight_codes_agreement.py` does not search yet: a web copy of it fails that test until the module is added to `SERVER_MODULES` |
| Any new caller of `change_status()` | It handles the `job_ad_required` refusal, as the status route does, or the refusal reaches the client as a 500 |
