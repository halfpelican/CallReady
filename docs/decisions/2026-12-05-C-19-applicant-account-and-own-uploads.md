# C-19: Benjamin's own account is an Applicant, which may delete the documents it uploaded

Date: 2026-12-05
Decided by: Benjamin (ruling and design approved 5 December 2026)
Status: Design approved, not built. S3-0d builds it, after S3-0b
Affects: CR-01, CR-02, CR-06, CR-07; S3-0d, S3-4, S6-4, P-14; the document delete route and the detail reply's `can_delete`; a new permission and its seed migration; C-06's account creation; C-14's rulings 3 and 5; C-15

## The ruling

"My account will be an 'Applicant'. The role will need the delete document and manage tags permissions for documents they uploaded only."

Until now the plan was one hosted account, created as an Administrator. The platform's delete and tag-administration rights belong to a whole role and only Administrator holds them; it has no right scoped to the user who uploaded a document. `security-reviewer` designed what follows on 5 December 2026, reading the code and running nothing, and Benjamin approved it with the answers recorded here.

## The design

### Deleting

1. **One new role permission, `delete_own_documents`, held by Applicant and Administrator.** A permission, and not an ownership rule written into the view alone, because a permission can be withheld from a role, appears in the role list, and meets C-15's rule that new code checks permissions and never a role name. A future Recruiter role simply does not receive it.
2. **The delete route's check, in order:** the scoped lookup's `404` first; then allow if the caller's role holds `manage_documents`, or if it holds `delete_own_documents` and the document's `uploaded_by` is the caller; otherwise `403`. The detail reply's `can_delete` uses the same check, as one function.
3. **What an Applicant gets:** their own upload, deleted; another user's document they can read, `403` with nothing changed; a document outside their scope, the same `404` an unknown id gets.
4. **Ownership never gets around the scope.** The uploader is read only from the row the scoped lookup returned. An Applicant whose own upload was narrowed away from them gets the `404`, byte for byte, so the reply cannot reveal that the document exists (invariant 1).
5. **The decision is made under the document's row lock,** re-reading through the scope, so that a link made at the same moment by another owner cannot change the answer mid-request. One consequence: a document deleted by a concurrent request then answers `404`, where today it answers `204`.
6. **Linking does not give the right to delete.** The ruling says "uploaded only". A link is a relation, and a document may be linked by more than one owner. An Applicant cannot delete a document the Administrator account uploaded; they can unlink it, under C-14's ruling 2.
7. **The narrowing permission is not this permission.** A link that takes read access from another role still needs `manage_documents` or `manage_meetings` (C-15). `delete_own_documents` does not confer it.

### Tags

8. **No new permission.** Every tag operation on one document is already open to both roles through `contribute_content`: add, confirm, remove, accept or reject a proposed tag, set the type and the department, and create a new Topic. It applies to any document the caller can read.
9. **Not narrowed to the Applicant's own uploads** (Benjamin's answer, departing from the ruling's words for tags only). Narrowing would change seven of the platform's tag routes and their tests, and would stop the Applicant correcting tags on a document the Administrator account loaded.
10. **The shared vocabulary stays Administrator-only:** the tag inventory, adding a value as vocabulary, retiring a tag, and the department list, all under `manage_tags`. Those pages count material across every source, unscoped, and a platform test requires every holder of `manage_tags` to read everything, which an Applicant does not.

### Calls and interviews

11. **An Applicant cannot delete a meeting, for now.** The ruling names documents and tags. A meeting has no record of who created it. S6-4, which has the phone create calls, decides this together with a creator record and its own permission. Until then the Administrator account deletes a call recorded by mistake.

### Deleting a linked document

12. **C-14's ruling 3 stands when the deleter is the owner.** Deleting a document removes its links and the application keeps its status, so an Applicant can now empty their own record of what was sent with an application. The snapshot lock guards the unlink route, not deletion. The web app asks for confirmation. C-14's line on ruling 3 gains a dated note with S3-0d.

## The accounts

13. **Two accounts, both Benjamin's.**
    - **An Administrator account,** used rarely, for the administration pages: roles, the tag vocabulary and departments, releasing a locked account, knowledge gaps, and deleting meetings or other users' documents. Its email address is not one that appears on a resume.
    - **An Applicant account,** for daily use and for the phone.
14. **A procedure, not yet enforced by code: the Administrator account owns no applications, uploads nothing and signs no phone in.** If it linked one of the Applicant's documents, that document would be narrowed to Administrator for good, because C-15's narrowing is one-way. P-14's design decides whether a permission should enforce this.
15. **How the Applicant account is made while registration is closed (C-06):** both accounts are created from the command line with `createsuperuser`, and the second one's role is then changed to Applicant on the role-management page by the first. That route is audited, the password rules ran at creation, the last-administrator guard is intact, and it needs no new code. S3-4's "create the single account" becomes "create both accounts".
16. **The alternative, an Applicant account alone, was not chosen.** It would leave the roles, tags, unlock and knowledge-gap pages unusable from the web, and meetings undeletable.

### What this does to earlier decisions

- **C-14's ruling 5** rested on one account that can own applications and no administrator other than the applicant. Its reasoning becomes: the applicant holds both accounts, and only the Applicant account owns applications. It reopens if any account the applicant does not hold can sign in, or if more than one account owns applications. C-14 gains a dated note to that effect with S3-0d.
- **C-15's "an Administrator reads everything marked for the owner's role"** is unchanged in code. It now means the Administrator account reads all of the Applicant's material, so that credential must be at least as strong as the Applicant's.
- **C-02's device tokens** are unaffected. The Applicant account signs the phone in, no token route reaches the new permission, and the delete route stays session-only.
- **C-18's rename** comes first. S3-0d is built after S3-0b.

## The build's conditions

- **The permission's seed is its own migration, `applications 0005`, depending on `applications 0004`.** It must not share the rename's migration: that would put a change of behaviour into a commit meant to change none, and reversing the rename would then also take the permission away. An `accounts` migration that depended only on `accounts 0013` would run before the rename on every fresh database and fail to find the role "Applicant". The seed uses frozen role names, is idempotent, and reverses by deleting the permission.
- **The check reads permissions, never a role name.** The permission without ownership deletes nothing, and ownership without the permission deletes nothing.
- **Tests, from both roles and a third case the two-role matrix cannot express:** an Applicant acting on another Applicant's upload. That needs a second Applicant user with its own client, and documents made with an explicit uploader. The tests cover: own upload deleted, with chunks, tags, extracted text and links gone and the application's status kept; another Applicant's readable upload refused; the Administrator's readable upload refused; the Applicant's own upload narrowed away answering the unknown id's `404` exactly; an Administrator still deleting any document; a role with neither permission refused on its own upload; an Administrator without `manage_documents` but with `delete_own_documents` deleting only its own; `can_delete` in each case; the seed through the migration executor both ways; a device token refused on the delete route; the vocabulary routes still refusing an Applicant; and the narrowing permission still required.
- **Existing tests that will mean the opposite** are split, not flipped: those expecting the base role to be refused on its own upload, and those that prove a grant using the base role's own upload.

## For P-14

A Recruiter must never hold `delete_own_documents`, `contribute_content`, which gives tag edits on anything readable, or the right to own applications. Keeping the narrowing permission apart from the delete permission leaves un-publishing to P-14's own design.
