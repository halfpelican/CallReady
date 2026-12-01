# C-15: everything CallReady creates is visible to its owner only by default

Date: 2026-12-01
Decided by: Benjamin
Status: Settled
Affects: CR-01, CR-02, CR-04, CR-05, CR-06, CR-08, CR-13; S2-4, S2-5, S2-6, S6-1, S6-2, S6-4, S7-1, P-14, and the Stage 2 work already built (S2-1, S2-2, S2-3)

Benjamin's message called this decision C-10. That number was already taken by the note on the database port and name, so it is recorded as C-15.

## Decision

Everything CallReady creates is visible to the owner role only by default. That covers applications, contacts, phone numbers, status events, call records, prep cards, and any Document or Meeting created through or linked to an application. Sharing is always an explicit act. New CallReady code checks permissions, never role names.

## Reason

A future version may let a hiring panel view and question a published subset of Benjamin's material (P-14). That must be a matter of choosing what to share, not of going back to lock things down.

## What it does not change

- C-06: registration stays closed.
- No role is renamed.
- Existing platform code is out of scope. The decision applies to CallReady's additions only. The platform's upload route still defaults a document or meeting to every role when the request names none.

## Where the Stage 2 code stood on the day

Read by the orchestrator on 1 December 2026, at commit `2f80cb2` (S2-3). Nothing was changed as a result; what to change is Benjamin's to rule on.

- **Applications, contacts, phone numbers and status events meet the decision.** They belong to one user, their owner, which is narrower than a role. They carry no `visible_to_roles`, they are not chunked or embedded, and no platform route, search, ask, dashboard or knowledge map reads their tables.
- **Linked documents and meetings do not meet it.** CallReady creates no document or meeting yet; S2-3 links ones that already exist and leaves their visibility as uploaded (C-14: "a link is a relation, never a second access rule"). A resume uploaded with the platform's default and then linked is readable, searchable and answerable from every role.
- **Chunks.** CallReady's code writes no `visible_to_roles`, so it has stamped nothing and broken nothing. Any change that narrows a linked document must write through the model, so the platform's cascade re-stamps its chunks in the same transaction (invariant 2).
- **No CallReady code branches on a role name.** The routes pass the caller's role, re-read on every request, to the platform's own scoping functions, and compare it with nothing. They also check no permission: they need a session and nothing more (C-13), so an Employee session can create and own an application.
- **"The owner role only" cannot shut out an Administrator.** The platform lets an Administrator read everything marked for Employees. A document narrowed to an Employee owner's role is still read by Administrators.

## Not yet decided

How a document or meeting linked to an application comes to be visible to its owner's role only: whether linking narrows it, whether linking refuses one that is shared more widely, and which permission that act requires. Whatever is chosen replaces C-14's rule that a link never narrows. It is to be proposed to Benjamin as its own Stage 2 ticket, built by `django-backend` with tests from both roles, and reviewed by `security-reviewer`.

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-4 | A device token carries its owner's permissions and nothing more. A request with a token is that user, with their role re-read on each request, and reaches only what their session would reach |
| S2-5 | Sync returns the signed-in user's own applications, contacts and numbers, and nothing of another user's. If it sends links or prep-card state, it reads them through the same owner and role rules as the detail route |
| S2-6 | The loader creates demo documents and meetings visible to the demo owner's role only, through the model so their chunks are stamped to match |
| S6-1, S6-2 | A prep card belongs to its application's owner and is read by no one else. Generation sends the model only passages the owner can read |
| S6-4 | A call record is a meeting created visible to the application owner's role only, never the platform's default of every role |
| S7-1 | An upload made from an application's page names the owner's role as its visibility. Widening it is a separate, deliberate control |
| P-14 | Sharing with a hiring panel is built as publishing a chosen subset. A panel account never owns an application and never changes the visibility of the applicant's documents (C-14, ruling 5) |
| Every new CallReady route | It checks a permission code where it needs more than ownership, and never compares a role's name |
