# C-02: the phone signs in with a revocable per-device token

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Proposed. `security-reviewer` reviews it before it ships (S2-4)
Affects: CR-06, S2-4, S2-5, S4-2

## Decision

The Android app signs in with a per-device API token that can be revoked from the web app. The web app keeps the platform's session cookies (D-21), unchanged.

## Alternative considered

Cookie and CSRF handling on Android, reusing the existing session authentication.

## Constraints on the build

- The token is a second way in to the same server-side checks. It must not bypass RBAC, permission-scoped retrieval or the lockout policy (`backend/CLAUDE.md` section 6, invariants 1 and 4).
- New routes are tested from both roles and added to `backend/docs/api-contract.md`.
- On the phone the token is kept in encrypted storage and never logged.
- This stays Proposed until `security-reviewer` has reviewed the design in S2-4.
