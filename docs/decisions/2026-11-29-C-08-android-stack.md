# C-08: the Android stack

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: everything under `android/`

## Decision

Kotlin, Jetpack Compose, Room, Hilt and Retrofit, with minSdk 29. This is the stack Stage 1 already built on, carried over unchanged by the platform pivot.

## Notes

- The versions pinned in Stage 1 are recorded in `2026-11-29-stage1-library-versions.md`.
- What changes is Room's role, not the stack: the server becomes the source of truth and Room becomes a read cache plus an outbox. S1-10 records which entities change.
