# Data model decisions after the S1-2 review

Date: 2026-11-29
Decided by: Benjamin
Raised by: the S1-2 review

## 1. Destructive migration is limited to debug builds before real data is loaded

Room is configured to wipe and rebuild the database when the schema version changes and no migration exists. CLAUDE.md allows that before `v0.1`, but S7-2 loads real applications onto the phone before the tag, and migrations are not written until P-5.

Decision: before S7-2, the destructive-migration fallback is limited to debug builds. Tracked as backlog ticket S7-1b.

Note for that ticket: an app installed from Android Studio is a debug build by default. Limiting the fallback to debug builds only protects real data if the phone is running a release build by then, so S7-1b must also cover how the phone gets a release build (signing config kept out of the repo), or turn the fallback off entirely.

## 2. CallLog gains `nextStepDue` (spec change)

F5 asks the after-call form for "next step and date", but section 6's CallLog had `nextStep` and no date.

Decision: CallLog gains a nullable `nextStepDue` calendar date, named to match `Application.nextStepDue`. SPEC section 6 is updated. The field was added to the S1-2 schema before S1-2 was committed, so the database stays at version 1.

Still open for S5-4: whether saving the form also copies the date to the linked application's `nextStepDue`, which is what P-2 reminders read.

## 3. Match score is a whole number

`MatchScore.score` is stored as an integer from 0 to 100. TF-IDF cosine similarity produces a fraction, so the backend rounds to a whole number before responding (S6-1). SPEC section 7 already says "score 0-100"; it could say "integer" explicitly.

## 4. A contact with only a phone number is named "Hiring Panel"

`Contact.name` is required. When the user saves a number without knowing who it belongs to, the app stores the name "Hiring Panel" (S3-2). The user can rename it later.
