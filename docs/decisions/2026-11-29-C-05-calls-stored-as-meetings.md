# C-05: calls are stored as Meetings linked to an Application

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Settled on 2 December 2026 (Benjamin, at the Stage 2 audit): S2-3's meeting links and S2-6's demo loader are built on it. S6-4 still decides what a call note under 50 words becomes ("Addition, S2-6" below)
Affects: CR-02, CR-05, S2-3, S6-4, P-8

## Decision

A call or interview is stored as a platform Meeting linked to an Application. Its notes are then chunked, embedded and answerable like any transcript, and the summary and action items come from the existing meeting-summary feature.

## Constraints on the build

- Meetings stay scoped by role, never by attendance (invariant 3). The link to an Application is a relation, not a second access rule.
- A failed summary never discards the notes (invariant 8).
- The platform does not summarise a transcript shorter than `MINIMUM_SUMMARY_TRANSCRIPT_LENGTH` (200 tokens; the summary routes answer 422). A 30-second after-call note will often be shorter, so S6-4 must say what the phone and the web app show in that case. The constant is tuned and is not lowered to make the feature fit.

## Addition, S2-6: a short note cannot be stored as a Meeting (2 December 2026)

Found while loading the demo call notes (S2-6). The platform refuses a transcript under `MINIMUM_CONTENT_LENGTH`, which is 50 words. `POST /api/meetings` answers 400, the ingestion function raises an error, and nothing is stored. The threshold is lower than the 200 words for a summary named above, but what it does is harsher: under 200 a note is stored and not summarised; under 50 it is not stored at all. A 30-second note will often be under 50.

The demo loader composes each note from the call log's fields, with a line of context and labels that add 22 to 26 words to each note in the demo set. The demo set does not lean on them: its tests keep each call log's own text at 50 words or more and each composed note at 60 or more.

S6-4 decides what a real short note becomes: for example text composed with more context, or a record that is kept without being indexed. The constant is tuned and is not lowered to make the feature fit.
