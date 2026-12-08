# Schema v1 — table definitions

Compiled from the table definitions in `Project_8-proposal_complete_V4.5.docx`, which
state them per functional requirement rather than in one place. This file is the
authoritative source for the schema: the tables of migration v1, written for the M6 scope,
and every table and column a migration has added since. Where the proposal is silent or
inconsistent, that is marked explicitly in §4 rather than resolved silently.

> **22 November 2026 (D-142).** Until this date this paragraph called the file the authoritative
> source for migration v1, and §1 was headed "Tables in migration v1 (M6 scope)", although §1 has
> held tables added after v1, for requirements outside M6, since `documents 0008` created
> `DocumentAnalysis` (D-105, 8 November 2026). The file keeps its name, so every reference to
> `docs/schema-v1.md` still holds.

Conventions: UUID primary keys throughout. Status fields use fixed vocabularies, not
free text. All timestamps are timezone-aware.

**Types.** A column whose type reads "text" is one of the following in the database.
It is `varchar(255)` (`NAME_MAX_LENGTH`, in `apps/core/models.py`) for a name, a title or a
department (`Users.name`, `permission_name`, `tag_name`, `Departments.name`, the three `title`
columns, `Documents.department`, `machine_department`), for a model name (`embedding_model` on
`ContentChunks` and `KnowledgeGaps`, `model` on `MeetingSummaries` and `DocumentAnalysis`,
`summary_model`), and for `owner_name` and `due_text`. It is `varchar(32)`
(`VOCABULARY_MAX_LENGTH`) for every column that holds one of §3's vocabularies, and for each
element of the three `visible_to_roles` columns, which are `varchar(32)[]`. It is Postgres `text`,
with no limit, for `extracted_text`, `chunk_text`, `transcript_text`, `summary_text`, `question`,
`answer_text`, `query_text`, `statement_text`, `KnowledgeGaps.subject`, `DocumentAnalysis.summary`,
the two `description` columns (`Roles`, `ActionItems`) and `LoginAttempts.source_ip`. Six columns
have lengths of their own: `Users.email` and `LoginAttempts.attempted_email` are `varchar(254)`,
`Users.password_hash` is `varchar(128)`, `Documents.content_hash` `varchar(64)`,
`Documents.file_path` `varchar(512)`, and `Users.picture` `varchar(100)`, Django's default for a
file column. Every "integer" and "bigint" column is non-negative, by a check constraint, and
"JSON" and "jsonb" are both `jsonb`.

> **1 December 2026 (CallReady, CR-01, S2-1).** CallReady's four tables at the end of §1 follow the
> same rules. `varchar(255)`: `role_title`, `employer`, `role_type`, `resume_version_label`, and the
> `name`, `organisation`, `role` and `label` columns of `Contacts` and `PhoneNumbers`. `varchar(32)`:
> `status`, `source`, `from_status` and `to_status`, which hold §3's vocabularies. Postgres `text`:
> `next_step` and `notes`. Three have lengths of their own: `Applications.source_url` is
> `varchar(2048)`, the most Django's URL validator accepts, `Contacts.email` `varchar(254)`, and
> `PhoneNumbers.e164` `varchar(21)`, the longest E.164 string libphonenumber can produce.
> `StatusEvents.sequence` is an integer, non-negative by its check constraint like the rest.
>
> **1 December 2026 (CallReady, CR-02, S2-3).** The two link tables follow them: `ApplicationDocuments.kind`
> is `varchar(32)`, holding §3's `APPLICATION_DOCUMENT_KINDS`, and neither table has another text
> column.
>
> **1 December 2026 (CallReady, CR-06, S2-4).** `DeviceTokens` follows them: `name` is `varchar(100)`
> (`DEVICE_NAME_MAX_LENGTH`), and `token_hash` and `password_fingerprint` are `varchar(64)`, a
> SHA-256 in hex.

**Foreign keys.** Each foreign key's row says what deleting the row it points to does:
**protect** refuses the delete while this row points to it, cascade delete removes this row with
it, and **set NULL** keeps this row and clears the column. D-12 set the policy for migration v1:
protect for a reference to `Users`, `Roles` or `Tags`, cascade for a row its parent owns, and set
NULL for `QueryLog.conversation_id`. D-67 made `AnswerCitations.chunk_id` set NULL, and the
references to a person that FR-16 and FR-19 added are set NULL too. CallReady's
`DeviceTokens.user_id` cascades, a deliberate exception Benjamin ruled for S2-4 (ruling 9 in C-02's
"Addition, S2-4"): a device token is a credential, not history (its row in §1 says why). Django applies each rule: no
foreign key in the database carries an `ON DELETE` action (`retrieval 0003`, D-67).
`ContentChunks` and `ContentTags` name their source with no foreign key at all, and the
application deletes them with their source, in the same transaction (gap G1, D-07).

**Django's own tables** are not defined here: `django_migrations`, `django_content_type`,
`django_session`, which holds FR-04's sessions (D-10, gap G4), and `auth_permission`,
`auth_group` and `auth_group_permissions`, which `django.contrib.auth` creates and no code of this
project reads or writes (D-14).

---

## 1. Tables: migration v1 (M6 scope) and every migration since

### Users — FR-01, FR-02, FR-05

| Field | Type | Notes |
|---|---|---|
| `user_id` | UUID PK | |
| `name` | text | required |
| `email` | text | unique case-insensitively (D-02): the address is stored in lower case and looked up in lower case at login, so a plain unique constraint on it is enough; 409 Conflict on duplicate registration |
| `password_hash` | text | bcrypt; never returned in any response |
| `role_id` | UUID FK → Roles | defaults to Applicant on registration (the capstone's Employee, renamed by C-18); **protect** on delete |
| `created_at` | timestamp | |
| `failed_attempts` | integer | default 0; incremented on failed login (FR-02) |
| `locked_until` | timestamp, nullable | five consecutive failures → 15 minutes (FR-02), by default; since D-130 decisions 7 and 8 the running `.env` policy, which can only be tightened |
| `last_login_at` | timestamp, nullable | |
| `picture` | text (FileField), blank | **D-137** — the profile picture, the name of a PNG under `MEDIA_ROOT`, `profile-pictures/<random>.png`; blank while the user has none |
| `picture_updated_at` | timestamp, nullable | **D-137** — when the picture last changed; null while there is none. The user object's `?v=` is this instant in whole microseconds |

`failed_attempts` and `locked_until` are written by FR-02 and read by FR-03. FR-02 is
MUST, so the columns belong in v1 even though the full lockout interface is FR-03
(SHOULD, NIT3004).

> **16 November 2026 (D-137).** `accounts 0012_user_picture` adds `picture` and
> `picture_updated_at`, which no FR names: Benjamin's decision gives every user a profile picture
> that every signed-in user sees. Both are written together, by `POST` and `DELETE
> /api/users/me/picture` only. The file is the PNG the server re-encodes from the upload, at most
> 512 pixels a side, and it leaves only through `GET /api/users/{id}/picture`. Nothing serves
> `MEDIA_ROOT`.

> **13 November 2026 (D-130).** FR-03 now writes both columns too: an Administrator's release
> (`POST /api/users/{id}/unlock`) sets `locked_until` to null and `failed_attempts` to 0, the state
> natural expiry reaches. Each lockout and each release is recorded in `LoginAttempts` (below).

### Roles — FR-05, FR-06, FR-11

| Field | Type | Notes |
|---|---|---|
| `role_id` | UUID PK | |
| `role_name` | text, unique | "Applicant", "Administrator": `ROLE_NAMES` (§3), both seeded by `accounts 0002`, the first as "Employee", which `applications 0004` renamed in place, keeping its `role_id` (C-18) |
| `description` | text | e.g. "Can curate and approve knowledge records" |

Two roles only. Administrator generalises Applicant.

> **CallReady, 5 December 2026 (C-18, S3-0b).** The base role was the capstone's "Employee" until
> `applications 0004_rename_employee_to_applicant` renamed it "Applicant": the `roles` row in place,
> with its id, its permissions and its users, and every `visible_to_roles` list on Documents,
> Meetings and ContentChunks element by element, in one transaction. Its `description` became "Can
> keep applications and add, search and ask about documents and calls" where it still held the
> seed's text. `accounts 0013_role_name_choices` changes only the migration state's choices. Applied
> migrations keep the name "Employee", and so do old lines of the role-change audit log.

### Permissions — FR-06

| Field | Type | Notes |
|---|---|---|
| `permission_id` | UUID PK | |
| `permission_name` | text, unique | e.g. `manage_documents`; the codes the migrations seed are listed under RolePermissions, below |

### RolePermissions — FR-06, FR-11

| Field | Type | Notes |
|---|---|---|
| `role_id` | UUID FK → Roles | composite PK with `permission_id`; cascade delete with its role |
| `permission_id` | UUID FK → Permissions | cascade delete with its permission |

Permissions are held against roles, never against individual users.

The codes the migrations seed, and the roles that hold each through `RolePermissions` (D-14): the
accounts migrations' eight, and since CallReady's C-19 one more, seeded by `applications 0005`
because it names the role "Applicant", which exists only once `applications 0004` has renamed it.
Administrator holds every code Applicant holds, which is what "Administrator generalises
Applicant" means here.

| `permission_name` | Held by | Seeded by | Checked for |
|---|---|---|---|
| `manage_roles` | Administrator | `accounts 0003` | FR-05: the user list and a change of role |
| `contribute_content` | Applicant, Administrator | `accounts 0004` | adding or changing content (D-30): uploads and reprocessing (FR-08), meetings (FR-09), FR-10's classification and tag routes, FR-16's summary runs and action items, and recording transcription (D-123) |
| `manage_documents` | Administrator | `accounts 0005` | FR-15's deletion of any document in the holder's scope (D-73) |
| `manage_meetings` | Administrator | `accounts 0006` | deleting a meeting, which no FR names (D-99) |
| `review_knowledge_gaps` | Administrator | `accounts 0007` | FR-19's routes and FR-14's knowledge-gap panel (D-107) |
| `manage_tags` | Administrator | `accounts 0008` | FR-10's tag list and the retiring of a tag (`GET /api/tags` and `DELETE /api/tags/{id}`, D-119 finding 5), an Administrator's new value (D-128) and, since D-129, the department list |
| `release_account_locks` | Administrator | `accounts 0010` | FR-03's release of a lock, and each account's lock state in the user list (D-130) |
| `view_knowledge_map` | Applicant, Administrator | `accounts 0011` | FR-20's knowledge map, both views (D-132, D-138) |
| `delete_own_documents` | Applicant, Administrator | `applications 0005` | deleting a document the caller uploaded (`Documents.uploaded_by`), after the scope's 404, and the detail's `can_delete` (CallReady C-19). Not the narrowing check on CR-02's links, which needs `manage_documents` (C-15) |

### Documents — FR-08, FR-11, FR-14, FR-15

| Field | Type | Notes |
|---|---|---|
| `doc_id` | UUID PK | |
| `title` | text | required; 400 if empty |
| `file_type` | text | "pdf", "docx", "xlsx", "txt" |
| `uploaded_by` | UUID FK → Users | **protect** on delete |
| `status` | text | fixed vocabulary — see §3; default `Processing` (`DEFAULT_DOCUMENT_STATUS`) |
| `uploaded_at` | timestamp | |
| `department` | text | see gap G3 |
| `visible_to_roles` | text[] | the FR-11 permission filter; set at upload, both roles when omitted — D-29 |
| `file_path` | text (FileField) | **v2** — where the stored original lives under `MEDIA_ROOT`; G7, D-18, D-05 |
| `content_hash` | text, unique, nullable | **v2** — SHA-256 of the uploaded bytes; FR-08's 409 compares content, not filename (§7.2) |
| `file_size_bytes` | bigint, nullable | **v2** — recorded on the document by §7.8 |

### ExtractedContent — FR-08, FR-15

| Field | Type | Notes |
|---|---|---|
| `content_id` | UUID PK | |
| `doc_id` | UUID FK → Documents | cascade delete |
| `extracted_text` | text (long) | |
| `extracted_at` | timestamp | |

Stored separately from the original file so text is reusable without re-parsing.

### ContentChunks — FR-08, FR-09, FR-12, FR-14, FR-15

| Field | Type | Notes |
|---|---|---|
| `chunk_id` | UUID PK | the identifier citation verification checks against |
| `source_type` | text | `document` or `meeting` — see gap G1 |
| `source_id` | UUID | Documents.doc_id or Meetings.meeting_id |
| `chunk_index` | integer | position within the source |
| `chunk_text` | text | |
| `embedding` | vector(`EMBEDDING_DIMENSION`) | pgvector; dimension from settings, never a literal |
| `embedding_model` | text | e.g. `embed-gemma` — see gap G2 |
| `embedding_dimension` | integer | 768 for embed-gemma |
| `created_at` | timestamp | |
| `visible_to_roles` | text[] | stamped from the source at ingestion so the filter and the vector share a table — D-17 |
| `ai_generated` | boolean, default false | true only for a passage of a meeting's AI-generated summary (FR-16); added by `documents 0012_content_chunk_ai_generated` — D-125 |

Index on `(source_type, source_id)` and on `embedding_model` — retrieval filters by
recorded model before ranking.

**A meeting's summary is indexed as chunks of the meeting itself (FR-16, UC-04; D-125).** They
carry `source_type` "meeting" and the meeting's id, so D-47's cascade re-stamps them with the
transcript's chunks and deleting the meeting removes them, with no second branch anywhere.
`ai_generated` is what tells them apart: it is how a Regenerate and `reindex` replace them, why
FR-12's title-only snippet never takes one for the opening of the transcript, and what the answer
and search payloads report so the interface can mark the passage as AI content (NFR-15). Their
`chunk_index` starts at 0 again, so `(source_type, source_id, chunk_index)` is not unique for a
meeting; nothing relies on it being so.

### Meetings — FR-09, FR-14

| Field | Type | Notes |
|---|---|---|
| `meeting_id` | UUID PK | |
| `title` | text | required |
| `meeting_date` | date | required; may not be in the future |
| `transcript_text` | text (long) | must exceed minimum length |
| `status` | text | fixed vocabulary — see §3; default `Received` (`DEFAULT_MEETING_STATUS`) |
| `created_at` | timestamp | |
| `visible_to_roles` | text[] | the FR-11 permission filter, mirrors Documents — G6, D-16 |

### MeetingAttendees — FR-09

| Field | Type | Notes |
|---|---|---|
| `attendee_id` | UUID PK | |
| `meeting_id` | UUID FK → Meetings | cascade delete |
| `user_id` | UUID FK → Users | **protect** on delete |

A participation record, never an access rule (D-16). Since FR-16 it is also read to decide
whose name an action item's owner means: an extracted item's owner is always one of the meeting's
attendees, and one whose role can read the meeting (D-125, its third note). Since FR-20 it is read
for the knowledge map's "attended" relationship (D-132): the attendees of a meeting the caller's
role already reads are contributor nodes of that caller's map. The rows are read through the
scoped meetings and never the other way round, so an attendee of a meeting their role cannot read
is not shown it. Neither link table is unique on its pair, so a person recorded twice on one
meeting is one edge. Nothing about who may see a meeting consults it.

### MeetingSummaries — FR-16

Added by `meetings 0003_fr16_meeting_summaries` (D-125). One row per summary run. The first five
fields are the proposal's field table; the rest are UC-04's (the decisions, the highlights, every
element's passages, "a record of the model that produced it and the date") and NFR-20's (the retry
flag).

| Field | Type | Notes |
|---|---|---|
| `summary_id` | UUID PK | |
| `meeting_id` | UUID FK → Meetings | deleted with the meeting |
| `summary_text` | text | the narrative's sentences joined; blank until the run is Ready |
| `status` | text | fixed vocabulary — see §3. Created `Processing`, ends `Ready` or `Unavailable` |
| `generated_at` | timestamp, nullable | when the run became Ready |
| `run_number` | integer | 1, 2, 3… per meeting, unique with `meeting_id`; "latest" is the highest, never a timestamp |
| `narrative`, `decisions`, `highlights` | JSON | lists of `{text, passages}`, holding only references to passages that were sent |
| `passages` | JSON | the text of every transcript passage an element names, by number |
| `model` | text | the chat model that answered |
| `input_truncated`, `passages_sent`, `passages_total` | boolean, integer, integer | how much of the transcript one request carried (`SUMMARY_INPUT_TOKENS`, `SUMMARY_INPUT_CHARACTERS`) |
| `action_items_extracted` | integer, nullable | how many items the run extracted; 0 is UC-04 A1's section recorded as empty |
| `requested_by` | UUID FK → Users, nullable | who pressed Generate or Regenerate; null for the run ingestion starts; **set NULL** if the user is deleted |
| `requested_at` | timestamp | when the run was requested |
| `started_at` | timestamp, nullable | when the current run began, set when the run is requested and again when the run, or a queued retry of it, starts, never between a run's `MAXIMUM_SUMMARY_ATTEMPTS` provider calls: a `Processing` row whose run began more than `SUMMARY_STALE_AFTER_SECONDS` ago is an orphan, and a row with none is never treated as one. Until the review of 22 November 2026 (D-142) this row shared one line with `requested_at` and did not say nullable |
| `queued_for_retry` | boolean | NFR-20's "flagged for automatic retry"; indexed |
| `retry_runs` | integer | queued runs made so far, at most `MAXIMUM_SUMMARY_RETRY_RUNS`; a malformed failure is queued only while it is below `MAXIMUM_MALFORMED_RETRY_RUNS` |
| `failure_reason` | text | fixed vocabulary — see §3; blank unless `Unavailable`; never shown to a user |

**The table is Create and Read in substance.** A row's status moves during its own run, and
`summary_text` and the element lists are written once, when it is Ready, and never edited; a
Regenerate makes a new row. The meeting's current summary is its latest Ready row. A failed row
holds no text and is never presented or cited (UC-04, on failure).

### ActionItems — FR-16

Added by the same migration. **The proposal names this table and gives it no field table**
(D-125): the columns are taken from FR-16's "description, suggested owner and due date" and
UC-04's "the person or role it was assigned to and, where the transcript states one, the date by
which it falls due".

| Field | Type | Notes |
|---|---|---|
| `action_item_id` | UUID PK | |
| `meeting_id` | UUID FK → Meetings | the item belongs to the meeting, so a person's additions and edits outlive a Regenerate; deleted with the meeting |
| `summary_id` | UUID FK → MeetingSummaries, nullable | the run that extracted it; null for an item a person added; **set NULL** if that row goes |
| `description` | text | |
| `owner_id` | UUID FK → Users, nullable | **null is unassigned**: FR-16 stores an item without a confident match that way; **set NULL** if the user is deleted |
| `owner_name` | text | the owner as the transcript named them ("Alex", "the facilities team"); blank where it named nobody |
| `due_date` | date, nullable | converted from `due_text` by the meeting's date, or set by a person; null where the phrase fixes no date |
| `due_text` | text | the deadline as said ("next Friday") |
| `passages` | JSON | passage numbers into the extracting summary's `passages`; empty for a person's item |
| `origin` | text | `ai` or `user` — see §3 |
| `position` | integer | the panel's order: an extracted item's place in the reply; a person's item after every item then present |
| `edited` | boolean | a person changed an extracted item; a Regenerate then leaves it alone |
| `created_by` | UUID FK → Users, nullable | who added the item; null for an extracted one; **set NULL** if the user is deleted. Never returned (D-125's third note: the security review of 12 November asked for it) |
| `updated_by` | UUID FK → Users, nullable | who last changed the item; null until a person does; **set NULL** if the user is deleted. Never returned (D-125's third note) |
| `created_at`, `updated_at` | timestamp | |

At most `MAXIMUM_ACTION_ITEMS_PER_MEETING` (200) items per meeting: a person's addition past it is
refused (D-125's third note).

### Conversations — FR-13

| Field | Type | Notes |
|---|---|---|
| `conversation_id` | UUID PK | |
| `user_id` | UUID FK → Users | **protect** on delete |
| `title` | text | e.g. "Leave policy questions" |
| `last_updated_at` | timestamp | |

### QueryLog — FR-12, FR-13, FR-14

| Field | Type | Notes |
|---|---|---|
| `query_id` | UUID PK | |
| `user_id` | UUID FK → Users | **protect** on delete |
| `conversation_id` | UUID FK → Conversations, nullable | null for a one-off question; **set NULL** if the conversation is deleted, so its queries stay in the log as one-off records (D-12) |
| `question` | text | |
| `answer_text` | text, nullable | null where no answer was returned |
| `retrieved_chunk_ids` | UUID[] | FR-12 traceability |
| `answered` | boolean | |
| `no_answer_reason` | text, nullable | see §3 — the two paths are recorded distinctly |
| `answered_at` | timestamp | |
| `rejected_count` | integer, nullable | statements verification removed; null where generation was not called |

`no_answer_reason` is the first of the two fields in this table the proposal does not name
explicitly, but FR-12 requires the two no-answer cases be "recorded separately", and
this is how. Without it the platform cannot tell a threshold that is too high from
retrieval that is returning irrelevant passages.

`rejected_count` is the second such field, added on 24 September 2026 and justified
the same way. Invariant 7 requires that no-answer path B's two kinds stay separable,
and `no_answer_reason` alone cannot do it: a model that proposes nothing and a model
whose every citation is rejected both arrive as `no_statement_verified`. The evidence
is the Stage 4 item 6 live runs — before the prompt fix, 2 questions where the model
declined and 3 where verification rejected everything; after it, 6 and 0. **The
aggregate moved 5 to 6, which on its own reads as "no effect"**, while what actually
happened was one failure mode removed and the other grown. Only the split shows it.

It is populated on **every call that reached generation**, answered rows included: an
answered row with `rejected_count` above zero is fabrication that has not yet cost
anyone an answer, which is the earliest warning the system produces. **Null means
generation was not called**, which is no-answer path A. The one exception is a row written
before `retrieval 0002` added the column, which cannot say whether it was. It never means "path
B did not occur" and it never means zero. Until 22 November 2026 (D-142) this paragraph also
named the keyword search path, as D-55 does. That path writes `SearchLogs` and never a
`QueryLog` row (D-41), so no row of this table comes from it.

It stores a count and never the claimed identifier, which section 7.9's rejection log
would also record. A fabricated identifier has no referent, so storing one invites a
later reader to resolve it against `ContentChunks` and read a hit or a miss as
provenance. A database column is a surface, and invariant 6 applies to it.

`rejected_count` and `no_answer_reason` are **record-only**. No serializer may expose
either: both would hand a caller the path-A/path-B distinction that the two paths'
identical reply exists to hide.

### SearchLogs — FR-12

| Field | Type | Notes |
|---|---|---|
| `search_id` | UUID PK | |
| `user_id` | UUID FK → Users | **protect** on delete |
| `query_text` | text | |
| `result_count` | integer | computed **after** permission filtering |
| `searched_at` | timestamp | |

### AnswerCitations — FR-12

| Field | Type | Notes |
|---|---|---|
| `citation_id` | UUID PK | |
| `query_id` | UUID FK → QueryLog | cascade delete with its query |
| `chunk_id` | UUID FK → ContentChunks, nullable | **set NULL** when the chunk is deleted — D-67 |
| `chunk_uuid` | UUID | **post-v1** — the cited chunk's identifier, kept when `chunk_id` is set NULL — D-67 |
| `statement_text` | text | the statement this citation supports |
| `position` | integer | order within the answer |

Rows are written only for statements that **survived** verification. A rejected
statement is not stored, consistent with there being no state in which an uncited
statement exists.

`chunk_id` was NOT NULL with cascade delete until 5 October 2026 (D-12), so a reprocess,
`manage.py reindex` or FR-15's deletion destroyed every citation of the chunks it
removed, and FR-12's traceability record with them. Retrieval migration `0003` makes it
nullable and `SET NULL`, and adds `chunk_uuid`, written with the same identifier by
`record_query` and backfilled from `chunk_id` for existing rows. A citation now outlives
its chunk.

**No passage text is stored, deliberately.** FR-15 removes a deleted document's content
"so that deleted material cannot subsequently be surfaced through search"; a snapshot
would be that material surviving the delete. **A row whose `chunk_id` is NULL is removed
for every reader**: its statement and identifier are not shown, exactly as when the
cascade deleted the row.

### Tags — FR-10, FR-15

| Field | Type | Notes |
|---|---|---|
| `tag_id` | UUID PK | |
| `tag_name` | text | unique within a dimension, case- and whitespace-normalised |
| `dimension` | text | `Department`, `Project`, `Process`, `Topic` |
| `active` | boolean | deactivated rather than deleted while content references it |
| `grown` | boolean | **`documents 0010`; its meaning since `documents 0011`: not vocabulary.** A tag that is not grown is in every document's scheme, whatever its links; a grown tag is in only where every role in the audience reads a source carrying it (D-105's dated note of 10 November 2026, night: the security review). Set on a Topic a person's `POST /api/documents/{id}/tags` name form creates or reactivates, and on the value a person's confirmation of a proposal creates or reactivates: a Topic, or a Project or Process value from a proposal a run made while D-128 was in force (an active tag either one reuses keeps its value, so vocabulary stays vocabulary); by `documents 0011` on every tag that then had links and no link on a source every role reads; and, until CallReady's C-16 removed the script, by `seed_objective02_tags.py`'s linked mode on the seeded values only restricted material carried. A value an Administrator adds through `POST /api/tags` (D-128) is not grown: it is vocabulary. A person's confirmation of a proposal, or their Topic name form, reactivates a retired tag only through a document every role can read (D-128's security review). For one day D-128 also had the classifier create and reactivate values; D-129 reversed it. Never unset. Until the review of 22 November 2026 (D-142) this cell named only the confirmation of a proposed Topic |

### Departments — FR-10 (D-129)

The department list an Administrator keeps on the Tags page, and the scheme the classifier suggests a
department from. A document's department stays the free-text `Documents.department`, the one field
FR-14 and FR-15 read (D-72). Added by `documents 0015_departments`, which seeds it from the departments
in use when it runs.

| Field | Type | Notes |
|---|---|---|
| `department_id` | UUID PK | |
| `name` | text | trimmed, internal spaces collapsed, **case kept**; unique ignoring case (`departments_unique_name_ignoring_case`, on `LOWER(name)`). Not a `Tags` row because `Tag` lower-cases names, and the classifier writes the scheme's spelling into a blank department |
| `active` | boolean | false once retired: a department in use is retired rather than deleted, stays on its documents and in the filters, and is no longer offered to the classifier |
| `grown` | boolean | hidden: offered only for a document whose whole audience reads everything, today an Administrator-only document, so a document an Applicant can read is never offered one (invariant 1; the security review of D-129, F1). Set by the seed on a department only material some role cannot read carries; an Administrator's addition is not hidden. Never unset |

### ContentTags — FR-10, FR-15

| Field | Type | Notes |
|---|---|---|
| `content_tag_id` | UUID PK | |
| `tag_id` | UUID FK → Tags | **protect** on delete: a tag content references is deactivated instead (`Tags.active`) |
| `source_type` | text | `document` or `meeting` |
| `source_id` | UUID | |
| `applied_by` | text | `ai` or `user` — provenance |
| `confirmed` | boolean | a user-confirmed tag is not altered by reprocessing |
| `confidence` | decimal(4,3), nullable | **v2** — the model's confidence for an AI-applied link, to three places; null for a link a person applied (FR-10, D-105; `documents 0008`) |
| `provisional` | boolean | **v2** — an AI link whose confidence was below the classifying model's threshold, `CLASSIFICATION_CONFIDENCE_THRESHOLD` or, since D-122, the model's own value in `CLASSIFICATION_CONFIDENCE_THRESHOLD_BY_MODEL` (`confidence_threshold`): held for confirmation and not a tag of the document until confirmed (FR-10, D-105; `documents 0008`). Until the review of 22 November 2026 (D-142) this cell named only `CLASSIFICATION_CONFIDENCE_THRESHOLD` |
| `removed` | boolean | **v2** — a person removed this link, the machine's or a person's: kept, an AI link with its `confidence` and `provisional` as the machine set them, read by nothing, and neither re-linked nor altered by reprocessing (FR-10's correction clause; D-105's dated note of 10 November 2026, night; `documents 0009`). A person's link was deleted on removal until the requirements re-audit of that night |

**Tags and ContentTags are in v1 even though FR-10 is NIT3004 work.** FR-15 is a
MUST-HAVE and its browse mode queries `ContentTags` directly. The tables will be
sparsely populated until FR-10 lands — browse by tag will simply return little — but
the schema and the query path must exist at M6, and adding them later means a
migration during the most congested week of the project.

**The two v2 columns (8 November 2026, D-105).** FR-10: "a confidence value is recorded with
each assignment. Assignments below the configured threshold are marked provisional and
presented for confirmation rather than applied silently." A provisional link is therefore not
a tag of the document: FR-15's readers in `apps/api/repository.py` (`tags_of`, the facets and
the tag filters) must exclude `provisional=True`, a change that follows the apply layer. A
confirmation (`confirm_tag`) sets `confirmed=True, provisional=False` and leaves `applied_by`
as `ai`, so provenance survives the confirmation; a rejection deletes the link.

> **10 November 2026 (night), `documents 0009`: a rejection no longer deletes an AI link.** It
> sets `removed=True` and keeps the row, so the machine's assignment survives beside the
> person's decision (FR-10: "the machine assignment is retained alongside it") and the next
> classify or reprocess does not link the tag again. A link a person applied was still deleted,
> holding no machine assignment, until the requirements re-audit the same night: deleted, it was
> linked again by the next run that suggested it, so it is kept, marked removed, too. Every reader
> that excludes `provisional=True` excludes `removed=True` as well, `tag_details` included, while
> `tag_scheme` still counts a removed link as a link (D-105's dated note of that night; D-119
> finding 3).

### DocumentAnalysis — FR-10

Added on 8 November 2026 by `documents 0008_fr10_document_analysis` (migration v2; D-105),
when FR-10 was built. One row per document; written by `apps/documents/classification.py` and
by nothing else.

| Field | Type | Notes |
|---|---|---|
| `analysis_id` | UUID PK | |
| `doc_id` | UUID FK → Documents, unique | one-to-one; cascade delete |
| `machine_doc_type` | text, nullable | the model's type, one of `DOCUMENT_TYPES`; overwritten by every run |
| `machine_doc_type_confidence` | decimal(4,3), nullable | |
| `machine_department` | text | the model's department as suggested, stripped; blank for none |
| `machine_department_confidence` | decimal(4,3), nullable | |
| `doc_type` | text, nullable | the **effective** type, one of `DOCUMENT_TYPES`; null while a provisional suggestion awaits confirmation |
| `doc_type_outcome` | text, nullable | `ASSIGNMENT_OUTCOMES` — see §3 |
| `department_outcome` | text, nullable | `ASSIGNMENT_OUTCOMES` |
| `department_applied_by` | text, nullable | **`documents 0009`** — whose value `Documents.department` holds, in `TAG_APPLIED_BY_VALUES`: `user` a person gave it (typed at upload, or written through the confirm route); `ai` a run wrote its suggestion into a blank department and no person has written it since; null for no department, or a row classified before 0009 and not set since (D-119 finding 10) |
| `user_edited` | boolean | true once a person confirmed or edited the type or department. Once it is set, a re-run writes the `machine_*` columns, `model`, `input_truncated`, `classified_at` and, since D-139, the five summary columns, and leaves `doc_type`, both outcomes, `department_applied_by` and `Documents.department` as a person left them. It does not guard the tags: rule 4 runs as on any row, so the run replaces `proposed_tags` and `discarded_suggestions` and creates or refreshes the unconfirmed AI link of each in-scheme value it suggests, leaving the document's other links alone; a link a person applied, confirmed or removed stays as it is, and a value a person rejected (`rejected_tags`, which no run replaces) is neither linked nor proposed, on this row as on any other (`apply_classification`, in `apps/documents/classification.py`). Until the review of 21 November 2026 this cell named only the first four, leaving out rule 4's two lists and the summary |
| `proposed_topics` (model field `proposed_tags`) | jsonb | **`documents 0012_proposed_tags`, D-128:** out-of-scheme Topic suggestions held for a person, at any confidence, `[{"dimension", "value", "confidence"}]` with `dimension` "Topic", deduplicated by normalised value; replaced by each run. Since D-134 none is longer than a tag name (255 characters); a longer entry was stored before D-134. The column keeps its first name (`db_column`) so that 0012 changes no column. 0012 stamped the earlier entries `"dimension": "Topic"`. For one day (D-128) it also held Project and Process values below the threshold; D-129 reversed that |
| `discarded_suggestions` | jsonb | suggestions that do not become a tag or a proposal, `[{"dimension", "value", "confidence"}]`; never shown; replaced by each run. The out-of-scheme Project and Process suggestions (Objective 05's clause 3), since D-128 a value that cannot be stored (U+0000 or a lone surrogate), recorded with U+FFFD so that the column accepts it (D-129), and since D-134 an out-of-scheme Topic longer than a tag name (255 characters once normalised), recorded as written |
| `rejected_tags` | jsonb | **`documents 0013_rejected_tags`, D-128 (the audit of 13 November):** proposals a person rejected on this document, `[{"dimension", "value", "confidence"}]`, one entry per dimension and value. The confidence is the machine's, kept beside the person's decision. Later runs neither propose, create nor link that value for this document, in any dimension, even after it enters the scheme. A person may still apply it. Never shown; never replaced by a run. A rejection made before 0013 was never recorded, so it is not honoured: existing rows start at `[]`, and none is guessed |
| `model` | text | the chat model that produced the run |
| `input_truncated` | boolean | the opening the classifier read to choose the type, the department and the tags was not the whole text: the text was longer than `CLASSIFICATION_INPUT_TOKENS`, or `CLASSIFICATION_INPUT_CHARACTERS` cut the opening (D-139, the closing security review's S1). Since D-139 a text of more than one section is classified by a final request that carries the section summaries beside that opening. The summary reads up to `MAXIMUM_SUMMARY_SECTIONS` sections, and `summary_truncated` says when text was left past them or cut from a section; a text of one section whose opening the character cap cut has no section summaries, so what the cap dropped is read by no request. Until D-139 the text was cut at `CLASSIFICATION_INPUT_TOKENS` before it was sent, and nothing past the opening was read. Until the review of 22 November 2026 (D-142) this cell named only the token cap |
| `classified_at` | timestamp | set by each run, not `auto_now`: a confirmation edits the row without reclassifying it |
| `summary` | text | **`documents 0016_document_summary`, D-139:** the machine's short summary of the document; `""` when it has none |
| `key_points` | jsonb | **`documents 0016`, D-139:** the machine's key points, a list of strings in the reply's order; `[]` when it has none |
| `summary_truncated` | boolean | **`documents 0016`, D-139:** the summary does not cover the whole document, and the interface says so: text lay past the first `MAXIMUM_SUMMARY_SECTIONS` sections, or a section was cut at `CLASSIFICATION_INPUT_CHARACTERS`. Not `input_truncated`, which is about the text the classifier read |
| `summary_model` | text | **`documents 0016`, D-139:** the chat model that wrote the summary; blank when there is none. Never shown |
| `summarised_at` | timestamp, nullable | **`documents 0016`, D-139:** when the summary was written; null when there is none. Never shown |

**Departures from the proposal's field table**, which gives `doc_type`, `department`, one
`confidence` and `user_edited`:

- **Two confidences, not one.** FR-10: "a confidence value is recorded with each assignment".
  The type and the department are two assignments, so each keeps its own, beside the machine
  value it belongs to.
- **The effective department is `Documents.department`**, not a column here. D-72 made that
  column the one source FR-14's and FR-15's department filters read, so the department FR-10
  applies is written there and there stays one source. The machine's suggestion stays in
  `machine_department`, so "the machine assignment is retained alongside it so that
  classification accuracy can be measured over time rather than being overwritten and lost".
- **An outcome per assignment** — `applied`, `provisional`, `discarded` or `confirmed` — so the
  record states how the rule disposed of each suggestion rather than leaving it to be inferred
  from which columns are null.
- **`model`, `input_truncated` and `classified_at`**, the provenance of the record (D-105): the
  chat model that answered, whether its request carried the whole text, and when it ran.
- **Two JSON lists, then three.**
  - **As first built (D-105),** a Topic outside the scheme "may be proposed only in the Topic
    dimension and requires user confirmation before it is created", so no `Tags` row could exist
    for it while it waited. A Project or Process outside the scheme was "discarded", and the
    discard was kept as evidence of that clause.
  - **Since D-128 (12 November 2026),** the list is `proposed_tags`, its entries carrying a
    dimension. For one day the classifier also created values at or above the threshold. Since
    D-129 it proposes a Topic outside the scheme at any confidence and discards a Project or
    Process value, as before. Since D-134 (15 November 2026) it discards a Topic longer than a tag
    name, 255 characters, which no `Tags` row could hold.
  - **Since the audit of 13 November (D-128),** `rejected_tags` (`documents 0013`) keeps each
    proposal a person rejected, with the machine's confidence. Later runs skip that value for that
    document: FR-10's correction clause, "retained and is not overwritten by later reprocessing,
    and the machine assignment is retained alongside it".
- **Whose department it is** (`department_applied_by`, `documents 0009`; D-119 finding 10).
  FR-10's provenance clause tells a machine's value from a person's, and the outcome alone cannot
  when the machine's suggestion equals the department a person typed.
- **The summary and the key points, five columns** (`documents 0016_document_summary`; D-139,
  21 November 2026). FR-10's front-end clause: "Each document displays a short summary and a list
  of key points". No column held either until 0016: D-104's note of 10 November 2026 deferred a
  *document's* summary, and D-139 reverses that.
  - **The machine's values, and no person's.** FR-10 makes the type, the department and the tags
    editable and says nothing of the kind about the summary. So D-139 has every run overwrite the
    five, on a `user_edited` row too.
  - **A model and a timestamp of their own.** D-139's backfill writes a summary without applying
    a classification, and `classified_at` must keep saying when the classification on record was
    made.
  - **Display only.** A summary is never a `ContentChunks` row, is never embedded, and keyword
    search does not match on it. The API shows `summary`, `key_points` and `summary_truncated` in
    two places: on the classification object, which travels only with a document the caller's
    scope resolved, and on each document result of `GET /api/search`, where the scoped document
    query itself selects them (invariant 1). It does not show the other two.
  - **Who writes them.** Every classification run writes all five with the classification
    (`apply_classification` rule 1): the upload, a reprocess, the classify route and
    `manage.py classify_documents`. `manage.py summarise_documents`, D-139's backfill, writes these
    five and no other column, on a row classified before 0016 (`apply_summary`). A reply with an
    empty summary resets all five to their defaults, so a row never claims a summary it does not
    hold. A row neither has reached holds the defaults.
  - **Not FR-16's.** `summarise_meeting` (D-125) summarises meetings, into `MeetingSummaries`
    above.

### KnowledgeGaps — FR-19, FR-14

Added on 9 November 2026 by `retrieval 0004_fr19_knowledge_gaps` (migration v2; D-107), when
FR-19 was built. In `apps/retrieval`, beside the logs it aggregates (D-13). Written by
`apps/retrieval/gaps.py::run_cycle` and by `PATCH /api/knowledge-gaps/{id}`, and by nothing
else.

| Field | Type | Notes |
|---|---|---|
| `gap_id` | UUID PK | |
| `subject` | text | the first member's wording, verbatim; no model writes it |
| `occurrence_count` | integer | equals the entry's number of `KnowledgeGapItems` rows, always |
| `status` | text | `Open` or `Addressed` — see §3; new entries are `Open` |
| `first_seen_at` | timestamp | **v2** — the earliest member's time (not in the proposal's table) |
| `last_seen_at` | timestamp | the newest member's time |
| `embedding` | vector(`EMBEDDING_DIMENSION`), nullable | **v2** — the mean of the members' vectors; its direction is D-109's centroid |
| `embedding_model` | text | **v2** — the model the members were embedded by; a join candidate only for an item from the same model (risk R10) |

**Departures from the proposal's field table**, which gives `gap_id`, `subject`,
`occurrence_count`, `status` and `last_seen_at`:

- **`first_seen_at`**, so an entry says how long a subject has been asked about as well as when it
  was last asked.
- **`embedding` and `embedding_model`**, for D-109's grouping by similarity. They follow
  `ContentChunks`' rule: a provider switch starts new entries instead of comparing vectors that
  cannot be compared. **The column stores the mean of the members' vectors, not its normalised
  form.** D-109 compares an item with "the normalised mean of its members' vectors" by cosine,
  which ignores length, so the two give identical join decisions; the mean is kept because the
  next member's exact update, `(n * mean + v) / (n + 1)`, needs the length normalising discards.

No column holds an asker, a role, a department or a reason (D-107, D-108).

### KnowledgeGapItems — FR-19

Added by `retrieval 0004` with `KnowledgeGaps` (D-107). One row per log row in the gap log.

| Field | Type | Notes |
|---|---|---|
| `gap_item_id` | UUID PK | |
| `gap_id` | UUID FK → KnowledgeGaps | cascade delete |
| `query_id` | UUID FK → QueryLog, unique, nullable | **protect** on delete |
| `search_id` | UUID FK → SearchLogs, unique, nullable | **protect** on delete |
| `added_at` | timestamp | |

A check constraint, `knowledge_gap_item_exactly_one_source`, requires exactly one of `query_id`
and `search_id`. Both are unique, so a log row is counted once across every cycle, and a row
re-scanned in a later cycle's grace window is skipped. **FR-19 writes neither `QueryLog` nor
`SearchLogs`** (its CRUD line says Read): this table is how a row's membership is remembered
without a column on it. Both foreign keys **protect**, so `occurrence_count` cannot fall behind
its items through a deleted log row; nothing in the product deletes one. Only rows that survived
D-108's permission exclusion become members, and a row left out is recorded nowhere.

### KnowledgeGapCycles — FR-19

Added by `retrieval 0004` with `KnowledgeGaps` (D-107). One row per aggregation cycle, written last,
in the cycle's transaction.

| Field | Type | Notes |
|---|---|---|
| `cycle_id` | UUID PK | |
| `started_at` | timestamp | bounds the next cycle's window, less `CYCLE_GRACE_SECONDS` |
| `finished_at` | timestamp | |
| `triggered_by` | UUID FK → Users, nullable | the Administrator behind `POST /api/knowledge-gaps/cycles`; null for `manage.py aggregate_knowledge_gaps`; **set NULL** if the user is deleted |
| `queries_considered` | integer | `QueryLog` rows this cycle added to the log |
| `searches_considered` | integer | `SearchLogs` rows this cycle added to the log |
| `entries_created` | integer | entries this cycle started |
| `entries_updated` | integer | entries that existed when the cycle began and gained a member |

**The counts are of rows that entered the log, never of rows read.** D-107: "No count of rows
left out is stored or returned anywhere." A count of the window's rows, less the rows added, would
be that number, so no such count exists.

### LoginAttempts — FR-03

Added by `accounts 0009_login_attempts` (D-130). FR-03: "Every lockout is recorded with the attempted
email, source address, and timestamp", and "Every release is recorded with the Administrator who
performed it, the account affected and the time" ("LoginAttempts (Create — release recorded as an
administrative event)"). **One row per lockout and one per release, and nothing else** (Benjamin's
decision 5, D-130). An ordinary failed or successful sign-in writes no row, so an unregistered
address is never stored.

| Field | Type | Notes |
|---|---|---|
| `attempt_id` | UUID PK | |
| `attempted_email` | text | a lockout: the address submitted, normalised to lower case; a release: the account's address |
| `source_ip` | text, nullable | DRF's `get_ident()`, which is `REMOTE_ADDR` under `NUM_PROXIES = 0` (the same key as the sign-in throttle); `X-Forwarded-For` is never trusted. On the loopback alpha it is always `127.0.0.1` |
| `success` | boolean, nullable | `false` on a lockout row (the attempt that locked the account failed); **null on a release row**, which is not an authentication attempt |
| `attempted_at` | timestamp | |
| `event` | text | `LOGIN_ATTEMPT_EVENTS` (§3): `lockout` or `release` |
| `user_id` | UUID FK → Users | the account affected; **protect** on delete |
| `released_by` | UUID FK → Users, nullable | the Administrator, on a release row; null on a lockout row; **protect** on delete |
| `locked_until` | timestamp, nullable | the end of the lock this row set (lockout) or cleared (release) |

**The last four columns are not in the proposal's field table,** which has the first five. FR-03's
own release clause needs the Administrator and the account, and a table that holds two kinds of
event needs the kind. `locked_until` lets `GET /api/users` find the lockout row that set the current
lock rather than an earlier one (D-130, security finding L5).

**The Read** is `GET /api/users`'s `lock` object, which only Administrators receive. It holds the
lockout row's `attempted_at` and `source_ip` (`docs/api-contract.md`, "NIT3004 — FR-03"). No route
lists the table.

**No retention rule** (D-130). A lockout row is written once per lock, and attempts during a live
lock write none, so the table grows by at most one row per account per lock window, plus one per
release.

### Applications — CR-01 (CallReady)

**CallReady's four tables** begin here: `Applications`, `Contacts`, `PhoneNumbers` and
`StatusEvents`, added by `applications 0001_initial` (S2-1, 1 December 2026), in `apps/applications`.
Their requirement is CR-01 in the repository root's `docs/SPEC.md`, not an FR of the proposal. The
phone keeps a read cache of the first three (`docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md`
at the repository root), so their fields follow the phone's Room entities, with the platform's UUID
keys and an application's creation time added. **Owner only** (Benjamin's ruling for S2-1): an
application belongs to the user who created it. It is not scoped by role and has no
`visible_to_roles`, and the routes that enforce the owner rule are S2-2's.

| Field | Type | Notes |
|---|---|---|
| `application_id` | UUID PK | the id the phone caches, as text (C-12) |
| `owner_id` | UUID FK → Users | the user who created it; **protect** on delete, as `Documents.uploaded_by`, so a user who owns applications cannot be deleted |
| `role_title` | text | required |
| `employer` | text | required |
| `role_type` | text | free text, e.g. "Internship"; blank when not recorded |
| `source` | text | fixed vocabulary — see §3 (`APPLICATION_SOURCE_VALUES`); blank when not recorded |
| `source_url` | text (URL) | the job ad's address; blank when not recorded |
| `status` | text | fixed vocabulary — see §3; default `Draft` (`DEFAULT_APPLICATION_STATUS`). Written when the row is inserted and by `Application.change_status()`, each time with a `StatusEvents` row |
| `applied_on` | date, nullable | |
| `closes_on` | date, nullable | many ads have none |
| `next_step` | text (long) | blank when there is none |
| `next_step_due` | date, nullable | |
| `resume_version_label` | text | blank when not recorded |
| `notes` | text (long) | |
| `created_at` | timestamp | the phone's "most recent" orders by it, because the id is random (C-12) |
| `updated_at` | timestamp | |

### Contacts — CR-01 (CallReady)

| Field | Type | Notes |
|---|---|---|
| `contact_id` | UUID PK | |
| `application_id` | UUID FK → Applications | cascade delete |
| `name` | text | the label the contact is shown by, a person or a desk such as "Talent team"; never blank once saved: `Contact.save()` stores a missing, blank or whitespace-only name as "Hiring Panel" (`DEFAULT_CONTACT_NAME`; S2-2), which the user can rename |
| `organisation` | text | blank when not recorded |
| `role` | text | blank when not recorded |
| `email` | text | blank when not recorded |

The same recruiter on two applications is two rows, as on the phone.

> **1 December 2026 (S2-2).** The "Hiring Panel" default is Benjamin's ruling for S2-2. It is applied
> in `Contact.save()`, not in the column: the field is unchanged, still not `blank`, so no migration
> was needed and `full_clean()` still reports a blank name as missing. `QuerySet.update()` and the
> bulk operations go around `save()` and can store a blank name. The routes hold the tables to
> limits the tables themselves do not have (Benjamin's ruling on the security review of S2-2):
> 10 numbers a contact (`MAXIMUM_PHONE_NUMBERS_PER_CONTACT`), 50 contacts an application
> (`MAXIMUM_CONTACTS_PER_APPLICATION`), 2,000 applications an owner
> (`MAXIMUM_APPLICATIONS_PER_OWNER`, counted without a lock, so a few over is possible), 200 status
> events an application (`MAXIMUM_STATUS_EVENTS_PER_APPLICATION`, the first included; see
> StatusEvents below), and `Applications.notes` and `next_step` at 10,000 and 1,000 characters.
> The columns are unchanged: no migration.

### PhoneNumbers — CR-01 (CallReady)

| Field | Type | Notes |
|---|---|---|
| `phone_number_id` | UUID PK | |
| `contact_id` | UUID FK → Contacts | cascade delete |
| `e164` | text | the number in E.164 and nothing else: `PhoneNumber.save()` normalises it (libphonenumber, default region AU; `docs/SPEC.md` section 6) and refuses a number that cannot be normalised, and since S2-2 one whose letters libphonenumber would read as keypad digits (a server-only rule, `apps/applications/phone_numbers.py`). What was typed is not kept |
| `label` | text | free text, e.g. "mobile" or "switchboard"; blank when there is none |

Unique on `(contact_id, e164)` (`phone_numbers_unique_number_per_contact`): a number appears once on
a contact, and may appear on any number of contacts and applications. The phone matches a call
against `e164` as exact text, so the server's normaliser must give the string the phone's gives:
`shared/phone-number-cases.json`, at the repository root, holds the cases both suites check (C-12).

### StatusEvents — CR-01 (CallReady)

| Field | Type | Notes |
|---|---|---|
| `status_event_id` | UUID PK | |
| `application_id` | UUID FK → Applications | cascade delete |
| `sequence` | integer | 1, 2, 3… per application, unique with `application_id`: the order the events were made in, and what a timeline orders by, never `changed_at` |
| `from_status` | text | fixed vocabulary — see §3; blank on an application's first event |
| `to_status` | text | fixed vocabulary — see §3 |
| `changed_at` | timestamp | the application's `created_at` on its first event, and the `updated_at` the change wrote on any other |
| `changed_by` | UUID FK → Users, nullable | who made the change, the owner on the first event; **set NULL** if the user is deleted, so the event outlives them |

One row is written when an application is created, in the same transaction, and one per change of
status through `Application.change_status()`, which writes the status and its event in one
transaction and writes nothing for a "change" to the status already stored. Any status may follow
any other. The write paths that change a status or create an application with no event are named
in `apps/applications/models.py`, and three are pinned by tests: an ordinary `save()` with an edited
status, `QuerySet.update()`, and a `bulk_create()` that writes no first event (C-13). Since S2-2 the
only route that changes a status is `POST /api/applications/{id}/status`, through
`change_status()`; an edit saves with `update_fields` that leave `status` out. That route refuses a
change once an application holds 200 events, the first included
(`MAXIMUM_STATUS_EVENTS_PER_APPLICATION`; Benjamin's ruling on S2-2's security review), because
every event comes back in the application's detail. The cap is the route's: the table has no such
limit, and `change_status()` itself writes any number of events.

**`sequence` orders the history** (Benjamin's ruling during S2-1). The first event is 1, and each
change takes the next number, read under the application's row lock that `change_status()` already
holds, so two changes at once cannot take the same number. One application's numbers have no gaps
while its events are deleted only with it. Deleting an event directly breaks that: deleting one other
than the last leaves a gap, and deleting the last frees its number for reuse by the next change. A
unique constraint, `status_events_unique_sequence_per_application`, backs the numbering in the
database. The model's default ordering is `application_id`, then `sequence`. `changed_at` says when
a change happened but cannot order the history: two changes can carry the same timestamp, as Windows
clocks tick at about 15.6 ms (the reason `MeetingSummaries.run_number` exists). An event created
other than through those two writers gets no number from the model: without one the database
refuses it (NOT NULL), and with a number the application already has, the constraint does.

> **1 December 2026 (CR-02, S2-3).** A change to `Applied` needs the job ad's text: since S2-3
> `Application.change_status()` refuses it, writing nothing, unless the application links a document
> of kind `job_ad` (`ApplicationDocuments` below) that its owner's role reads and whose newest
> `ExtractedContent` row is not blank, and `Application.save()` refuses an insert with the status
> `Applied`. Applied already stored is not refused. The write paths that go around
> `change_status()` go around this rule too, except an insert through `save()`, which is refused
> (an `update_or_create()` that creates its row among them); `bulk_create()` of rows already
> `Applied` skips that refusal. `apps/applications/models.py` names each one.

### ApplicationDocuments — CR-02 (CallReady)

**CallReady's two link tables**, `ApplicationDocuments` and `ApplicationMeetings`, are added by
`applications 0002_snapshot_links` (S2-3, 1 December 2026). Their requirement is CR-02 in the
repository root's `docs/SPEC.md`: "Documents and Meetings can be linked to an Application. Marking an
application Applied requires the job ad text and records which resume and cover letter were sent."
The rulings behind them are in `docs/api-contract.md`, "CallReady — CR-02 snapshot". The document
or meeting stays scoped by its own `visible_to_roles`, and the application by its owner.

> **1 December 2026 (S2-3b, C-15).** S2-3 built a link that changed no one's access. Since S2-3b a
> link made through the routes, or through `apps/applications/links.py` (which S2-6's loader can
> call), also sets the linked document's or meeting's `visible_to_roles` to the owner's role alone,
> through the model, so its `ContentChunks` are re-stamped in the same transaction (invariant 2);
> an item already at the owner's role is not rewritten, but its chunks are re-stamped to match it.
> A link never widens: a narrowed list some role would read where it does not read the stored one
> is refused under the item's row lock, with nothing written. No column changes and no migration is
> added: the narrowing writes the platform's existing `visible_to_roles`. Nothing widens it back
> when the link or the application is deleted. A row inserted into either link table any other way
> (`objects.create()`, `bulk_create()`, `loaddata`, raw SQL) links without narrowing.

| Field | Type | Notes |
|---|---|---|
| `application_document_id` | UUID PK | |
| `application_id` | UUID FK → Applications | cascade delete |
| `doc_id` | UUID FK → Documents | cascade delete: a document deleted through the platform's routes takes its links with it, and the application keeps its status (Benjamin's ruling 3). Named `doc_id`, as `ExtractedContent`'s and `DocumentAnalysis`' references to Documents are. No reverse relation is named on `Document`, so nothing reached from a document leads to an application |
| `kind` | text | fixed vocabulary — see §3 (`APPLICATION_DOCUMENT_KINDS`): `job_ad`, `resume`, `cover_letter` or `other` |
| `linked_at` | timestamp | when the link was made |

Unique on `(application_id, doc_id)` (`application_documents_unique_document`): a document links an
application once, whatever its kind; another application may link the same document. Unique on
`(application_id, kind)` where `kind` is `job_ad`, `resume` or `cover_letter`
(`application_documents_one_per_snapshot_kind`, a conditional constraint): at most one job ad, one
resume and one cover letter per application, and any number of `other`.

**The job ad is a link, not a column** (Benjamin's ruling 1): `Applications` gained no field. "The
job ad text" is the stored extracted text of the document linked as `job_ad`.

**The snapshot lock** (Benjamin's ruling 2): the routes remove a `job_ad`, `resume` or
`cover_letter` link only while the application is a Draft; `other` links at any status. It is the
routes' rule, checked before they delete, not a refusal in the model or the database, and
`apps/applications/models.py` names what goes around it.

### ApplicationMeetings — CR-02 (CallReady)

| Field | Type | Notes |
|---|---|---|
| `application_meeting_id` | UUID PK | |
| `application_id` | UUID FK → Applications | cascade delete |
| `meeting_id` | UUID FK → Meetings | cascade delete, as `doc_id` above. No reverse relation is named on `Meeting` |
| `linked_at` | timestamp | |

Unique on `(application_id, meeting_id)` (`application_meetings_unique_meeting`). A meeting may link
any number of applications: a uniqueness across applications would refuse the second owner's link
and so tell them of the first's. Since S2-3b that second link narrows the meeting to the second
owner's role, which can hide it from the first. A call stored as a meeting (C-05) is linked through
this table.

> **The routes hold the tables to limits the tables do not have:** 50 documents and 100 meetings an
> application (`MAXIMUM_DOCUMENTS_PER_APPLICATION`, `MAXIMUM_MEETINGS_PER_APPLICATION`), counted
> under the application's row lock over the links whose document or meeting the caller's role reads.
> The columns and constraints are as above: no limit in the database.

### DeviceTokens — CR-06 (CallReady)

**The phone's sign-in**, added by `applications 0003_device_tokens` (S2-4, 1 December 2026), in
`apps/applications` with CallReady's other tables. Its requirement is CR-06 in the repository root's
`docs/SPEC.md` ("Token sign-in"), and its design is that root's
`docs/decisions/2026-11-29-C-02-device-token-sign-in.md`, "Addition, S2-4". The routes are
`docs/api-contract.md`'s "CallReady — CR-06 device tokens". A row belongs to a user, not to an
application, and is not scoped by role.

| Field | Type | Notes |
|---|---|---|
| `device_token_id` | UUID PK | the device's `id` in the API |
| `user_id` | UUID FK → Users | the account the token signs in as; **cascade delete**, a deliberate exception to D-12's protect for references to Users (Benjamin's ruling 9 in C-02's "Addition, S2-4"): a token is a credential, not history, and one that outlived its account, or kept it from being deleted, would serve no one. No route deletes a user; an account is retired with an unusable password (D-89), which ends its tokens through the liveness test below, and the cascade covers a user deleted outside the routes, as D-88 and D-89 record |
| `name` | text | the device's label as the phone sent it, trimmed: 1 to 100 characters, no control or format character (checked by the sign-in route) |
| `token_hash` | text | the SHA-256, in hex, of the token the sign-in returned once; **unique**, and what a request's token is looked up by. The token itself is stored nowhere |
| `password_fingerprint` | text | the SHA-256, in hex, of the stored password hash (`Users.password_hash`) the token was issued under, taken from the password that was verified. Not keyed: independent of `SECRET_KEY` |
| `created_at` | timestamp | when the token was issued |
| `last_used_at` | timestamp | equal to `created_at` at issue, never null; moved forward, at most once an hour and never backwards, by a request with a live token |

**A token is live** while its `password_fingerprint` is the fingerprint of its user's
`password_hash` now, that password is usable, less than 90 days have passed since `last_used_at`
(`DEVICE_TOKEN_IDLE_LIFETIME`) and less than 365 since `created_at`
(`DEVICE_TOKEN_MAXIMUM_LIFETIME`). One function decides it (`apps/applications/device_tokens.py`,
`is_live`), on the stored values, before anything is written. A dead row stays until
`DELETE /api/devices/{id}` deletes it (the web app's Devices page, S7-1f, calls that route) or
the account's next device sign-in does.

> **The route holds the table to a limit the table does not have:** at most 10 live tokens an account
> (`MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT`). The sign-in deletes the account's dead rows and counts the
> rest under the account's `users` row lock, so an account holds at most 10 rows of any kind. The
> database has no such limit.

---

## 2. Deferred to NIT3004 — not in migration v1

| Table | Requirement | Tier |
|---|---|---|
| `MFARecoveryCodes`, `Users.mfa_enabled`, `Users.mfa_secret` | FR-07 | COULD |
| `OnboardingTemplates`, `OnboardingItems`, `UserOnboardingProgress` | FR-17 | COULD |
| `Conversations.mode` | FR-18 | COULD |

Add these in migration v2 when their requirement is built. Do not create empty tables
now for work that may be descoped.

> **8 November 2026.** `DocumentAnalysis` (FR-10 classification, confidence) left this table
> for §1 when FR-10 was built: `documents 0008_fr10_document_analysis` creates it and adds
> `confidence` and `provisional` to `ContentTags` (D-105). The summary the row was deferred
> with is not in it; see the §1 entry.

> **9 November 2026.** `KnowledgeGaps` (FR-19 gap log) left this table for §1 when FR-19 was
> built: `retrieval 0004_fr19_knowledge_gaps` creates it, with `KnowledgeGapItems` and
> `KnowledgeGapCycles` (D-107). FR-14's `KnowledgeGaps (Read)`, deferred by D-69, is now the
> dashboard's knowledge-gap panel.

> **13 November 2026.** `LoginAttempts` (FR-03) left this table for §1 when FR-03 was built:
> `accounts 0009_login_attempts` creates it, with four columns the proposal's field table lacks, and
> `accounts 0010_seed_release_account_locks` seeds the release permission (D-130).

> **11 November 2026.** `MeetingSummaries` and `ActionItems` (FR-16) were never listed here, though
> they were deferred with the rest of NIT3004. `meetings 0003_fr16_meeting_summaries` creates both
> and `documents 0012_content_chunk_ai_generated` adds `ContentChunks.ai_generated` (D-125). The
> summary of a *document* that FR-10's front-end clause names is still not built (D-104's note).

> **21 November 2026.** The summary `DocumentAnalysis` was deferred with now has its columns:
> `documents 0016_document_summary` adds `summary`, `key_points`, `summary_truncated`,
> `summary_model` and `summarised_at` (D-139, which reverses D-104's deferral). See the §1 entry.

> **22 November 2026 (D-142).** FR-17's three tables and FR-18's `Conversations.mode` were never
> listed here, though both requirements are COULD and unbuilt, as FR-07 is. None of them exists:
> no migration creates an onboarding table, and `Conversations` has no `mode` column. As for
> FR-07, this table names them and does not transcribe their fields.

---

## 3. Fixed vocabularies

```python
DOCUMENT_STATUS_VALUES = ("Processing", "Extraction failed", "Insufficient content",
                          "Too large to index", "Indexing failed", "Partially indexed",
                          "Indexed")
MEETING_STATUS_VALUES  = ("Received", "Indexed", "Processing failed")
CLASSIFICATION_DIMENSIONS = ("Department", "Project", "Process", "Topic")
SOURCE_TYPES = ("document", "meeting")
NO_ANSWER_REASONS = ("no_relevant_passage",     # nothing above RELEVANCE_THRESHOLD
                     "no_statement_verified")   # retrieved, but verification stripped all
# Listed here since 22 November 2026 (D-142), though each backed a column before:
ROLE_NAMES = ("Applicant", "Administrator")   # "Employee" until C-18 (5 December 2026)
TAG_APPLIED_BY_VALUES = ("ai", "user")
ACCEPTED_FORMATS = frozenset({"pdf", "docx", "xlsx", "txt"})   # four since documents 0004 (D-15)
# FR-10 (D-105), 8 November 2026:
DOCUMENT_TYPES = ("Policy", "Procedure", "Report", "Meeting Paper")
ASSIGNMENT_OUTCOMES = ("applied", "provisional", "discarded", "confirmed")
# FR-19 (D-107), 9 November 2026:
KNOWLEDGE_GAP_STATUS_VALUES = ("Open", "Addressed")
# FR-16 (D-125), 11 November 2026:
SUMMARY_STATUS_VALUES = ("Processing", "Ready", "Unavailable")
SUMMARY_FAILURE_REASONS = ("provider_unavailable", "provider_refused", "malformed",
                           "no_verified_narrative", "indexing_failed", "orphaned", "error", "busy")
ACTION_ITEM_ORIGINS = ("ai", "user")
# FR-03 (D-130), 13 November 2026:
LOGIN_ATTEMPT_EVENTS = ("lockout", "release")
# FR-20 (D-132), 14 November 2026:
KNOWLEDGE_MAP_NODE_TYPES = (*SOURCE_TYPES, "tag", "contributor")
KNOWLEDGE_MAP_RELATIONSHIPS = ("tagged", "uploaded", "attended")
KNOWLEDGE_MAP_TRUNCATION_REASONS = ("node_count", "depth")
# The knowledge map's second view (D-138), 16 November 2026:
EVIDENCE_MAP_NODE_TYPES = ("claim", "passage")
EVIDENCE_MAP_RELATIONSHIPS = ("cites",)
# CallReady, CR-01 (S2-1), 1 December 2026:
APPLICATION_STATUS_VALUES = ("Draft", "Applied", "Contacted", "Interview", "Offer", "Rejected",
                             "Withdrawn", "Closed")
LIVE_APPLICATION_STATUSES = ("Applied", "Contacted", "Interview")   # a subset, no column's
APPLICATION_SOURCE_VALUES = ("Seek", "LinkedIn", "direct", "uni", "other")
# CallReady, CR-02 (S2-3), 1 December 2026:
APPLICATION_DOCUMENT_KINDS = ("job_ad", "resume", "cover_letter", "other")
SNAPSHOT_DOCUMENT_KINDS = ("job_ad", "resume", "cover_letter")   # a subset, no column's
```

These live in `apps/core/constants.py`. Status values are fixed rather than free text
so a status can be filtered on and its meaning does not drift.

`ROLE_NAMES` is `Roles.role_name`'s vocabulary, the two roles `accounts 0002` seeds, and the
values the upload and meeting routes accept for `visible_to_roles`, a column whose model field has
no choices, so the serializers are its only check (D-11, D-29). `TAG_APPLIED_BY_VALUES` is `ContentTags.applied_by`'s and,
since `documents 0009`, `DocumentAnalysis.department_applied_by`'s (D-119 finding 10): the
machine's, or a person's. `ACCEPTED_FORMATS` is `Documents.file_type`'s, the four formats of
D-15; the column's choices are the set, sorted. Each backed its column before 22 November 2026,
when it was added to the list above.

`DOCUMENT_TYPES` is FR-10's fixed list: "the type must be selected from a fixed list rather
than generated freely, so that filtering remains consistent". `ASSIGNMENT_OUTCOMES` is how the
apply layer disposed of one assignment (`DocumentAnalysis.doc_type_outcome`,
`department_outcome`): **applied**, at or above the classifying model's threshold for that kind
(`CLASSIFICATION_CONFIDENCE_THRESHOLD`, or the model's value, for the type; since D-129 the department
has its own, `CLASSIFICATION_DEPARTMENT_CONFIDENCE_THRESHOLD_BY_MODEL`) and written to the effective field, still marked AI-generated and editable; **provisional**, below
the threshold, held for confirmation and not written; **discarded**, outside the established
scheme (the department only, whose scheme since D-129 is the department list — the type is always in
the fixed list because the parser refuses anything else); **confirmed**, a person confirmed or edited it, after which reprocessing leaves
it alone.

`KNOWLEDGE_GAP_STATUS_VALUES` is FR-19's "the ability to mark an entry as addressed": an entry
starts `Open`, and `PATCH /api/knowledge-gaps/{id}` moves it to `Addressed` and back. Only an `Open`
entry is a join candidate for D-109's grouping, so a subject that recurs after being addressed
opens a new entry.

`SUMMARY_STATUS_VALUES` are FR-16's own words: a summary is processing, "Ready" (the proposal's
example value), or "marked unavailable". `SUMMARY_FAILURE_REASONS` says why a run ended
Unavailable, for the operator and never for a user: the provider was unreachable after
`MAXIMUM_SUMMARY_ATTEMPTS`, it refused the request (D-118), two replies broke the schema, **no
narrative sentence named a passage that was sent** (FR-12's no-answer path (b) for a summary,
kept apart as invariant 7 keeps the two no-answer paths apart), the summary could not be
embedded, the server stopped mid-run, something unexpected was raised, or, since the security
review of 12 November 2026 (D-125's third note), the server had no room to start the run
(**busy**: `MAXIMUM_SUMMARIES_IN_FLIGHT` runs already calling the provider and
`MAXIMUM_SUMMARIES_WAITING` more waiting, or a thread the operating system refused), so the run
never reached the provider and is queued for the hourly retry. `ACTION_ITEM_ORIGINS`
is where an item came from: extracted by the model, or added by a person. `SOURCE_TYPES` did not
gain a value for a summary: its passages are the meeting's (D-125, choice 1).

The three `KNOWLEDGE_MAP_` vocabularies are FR-20's, and are values of a response, not of a
column: FR-20 stores nothing. `KNOWLEDGE_MAP_NODE_TYPES` is what `GET /api/knowledge-map` calls
each kind of node, the two source types and then the two kinds with no visibility column of their
own, a tag and a contributor, which are nodes only through a link to a source the caller reads.
`KNOWLEDGE_MAP_RELATIONSHIPS` are the three links FR-20's Server-End clause names: a source is
**tagged** with a tag (`ContentTags`), a contributor **uploaded** a document
(`Documents.uploaded_by`), a contributor **attended** a meeting (`MeetingAttendees`).
`KNOWLEDGE_MAP_TRUNCATION_REASONS` says which cap cut a view short, `MAXIMUM_NODE_COUNT` or
`MAXIMUM_TRAVERSAL_DEPTH`; `node_count` is reported when both apply (D-132).

The two `EVIDENCE_MAP_` vocabularies are the map's second view's (D-138), and are values of a
response too: that view stores nothing either. `EVIDENCE_MAP_NODE_TYPES` is what
`GET /api/knowledge-map/evidence` calls its two kinds of node: a **claim**, a verified statement
of an answered question (`AnswerCitations.statement_text`), and a **passage**, the chunk it
cites. `EVIDENCE_MAP_RELATIONSHIPS` is its one link: a claim **cites** a passage. The caps and
the truncation reasons are the first view's.

The three `APPLICATION` vocabularies are CallReady's (CR-01, S2-1), and the phone holds copies of
two of them, so each value is spelled exactly as the phone stores it (C-12, "The status list"):
`apps/applications/tests/test_phone_agreement.py` holds them to the phone's enums.
`APPLICATION_STATUS_VALUES` is `Applications.status`'s and `StatusEvents`' two columns'; a new
application is a `Draft` (`DEFAULT_APPLICATION_STATUS`), and any status may follow any other.
`LIVE_APPLICATION_STATUSES` is CR-01's "live", the statuses the phone's caller alert counts; it backs
no column. `APPLICATION_SOURCE_VALUES` is `Applications.source`'s: the four values the phone held at
S2-1, then `other` (C-13). Since S4-1 the phone holds all five, and reads a source it does not know
as `other` (C-12).

`APPLICATION_DOCUMENT_KINDS` is `ApplicationDocuments.kind`'s (CR-02, S2-3): what a linked document
is to its application, the job ad, the resume or the cover letter sent with it, or another document.
Since S4-1 the phone holds a copy, the four kinds in the same order (`DocumentKind.kt`), and reads a
kind that is null, empty or not one of the four as `other`, as Benjamin ruled (C-12, "Addition,
S2-5", "Ruled after the reviews"); `apps/applications/tests/test_phone_agreement.py` holds the two
lists equal. `SNAPSHOT_DOCUMENT_KINDS`, the first three, backs no column: each is linked
at most once per application, by a conditional unique constraint, and the routes remove a link of
one of them only in Draft (Benjamin's ruling 2).

`DOCUMENT_STATUS_VALUES` is the proposal's own §7.0 set. It **supersedes** the five
values this section carried until 2026-09-21 — `Uploaded`, `Extracting`, `Indexed`,
`Insufficient content`, `Processing failed` — which were written from the requirement
summaries, before `Project_8-proposal_complete_V4.5.docx` reached the team. See
**D-28** for the mapping and for why `Partially indexed` had to exist: §7.7 abandons a
chunk after `MAXIMUM_EMBED_ATTEMPTS`, and the superseded set had no status for a
document whose chunks partly embedded.

**`Too large to index` is the seventh value**, added on 2026-09-26 by Stage 4 item 12b
(`documents 0007_document_status_too_large_to_index`). `MAXIMUM_CHUNKS_PER_SOURCE`
refuses a document before the first embed call, and item 12a recorded that refusal as
`Indexing failed` — which in this vocabulary means *attempted, and every chunk failed*.
Nothing was attempted. The set already separated **refused before attempting, on a
property of the content** (`Insufficient content`) from **attempted and failed**
(`Indexing failed`), so the new value completes that distinction rather than
introducing one, which is D-28's own argument one state further on; it sits beside
`Insufficient content` for that reason rather than at the end. The proposal is silent
here, not contrary: `MAXIMUM_CHUNKS_PER_SOURCE` was settled in the week the value was
added and the proposal predates it.

The difference is user-visible, which is why the detail message was not enough. FR-08's
interface offers "Processing failed. Please try again" against a document that did not
index; a reprocess of an over-cap document fails identically every time, because nothing
about the file has changed, and D-32's retry re-runs extraction and chunking in full
before failing at the same point. **The front end suppresses the retry affordance for this
status** — done on 27 September 2026, not deferred to Stage 5: `canReprocess()` refuses it,
and the row carries a sentence explaining why no retry is offered rather than a button that
cannot honour one.

`MEETING_STATUS_VALUES` is untouched. The proposal defines no status column on
`Meetings` at all, only FR-09's CRUD line "Meetings (Create, Read, Update status)", so
these three values have nothing to contradict.

`MINIMUM_CONTENT_LENGTH` is counted in **tokens**, not characters, and a token is a
whitespace-delimited word (**D-31**). §7.5 and §7.8 both call `lengthInTokens()`, and
one function serves both the chunker and the insufficient-content check so the two
cannot drift.

---

## 4. Gaps and inconsistencies in the proposal

These are places where the source document does not settle the question. Each needs a
line in `docs/decisions.md`. Do not resolve them silently in code.

**G1 — `ContentChunks.source_id` is polymorphic.** The proposal writes it as
`UUID (FK → Documents/Meetings)`, which cannot be a real foreign key to two tables.
Recommendation: `source_type` + `source_id` with no database-level FK, matching the
pattern FR-10 already uses for `ContentTags` ("keyed on source type and identifier").
Enforce referential integrity in the application and cascade deletes explicitly. The
alternative — two nullable FK columns with a check constraint — keeps FK enforcement
but does not match the ContentTags pattern, so one join path would differ from the
other.

**Settled by D-07** on 12 September 2026, as recommended. Deleting a document or a meeting deletes
its chunks and tag links in the same transaction (`apps/documents/deletion.py`,
`apps/meetings/deletion.py`).

**G2 — `ContentChunks` has no embedding column in the proposal's tables**, despite
FR-08 requiring that "the embedding model and dimension are recorded against every
stored vector". The three columns above are the minimum that satisfies that clause.
This is an omission in the document, not a design choice.

**Settled by D-08** on 12 September 2026: the three columns, with an index on `embedding_model`
(`content_chunks_model_idx`).

**G3 — `Documents.department` vs `department_tag`.** FR-11 calls the column
`department_tag`; FR-12 and FR-14 call it `department`. Pick one and use it
everywhere. Recommendation: `department`, since two of the three sections use it.

**Settled by D-09** on 12 September 2026: the column is `department`, everywhere.

**G4 — No `Sessions` table is defined.** FR-04 lists `Sessions (Delete)` in its CRUD
and requires server-side destruction on logout plus 60-minute inactivity expiry, but
gives no field list. Recommendation: use Django's own session framework rather than a
hand-rolled table — `django.contrib.sessions` gives server-side storage, deletion on
logout, and an inactivity expiry from `SESSION_COOKIE_AGE` with
`SESSION_SAVE_EVERY_REQUEST = True`. Record this as the decision; it satisfies the
requirement without inventing a table the proposal never specified.

**Settled by D-10** on 12 September 2026, as recommended: `config/settings.py` derives
`SESSION_COOKIE_AGE` from `SESSION_INACTIVITY_MINUTES` and sets
`SESSION_SAVE_EVERY_REQUEST = True`. Since D-137 (16 November 2026) a session started with
"Remember me" expires after `REMEMBERED_SESSION_DAYS`, seven days, without use, instead of
60 minutes.

**G5 — `visible_to_roles` as `text[]` is the proposal's shape**, holding role names
rather than role IDs. That denormalises the role name into every document row and
breaks if a role is renamed. Recommendation: keep the proposal's shape for v1 since
FR-11 is written against it and two roles will never be renamed in this project, but
note the limitation rather than presenting it as a design strength if asked at the
demonstration.

**Settled by D-11** on 12 September 2026, as recommended.

**G6 — Meetings has no permission filter** although FR-11 must scope meeting chunks.
Resolved by D-16: `Meetings.visible_to_roles` mirrors Documents; attendance is not an
access control. D-17 additionally stamps `visible_to_roles` onto every chunk.

**G7 — Documents has no column for the stored original** although FR-08 stores it.
Resolved by D-18: deferred to migration v2 at the start of Stage 3, because its shape
depends on the storage implementation. **Closed on 2026-09-21** by
`documents 0006_schema_v2_storage_and_status`: D-05 fixes storage as a local media
directory, so the column is a Django `FileField` reading `MEDIA_ROOT` from the
environment. `content_hash` and `file_size_bytes` land in the same migration, because
§7.2 and §7.8 record both on the document and FR-08's 409 is a comparison of content
rather than of filenames.

---

## 5. Ordering

Migrate in dependency order: Roles → Permissions → RolePermissions → Users →
Documents → ExtractedContent → Meetings → MeetingAttendees → ContentChunks →
Conversations → QueryLog → SearchLogs → AnswerCitations → Tags → ContentTags.
`DocumentAnalysis` (v2, `documents 0008`) follows Documents and ContentTags; the executor
plans it immediately after `documents 0007`, `documents 0009` (`ContentTags.removed`,
`DocumentAnalysis.department_applied_by`) immediately after 0008, `documents 0010`
(`Tags.grown`) immediately after 0009, and `documents 0011` (the backfill that marks grown every tag
only restricted material carries) immediately after 0010. 0011's backfill reads meetings'
`visible_to_roles`, so it depends on `meetings 0002`, and a clean start now plans `meetings 0002`
directly after `meetings 0001`, before `documents 0002`. Two migrations numbered 0012 follow 0011,
from two branches built at the same time. `documents 0012_content_chunk_ai_generated`
(`ContentChunks.ai_generated`, FR-16, D-125) is one. `documents 0012_proposed_tags` (D-128: the
proposal list renamed `proposed_tags` on its unchanged column, its entries stamped with a dimension)
is the other, and `documents 0013_rejected_tags` (`DocumentAnalysis.rejected_tags`) follows it.
`documents 0014_merge_fr16_and_d128` joins the two branches. It has no operations; it only gives
the app one leaf again, so neither pushed migration was renumbered or edited. The executor plans
0012_proposed_tags, 0013, 0012_content_chunk_ai_generated, 0014, `documents 0015_departments` (the
department list, D-129), `documents 0016_document_summary` (`DocumentAnalysis`'s five summary
columns, D-139), then `meetings 0003_fr16_meeting_summaries`.
`KnowledgeGaps`, `KnowledgeGapCycles` and `KnowledgeGapItems` (v2, `retrieval 0004`) follow
QueryLog and SearchLogs; the executor plans them immediately after `retrieval 0003`, and
`accounts 0007` (the `review_knowledge_gaps` seed) immediately after `accounts 0006`, and
`accounts 0008` (the `manage_tags` seed, D-119 finding 5) immediately after `accounts 0007`.
`LoginAttempts` (v2, `accounts 0009`, FR-03) follows Users. The executor plans it immediately after
`accounts 0008`, and `accounts 0010` (the `release_account_locks` seed) immediately after 0009,
both before `documents 0001` (D-130).
`accounts 0011` (the `view_knowledge_map` seed, held by both roles, FR-20, D-132) depends on
`accounts 0010` and is planned immediately after it. It adds no table: FR-20 reads existing ones.
It was written against `accounts 0008` while FR-03's branch held 0009 and 0010, and was re-pointed
to 0010 in the merge of 15 November 2026, before it had been pushed or applied to any database
(D-132's dated note of that day).
`accounts 0012_user_picture` (Users' `picture` and `picture_updated_at`, D-137) depends on
`accounts 0011` and is planned immediately after it, before `documents 0001`. It was re-pointed
from 0010 in the merge of 17 November 2026, as 0011 was in the merge of 15 November, with no
merge migration.
CallReady's `applications 0001_initial` (CR-01, S2-1, 1 December 2026) depends only on `Users`,
through Django's swappable dependency on `AUTH_USER_MODEL`, which names `accounts 0001`. It creates
its four tables and touches none of the platform's, and the plan check in
`apps/core/tests/test_schema.py` does not pin where the executor places it.
`applications 0002_snapshot_links` (CR-02, S2-3, 1 December 2026) depends on `applications 0001`
and on the two migrations that create the tables its foreign keys point to, `documents 0001` and
`meetings 0001`. Django generated it depending on the latest documents and meetings migrations,
`documents 0016` and `meetings 0003`, and that moved the platform's own migrations within the plan
above, which the plan check pins; its dependencies were narrowed before it was committed or applied
anywhere but a test database, and the plan above is unchanged. It creates two tables and adds no
migration to documents or meetings.
`applications 0003_device_tokens` (CR-06, S2-4, 1 December 2026) depends on `applications 0002` and,
through the swappable dependency, on `Users`, as Django generated it. It creates `DeviceTokens` and
touches none of the platform's tables or plan.
`accounts 0013_role_name_choices` (C-18, S3-0b, 5 December 2026) changes the role name's choices in
migration state only, with no SQL. It depends on `accounts 0012` and is planned immediately after it,
before `documents 0001`: the one line the rename adds to the plan the check pins.
`applications 0004_rename_employee_to_applicant` (C-18, S3-0b) renames the role "Employee" to
"Applicant" in `roles` and in `visible_to_roles` on Documents, Meetings and ContentChunks. It depends on
`applications 0003`, `accounts 0013`, `documents 0015` and `meetings 0002`, so a clean start runs it
after `documents 0011` and `0015`, whose frozen code reads the old name. Moving `applications` below
0004, `accounts` below 0013, `documents` below 0015 or `meetings` below 0002, or `retrieval` or
`core` to zero, reverses it first. The executor plans it after `documents 0015`, just
before `documents 0016`; the plan check does not pin `applications`, and the platform's own order is
unchanged.
`applications 0005_seed_delete_own_documents` (C-19, S3-0d, 5 December 2026) seeds
`delete_own_documents` for Applicant and Administrator: rows only, one `RunPython`, no schema change. It
depends on `applications 0004` alone, because it names "Applicant": an `accounts` migration
depending on `accounts 0013` alone would run before the rename on a clean start and find no such
role. The executor plans it immediately after `applications 0004`, before `documents 0016`, 38th of
the project's 43 migrations. Every move that reverses the rename, listed above, reverses it first,
and `applications` moved to 0004 reverses it alone. The platform's own order is unchanged.

Enable the `vector` extension in its own migration before any table carrying a vector
column.
