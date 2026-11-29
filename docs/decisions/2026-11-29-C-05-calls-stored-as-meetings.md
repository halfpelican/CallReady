# C-05: calls are stored as Meetings linked to an Application

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Proposed
Affects: CR-02, CR-05, S2-3, S6-4, P-8

## Decision

A call or interview is stored as a platform Meeting linked to an Application. Its notes are then chunked, embedded and answerable like any transcript, and the summary and action items come from the existing meeting-summary feature.

## Constraints on the build

- Meetings stay scoped by role, never by attendance (invariant 3). The link to an Application is a relation, not a second access rule.
- A failed summary never discards the notes (invariant 8).
- The platform does not summarise a transcript shorter than `MINIMUM_SUMMARY_TRANSCRIPT_LENGTH` (200 tokens; the summary routes answer 422). A 30-second after-call note will often be shorter, so S6-4 must say what the phone and the web app show in that case. The constant is tuned and is not lowered to make the feature fit.
