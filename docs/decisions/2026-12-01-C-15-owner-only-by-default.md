# C-15: everything CallReady creates is visible to its owner only by default

Date: 2026-12-01
Decided by: Benjamin
Status: Settled
Affects: CR-01, CR-02, CR-04, CR-05, CR-06, CR-08, CR-13; S2-3b (built with this note's addition), S2-4, S2-5, S2-6, S6-1, S6-2, S6-4, S7-1, P-14, and the Stage 2 work already built (S2-1, S2-2, S2-3)

Benjamin's message called this decision C-10. That number was already taken by the note on the database port and name, so it is recorded as C-15.

## Decision

Everything CallReady creates is visible to the owner role only by default. That covers applications, contacts, phone numbers, status events, call records, prep cards, and any Document or Meeting created through or linked to an application. Sharing is always an explicit act. New CallReady code checks permissions, never role names.

## Reason

A future version may let a hiring panel view and question a published subset of Benjamin's material (P-14). That must be a matter of choosing what to share, not of going back to lock things down.

## What it does not change

- C-06: registration stays closed.
- No role is renamed.
  [5 December 2026: replaced by C-18, `2026-12-05-C-18-employee-becomes-applicant.md`. The role "Employee" became "Applicant" in S3-0b; nothing else in this note moves.]
- Existing platform code is out of scope. The decision applies to CallReady's additions only. The platform's upload route still defaults a document or meeting to every role when the request names none.

## Where the Stage 2 code stood on the day

Read by the orchestrator on 1 December 2026, at commit `2f80cb2` (S2-3). Nothing was changed as a result of the reading itself; what to change was Benjamin's to rule on. [He ruled the same day, and S2-3b changed the second, third and fourth findings below: see "Addition, S2-3b".]

- **Applications, contacts, phone numbers and status events meet the decision.** They belong to one user, their owner, which is narrower than a role. They carry no `visible_to_roles`, they are not chunked or embedded, and no platform route, search, ask, dashboard or knowledge map reads their tables.
- **Linked documents and meetings do not meet it.** CallReady creates no document or meeting yet; S2-3 links ones that already exist and leaves their visibility as uploaded (C-14: "a link is a relation, never a second access rule"). A resume uploaded with the platform's default and then linked is readable, searchable and answerable from every role.
- **Chunks.** CallReady's code writes no `visible_to_roles`, so it has stamped nothing and broken nothing. Any change that narrows a linked document must write through the model, so the platform's cascade re-stamps its chunks in the same transaction (invariant 2).
- **No CallReady code branches on a role name.** The routes pass the caller's role, re-read on every request, to the platform's own scoping functions, and compare it with nothing. They also check no permission: they need a session and nothing more (C-13), so an Employee session can create and own an application.
- **"The owner role only" cannot shut out an Administrator.** The platform lets an Administrator read everything marked for Employees. A document narrowed to an Employee owner's role is still read by Administrators.

## Addition, S2-3b: linking narrows

The check above found one gap, and on 1 December 2026 Benjamin approved the ticket S2-3b to close it. `backend/docs/api-contract.md` has the routes as they now behave.

**Benjamin's ruling:**

1. **Linking narrows.** Linking a document or meeting to an application sets its visibility to the owner's role only, in the same transaction as the link, written through the model so the platform re-stamps every chunk of it in that transaction (invariant 2). A target already visible to exactly the owner's role is left alone.
2. **This replaces C-14's rule that a link never narrows.** A link still never widens anything.
3. **A narrowing that takes read access away from another role needs a permission:** the one that deleting the item needs, `manage_documents` for a document and `manage_meetings` for a meeting. Without it the link is refused with a 403 and nothing is written. The target's 404 is decided first, so the 403 is only ever given about a target the caller can already read. A narrowing that takes access from no role needs no permission.
4. **Unlinking never widens.** Removing a link, or deleting the application, leaves the visibility as narrowed. There is no route that widens: sharing is P-14's.

**Decided in the build:**

- **One module narrows and links,** `backend/apps/applications/links.py`. The two link routes call it after their checks, and a loader can call it too. A link created any other way, such as directly through the model, links without narrowing; the module names those paths.
- **"Another role" means every role in the roles table,** each judged by the platform's own mapping of which roles read what. CallReady's server code uses no role name as a value: no literal, and no imported role-name constant. A test scans for both. Its comments and docstrings do name roles when they give examples.
- **"Never widens" is checked, not assumed.** Before it writes, the module compares the stored visibility with the narrowed one, under the item's row lock, and refuses, writing nothing, if any role would gain read access. Both reviews of the first build found that a link could widen without this: a loader linking an Administrator-only item to an Employee owner, or a route whose caller was demoted in the middle of the request. Through a route the refusal is the same 404 as a target the caller cannot read. With the shipped roles a route cannot reach it; it is the backstop.
- **A link request reads its caller's role once,** right after it has found and locked the application, and uses that one reading for what the caller can read, for the narrowed visibility and for the permission decision. A role changed during the request takes effect on the next request.
- **After a link, every chunk of the item carries the narrowed visibility,** including when the item was already visible to exactly the owner's role: the chunks are re-stamped in that case too, so a chunk that disagreed with its item beforehand is corrected.
- **The order of refusals** on a link request: 401, the CSRF 403, 429, the application's 404, the limit's 409, the body's 400, the target's 404, the narrowing's 403, then the link's own 409s. The narrowing is the last step, so a refused request narrows nothing.

**Known and accepted:**

- **Linking is one-way.** No route widens a document's or meeting's visibility, so an item linked by mistake stays narrowed after it is unlinked. The only way back to a wider audience is to delete it and add it again.
- **A second owner can hide an item from the first.** If two users of different roles link the same document or meeting, the later link narrows it to the later owner's role. Where the first owner's role can no longer read it, the first owner's link behaves as any hidden link does, including the disclosure in C-14's ruling 5. This needs two accounts that can own applications, which is the condition under which ruling 5 is reopened.
- **An Employee owner's material is still read by Administrators,** as found above. With the shipped roles, an Employee's link takes access from no one and needs no permission. An Administrator's link of an item Employees can read takes access from them and needs the permission, which Administrators hold; an Administrator's link of an item that is already Administrator-only takes access from no one.
- **What another role can still infer about a narrowed item.** Besides ruling 5's disclosure above, none of it comes through CallReady's routes:
  - the platform's upload refuses a file whose bytes are already stored, whoever can read them (the platform's accepted D-33 behaviour);
  - a question someone asked before the narrowing, whose answer cited only the item, reopens in their conversation as unanswered, so a user who remembers the answer can tell that something changed. An answer that also cited other material keeps its other statements, and a statement that cites a passage still readable may carry the substance of a narrowed passage that was in the same prompt (the limit the platform's invariant 5 concedes);
  - anyone who still reads the item sees its new visibility.
- **Not probed by this ticket's tests:** which tags and departments the platform's classifier offers when a value is carried only by a narrowed document. The platform's own rules decide that (D-105, D-129). `security-reviewer` traced those rules by reading the code and found that a narrowed carrier leaves another role's suggestions as a deleted one would.

## What later tickets pick up

| Ticket | From this note |
|---|---|
| S2-4 | A device token carries its owner's permissions and nothing more. A request with a token is that user, with their role re-read on each request, and reaches only what their session would reach |
| S2-5 | Sync returns the signed-in user's own applications, contacts and numbers, and nothing of another user's. If it sends links or prep-card state, it reads them through the same owner and role rules as the detail route |
| S2-6 | The loader creates demo documents and meetings visible to the demo owner's role only, and links them through `backend/apps/applications/links.py`, which narrows as the routes do. It never creates a link directly through the model. It does not pass the narrowed visibility in: the module then re-reads the owner's role itself, and its check that no role gains access also refuses an item the owner could not read. Only a caller that has just read the owner's role, as the routes do, passes that value. A caller that passed another role could narrow an item out of its own owner's reach, so S2-6's first step makes that parameter keyword-only and names it for what it is (`security-reviewer`, round 2; Benjamin ruled on 1 December 2026 that this waits for S2-6) |
| S6-1, S6-2 | A prep card belongs to its application's owner and is read by no one else. Generation sends the model only passages the owner can read |
| S6-4 | A call record is a meeting created visible to the application owner's role only, never the platform's default of every role |
| S7-1 | An upload made from an application's page names the owner's role as its visibility. Widening it is a separate, deliberate control |
| P-14 | Sharing with a hiring panel is built as publishing a chosen subset. A panel account never owns an application and never changes the visibility of the applicant's documents (C-14, ruling 5) |
| Every new CallReady route | It checks a permission code where it needs more than ownership, and never compares a role's name |
