# C-04: prep-card generation is a new operation on the AI provider interface

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Proposed
Affects: CR-04, S6-1, S6-2, S6-5

## Decision

Prep-card generation is a new operation on `AIService` with its own structured-output schema, built the way classification (D-104) and meeting summaries (D-125) were.

- Key requirements and suggested stories cite passage IDs and go through citation verification.
- The 60-second pitch is labelled a draft.

## Constraints on the build

- No vendor SDK import outside `backend/apps/ai/`. The operation is added to the list in `backend/CLAUDE.md` section 4 and to `backend/docs/ai-provider.md`, because that list is the source of truth for the interface.
- Verification is set membership on passage identifiers in application code, not a second model call (invariant 5). A reply that does not conform to the schema is treated as no response and retried (invariant 10).
- The stub provider gets the operation first, so the suite never reaches a live model.
- The demo prep cards in `demo-data/` use a story shape chosen in S1-5 (`2026-11-29-demo-data-format.md`). The real schema either matches it or that note and the demo set are updated in the same ticket.
