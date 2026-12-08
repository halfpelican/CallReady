---
trigger: model_decision
description: "Apply when building or testing any front-end code that calls the applications, contacts, phone-number or status routes (/api/applications), or that links documents and meetings to an application."
---

# Building against the applications routes

The contract is the source of truth: `backend/docs/api-contract.md`, the section headed "CallReady — CR-01 applications", and the section after it, "CallReady — CR-02 snapshot". Read both in full before writing code. Three decision notes in `docs/decisions/` each have a table row headed S7-1 that says what the web pages must do: `2026-12-01-C-13-applications-data-model.md` (warn from a number's `valid` flag, link `source_url` only when it is http or https, render names and notes as text), `2026-12-01-C-14-snapshot-links.md` (how "mark as applied" works and which codes the page handles) and `2026-12-01-C-15-owner-only-by-default.md` (an upload made from an application's page names the owner's role as its visibility; widening is a separate control). C-12's "Addition, S2-5" also has a line for S7-1d: the detail page can receive a link whose kind is an empty string or unknown, and must not fail on it. Read those rows too. What follows is a short list of behaviour that is easy to get wrong; where it and the contract differ, the contract wins and you tell Benjamin.

## Who sees what

- Every route needs a signed-in session and no particular role. An application belongs to the user who created it, and every route reaches only the caller's own.
- Someone else's application is `404`, never `403`, with the same body as an id that names nothing. Show one "not found" state for both. See `.agents/rules/hiring-panel-boundary.md`.
- Do not gate these pages on a role in the front end.

## The list

- `GET /api/applications` returns the caller's applications, newest first, with no contacts or history. It is not paginated; the server caps the count.
- "Live" means the status is Applied, Contacted or Interview. Filters and sorting live in the URL.

## Creating and editing

- Create needs `role_title` and `employer`. The status defaults to Draft and can never be Applied at creation.
- `PATCH` changes fields and never the status. A `status` key in a `PATCH` is refused.
- The status changes only through `POST /api/applications/{id}/status`, which also writes the history entry. Sending the status already stored succeeds and changes nothing.
- Marking an application Applied is refused with `job_ad_required` until it links a job ad whose text has been extracted. Show the way forward, do not just show the refusal.

## Contacts and phone numbers

- A `PATCH` to a contact that includes `phone_numbers` **replaces** the whole list. Leaving the key out leaves the numbers alone. Send the full list or omit the key; never a partial list.
- Numbers are sent as typed and stored in E.164. What was typed is not kept, so after a save show what the server returned.
- A refused number is reported by its position in the list. Put the message beside that row.
- A blank contact name is stored as "Hiring Panel". That is only the default name for an unnamed contact; it has nothing to do with the future hiring-panel feature.

## Refusals to handle

Each has a `code` the contract names. Give each a clear message and leave the form as the user left it:

- `409` for a full list: too many applications, contacts or status changes.
- `400` keyed on the field, in the framework's shape, for invalid input.
- `429` when the rate limit is passed. The front end already has a pattern for this (`src/utils/retryAfter.js`).
- `401` when the session has ended. Follow what existing pages do.

## Links to documents and meetings (CR-02)

The contract's snapshot section and the C-14 and C-15 notes belong to tickets S2-3, S2-3b and S2-3c, which are committed on `main`. Slice S7-1d, which uses them, is committed too. Read the section and the notes fresh before changing anything that calls those routes.

## If the contract is not enough

If a screen needs a field, a filter, a sort order or a route the contract does not have, stop and ask. Do not compute around it, and do not guess a response shape.
