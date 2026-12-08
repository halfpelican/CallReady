# C-02: the phone signs in with a revocable per-device token

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Settled on 1 December 2026: `security-reviewer` reviewed the design before any code was written, and Benjamin ruled on the nine points below. The build was reviewed again in S2-4, with no must-fix item
Affects: CR-06, S2-4, S2-5, S3-2, S3-4, S3-5, S4-2, S6-2, S6-4, S7-1f

## Decision

The Android app signs in with a per-device API token that can be revoked from the web app. The web app keeps the platform's session cookies (D-21), unchanged.

## Alternative considered

Cookie and CSRF handling on Android, reusing the existing session authentication.

## Constraints on the build

- The token is a second way in to the same server-side checks. It must not bypass RBAC, permission-scoped retrieval or the lockout policy (`backend/CLAUDE.md` section 6, invariants 1 and 4).
- New routes are tested from both roles and added to `backend/docs/api-contract.md`.
- On the phone the token is kept in encrypted storage and never logged.
- This stays Proposed until `security-reviewer` has reviewed the design in S2-4. [It did, on 1 December 2026: see the addition below.]

## Addition, S2-4: the design (1 December 2026)

### Benjamin's rulings

1. **The phone gets its token with the password.** It sends the account's email and password once to a new sign-in route and gets a token back. The route applies the same lockout policy and rate limit as the web login. The password is never stored on the phone. The alternative was a token created in the web app and typed into the phone.
2. **A token works only on routes that opt in.** It is not a default way in, and it reaches no other platform route. A stolen phone token cannot delete documents, change roles or upload files.
3. **Those routes are sync (S2-5), posting an after-call note (S6-4) and revoking itself.** Prep cards reach the phone inside sync (CR-06). Generating a prep card stays on the web app with a session, so a stolen token cannot spend AI credit.
4. **A token stops working after 90 days without use.**
5. **A token stops working 365 days after it was issued,** however much it is used. This bounds how long an unnoticed stolen token can live.
6. **Changing or resetting the password ends every token on the account.**
7. **The web login and the device sign-in share one function** for the credential and lockout decision. The platform's login code is refactored to call it; its behaviour and its tests stay as they are. Two copies would drift, and drift here is a lockout bypass or a way to tell which accounts exist.
8. **A refused token leaves the phone's cache alone** (the question C-12 left for this ticket). The phone stops syncing, shows that it is signed out and asks for a sign-in. The caller alert keeps working from the cache, and unsent notes are kept. An explicit sign-out on the phone still clears synced rows, as C-12 says. For a lost phone: revoke the token, change the password and use Android's remote erase.
9. **A device token is deleted with its account** (ruled after the audit of the build). This is a deliberate exception to the platform's D-12, under which a user that anything refers to cannot be deleted. A token is a credential: it must never outlive the account it signs in, and it must never be what stops an account being removed.

### Constraints on the build, from the design review

These four are the review's must-change items. The design is unsafe without them.

- **Ruling 2 is enforced by tests, not by convention.** A test reads each route's actual authenticators and compares the set of routes that accept a token with a list written in the test, so a later ticket adds a route to it on purpose. A second test presents a valid token, with no cookie, to every other protected route and expects 401. Each token route refuses a session. The check that the default authenticators are the session cookie alone stays.
- **One credential decision, and the token issued inside its transaction** (ruling 7). The device route issues its token while the account's row is still locked by that decision.
- **The record of the password a token was issued under comes from the password that was verified,** never from the row read afterwards. If the password changed between the check and the lock, no token is issued and the reply is the ordinary refusal.
- **Whether a token is live is judged on its stored values before anything is written.** One function decides it, and the write of "last used" comes after, at most once an hour, and never moves the time backwards. A token can therefore expire up to an hour early, never late.

### The design

- **The token** is 32 random bytes, returned once by the sign-in route and never again. The server stores only its SHA-256. No route returns or logs a token, its hash or an Authorization header.
- **Sign-in:** `POST /api/auth/device-token`, with the email, the password and a name for the device. It never accepts a session in place of the password and creates no session. A request that carries no cookie, which is what the phone sends, gets none back. A request whose cookie names a live session has that same cookie refreshed by the platform's middleware. A request whose cookie names no live session gets a new, empty, signed-out session from that middleware, on this route as on several others (see the hosting row below). [6 December 2026, S3-2b: no longer. Such a cookie is now deleted and no session row is written, on this route and every other, except that on a 5xx reply nothing is saved and the cookie is left as it was; see the hosting row below.] It does not record a last sign-in time, so a password-reset link issued earlier stays usable, unless that sign-in upgrades how the password is stored, which ends the link as it ends the tokens.
- **Presenting a token:** the `Authorization: Bearer` header only. One identical 401 answers a token that is unknown, revoked, expired, issued under an earlier password, or malformed.
- **A token is its user and nothing more** (C-15). Permissions and role are read on each request, as for a session. Token requests are not CSRF-checked: no token route reads a cookie, and a browser never adds a Bearer header by itself, so another site cannot make one. No route accepts both a token and a session.
- **Ruling 6 without a hook.** Each token records a fingerprint of the stored password it was issued under, and a token whose fingerprint no longer matches is dead. Every way of changing a password is covered, including a management command and retiring an account. A sign-in that upgrades how the password is stored also ends the tokens, as it ends other sessions; that is over-cautious, not unsafe.
- **At most 10 live tokens for one account.** Dead ones are cleared before counting, so a password change does not fill the limit.
- **In the web app, with a session:** list the account's own devices and revoke one. **With a token:** revoke itself, which is the phone's sign-out.
- **Lockout.** A phone that is already signed in keeps working while the account is locked: a lock stops new sign-ins, on both routes, and nothing else.

### Known and accepted

- **Anyone who knows the account's email can keep it locked** by guessing: five wrong guesses every fifteen minutes is inside the rate limit, and with one account nobody else can release the lock. This is the web login's behaviour already, and the device route shares it by ruling 1. It blocks new sign-ins, not a phone already signed in. For hosting (S3): sign in with an address that is not on the resume. [5 December 2026, C-19: there are now two accounts. The Administrator account can release the Applicant account's lock, on the page FR-03 gives it. The Administrator account's own lock still cannot be released by either account: FR-03 forbids releasing one's own, and the Applicant role does not hold `release_account_locks`. So "nobody else can release the lock" now holds for the Administrator account only.]
- **A revoke takes effect on the next request.** A request already in progress finishes.

### What later tickets pick up

| Ticket | From this addition |
|---|---|
| S2-5 | The sync route accepts a token and no session, and is added to the test's list of token routes |
| S6-2 | Generating a prep card accepts a session and no token (ruling 3) |
| S7-1f | The web app's devices page: list the account's devices and revoke one, against the two session routes. Until it exists, a password change is the web app's way to end tokens (ruling 6). The server's message for an eleventh device already points the user to that page. The ticket names no builder: the root `CLAUDE.md` gives Gemini slices S7-1a to S7-1d only, so Benjamin says who builds S7-1f [6 December 2026, S7-1f: the page is built, at `/devices` in the web app, by Gemini (Benjamin's ruling of 2 December 2026, C-09's addition of that date). A password change still ends every token on the account.] |
| S6-4 | The after-call note route accepts a token and no session, and is added to the test's list. The outbox does not write through the applications routes, which stay session only |
| S4-2 | The phone attaches the token only to requests to the configured server over HTTPS, never logs the Authorization header, the sign-in request or its reply, and keeps the token out of Android backups and device transfer. On a 401 from a token route it deletes the token and shows the sign-in screen without retrying; a 403 is not a sign-out. Sign-out calls the self-revoke route and deletes the local token whatever the result. The cache is kept on a refused token (ruling 8). The device name is a plain label, not a hardware identifier. `docs-researcher` confirms the current encrypted-storage library first [8 December 2026: done, in C-24. `androidx.security:security-crypto` is deprecated, and Benjamin ruled that the app encrypts the token with a key held in the Android Keystore (C-24, ruling 1).] |
| S3-2, S3-4, S3-5 | Set the proxy count to match the reverse proxy, or the sign-in rate limit becomes one bucket for everyone and the login record stores the proxy's address. The proxy's access log must not record the Authorization header. Port 80 only redirects. No CORS is needed for the phone. After a database restore, delete every device token. Found in this ticket's review. It is the platform's behaviour, and this ticket extends it: until now every `/api/` route loaded the session and so removed such a cookie, and the device sign-in and the self-revoke are the first two `/api/` routes that do not. A request whose session cookie names no live session makes the server write a new empty session row, with no sign-in and no rate limit. It happens on the web app's page route, on any unmatched path, on the device sign-in and on the token routes, and nothing clears expired session rows. On one small server that can fill the disk. S3-2 makes an unknown session key count as empty so no row is written, S3-4 schedules the clearing of expired sessions, and S3-5 checks both and a per-address rate limit at the proxy. [5 December 2026, C-21: the proxy count does not change. Waitress 3.0.2 removes X-Forwarded-For from every peer it does not trust, so `NUM_PROXIES` stays 0 (Benjamin's ruling 3). Waitress trusts the proxy by its fixed address and sets REMOTE_ADDR to the client the proxy saw, which the login record stores. S3-2a built it.] [6 December 2026, C-21: on Docker Desktop every request sent from this machine reached the proxy from one address, the proxy network's gateway, so locally the sign-in limit is one bucket and the login record stores the gateway's address, not the client's. That the phone's routes arrive from the same address is inferred (Benjamin's note under ruling 3 in C-21; S3-4c re-tests on the VM). The session-row fix in this row is now S3-2b's.] [6 December 2026, S3-2b: the fix covers every route, not only the device sign-in, the self-revoke and sync that the backlog's line names. It is made in one place, the session middleware (`backend/config/middleware.py`, in `MIDDLEWARE` in place of Django's own): before it decides whether to save, it loads the session a cookie names, so a key naming no live session leaves the session empty and the cookie is deleted, as every session-authenticated route already did. Tests cover the device sign-in, the self-revoke, sync, the web app's page route and an unmatched path (`backend/apps/api/tests/test_dead_session_cookie.py`). A live session still slides its expiry on every request. A request with no session cookie costs the session middleware no query, as before. A request whose cookie names no live session now costs it one query, the read of the row it names, where it cost that read, a second read and an insert. A cookie that cannot be a session key (anything but 32 lower-case ASCII letters and digits, the shape of every key the database engine makes) is treated as no cookie: it is deleted and costs no query. Before that check, such a value holding a NUL reached the lookup and made it fail with a 500 (`security-reviewer`, S3-2b). On a 5xx reply nothing is saved, as before: no row is written, and a well-shaped cookie naming no live session is left as it was, not deleted. The clearing of expired sessions stays with S3-4 and the per-address limit with S3-5.] |

[7 December 2026, S3-4a (C-22). Two things this note asked of the hosted instance are built. A scheduled task is built to run `clearsessions` daily in the server container (`register_schedules.ps1`, `ops.py run clearsessions`); the command ran once in S3-4a's proving run, and until Benjamin registers the task (`docs/deployment.md`, section 17) nothing clears expired sessions on the hosted instance. A restore deletes every device token and every session (`after_restore`); in the proving run a token issued before the backup answered 401 after the restore.]
