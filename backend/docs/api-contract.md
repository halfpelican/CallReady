# API contract

The request and response shapes every endpoint honours. The front end builds against
this file; the tests assert it. Each stage appends its own endpoints.

**Stage 2 was rewritten on 2026-09-13 against the proposal's own FR text**, which
arrived after the endpoints were built. The earlier version was written from the
requirement summaries available at the time and was wrong in four places: the logout
status code, the code for an unknown role, the code for a malformed login address,
and the password rules. Where a status code below is still a *convention*, the FR
enumerates no code for that case and the choice is recorded in `docs/decisions.md`.

Conventions: JSON bodies; `Content-Type: application/json`; all paths under `/api/`;
authentication per D-21 (session cookie, `X-CSRFToken` on unsafe methods), except the routes that
accept CallReady's device token, which take `Authorization: Bearer` and no session (see "CallReady —
CR-06 device tokens" at the end of this file);
authorisation errors are `401 {"detail": "..."}` for no valid session and
`403 {"detail": "..."}` for a session whose role lacks the permission (`CLAUDE.md` §6
invariant 4). Validation errors are `400 {"field": ["message"], ...}` in DRF's shape.
Error messages never disclose whether an email address is registered, except the
409 on registration, which FR-01 specifies (since CallReady's S3-3, only while registration is
open). Every response under `/api/`, whatever its status,
carries `Cache-Control: max-age=0, no-cache, no-store, must-revalidate, private` and an
`Expires` header (D-76). Two routes answer with something other than JSON: FR-15's download,
which returns the stored original (D-75), and since D-137 `GET /api/users/{id}/picture`, which
returns a profile picture as PNG bytes.

> **7 December 2026 (S3-3).** Registration is closed unless the server's environment opens it
> (CallReady's C-06; Benjamin's rulings of 7 December 2026). Two replies change; each says what it
> replaced.
>
> - **`POST /api/auth/register` with registration closed:** `403 {"detail": "Registration is closed
>   on this server. No account was created.", "code": "registration_closed"}`, for every caller,
>   signed out, Applicant or Administrator, and for every body: a valid one, an empty, malformed or
>   deeply nested one, one that is not JSON, one naming an address already registered or locked. It
>   is given before the body is read, so it is byte for byte the same in each case and says nothing
>   about any address. It creates no user, login record, session, device token or email; a
>   signed-in caller's existing session is saved again, as on every request.
>   Before, the route always answered as FR-01 does: `201` with the new account, `400` for field
>   errors or a body DRF cannot parse, `415` for a body that is not JSON, and `409` for an address
>   already registered. It still answers so while `REGISTRATION_OPEN` is on.
> - **Unchanged in both states:** the route stays open to anyone (`AllowAny`) and counts against the
>   `auth` rate, refused requests included, so a spent budget is the `429` first. A signed-in
>   browser session that holds the CSRF cookie and sends no `X-CSRFToken` meets DRF's CSRF `403`,
>   `{"detail": "CSRF Failed: CSRF token missing."}`, which carries no `code`, before the setting is
>   read; with the matching `X-CSRFToken` it gets the closed `403` above. Both are tested with
>   registration closed, from an Applicant and an Administrator session; open, the CSRF check runs
>   first by DRF's order, which S3-3 did not test. `GET`, `PUT`, `PATCH`, `DELETE` and `OPTIONS`
>   still answer `405` with `Allow: POST`. The closed reply carries the headers the route's other
>   replies carry, the never-cache headers and `nosniff` among them. A `Content-Type` that cannot be
>   read is still `config/wsgi.py`'s `400`, before Django.
> - **`GET /api/auth/lockout-policy` gains `registration_open`,** a JSON boolean:
>   `{"lockout_threshold": 5, "lockout_duration_seconds": 900, "registration_open": false}` at the
>   defaults. Before, the reply was the two numbers alone. The value is the setting the register
>   route reads, read at each request. A hosted instance says `false` wherever the start-up check
>   runs: the container entrypoint's `manage.py check` and `config/wsgi.py` each refuse to start
>   one with registration open (`hosted.E007`). C-21's S3-5 item 8 records two deliberate ways to
>   serve without that check. Nothing else about the route changed: `GET` only, with `HEAD`
>   answering as `GET`; open to anyone; not throttled; nothing read from the request and nothing
>   created; and the same reply for every caller.
> - **The web app is to read `registration_open` and the `403`'s `code`, never `detail`.** It
>   restates neither yet; its half is a later ticket.
> - **What the two disclose:** whether registration is open, to any caller who asks either route.
>   Neither says anything about any account.
> - **The setting:** `REGISTRATION_OPEN` in the server's environment, which `backend/.env` adds to in
>   development. Hosted, it must stay unset: `deploy/.env` reaches the server whole, and a value
>   there that opens registration makes the start-up check refuse to start the server
>   (`hosted.E007`). Off when unset or empty. A value holding any character outside ASCII is off.
>   Otherwise, with spaces, tabs, carriage returns, line feeds, vertical tabs and form feeds removed
>   from its ends and nothing else, it is on only for `true`, `on`, `ok`, `y`, `yes` or `1`, in any
>   letter case; any other value leaves it off (`config/settings.py`).

> **6 December 2026 (S3-2c).** Five changes, from C-13's row for S3-2 and S3-5 and C-21's item 12
> for S3-5. Each says what it replaced; the routes each one reaches differ.
>
> - **OPTIONS, on every route under `/api/`:** `405 {"detail": "Method \"OPTIONS\" not allowed."}`,
>   after the checks every method gets: the `401` on a protected route without a valid session or
>   device token, the `403` for a role lacking the route's permission, and the `429` past a rate the
>   route counts every method against (`auth` on the open routes, for example). It replaced a `200`
>   with DRF's metadata, which named the view and gave its class docstring where it had one, for any
>   caller past those checks; `/api/sync` already answered `405`. **`Allow` never lists OPTIONS:**
>   every `/api/` reply that carries `Allow` names the route's own methods and no others, `Allow:
>   POST` on `/api/auth/login` for example, where it used to add `OPTIONS`.
> - **A JSON body nested too deeply to decode, on every route that reads a JSON body:** `400
>   {"detail": "JSON parse error - nested too deeply to decode."}`, the open routes included. It
>   replaced a `500 {"detail": "A server error occurred."}`. The bound is CPython's C recursion
>   limit, which Python 3.12 sets at 3,000 under `_WIN32` and 10,000 on a release build for Linux on
>   x86-64, less what the stack already holds: on the Windows development machine S3-2c measured
>   2,932 levels decoded and 2,933 refused on `POST /api/auth/login`. The limit on Linux, where the
>   container and CI run, was not measured.
> - **A multipart part whose header names an encoding that cannot be used**, in a parameter's RFC 2231
>   form (`filename*=<encoding>''...`, `name*=...`), on the four multipart routes (`POST
>   /api/documents`, `POST /api/meetings`, `POST /api/users/me/picture`, `POST /api/transcriptions`):
>   `400 {"detail": "Multipart form parse error - a part's header names a character encoding that
>   cannot be used."}`. It replaced a `500 {"detail": "A server error occurred."}`.
> - **The refusal of every choice field outside the applications routes:** `"Not one of the allowed
>   values."`, which repeats nothing, as the applications routes' has since S2-2. That is `doc_type` on
>   the classification, each `dimension`, an entry of `visible_to_roles` on a document or a meeting,
>   browse's `status` and `sort`, both maps' `focus_type`, and a knowledge-gap `status`. For an
>   ordinary value outside the list it replaced DRF's `400` with `"\"<value>\" is not a valid
>   choice."`; for a value holding a lone surrogate, which that sentence repeated and the reply could
>   not encode, it replaced a `500`.
> - **Two headers checked before Django sees the request,** on every path, inside `/api/` or not, and
>   before any authentication, so every caller gets the same answer; the body is never read.
>   `Content-Type` is checked first (its length, then whether it can be read, then its charset), then
>   `Accept` (its length, then whether it can be read); the first refusal answers:
>   - A `Content-Type` longer than 2,048 characters: `400 {"detail": "The Content-Type header is longer
>     than 2048 characters."}`; an `Accept` longer than that: `400 {"detail": "The Accept header is
>     longer than 2048 characters."}`. Neither is parsed. The limit counts characters of the value as
>     the WSGI server hands it over, which for Waitress is one for each byte sent. Before, any length
>     was parsed, and parsing takes time quadratic in the semicolons inside a quoted value
>     (`security-reviewer` measured seconds for the check of one header of a few hundred kilobytes).
>   - A `Content-Type` that cannot be parsed, or with a parameter whose name or value cannot be
>     encoded as UTF-8 (an RFC 2231 `boundary*=` can decode to a lone surrogate): `400 {"detail": "The
>     Content-Type header could not be read."}`. Before, a parameter in RFC 2231's form in an
>     encoding Python does not know was Waitress's own plain-text `500`, and a multipart boundary
>     decoding to a lone surrogate was a `500` on the four multipart routes (`security-reviewer` on the
>     picture route; S3-2c through the Django test client on all four). A `Content-Type` that is not
>     multipart and has a parameter that cannot be encoded as UTF-8 was, by the code, read as usual;
>     that was not run.
>   - A `Content-Type` naming a charset that is not UTF-8: `400 {"detail": "The Content-Type header's
>     charset, when one is given, must be utf-8."}`. Every name Python's codec registry resolves to
>     UTF-8 passes (`utf-8`, `UTF-8`, `utf8`...); any other codec, an unknown name and an empty one are
>     refused. No charset, and no `Content-Type` at all, pass. Before, a charset Django could look up
>     was used to read the query string, form fields and a JSON body (`raw_unicode_escape` let six ASCII characters
>     become a lone surrogate there, a `500` on some routes), an unknown name was ignored and the
>     request read as UTF-8, and a name `codecs.lookup` refused, such as one holding a NUL, was
>     Waitress's own plain-text `500`.
>   - An `Accept` holding a media type that cannot be parsed, or with a parameter that cannot be
>     encoded as UTF-8: `400 {"detail": "The Accept header could not be read."}`. Before, an
>     `Accept` that could not be parsed was a `500` on the routes that negotiate
>     (`q*=nonexistent''%41` raised `LookupError` in DRF's negotiation), while the two download
>     routes, which do not consult `Accept`, answered as usual (the document download in S3-2c's
>     run; the picture route by its code), and so, by the code of `config/spa.py`, did the web app's
>     pages. An `Accept` that parsed but had a parameter that cannot be encoded as UTF-8 was served:
>     `200` on a route that negotiates, in `security-reviewer`'s run before this check existed.
>
>   These replies come from `config/wsgi.py`, outside Django's middleware, with `Content-Type:
>   application/json`, `Content-Length`, `X-Content-Type-Options: nosniff` and the never-cache headers
>   above, on every path. A NUL byte in a header value never reaches this check through Waitress:
>   S3-2c sent one in `Authorization`, `Cookie`, `X-CSRFToken` and `Content-Type`, and Waitress
>   answered each with its own plain-text `400` without calling the application. Its header grammar
>   (`waitress/rfc7230.py`) admits, besides visible ASCII, a space or a horizontal tab between
>   visible characters and the bytes 0x80 to 0xFF, which include the C1 control characters 0x80 to
>   0x9F; it admits no other control character. S3-2c's builder sent only NUL. `security-reviewer`
>   sent the byte 0x85 in a header value, and the request was served.

The user object, wherever a user is returned:

```json
{"id": "uuid", "name": "Ada Lovelace", "email": "ada@example.com",
 "role": "Applicant", "created_at": "2026-09-12T10:00:00+10:00",
 "picture": "/api/users/uuid/picture?v=1794823200123456"}
```

Never `password_hash` or `failed_attempts`, and never `locked_until` except, since D-130, inside
FR-03's `lock` object (below).

> **CallReady, 5 December 2026 (C-18, S3-0b).** The base role is called **"Applicant"**; until
> then it was the capstone's "Employee". "Administrator" keeps its name. Every role value a reply
> carries says so: the user object's `role`, `name` in `GET /api/roles`, and `visible_to_roles` on
> documents, meetings and their passages. A request naming "Employee" in `visible_to_roles` is now
> the `400` any unknown role name gets. The Applicant role's `description` in `GET /api/roles` is
> "Can keep applications and add, search and ask about documents and calls" where the seed's text
> had not been edited. Who reads what is unchanged, and so is every route, status code and key: the
> stored name was changed by migration (`accounts 0013`, `applications 0004`), and no session or
> device token stores a role name, so nobody is signed out. Old lines of the role-change audit log
> still name the role "Employee".

> **16 November 2026 (D-137).** Every user object carries `picture`: the address of the user's
> profile picture, `/api/users/{id}/picture?v=<version>`, or `null` while they have none. Never a
> path under `MEDIA_ROOT`. See "Profile pictures" at the end of this file.

> **13 November 2026 (D-130).** `GET /api/users`, and the `200` of `POST /api/users/{id}/unlock`, add
> one field, `lock`, for a requester holding `release_account_locks`, which only Administrators hold.
> That is FR-03's "An Administrator viewing a locked account". Every other route's user object is
> unchanged. See "NIT3004 — FR-03" below. (Corrected 22 November 2026, D-142: until then this note
> named `GET /api/users` alone, though the unlock route's `200` has carried `lock` since the route
> was built.)

## Stage 2 — FR-01, FR-02, FR-04, FR-05, FR-06

Every code below is quoted from the FR's own Responses clause unless marked
*convention*. A row or a clause marked "Since D-137" quotes D-137, the lead's decision of 16
November 2026, not an FR.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/auth/register` | none | `201` user object; role is Applicant. Since CallReady's S3-3, only while `REGISTRATION_OPEN` is on, which it is not unless the server's environment opens it | `403 {"detail": "Registration is closed on this server. No account was created.", "code": "registration_closed"}` while registration is closed, the same for every caller and body, given before the body is read (S3-3); while it is open, `400` a field is missing, the address is not a valid format, or the password fails the complexity rules, and `409` the address is already registered; in both states `429` past the `auth` rate (D-26), which comes first |
| POST | `/api/auth/login` | none | `200` user object; sets the session cookie and the `csrftoken` cookie. The body is `{"email", "password"}` and, since D-137, an optional `"remember"` boolean, `false` when absent: `true` gives the session 7 days without use instead of 60 minutes (see "FR-04 — account self-service" at the end of this file) | `400` a field is missing, the address is not a valid format (checked before the database lookup), or `remember` is not a boolean; `401 {"detail": "Invalid email or password."}` for an unknown address, a wrong password, or a locked account whose password was also wrong, byte-identical in every case; `403 {"detail": "...", "code": "account_locked", "retry_after": 812}` only when the account is locked **and** the password matched, `retry_after` being, since D-130, the whole seconds until the lock ends, rounded up and at least 1; `429` past the `auth` rate (D-26) |
| POST | `/api/auth/logout` | session | `200 {"detail": "You have been logged out."}`; the session record is destroyed server-side | `401` no valid session |
| GET | `/api/auth/me` | session | `200` user object; refreshes the `csrftoken` cookie | `401` |
| POST | `/api/auth/change-password` | session | Since D-137: `200 {"detail": "Your password has been changed."}`; this session stays signed in and every other session of the user ends (see "FR-04 — account self-service" at the end of this file) | `400` field errors, a wrong current password included, never `401`; `401` no valid session; `403` CSRF; `429` past the `password_change` rate, all as listed there |
| POST | `/api/auth/password-reset` | none | Since D-137: `200 {"detail": "If an account uses this address, ..."}` for every well-formed address, the same status and body whether or not an account uses it; only an account is emailed a reset link (see "Resetting a forgotten password" at the end of this file) | `400` the address is missing or not a valid format; `429` past the `auth` rate, all as listed there |
| POST | `/api/auth/password-reset/confirm` | none | Since D-137: `200 {"detail": "Your password has been reset. Sign in with your new password."}`; every session of the account ends, and nobody is signed in (see "Resetting a forgotten password" at the end of this file) | `400` a field is missing, blank or null; `400 {"detail": "This password reset link does not work. ..."}` for every link that does not work, one body for all; `400 {"new_password": [...]}` a password registration would refuse; `429` past the `auth` rate, all as listed there |
| GET | `/api/roles` | session | `200 [{"role_id": "uuid", "name": "Applicant", "description": "...", "permissions": ["..."]}]` | `401` |
| GET | `/api/users` | Administrator | `200 [user object, ...]` ordered by `created_at` | `401`; `403` Applicant |
| GET | `/api/users/directory` | session | `200 [{"id", "name", "email", "picture"}, ...]` ordered by name; `picture` since D-137, as in the user object | `401` |
| PATCH | `/api/users/{id}/role` | Administrator | `200` updated user object; writes an audit entry | `400` the body is missing `role_id` or it is not a UUID; `401`; `403` Applicant, or an administrator demoting themselves (*convention*: FR-05 enumerates only 200, 403 and 404); `404` the user or the role does not exist |

**The directory is not the user list (D-34).** `GET /api/users/directory` carries a
name and an address and nothing else — no role, no timestamps, no account state. (Since D-137 it
also carries `picture`, which every signed-in user may see.) It
exists because FR-09 gives attendee association to *any* user, while `GET /api/users`
is Administrator-only: it carries the role each person holds and drives role
management, so an Applicant had no way to populate an attendee picker and FR-09's
clause was unreachable for them. Relaxing `GET /api/users` would have handed every
Applicant the role of every colleague to satisfy a requirement that needs only their
name, so the two stay separate and a test asserts `GET /api/users` is still `403`
for an Applicant. What the directory does disclose, stated rather than glossed: every
signed-in user can read every registered user's name and address. That is what a
staff directory is.

**FR-01 password complexity.** "min 8 chars, 1 uppercase, 1 number, 1 special
character", enforced server-side. The client shows the same rules as the user types
and keeps submit disabled until they all pass. Both derive from one policy so they
cannot drift.

**Rate limiting.** `POST /api/auth/register` and `POST /api/auth/login` are limited
per client address and answer `429` past the rate (D-26), and since D-137 so are the password
reset's two routes, on the same budget, as is CallReady's device sign-in since S2-4. Since Stage 5 item 5, asks, ingestion
and thread creation are limited per user as well, and keyword search and a person applying a tag
since 10 November 2026, a recording segment sent for transcription since D-123, a person adding,
editing or deleting an FR-16 action item since 12 November 2026 (D-125's third note), an
Administrator adding a tag or a department since D-128 and D-129, a password change and a profile
picture upload since D-137, and the knowledge map's two views since 17 November 2026 (D-138);
"Stage 5 item 5" below lists every throttled route (D-79).

**FR-02 login side effects.** A failed attempt increments `failed_attempts`; five
consecutive failures lock the account for `LOCKOUT_DURATION`. While the lock holds,
login is `403` **only when the password also matched**; a wrong password against a
locked account is the ordinary `401`, indistinguishable from an unregistered address.
Past twice the threshold the lock stops being announced at all and every attempt gets
the `401`, so the lock bounds guessing and not merely the session (D-26).
Announcing the lock to anyone who merely knows an address would make it an
account-enumeration oracle, which is why the proposal's own login pseudocode branches
there. A success resets `failed_attempts` to 0, clears
`locked_until`, and sets `last_login_at`. The lock is FR-02's own clause and is
enforced here; FR-03 adds only the warning interface and stays out of the gate
(D-25).

> **13 November 2026: FR-03 is built (D-130).**
>
> - **What it adds:** the warning, the countdown, `POST /api/users/{id}/unlock`, `lock` on
>   `GET /api/users`, `retry_after` on the login `403`, and the `LoginAttempts` table. See
>   "NIT3004 — FR-03" below. The `401` is unchanged.
> - **The threshold and the duration are the running `.env` policy** (D-130 decisions 7 and 8,
>   14 and 15 November). The policy is five failures and `LOCKOUT_DURATION` (15 minutes) by
>   default, and can only be tightened. Login reads it at request time, and
>   `GET /api/auth/lockout-policy` gives it to the sign-in page. "Five consecutive failures"
>   above is the default.
> - **The locked-account message names the release again** (D-26 finding 4 removed it while no
>   release existed): "…Try again later, or ask an administrator to unlock it."
> - **The decision is made on the row read under lock** (D-130's H1). Login now decides on the
>   account row read with `select_for_update()` after the password check: whether the account is
>   locked, the count, the lock itself, and on success the sign-in and the reset. All of it happens
>   while that row lock is held.
>   - **Before,** it decided on an unlocked read taken before the check. Concurrent wrong passwords
>     could erase a lock that one of them had just set, and a right password could get a session for
>     an account a concurrent request had just locked.
>   - **What the lock does not reach:** Django saves the new session's signed-in keys just after the
>     view returns, which is after the row lock is released. A lock committed after that decision is
>     D-26's residue, that a lock does not end a session.

**FR-05 role change.** The body is `{"role_id": "<uuid>"}`, matching the FR's
`{ user_id, new_role_id }`; the user id travels in the path. A user cannot remove
their own administrator role, and no change may empty the administrator set, so the
last administrator cannot be locked out by either route. Both refusals are `403`.

**FR-02 role-specific dashboard.** Login sends an Administrator to `/admin` and an
Applicant to `/dashboard`, unless the user was bounced off a guarded route, in which
case they return there. Both routes exist. Until Stage 5 the destination differed by role and the
content did not. Since Stage 5 both render FR-14's dashboard: what its panels show differs only because
`GET /api/dashboard` scopes it to the caller (D-70), and a role holding `review_knowledge_gaps` also
gets FR-19's knowledge-gap panel (D-107).

Session: 60-minute inactivity expiry (D-10). An expired or invalid session cookie is
`401` on every route that needs one. Since D-137, a session started with `"remember": true`
expires after 7 days without use instead, and every other session keeps the 60 minutes.

Response bodies the front end relies on (Stage 2 implementation):

- `409` on registration: `{"detail": "This email address is already registered."}`.
  The client shows it under the email field, as FR-01 requires, rather than as a
  form-level banner.
- `403` on registration while it is closed (S3-3): `{"detail": "Registration is closed on this
  server. No account was created.", "code": "registration_closed"}`. A client tells it from any
  other `403` by `code` alone.
- `403`: `{"detail": "Your role does not hold the 'manage_roles' permission."}`.
- Unmatched path under `/api/`: JSON `404 {"detail": "Not found."}`. Since Stage 5 item 9 a path
  outside `/api/` is the SPA's (see "Stage 5 item 9" below).
- CSRF: every `POST`, `PATCH` and `DELETE` under `/api/` from a signed-in session requires
  `X-CSRFToken` (D-21), `POST /api/auth/logout` included. The anonymous routes,
  `POST /api/auth/register`, `POST /api/auth/login` and, since D-137, `POST /api/auth/password-reset`
  and `POST /api/auth/password-reset/confirm`, require it only when the browser already holds a
  session.
  - **The token is read from that header only, never from a `csrfmiddlewaretoken` form field
    (D-124).** That is so the check never reads the request body. Every client already sends the
    header.
  - **A refusal is `403 {"detail": "CSRF Failed: ..."}`,** given before any permission check,
    throttle or body is read.
- `POST /api/auth/register` starts no session (D-23).
- Any endpoint that reads a body, a body in a format the route does not parse: `415`. The default
  parser is JSON alone, which is what stops a cross-site form from posting credentials (D-24). Four
  routes parse `multipart/form-data`, each behind a session, so a cross-site post fails the CSRF
  check: `POST /api/documents` and `POST /api/meetings` since Stage 3, `POST /api/transcriptions`
  since D-123 and `POST /api/users/me/picture` since D-137. `POST /api/meetings` takes JSON as well;
  the other three take multipart only.
- Any endpoint that reads a JSON body, one declaring more than 2.5 MiB:
  `400 {"detail": "Bad request."}`, refused unread.
  - **Why:** DRF parses JSON from `request.body`, which applies Django's
    `DATA_UPLOAD_MAX_MEMORY_SIZE` to the declared length.
  - **Not new:** it held from the start and was first written down at D-124. The one body it does
    not cover is FR-09's pasted transcript above 50 MB, which gets the upload ceiling's `413`.
- Any endpoint, a body declaring `MAX_REQUEST_BODY_BYTES` (54,525,952) or more: `413` from Waitress,
  not from the API (D-124).
  - **It is Waitress's own plain-text page, not JSON.** Waitress gives it at the request's headers,
    before reading the body, then closes the connection. A client still sending may see the
    connection reset instead.
  - **A chunked body declares no length.** Waitress counts it as it arrives and refuses it when it
    reaches the cap, so up to the cap is received first.
  - **It applies only where the server is started as `docs/alpha-deployment.md` starts it.**

## Stage 3 — FR-08, FR-09

Every code below is quoted from the FR's own Responses clause unless marked
*convention*.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/documents` | session + `contribute_content` | `201` document object, carrying `doc_id`, and since FR-10 `classification` (the object or `null`; see NIT3004 — FR-10). Since D-139 the object carries the document's `summary`, `key_points` and `summary_truncated`, which the same single classification request returned and the upload stored | `400` no file, or an empty title, or a `visible_to_roles` that is empty or names an unknown role (since S3-2c an unknown role's message, keyed on its place in the list, is "Not one of the allowed values.", which repeats nothing); `401`; `403` the role lacks `contribute_content`, or the list excludes the uploader's own role (*convention*, D-29); `409` a document with the same content already exists; `413` over 50 MB, or a DOCX or XLSX whose members declare more decompressed content than a parser may inflate (*convention*, Stage 4 item 12b — a size rejection of decompressed size, carrying its own message, not the 415); `415` the file signature is not one of the four accepted formats, or the body is not multipart (DRF's own body); `422` the document was stored but no text could be extracted, or it holds too little text to index, or it is too large to index (D-51; for a PDF, any of D-81's bounds), or every chunk failed to embed; `429` past `INGESTION_THROTTLE_RATE`, shared with meeting ingest, reprocess, since FR-10 classify (D-79, D-105), and since FR-16 `POST /api/meetings/{id}/summary` (D-125); `429 {"detail": "...", "code": "ingestion_in_flight"}` while another upload, transcript, reprocess or (since D-139's further choices) classify of this user's is still being processed, nothing stored (D-85) |
| POST | `/api/documents/{id}/reprocess` | session + `contribute_content` | `201` the document object, now `Indexed` or `Partially indexed`, with `classification` since FR-10 (NIT3004 — FR-10), which since D-139 carries the summary the reprocess's classification wrote | `401`; `403` the role lacks `contribute_content`; `404` no such document, or one outside the caller's scope, also one deleted after the lookup and before the route locks it, which is the `404` before any `409` or `422`, and before the `429` too unless another request holds the document's row; one deleted after the lock waits for the reply (D-143, D-145); `409` already indexed, or restoring its content hash collided with a copy indexed meanwhile; `422` the reprocess failed the same way the upload did, or the document has no stored original: its `file_path` is blank or names a file missing from disk or outside the media folder (`NO_STORED_ORIGINAL_MESSAGE`, D-75); `429` past the ingestion rate (D-79); `429 {"detail": "...", "code": "ingestion_in_flight"}` while another upload, transcript, reprocess or (since D-139's further choices) classify of this user's is still being processed, the document left as it was (D-85) |
| GET | `/api/documents` | session | `200 [document object, ...]`, newest first, scoped to the caller's role | `401` |
| GET | `/api/documents/{id}` | session | `200` document object, with the detail fields Stage 5 adds (`extracted_text`, `tags`, `can_delete`; see Stage 5 — FR-15) and, since FR-10, `classification`, `tag_details` and `tag_options` (see NIT3004 — FR-10) | `401`; `404` no such document, or one outside the caller's scope |

The document object:

```json
{"doc_id": "uuid", "title": "Leave Policy 2026", "file_type": "pdf",
 "status": "Indexed", "uploaded_at": "2026-09-21T10:00:00+10:00",
 "department": "", "visible_to_roles": ["Applicant", "Administrator"],
 "file_size_bytes": 14203, "uploaded_by": "erin@example.com"}
```

Never `file_path` (a path inside `MEDIA_ROOT`, of no use to a client and an
invitation to construct one) and never `content_hash` (it exists to answer the 409,
and echoing it would let a caller probe whether a document they cannot see has
already been uploaded).

**The request is `multipart/form-data`**, and only that: a JSON body is `415`. It is one of the
four multipart routes Stage 2's `415` bullet lists. (Until 22 November 2026 this paragraph called it
the only endpoint that accepts anything other than JSON, which FR-09's transcript file had made
untrue on the day this route was built.) The global JSON-only parser (D-24) is what stops a
cross-site HTML form reaching an *anonymous* endpoint; it is not what protects this
one. This route requires a session, and DRF enforces CSRF as soon as its session
authenticator resolves a user, so a cross-site multipart POST is rejected for want of
the token.

Fields: `file` (required), `title` (required, non-blank), `department` (optional),
`visible_to_roles` (optional, repeated field, each value a role name).

**The rejection order is fixed** by the proposal's §7.2 `validateUpload()` and is
part of the contract, not an implementation detail: contribute permission (403),
then signature (415, **or the 413 below where the archive declares more decompressed
content than may be inflated — the same step, a different rejection**), then size
(413), then title (400, with the other fields checked at the same step), then duplicate (409). §7.2
says why the permission is first — "it is the cheapest rejection, and the user's role
may have changed during a transfer of up to 50 MB". Steps §7.2 does not name sit inside that
order. After the permission's `403` comes the ingestion rate's `429` (D-79), then the
declared-length `413` described below. Before the signature is read come DRF's `415` for a body
that is not multipart, then `400 {"file": ["No file was submitted."]}` for a body with no file
part. After the fields' `400` comes the `403` for a `visible_to_roles` that excludes the uploader's
own role (D-29), before the `409`.

**The size ceiling is applied twice**: once against the declared `Content-Length`, before the
body is read, and once against the bytes actually received. The second is defence in depth:
Django reads no more of a body than its declared length, so a body cannot carry a larger file than
it declares.

- **One step runs ahead of the order above, as it has since Stage 3.** The declared-length 413
  comes before the signature's 415, because the signature cannot be read without reading the body.
  So an oversized disguised file is `413`, not `415`.
- **Every step after it** runs in §7.2's order.
- **Nothing reads the body before the view** (D-124). The view reads it only after the 403, the 429
  and the declared-length 413.

> **Corrected 11 November 2026 (D-124).** From Stage 3 until then, this paragraph said the first
> check refused a 50 MB transfer "without being buffered".
>
> - **For every signed-in browser session it did not.** DRF's CSRF check read `request.POST`, which
>   parsed the whole body, spooling the upload to temporary files. That happened before the 403,
>   the 429 and this 413, so §7.2's "cheapest rejection" was not cheap.
> - **The suite did not catch it,** because the test client enforces CSRF only when asked.
> - **The fix:** the CSRF check now reads its token from the `X-CSRFToken` header and parses
>   nothing.

**What is not refused unread: receiving.** Waitress reads the whole body before Django sees the
request. The serve command's `--max-request-body-size` caps that, on every route, at
`MAX_REQUEST_BODY_BYTES`: 54,525,952 bytes, 2 MiB over the upload ceiling (D-124). A body at or
over that cap is refused by Waitress itself (see Stage 2's last bullet), as is a chunked one when it
reaches the cap. A body over 50 MB and under the cap gets this route's JSON `413`.

**A third size rejection shares the 413 and does not share the message** (Stage 4
item 12b). Both checks above are checks on the *upload*, and a 199 KB DOCX whose
`word/document.xml` declares 200 MB passes both: the size that matters there is the
decompressed one. The signature step now reads every member's declared size out of the
archive's central directory — no member is inflated to do it — and refuses a DOCX or
XLSX declaring more than `MEMBER_MAXIMUM_BYTES` in one member or
`ARCHIVE_MAXIMUM_DECLARED_BYTES` across all of them (`apps/ingestion/signatures.py`,
which also records why a declared size cannot usefully lie). It is **413 and
deliberately not the neighbouring 415**: the file's format is not the problem, it is a
real DOCX, and answering "File type not supported" would send its uploader to convert
something that was never the wrong type — the argument that made a NUL byte in a
search term its own rejection rather than "too short". Its message names decompressed
size and never the 50 MB transfer limit, which does not apply to it. **The protection
is OOXML-only: PDF is not covered**, because `pypdf` inflates object streams with no
ZIP involved, and that gap is stated rather than implied.

The same bound applies to an uploaded FR-09 transcript file, which reports it as a
`400` on the `file` field with the same message, because FR-09 enumerates only `201`
and `400`.

**Format is decided by content, never by extension.** FR-08: "file type is confirmed
by inspecting the file signature rather than the extension alone, preventing a
disguised file from being accepted". `ACCEPTED_EXTENSIONS` gates only the upload
control's own pre-transfer check, client-side, and admits nothing on the server.

**Duplicates are compared by content hash, not filename** (§7.2), "so that the same
document uploaded under two different names is still caught".

**`visible_to_roles` (D-29).** Omitted means both roles: a document nobody thought
about is visible to everybody, so an omitted field can never accidentally hide
content. An empty list is `400` — "visible to nobody" is not something anyone means
to ask for, and FR-11 would filter such a document out of every search in silence. A
list excluding the uploader's own role is `403`, because uploading into a scope you
cannot read is how content is lost.

**The retry re-runs ingestion on the stored original (D-32).** FR-08's interface
shows a "Processing failed. Please try again" action against a document that did not
index. That action calls `POST /api/documents/{id}/reprocess`, which re-reads the
file already under `MEDIA_ROOT` — invariant 8 kept it — rather than asking for the
upload again: a re-upload would create a second row per attempt and leave FR-15's
list full of near-identical entries.

**A failed ingestion reserves no duplicate slot.** On every `422` the row is
committed with `content_hash` NULL, so re-sending the same bytes is an ordinary
fresh upload rather than a `409`. A successful reprocess restores the hash, so an
indexed document is protected by the duplicate check exactly as one indexed on the
first attempt is. Several failed attempts at one file coexist, because Postgres
permits many NULLs under a unique constraint.

**A `422` carries the record that was stored.** On `POST /api/documents` and on reprocess, a `422`
for content stored but not indexed is the document object, with the status that says why, plus
`detail`, the reason in words. It does not carry `classification`. FR-08's "Processing failed.
Please try again" action reads the `doc_id` and the status from it. Reprocess's other `422`, for a
document with no stored original, is
`{"detail": "This document has no stored original to reprocess."}` alone, because nothing ran.

**What the retry can and cannot do.** FR-08 ties the action to extraction failing,
but a scanned PDF with no text layer parses identically however many times the same
bytes are submitted. The retry genuinely recovers only an `Indexing failed` — a
provider outage. The action is shown in every case the clause names; its wording
differs by status so it stops promising what identical bytes cannot deliver. D-32
records this as a flaw in the requirement rather than in the build.

**`GET /api/documents/{id}` was added at Stage 4 item 10b, for FR-12 (D-46).** It is in
this table rather than in the Stage 4 section because it is a document route and a reader
asking what the API offers for a document should find all three in one place — and because
FR-15 (Stage 5) reads it for its detail screen rather than adding one of its own, so it
outlives the clause that prompted it. The clause that prompted it is FR-12's "each
citation … links to the source document or meeting": `GET /api/meetings/{id}` had served
the meeting half since Stage 3, and a document citation could only be pointed at the list.

Its authorisation is `GET /api/documents`'s exactly — a session, and no permission beyond
it, because reading a document one's role may see is not a privileged action and a citation
must stay followable for the role the answer was generated for. **A document outside the
caller's scope is `404`, never `403`.** A 403 distinguishes "exists but you may not see it"
from "does not exist", which is the disclosure `CLAUDE.md` invariant 1 forbids by name; the
precedent is D-33's treatment of the upload `409` as an existence oracle, and the sibling
behaviour is `GET /api/meetings/{id}`. An unknown id and an out-of-scope id are answered by
the same scoped query, so the two replies are identical in status and in body. The response
is the document object above, so `file_path` and `content_hash` are absent here for the
same reasons.

**`GET /api/documents` is scoped by `visible_to_roles` from the first day it exists.**
FR-11 is Stage 4 work and this is not that filter, but a list disclosing documents
outside the caller's scope would be a leak to remove later rather than a feature
(`CLAUDE.md` §6 invariant 1: not by a result count, a total, or an error message).
FR-15's filtered browsing builds on this in Stage 5.

**What "scoped to the caller's role" means everywhere in this file (D-66).** A document,
meeting or chunk is in scope when its `visible_to_roles` overlaps the caller's *effective
roles*: an Applicant reads rows naming `Applicant`, and an Administrator reads rows naming
either role, because Administrator generalises Applicant in scope as well as in
permissions. So an Applicant-only document is listed, found and readable for an
Administrator, and an Administrator-only one is never any of those for an Applicant. What
an upload may *write* into `visible_to_roles` is unchanged (D-29).

### FR-09 — meeting transcripts

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/meetings` | session + `contribute_content` | `201` meeting object, carrying `meeting_id` | `422` the transcript was stored but every chunk failed to embed, or, since Stage 4 item 12a, it holds too much text to index in one request (`MAXIMUM_CHUNKS_PER_SOURCE`): the meeting object, with status `Processing failed`, plus `detail` (*convention*: FR-09 enumerates only 201 and 400, and this mirrors FR-08's code for the same condition); `400` a missing or empty title, or one over 255 characters, a missing date, a date in the future, a transcript below the minimum length, neither text nor file, both text and file, a file whose signature is not one of the four accepted formats, a DOCX or XLSX file declaring more decompressed content than may be inflated (`{"file": ["..."]}`, where the document upload answers `413`; Stage 4 item 12b), an unreadable file, a PDF file over one of D-81's extraction bounds (`{"file": ["..."]}` with that bound's own message, nothing stored), an attendee id that is not a UUID or names no registered user, or a `visible_to_roles` that is empty or names an unknown role (since S3-2c an unknown role's message, keyed on its place in the list, is "Not one of the allowed values.", which repeats nothing); `401`; `403` the role lacks `contribute_content`, or `visible_to_roles` excludes the ingester's own role; `413 {"detail": "Transcript exceeds the maximum permitted size of 50 MB."}` a body, pasted or a file, declaring more than 50 MB, refused before it is read, after the 403 and the 429, nothing stored (*convention*, D-124: FR-09 enumerates only 201 and 400, and a body refused unread has no field to report on); `400 {"detail": "Bad request."}` a pasted transcript whose JSON body declares between 2.5 MiB and 50 MB, refused unread by Django's `DATA_UPLOAD_MAX_MEMORY_SIZE`, nothing stored (always so; first written down at D-124); `429` past the ingestion rate (D-79); `429 {"detail": "...", "code": "ingestion_in_flight"}` while another upload, transcript, reprocess or (since D-139's further choices) classify of this user's is still being processed, nothing stored (D-85) |
| GET | `/api/meetings` | session | `200 [meeting object without `transcript_text`, ...]`, newest first, scoped to the caller's role | `401` |
| GET | `/api/meetings/{id}` | session | `200` meeting object **with** `transcript_text`, and `can_delete` since D-99 (see Meeting deletion, below FR-15), and `attendee_people` since D-137 (see "Profile pictures" at the end of this file) | `401`; `404` no such meeting, or one outside the caller's scope |
| DELETE | `/api/meetings/{id}` | session + `manage_meetings` | `204` no body (D-99; not in the proposal, see Meeting deletion, below FR-15) | `401`; `404` no such meeting, or one outside the caller's scope, checked **before** the permission; `403` the meeting is in scope and the role lacks `manage_meetings` |

The meeting object:

```json
{"meeting_id": "uuid", "title": "Q3 Planning Sync", "meeting_date": "2026-07-28",
 "status": "Indexed", "created_at": "2026-09-21T10:00:00+10:00",
 "visible_to_roles": ["Applicant", "Administrator"],
 "attendees": ["erin@example.com"], "transcript_text": "..."}
```

**The transcript arrives as pasted text or as a file**, which is FR-09's "upload a
transcript file or paste transcript text directly into a form". JSON carries
`transcript_text`; multipart carries `file`. Supplying both is `400` rather than a
silent preference, because whichever the server picked the other would be discarded
without the user knowing which. An uploaded file goes through the same signature
check and the same parsers as FR-08 — FR-09 says the transcript is "passed to the
chunking and embedding process in FR-08", and a second extraction path would be a
second thing to keep correct.

Fields, in either form: `title` (required, non-blank, at most 255 characters), `meeting_date`
(required, `YYYY-MM-DD`), exactly one of `transcript_text` and `file`, `attendees` (optional, a
list of user ids as `GET /api/users/directory` gives them; a repeated field in multipart) and
`visible_to_roles` (optional, a list of role names; a repeated field in multipart; omitted means
both roles, D-29). **`attendees` is ids on the way in and addresses on the way out:** the meeting
object lists each attendee's address.

**Too little content is `400` here and `422` on a document.** FR-09's Responses
clause names "400 Bad Request for missing fields or insufficient content"; FR-08's
names 422. Each requirement gets the code its own clause names rather than one being
made to match the other. The threshold itself is the same `MINIMUM_CONTENT_LENGTH`,
counted by the same token definition the chunker uses (D-31).

**The date may not be in the future**, compared in the project's own timezone
(`TIME_ZONE`) rather than UTC — a meeting minuted this morning in Melbourne is
otherwise "tomorrow" for part of the day. Today is accepted; the boundary has a test.

**Speaker and timestamp parsing is out of scope for this version**, which FR-09
states explicitly. The transcript is stored verbatim — out of scope means untouched,
not quietly stripped, and a test asserts the labels survive into the stored chunks.

**Attendees are a participation record, never an access control (D-16).** Meetings
are scoped by `visible_to_roles`, mirroring documents exactly, and the scoping code
does not consult `MeetingAttendees` at all. An Applicant who attended a meeting
visible only to Administrators still cannot read it; there is a test that says so by
name. Knowledge has to outlive the people who were in the room, and a second scoping
mechanism would mean two code paths through the one filter that matters most.

**A meeting outside the caller's scope is `404`, not `403`.** A 403 would confirm
that the id names something real (`CLAUDE.md` §6 invariant 1).

## Stage 4 — FR-12, FR-13

FR-12 is two paths, and both are contracted here: the keyword search immediately below,
and `POST /api/ask` further down, which returns an answer built from cited statements and
is also FR-13's conversational turn.

### FR-12 — keyword search

FR-12's Responses clause names `200 OK with grouped results` and `400` for an invalid
query; the codes below are its own except where marked *convention*.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/search?q=<term>` | session | `200` grouped results, scoped to the caller's role; also `200` when nothing matched | `400 {"q": ["..."]}` `q` was not sent, or the term is shorter than `MINIMUM_SEARCH_LENGTH` (2 characters), which includes `?q=`, or longer than `MAXIMUM_SEARCH_LENGTH` (500, D-79's note of 10 November 2026), or the term contains a NUL byte (Stage 4 item 12a, D-54), and no `SearchLog` row is written; `401`; `429` past `SEARCH_THROTTLE_RATE`, with DRF's body and `Retry-After`, and no row written (D-79's note) |

The reply:

```json
{"query": "annual leave",
 "documents": {"count": 2, "results": [ ... ]},
 "meetings":  {"count": 1, "results": [ ... ]},
 "total_count": 3}
```

Each result in either group:

```json
{"source_type": "document", "source_id": "uuid", "title": "Leave policy",
 "snippet": "...may take annual leave once probation has ended...",
 "snippet_ai_generated": false,
 "department": "People", "date": "2026-09-21T10:00:00+10:00",
 "summary": "A short paragraph.", "key_points": ["First point.", "Second point."],
 "summary_truncated": false}
```

Those are the four things FR-12's Front-End clause says a result shows — "its title, the
matching passage as a snippet, its department, and its date" — plus the type and
identifier the front end links with, `snippet_ai_generated` (FR-16, D-125; see "The summary as
source material" in the FR-16 section), and since D-139 the document's FR-10 summary (below).
`source_type` is `"document"` or `"meeting"`, from
the same fixed vocabulary the chunks use. Never `file_path` and never `content_hash`,
for the two reasons the document object gives above; a search result is built from the
scoped query's own output and not from the `Document`, `Meeting` or `ContentChunk` row,
so neither column is reachable from it at all.

**`summary`, `key_points` and `summary_truncated` are the document's FR-10 summary (D-139,
21 November 2026).** FR-10: "Each document displays a short summary and a list of key points,
shown beneath the title in search results so users can judge relevance before opening the file."

- **What they hold.** `summary` is a short paragraph, `key_points` a list of strings in the
  model's order, and `summary_truncated` is `true` where the summary covers only part of
  the document, which the interface says: text lay past the first `MAXIMUM_SUMMARY_SECTIONS`
  sections, or a section was cut at `CLASSIFICATION_INPUT_CHARACTERS`. A summary that is not empty is AI
  content, and the interface marks it (NFR-15).
- **A document with no summary, and every meeting, carries `""`, `[]` and `false`.** The keys
  are always present. A meeting's FR-16 summary is not put here: it is reached through
  `snippet_ai_generated`, as before.
- **The summary is read through the same scoped query that admitted the result** (invariant 1).
  It is never looked up by an identifier outside the caller's scope, and no count or flag about
  it exists. A search that would match a document outside the caller's scope returns nothing of
  that document, its summary included.
- **Search does not match on summary text.** A summary is shown, not searched: it is never a
  passage, never embedded and never retrievable. A term that occurs only in a summary finds
  nothing, and is recorded in `SearchLog` as any search that found nothing is.
- **`summary_model` and `summarised_at` are not exposed,** here or in the classification object:
  they record which model wrote the summary and when.

**No route of this endpoint adds a role permission.** A session is the whole
authorisation, exactly as on `GET /api/documents`: what a search may find is decided by
the scope, not by a permission code, and a role that may list the repository may search
it.

**The counts are computed after permission filtering, so a total never discloses
inaccessible content.** `count` is derived from the rows in the group it labels and
`total_count` from the two counts, in `apps/retrieval/search.py`, as properties rather
than stored integers — the serializer reads them and computes nothing. There is
therefore no "showing n of m" anywhere in the reply, and no wider figure exists to be
put there: `CLAUDE.md` §6 invariant 1 forbids disclosing out-of-scope material "by a
result count, a total, or an error message", and a grouped search reply is mostly
counts.

**The same term returns different counts to different roles, and that is by design.**
An Applicant and an Administrator searching one word over one corpus are told different
numbers whenever a matching source is Administrator-only. The Applicant's count is what
the Applicant can see, not what exists, and there is no signal — no count, no total, no
message, no altered wording — that anything was withheld. A test asserts the restricted
title, passage and identifier appear nowhere in the Applicant's rendered body.

**Results are ordered by recency, never by relevance.** Documents newest-uploaded first,
meetings newest-met first, character for character the orderings `GET /api/documents`
and `GET /api/meetings` use, so one corpus does not appear in two orders in one
interface. Nothing on this path embeds, ranks or scores: §7.10 excludes it from the
pseudocode because "it is a filtered read rather than an algorithm", and an order
presented as relevance that was not computed from relevance is precisely what FR-12
rejects on its other path. A result is one item, not one matching chunk, so
`"documents": {"count": 3}` means three documents.

**A title match counts as a match.** A search for the name of a handbook finds the
handbook even where the title appears nowhere in its body. Two visible consequences: a
source that matched only by title carries the opening of its first passage as its
snippet, which does not contain the search term; and a source with no indexed passage at
all — an FR-08 "Insufficient content" document — carries `"snippet": ""`. Both are
honest renderings rather than invented text.

**`department` is `""` for every meeting**, permanently and by decision: schema v1 gives
`Meetings` no department, deriving one from attendees would reintroduce attendance into
a role-scoped path (D-16), and a literal like "Meeting" would put the item's type in the
column that says which part of the organisation it came from. A document may also have a
blank department, so an absent one is already a case the front end renders.

**Every search writes one `SearchLog` row**, including one that found nothing — a term
that returns nothing twice a day is a knowledge gap, which is FR-19's evidence.
`result_count` is the same post-filter total the caller is given, so the record and the
screen cannot disagree. A `400` writes no row at all: a query too short to run was not a
search, and counting it would put noise into that evidence.

**The term is stored exactly as typed, and matched with whitespace collapsed (D-71).**
There is no sanitiser. The term reaches the database only as a bound parameter of an ORM
lookup, and `%` or `_` in a term match those characters rather than acting as wildcards.
The two-character minimum is measured on the term as typed. For matching, every run of
whitespace (spaces, tabs, line breaks) is collapsed to one space in the term and in the
stored text and title alike. So `escalation ladder` finds a passage that wraps as
`escalation⏎ladder`, and each snippet is shown with its whitespace collapsed. One
consequence, stated rather than hidden: a two-character query of whitespace is long enough
and lists everything the caller may already list. That is odd-looking, but every row it can
reach is in scope.

### FR-12 — the answer path, which is also FR-13's turn

One endpoint serves both, because FR-13 says so: "Answer generation and citation
verification follow FR-12 unchanged", and each turn "triggers a fresh retrieval based on
the resolved question rather than reusing the previous turn's passages". A separate
conversational route would be the same call with a conversation attached, and two routes
through generation is two places for the permission scope to be got wrong.

Every code below is FR-12's own except where marked *convention*: its Responses clause
names `200 OK with ... answer and citations`, `200 OK with answered: false where nothing
was sufficiently relevant or no statement survived verification`, `400` for an invalid
query and `503 Service Unavailable where the AI service cannot be reached after retries`.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/ask` | session | `200` the answer: verified statements, each with its `chunk_id`, and the sources consulted; also `200` with `answered: false`, the fixed no-answer message and any partially related items found | `400 {"question": ["..."]}` no question was sent, or its length is outside `MINIMUM_QUESTION_LENGTH`–`MAXIMUM_QUESTION_LENGTH`; `400 {"conversation_id": ["..."]}` the id is not a UUID; `401`; `404` (*convention*) a well-formed `conversation_id` that is not this caller's; `503` the AI service could not be reached after `MAXIMUM_GENERATION_ATTEMPTS`, or refused the request (D-118); `429` past `ASK_THROTTLE_RATE`, with DRF's body and `Retry-After`; `429 {"detail": "...", "code": "ask_in_flight"}` while this user's previous question is still being answered (D-79) |

The request:

```json
{"question": "How much annual leave do I get?", "conversation_id": "uuid"}
```

`conversation_id` is optional. Omitted, the question is a one-off and its `QueryLog.conversation`
stays NULL, which is that column's documented meaning (D-12). Present, the question is a
turn of that thread and the prior questions of it are composed into the retrieval and the
prompt (D-42).

The reply, answered:

```json
{"answered": true, "message": null, "result_count": 2,
 "statements": [{"position": 1, "text": "Staff accrue twenty days a year.",
                 "chunk_id": "uuid"}],
 "sources": [{"source_type": "document", "source_id": "uuid",
              "title": "Leave Policy 2026", "date": "2026-09-21T10:00:00+10:00",
              "passages": [{"chunk_id": "uuid", "text": "Staff may take annual leave...",
                            "ai_generated": false}]}],
 "partial_matches": [],
 "conversation": {"conversation_id": "uuid", "title": "Leave policy questions",
                  "last_updated_at": "2026-09-24T09:26:00+10:00"}}
```

The reply, not answered:

```json
{"answered": false,
 "message": "This question cannot be answered from the available documents, calls and interviews.",
 "result_count": 0, "statements": [], "sources": [],
 "partial_matches": [{"source_type": "document", "source_id": "uuid",
                      "title": "Parental leave guidance",
                      "date": "2026-07-14T11:30:00+10:00"}],
 "conversation": null}
```

`message` is `NO_ANSWER_MESSAGE` (`apps/core/constants.py`), fixed text defined once (D-27). Its
words are CallReady's since S7-1e (C-17, in the repository root's `docs/decisions/`), which replaced
D-27's wording and kept its rule.

**The key set is the same on every exit**, so the two shapes above are one shape with
different contents. That is one branch in the front end rather than two response formats,
and it is what makes the paragraph below true without the serializer arranging anything.

**`result_count` is the number of passages supplied to generation**, counted after the scope, the
threshold and the context budget: the passages the answer could cite and the Sources panel shows,
never a count of what exists. It is 0 on both no-answer paths (below).

**The two no-answer paths are one reply, byte for byte.** Section 7.10 returns
`response(200, answered = FALSE, message = NO_ANSWER_MESSAGE)` from step 6 — nothing
cleared `RELEVANCE_THRESHOLD`, so generation was never called — and identically from step
10, where passages were supplied and no statement survived verification. A caller must not
be able to tell which happened: the second discloses that material exists which could not
be cited, which is the disclosure `CLAUDE.md` §6 invariant 1 forbids and the one a user
would act on ("there *is* something there, keep asking"). **`no_answer_reason` and
`rejected_count` are therefore record-only and no response body carries either**, on this
route or on the conversation read below. They live in `QueryLog`, for the team reading the
log, and invariant 7 is what they are for. A test asserts both are absent from the raw
rendered body, and that the two paths' bodies compare equal while their rows carry
different reasons.

**A no-answer reply carries `result_count` 0 and no sources**, on both paths. On path B
passages genuinely were supplied to generation, so a non-zero count would be the more
literal report of what happened, and it is still wrong: any other value would make the
count the field that leaks which path was taken. The identifiers of what was supplied are
in `QueryLog.retrieved_chunk_ids`, which is the traceability record and is not part of any
reply.

**`partial_matches` is FR-12's "partially related items", and it is present on every
reply.** The clause is one sentence of the Front-End section: "Where no sufficiently
relevant content is retrieved, the interface states plainly that it cannot answer from the
available knowledge base and does not present a speculative answer. Any partially related
items found are offered, clearly labelled as partial matches." Each entry carries exactly
four sub-fields — the same four shapes a search result and a Sources panel entry use:

```json
{"source_type": "document", "source_id": "uuid", "title": "Parental leave guidance",
 "date": "2026-07-14T11:30:00+10:00"}
```

`source_type` is `"document"` or `"meeting"` from the same fixed vocabulary; `date` is the
source's own date, `uploaded_at` or `meeting_date`, rendered by the same field the listing
endpoints use.

- **Derived from the ranked, permission-scoped candidates, irrespective of the
  threshold, above a lower floor of its own.** It is taken from the output of ranking
  *before* the relevance threshold is applied, so an item that came close is offered whether
  or not it cleared the threshold, provided its best passage reaches the partial-match floor of
  the question's embedding model (`partial_match_floor` in `apps/retrieval/partial_matches.py`,
  D-56's floor). **Since D-120 the threshold and the floor are per embedding model.** For
  `voyage-4`, the default provider's model since D-122, they are 0.2687 and 0.2468, and D-56 is
  narrowed there. For EmbeddingGemma, and any model not listed, they are `RELEVANCE_THRESHOLD`,
  0.30, and `PARTIAL_MATCH_FLOOR`, 0.0, which is no floor, and there D-56 stays open: at the 0.30
  threshold kept in step 7, the margin rule could not set one. Any floor is below the threshold,
  so every item a path-B reply admitted is offered, and a path-A reply offers only items in the
  band between the two. With a floor above zero, as on `voyage-4`, a question nothing in the
  caller's scope comes near is offered `[]`, which says path A ran; with none, `[]` means the
  scope held nothing rankable. A non-empty list is consistent with either path. The
  scope is not in question and is not applied twice: the candidate set was restricted in the
  query before it was ranked (invariant 1), so every item named is one the asking role may
  read, and a second filter here could only disagree with the first. A test asserts that an
  Administrator-only document nearer the question than anything an Applicant may read appears
  nowhere in the Applicant's rendered body, and that the same document *is* offered to an
  Administrator asking the same question — the weakest way to pass the first assertion would
  be a field that is empty for everybody.
- **Identical on both no-answer paths, by design.** It is derived once, from the
  pre-threshold ranked list, above the point where path A returns, and both no-answer
  replies are built from that one value. A list derived from anything that differs between
  the paths — the admitted set, the passages supplied to generation, the statements
  verification rejected, or a count of any of them — would hand a caller the distinction the
  paragraphs above keep in `QueryLog`: that material existed which could not be cited. A
  test asserts the two rendered bodies compare equal with the list non-empty on both.
- **No passage text, and no score.** There is no `snippet`, no `text` and no `passages` key,
  and the objects behind the field have no attribute for any of them. A fragment of source
  text sitting under a message that has just said the question cannot be answered reads as a
  partial answer — an uncited factual statement in all but name, which is invariant 6
  arriving by a side door, and FR-12's own "does not present a speculative answer" in the
  sentence before. A title, a type and a date are an offer to go and read something, which
  is what the clause asks for. A score is withheld for the reason it is withheld everywhere
  else in this API: it would invite the reader to treat the nearest item as the answer.
- **One entry per source, capped, in rank order.** A document with five near-miss passages
  is one item, because a list whose length counts chunks misdescribes the corpus — the rule
  `GET /api/search` already follows. The cap is `MAXIMUM_PARTIAL_MATCHES` in
  `apps/retrieval/partial_matches.py` (5): `TOP_K` is 25, and twenty-five items under a
  notice saying the question cannot be answered stop reading as "you might look at these"
  and start reading as the result set the notice has just denied.
- **Present on every exit, and empty on an answered reply.** The key set does not vary
  between outcomes — `message` is present and null on an answered reply for the same reason
  — so one client branch renders both. An answered reply carries `[]`: the clause is about
  the no-answer state, that reply already lists every item consulted with its date, and a
  second list of items that did *not* make it into the answer, beside statements citing the
  ones that did, would present unadmitted material as though it supported the answer. It is
  also `[]`, rather than absent, where the caller's scope holds nothing rankable at all.
- **A stored turn carries none.** The conversation detail route returns no
  `partial_matches` for a past turn: nothing records what a turn's ranking found, and the
  field would have to be invented to be filled. It does return `sources` since D-78, because
  `retrieved_chunk_ids` records what was supplied to generation; nothing records the
  candidates that fell below the threshold.

This replaced a front-end heuristic. Until Stage 4 item 10a the screen built this list
itself, from `GET /api/search` on one word plucked out of the question, because the search
endpoint matches a term as a single substring and a whole question matches nothing. Those
were keyword hits rather than near misses, and each no-answer cost an extra request and an
extra `SearchLog` row. Both are gone.

**Every statement carries its `chunk_id`, and there is no field for one that does not.**
Invariant 6: there is no interface state that shows an uncited factual statement. A
statement whose citation was absent, unrecognised or fabricated is removed by
`verifyCitations` before the pipeline returns, and `RetrievalOutcome` carries no list of
rejected statements for a serializer to reach — so the guarantee is that the text is
unreachable rather than that no view chose to render it. `position` starts at 1 and is the
same number stored on that statement's `AnswerCitation` row, so FR-12's "numbered inline
citations" and the traceability record cannot disagree. No prose is composed server-side:
the statements arrive as a list and the interface places the markers, because a single
string with "[1]" spliced into it cannot be re-checked against anything afterwards.

**`sources` is every item CONSULTED, not only every item cited.** FR-12: "a Sources panel
lists every item consulted with its date, allowing the user to judge how current the
underlying material is", which is section 7.10 step 11's
`resolveSourceDetails(suppliedPassageIds)`. A panel listing only the items a surviving
statement happened to cite would misdescribe what the answer was drawn from. An item whose
own source row the caller's role may not read is omitted from `sources` and from
`partial_matches`, even where its chunk was admitted (D-53: fail closed). The visibility
cascade keeps the two in agreement on every shipped write path, so this changes no reply
in normal use. The shape is unchanged. Each entry
carries the passages of that item that were supplied, because FR-12 also requires that
"each citation expands to display the source passage and links to the source document or
meeting" and no endpoint in this API returns a chunk — so the passage travels with the
answer built from it. `date` is the source's own date, `uploaded_at` for a document and
`meeting_date` for a meeting, rendered by the same field `GET /api/documents` and
`GET /api/meetings` use, so one row never appears with two date strings in one interface.
FR-12's "links to the source document or meeting" is `GET /api/meetings/{id}` for a meeting
and `GET /api/documents/{id}` for a document — the second added at Stage 4 item 10b (D-46),
before which a document citation could only be pointed at the repository list.
**No similarity score is exposed**: it is a tuning signal for the team, and an interface
showing it would present relevance as a fact about the answer. Since FR-16 each passage also
carries `ai_generated`, `true` for a passage of a meeting's AI-generated summary (D-125; see "The
summary as source material" in the FR-16 section), and a reopened turn's passages carry it too.

**A `conversation_id` that is not the caller's is `404`, never `403`.** This is the one
status code on this route that the FR does not name, and it is load-bearing rather than
tidy. A 403 confirms that the id names a real thread, which is the disclosure invariant 1
forbids and the rule `GET /api/meetings/{id}` already follows. It also has a second job: the
conversation history read is filtered by conversation **and** user, so passing a foreign
thread would yield no history rather than someone else's questions — but the turn's
`QueryLog` row would still be written against that thread, and would then surface in its
owner's reopened thread as a turn that is not theirs. The row is fetched with the user as a
predicate and anything else is 404; a test asserts that no `QueryLog` row was written.

**The length rule is the pipeline's, and the request serializer does not restate it.**
`MINIMUM_QUESTION_LENGTH` and `MAXIMUM_QUESTION_LENGTH` are checked in
`apps/retrieval/pipeline.py`, which raises, and the view maps the exception — the same
arrangement the keyword search uses for its minimum term length (D-41), so there is one
definition of "too short" and the two cannot drift. Both bounds are inclusive. The question
travels character for character, with no trimming and no sanitiser, and `QueryLog.question`
stores it as asked.

**One sequence is neutralised on the way into the prompt, and only there (D-45).** A
question containing the prompt's own passage label, `[chunk_id: <uuid>]`, would inject a
pseudo-passage into the asker's own prompt, so those square brackets become round ones
before the question reaches generation — every other character is untouched, and nothing is
trimmed. It is a targeted transformation of one known sequence and not a sanitiser; D-45
says at length why a general sanitiser is the wrong instrument here. It changes nothing a
caller can observe: the reply is unaffected, and `QueryLog.question` still holds the
question as asked, delimiter included, because the record is evidence of what was typed.

**`503` is NFR-19's**, which requires "a 503 Service Unavailable response with an
informative notice, rather than crashing or hanging indefinitely". It is reached after
`MAXIMUM_GENERATION_ATTEMPTS` — one initial call and two retries — or when embedding the
question fails: after `MAXIMUM_EMBED_ATTEMPTS` for an outage, and at once for a reply that cannot
be used as a query vector. Since D-118 a provider's `429` counts as one of those failed attempts,
and any other `4xx`, an exhausted credit included, ends the attempts at once with the same `503`.
The cause is logged, never put in the reply. **An outage is never converted into a no-answer**:
"the system could not ask" and "the corpus has no answer" are different events and
invariant 7's signal depends on them staying apart. No `QueryLog` row is written, as 7.10
returns its 503 without calling `recordQuery`, so the notice says the question was not
recorded and can safely be asked again.

**A question outside the caller's scope cannot reach the reply, the log or the provider.**
The candidate set is restricted in the query, before ranking (invariant 1), and there is a
test asserting that an Administrator-only passage nearer the question than any visible one
appears nowhere in an Applicant's rendered body, moves their `result_count` by nothing, and
was never put in front of the AI service.

### FR-13 — conversations

FR-13's Database clause is `Conversations (Create, Read, Update)`, and its Front-End clause
needs three things of them: previous conversations listed, a conversation reopened with its
thread, and the active thread cleared to begin a new topic — which is starting a new
conversation, not deleting one. FR-13 enumerates only `200 OK with the answer and updated
conversation state`, which describes the turn rather than the thread, so every code below
is *convention* and follows the rest of this contract.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/conversations` | session | `200 [conversation object, ...]`, newest activity first, the caller's own only, and only threads with at least one turn (D-80) | `401` |
| POST | `/api/conversations` | session | `201` conversation object | `400` a title over 255 characters; `401`; `429` past the create rate (D-79, D-80) |
| GET | `/api/conversations/{id}` | session | `200` conversation object **with** `turns` | `401`; `404` no such thread, or one that is not the caller's |

The conversation object, which is also the `conversation` field of an `/api/ask` reply:

```json
{"conversation_id": "uuid", "title": "Leave policy questions",
 "last_updated_at": "2026-09-24T09:26:00+10:00"}
```

Never `user`: every thread a caller can reach is their own, so the field would only echo
the requester back to themselves and would invite a client to send one.

The thread, on the detail route:

```json
{"conversation_id": "uuid", "title": "How do I request annual leave?",
 "last_updated_at": "2026-09-24T09:26:00+10:00",
 "turns": [{"question": "How do I request annual leave?", "answered": true,
            "asked_at": "2026-09-24T09:25:00+10:00", "message": null,
            "statements": [{"position": 1, "text": "Your manager approves it.",
                            "chunk_id": "uuid-1"}],
            "sources": [{"source_type": "document", "source_id": "uuid",
                         "title": "Leave policy", "date": "2026-08-01T10:00:00+10:00",
                         "passages": [{"chunk_id": "uuid-1", "text": "...", "ai_generated": false},
                                      {"chunk_id": "uuid-2", "text": "...", "ai_generated": false}]}]}]}
```

Turns are chronological and each answered turn's statements are in the order they were
numbered in, so a reopened thread reads as it did when it was live. An unanswered turn
carries `answered: false`, the same fixed `message` the live reply carried, and no
statements. **A turn carries no `no_answer_reason`, no `rejected_count` and no
`retrieved_chunk_ids`**. The first two are left out for the reason the answer path gives: a
thread read is a second route past them. The third is not a field either, but an answered
turn's `sources` is built from it (D-78). On an answered turn it is exactly the list the live
Sources panel was built from (D-44), so the reader was shown it. On a turn stored as unanswered
it is never read, because `answered` plus its length tells the two no-answer paths apart.

**`sources` (D-78)** has the live reply's shape (D-44): every item consulted, in rank order, with
its passages. It is rebuilt on every read from one `scoped_chunks` query over the whole thread.
A consulted item that is now outside the reader's scope, deleted or re-indexed is absent, with
no count and no marker. Passage text is read from the chunk itself, and nothing stores a copy
(D-67), so deleted material is not surfaced again. Every passage a statement cites is in the
same list, unless D-53's fail-closed read dropped its source, which leaves that citation with
nothing to expand to, as on the live reply. A turn that does not render as answered, in the second or third state below, carries
`sources: []`. A turn carries no `partial_matches`, because nothing records them.

**One turn in three states, and a seventh key on exactly one of them** (Stage 4 item 1c;
`sources` since D-78):

| State | `answered` | `message` | `sources` | `provenance_removed` |
|---|---|---|---|---|
| answered, and still readable by this reader | `true` | `null` | the consulted items still readable | absent |
| never answered, **or** answered and re-scoped away from this reader | `false` | `NO_ANSWER_MESSAGE` | `[]` | absent |
| answered, and none of its citation rows still points at an existing chunk | `false` | `PROVENANCE_REMOVED_MESSAGE` | `[]` | `true` |

The second row is two states in one rendering **on purpose**: a turn whose statements were
drawn from material the reader's current role may no longer see is byte-for-byte a turn that
was never answered, because a notice that something was removed is itself a disclosure that
material exists which this role may not read (invariant 1). `provenance_removed` is therefore
**absent unless it is true** — a key present and false on a re-scoped turn would be a new
place for that notice to grow.

The third state is not a permission state at all and says nothing about one.
`POST /api/documents/{id}/reprocess`, `manage.py reindex` and FR-15's deletion when it lands
**each** delete a source's chunks. Since D-67 `AnswerCitation.chunk` is `on_delete=SET_NULL`,
so every citation of the deleted chunks survives as a record with `chunk_id` NULL and
`chunk_uuid` naming what it cited, for FR-12's traceability clause. **A citation whose chunk
is NULL is removed for every reader**: its statement and identifier never appear in a body,
and it does not count as a row when the state is decided. A turn none of whose rows still
points at an existing chunk is this third state, which is what a turn whose rows had been
destroyed was until D-67, when the foreign key cascaded (D-12). A turn with a NULL-chunk row
beside a row whose chunk exists but is out of the reader's scope is the **second** state,
silent, decided by the row whose chunk exists. A re-index and a successful reprocess write new chunks
with fresh identifiers, so the passage still exists word for word under a new id; **a
reprocess that fails leaves none at all**, because it deletes the chunks before running the
pipeline and a decided failure commits, and FR-15's deletion removes the material for good. The turn carries no statements
(invariant 6) and its own message, because `NO_ANSWER_MESSAGE` would tell the reader their
question cannot be answered from the available documents, calls and interviews, which asserts a corpus state that is false on a failed
reprocess and on FR-15's deletion. Its own message promises nothing about the corpus for that
reason. **No count of what was lost**, in either state. The response shape did not change
with D-67: no field carries `chunk_uuid`, and no passage text is stored to return. Since D-78 a
turn carries passage text, read from the chunk itself, and a citation whose chunk is NULL has
none to read.

**Where a title comes from (D-43).** `Conversations.title` is a non-blank column and FR-13's
interface never asks the user to name a topic before typing — it clears the thread and lets
them start. So `title` is **optional on create**: supplied, it is used as sent; omitted or
blank, the thread is created as "New conversation" and **the first turn through
`POST /api/ask` replaces that with that turn's question**, truncated to the column width.
That replacement is the `Update` in FR-13's CRUD, alongside the `last_updated_at` the
pipeline touches on every turn. Both conditions are required for the rename — the
placeholder still standing and no turn logged yet — so a title the user chose is never
overwritten and a thread in use is never renamed under them. What keeps the list legible is
therefore the question itself, which is what the user would have typed as a name anyway.
Since D-80 a thread with no turn is not listed, so the list shows the placeholder only on a
thread whose first question was nothing but whitespace, which leaves nothing to name it with.

**There is no rename route and no delete route.** FR-13's CRUD has no Delete, and its
interface has no rename control, so the two server-side updates above are the whole of
`Update`; `DELETE` on either path is `405`. Clearing the active thread is `POST
/api/conversations`, and the old thread's `QueryLog` rows are FR-19 evidence that survives
deletion on purpose (D-12) — deleting the thread would remove only the part a user could
still read. If a rename is wanted later it is one `PATCH` on an existing route rather than a
new resource.

**Every conversation route is scoped to `request.user`, and someone else's id is `404`**,
for the same reason `POST /api/ask` answers 404: a caller must not be able to enumerate the
existence of another user's threads one request at a time. The list is filtered by user
rather than filtered after reading, so no count or ordering can reflect a thread that is
not the caller's.

**The permission scope is re-resolved on every turn, never cached from the first.** That is
FR-13's Validation clause — "so that a follow-up cannot inherit access the user no longer
holds" — and it is structural rather than remembered: `answer_question` reads the role from
the user row on each call and the conversation carries no scope for a follow-up to inherit.
A test demotes and promotes across two turns of one thread, on one session cookie with no
re-login, and asserts the second turn's answer changed with the role.

## Stage 5 — FR-14, FR-15

### FR-14 — dashboard

One endpoint aggregates every panel, in one request (FR-14's Server-End clause). Decisions:
D-68 (recent questions), D-69 (KnowledgeGaps deferred, closed by D-107 on 9 November 2026), D-70
(filters and totals), D-65 (how the query parameters are read), D-66 (what "scoped to the caller's
role" means).

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/dashboard?date_from=&date_to=&department=` | session | `200` the summary object below, including when every list is empty and every count is 0 | `400 {"<parameter>": ["..."]}` a date that is not `YYYY-MM-DD`, `date_from` later than `date_to` (keyed on `date_to`), or a department that is not a string up to 255 characters, or that carries a NUL byte (*convention*: FR-14 lists no 400; D-65); `401` no valid session |

All three parameters are optional, and an empty value for any of them (`date_from=`, `date_to=`, `department=`) is the same as leaving it out. `department` is trimmed of surrounding spaces first, so a department of spaces only is empty too.

```json
{
  "filters": {"date_from": "2026-09-01", "date_to": "2026-09-30", "department": "Finance"},
  "departments": ["Finance", "Human Resources", "Operations"],
  "indexed_totals": {"documents": 4, "meetings": 2, "total": 6},
  "recent_documents": [document object, ...],
  "recent_meetings": [meeting object without transcript_text, ...],
  "recent_questions": [
    {"question": "How is annual leave accrued?", "asked_at": "2026-09-14T10:02:11+10:00",
     "conversation_id": "uuid or null"}
  ]
}
```

- **`filters`** echoes the filters the server applied, after validation, with `null` for any
  not applied. The screen shows the active range from it (D-70).
- **`departments`** lists the distinct non-blank `department` values of the documents in the
  caller's scope, sorted, and is not narrowed by the active filters. It never lists a
  department found only on documents the caller cannot see (invariant 1).
- **`indexed_totals`** counts documents with status `Indexed` and meetings with status
  `Indexed`, in scope and after the filters, and `total` is their sum. `ContentChunks` is not
  read (D-70).
- **`recent_documents`** holds up to `DASHBOARD_RECENT_ITEMS` (5) documents in scope, newest
  `uploaded_at` first, in any status. They are the same document object `GET /api/documents`
  returns.
- **`recent_meetings`** holds up to 5 meetings in scope, newest `meeting_date` first. They are
  the same object `GET /api/meetings` returns.
- **`recent_questions`** holds up to 5 of the **caller's own** `QueryLog` rows, newest
  `answered_at` first: the question as asked, when, and its conversation if any. There is no
  answer text, no `answered` flag and no reason field (D-68).
- **`knowledge_gaps`** is present **only** for a caller whose role holds
  `review_knowledge_gaps`, and absent from every other payload, so an Applicant's dashboard has
  exactly the six keys above. Its shape is under FR-19 below (D-107).

**What each filter narrows (D-70):**

| | `date_from` / `date_to` (inclusive) | `department` |
|---|---|---|
| `recent_documents`, `indexed_totals.documents` | `uploaded_at`, by its Melbourne date | yes |
| `recent_meetings`, `indexed_totals.meetings` | `meeting_date` | **no** |
| `recent_questions` | `answered_at`, by its Melbourne date | **no** |

**No count discloses anything out of scope.** Every number and list is computed over the rows
`scoped_documents` and `scoped_meetings` return, or over the caller's own `QueryLog` rows, and
never over a wider set filtered afterwards (FR-14's "counts are computed after permission
filtering"; invariant 1). A `department` the caller cannot see and one that does not exist
return the identical payload apart from `filters.department`, which echoes the value sent: the
value is validated for shape and never looked up (D-65).

### FR-15 — document repository

The repository screen reads `GET /api/documents/browse`. `GET /api/documents` is unchanged: it
stays as FR-08's contracted list, although after Stage 5 item 2 no screen calls it (D-72's
dated note). Both routes build their documents through one scoped query function (D-72). Decisions: D-72 (browse), D-73 (deletion and the detail fields), D-74 (the
demonstration tags), D-65 (how parameters are read), D-66 (what scope means), D-63 (extracted
content), D-75 (the download, Stage 5 item 2a).

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/documents/browse?q=&status=&department=&project=&process=&topic=&sort=` | session | `200` the browse object below; also `200` when no filter is set and nothing is in scope | `204` no body: at least one filter is set and no document in the caller's scope matches (FR-15); `400 {"<parameter>": ["..."]}` a `status` or `sort` outside its vocabulary (since S3-2c with the message "Not one of the allowed values.", which repeats nothing), a NUL byte, or a value over 255 characters (*convention*, D-65); `401` |
| GET | `/api/documents/{id}` | session | `200` the document object **with** `extracted_text`, `tags` and `can_delete` (below), and since FR-10 `classification`, `tag_details` and `tag_options` | `401`; `404` no such document, or one outside the caller's scope |
| GET | `/api/documents/{id}/download` | session | `200` the stored original as an attachment (below) | `401`; `404` no such document, one outside the caller's scope, or one whose original is not stored or is missing from disk or outside the media folder, with the **same body** in every case |
| DELETE | `/api/documents/{id}` | session + `manage_documents`, or since CallReady's C-19 `delete_own_documents` on a document the caller uploaded | `204` no body. The document, its extracted content, its classification (since FR-10, and since D-139 with its summary), its chunks and its tag links are deleted in one transaction; the stored file is removed when that transaction commits (*convention*: FR-15 names no success code for a delete) | `401`, also for a CallReady device token, which this route does not accept (C-02); `404` no such document, or one outside the caller's scope, checked **before** the permission, with the **same body** for both, the caller's own upload outside their scope included; since C-19 also, for a caller the permission allows, a document deleted by another request, or narrowed out of the caller's scope by a link, after the lookup and before the route locks it; `403 {"detail": "Your role does not hold the 'manage_documents' permission."}` the document is in scope and the caller may not delete it: the role lacks `manage_documents`, and either lacks `delete_own_documents` or the caller did not upload the document. Given at once, before the route locks the document, unless the role's permissions change in between, when the check under the lock gives it (C-19) |

**Parameters.** All are optional, and an empty value is the same as leaving it out. A value is
trimmed of surrounding spaces first.

| Parameter | Meaning |
|---|---|
| `q` | Text filter: the title contains it, case-insensitively, with runs of whitespace collapsed on both sides (D-71) |
| `status` | One of the document statuses in `docs/schema-v1.md` §3 |
| `department` | Exact match on the document's `department` column (D-72) |
| `project`, `process`, `topic` | A tag name in that dimension, matched after the same normalisation `Tags` applies: lower case, single spaces |
| `sort` | `title`, `file_type`, `uploaded_by`, `uploaded_at` or `status`, each optionally prefixed `-` for descending. The default is `-uploaded_at`, newest first, and the primary key breaks ties. `title` sorts case-insensitively, `uploaded_by` by the uploader's address (the value the document object carries), and `status` alphabetically |

`q`, `status`, `department`, `project`, `process` and `topic` are filters, and they combine with
AND. `sort` is not a filter: it never causes a 204.

```json
{
  "filters": {"q": null, "status": null, "department": "Finance", "project": null,
              "process": "purchasing", "topic": null, "sort": "-uploaded_at"},
  "facets": {
    "department": [{"value": "Finance", "count": 3}, {"value": "Operations", "count": 1}],
    "project":    [{"value": "supplier review", "count": 3}],
    "process":    [{"value": "purchasing", "count": 3}],
    "topic":      [{"value": "finance", "count": 3}]
  },
  "documents": [document object, ...]
}
```

- **`filters`** echoes what the server applied after validation, with `null` for any filter not
  applied. `sort` is always present. Tag names are echoed normalised; `q` is echoed trimmed and
  otherwise as sent, because collapsing its whitespace is part of the match, not of the value.
- **`facets`** gives, for each dimension, the values found on documents in the caller's scope
  that match **every active filter except that dimension's own**, each with its count (the number
  of those documents carrying the value), sorted by value, with zero counts omitted (D-72). The values are read from the scoped documents and their
  tag links, never from the `Tags` table, so a value used only on documents the caller cannot see
  is never offered.
- **`documents`** is the document object `GET /api/documents` returns, filtered and sorted, with
  no paging.

**The detail object adds three fields** to the document object (D-63, D-73), and since FR-10 three
more, `classification`, `tag_details` and `tag_options` (NIT3004 — FR-10, below):

```json
{
  "...document object...": "...",
  "extracted_text": "Employees may request annual leave...",
  "tags": {"project": ["policy refresh"], "process": [], "topic": ["people"]},
  "can_delete": false,
  "classification": null,
  "tag_details": [tag_details entry, ...],
  "tag_options": {"Project": [...], "Process": [...], "Topic": [...]}
}
```

- **`extracted_text`** is `ExtractedContent.extracted_text`, read through the same scoped lookup,
  never reassembled from chunks. It is `null` when the document has no `ExtractedContent` row,
  for example "Extraction failed" or "Insufficient content". The client keys its empty state on
  `null`, not on the status. It is plain text and is rendered as text, never as HTML.
- **`tags`** lists the document's applied tag names in each of the three tag dimensions, sorted,
  each once, with every dimension present. Since FR-10 a provisional link, held for confirmation,
  and a link a person removed are not tags: neither is here, a facet value or a filter hit (D-105
  and its dated note of 10 November 2026, night; see "FR-15's reads and provisional links" and
  "Removed links" in NIT3004 — FR-10). Department is the `department` field (D-72).
- **`can_delete`** says whether the caller may delete the document: the role holds
  `manage_documents`, or, since CallReady's C-19, it holds `delete_own_documents` and the caller
  uploaded the document (`uploaded_by`). It is the `DELETE`'s own check, one function for both. It
  is a hint for showing the delete control. The server checks again on every `DELETE` whatever the
  screen did (invariant 4).

> **CallReady, 5 December 2026 (C-19, S3-0d): an uploader may delete their own document.**
> `delete_own_documents`, seeded by `applications 0005`, is held by Applicant and Administrator.
> `DELETE /api/documents/{id}` and `can_delete` allow a caller whose role holds `manage_documents`,
> as before, or holds `delete_own_documents` and uploaded the document. So an Applicant deletes their
> own upload, and gets the `403` on a document another user uploaded, another Applicant or the
> Administrator, though they read it.
>
> - **The scope still comes first.** The uploader is read only from the row the caller's scope
>   returned. An uploader whose own document has been narrowed away from them gets the `404` an
>   unknown id gets, byte for byte.
> - **A refusal is given at once; the decision to allow is made under the document's row lock.**
>   The check is made first on the row the scoped lookup returned, and the `403` is given there,
>   before any lock, so a refused request never waits for a row another transaction holds. A caller
>   the check allows then takes the row's lock, reading the row again through the scope, and the
>   same check is made on it. A link that narrows the document at the same moment either goes first,
>   and the delete is then the `404` if the document has left the caller's scope, or waits for the
>   delete. A document deleted by a concurrent request is the `404` too, where it was the `204` until
>   this change. Under the lock the check refuses only if the role's permissions changed in between.
> - **The `403`'s body is unchanged.** It names `manage_documents`, which every caller refused
>   lacks.
> - **`GET /api/roles` lists the new code** in both roles' `permissions`, sorted by name with the
>   rest: the Applicant's are `contribute_content`, `delete_own_documents` and
>   `view_knowledge_map`.
> - **Nothing else gains the right.** `delete_own_documents` does not satisfy the narrowing check on
>   the CR-02 link routes, which still needs `manage_documents` (C-15). It gives no tag permission and
>   does not delete meetings, which still need `manage_meetings`. Linking a document does not make
>   the linker its uploader. The route still takes a session and no device token.
> - **Deleting a linked document removes its links** and the application keeps its status, so an
>   Applicant can now empty their own application's record of what was sent (C-14's ruling 3). The
>   links go on every application, another owner's included, where that owner linked the uploader's
>   document.

**After a delete,** a phrase that was in the document is found by neither `GET /api/search` nor
`POST /api/ask`, because its chunks are gone (FR-15: "so that deleted material cannot
subsequently be surfaced through search"). Answers that cited it keep their `QueryLog` and
`AnswerCitation` rows, with the citation's chunk null (D-67), and a reopened turn renders them as
D-67 describes.

**The download** (D-75) returns the stored original's bytes, not JSON, for a document in any
status. The client links to this route, never to a `/media/` path, which nothing serves.

- **`Content-Type`** comes from the format the file's signature proved at upload, never from its
  name: `application/pdf`; `application/vnd.openxmlformats-officedocument.wordprocessingml.document`;
  `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`; or
  `text/plain; charset=utf-8`. The response also carries `X-Content-Type-Options: nosniff`.
- **`Content-Disposition`** is `attachment` with the stored original filename, its last extension
  corrected to the signature's. The comparison ignores case, and an extension is added when there
  is none.

  | Uploaded as | Proven format | Downloads as |
  |---|---|---|
  | `Report.PDF` | pdf | `Report.PDF` |
  | `Q3_budget.vbs` | txt | `Q3_budget.txt` |
  | `invoice.html` | txt | `invoice.txt` |
  | `report.pdf.exe` | txt | `report.pdf.txt` |
  | `minutes` | docx | `minutes.docx` |
- **A 404 body** is `{"detail": "No Document matches the given query."}` for an unknown id, an id
  outside the caller's scope and a document with no file alike. A missing file is logged on the
  server and not described to the client.
- **`Accept` is not consulted** on this route, so it never answers 406. Every other route
  negotiates as usual and answers 406 to an `Accept` that excludes JSON; here that would refuse
  `Accept: application/pdf` before the view ran. The route's 401 and 404 are JSON whatever the
  client asked for. Since S3-2c (6 December 2026) an `Accept` that cannot be read, or that is
  longer than 2,048 characters, gets `config/wsgi.py`'s `400` before the route runs, as on every
  path (the note at the top of this file).

### Meeting deletion (D-99)

**Not in the proposal.** FR-09 gives Meetings Create, Read and Update status only, and FR-15's
permissioned deletion covers documents. The lead asked for meeting deletion on 7 November 2026.
It mirrors the document delete (D-73) clause for clause, under a permission of its own,
`manage_meetings`, seeded by accounts 0006 and held by Administrator only. `manage_documents` does
not grant it, and it does not grant `manage_documents`. Nor does CallReady's `delete_own_documents`
(C-19), which is about a document's uploader: a meeting has no uploader's right.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/meetings/{id}` | session | `200` the meeting object **with** `transcript_text` and `can_delete` (below), and since D-137 `attendee_people` (see "Profile pictures" at the end of this file) | `401`; `404` no such meeting, or one outside the caller's scope |
| DELETE | `/api/meetings/{id}` | session + `manage_meetings` | `204` no body. The meeting, its attendees, its chunks and its tag links, and since FR-16 its summaries and action items, are deleted in one transaction (*convention*: the document delete's code) | `401`; `404` no such meeting, or one outside the caller's scope, checked **before** the permission, with the **same body** for both; `403` the meeting is in scope and the role lacks `manage_meetings` |

```json
{
  "...meeting object with transcript_text...": "...",
  "can_delete": false
}
```

- **`can_delete`** says whether the caller's role holds `manage_meetings`. It is a hint for showing
  the delete control. The server checks the permission on every `DELETE` whatever the screen did
  (invariant 4). Only the detail carries it: `GET /api/meetings`, `POST /api/meetings` and the
  dashboard's `recent_meetings` return the meeting object without it.
- **There is no file to remove.** A transcript uploaded as a file is read for its text and not
  stored, so unlike the document delete nothing waits for the commit.
- **After a delete,** the meeting is gone from `GET /api/meetings`, the detail and the dashboard,
  and a question only it answered takes no-answer path A from `POST /api/ask`, because its chunks
  are gone. Answers that cited it keep their `QueryLog` and `AnswerCitation` rows, with the
  citation's chunk null (D-67), and a reopened turn renders them as D-67 describes. The users who
  attended are not touched.

## Stage 5 item 5 — throttles, the in-flight ask and empty threads

**Rate limits (D-79)** are per user, through DRF's `ScopedRateThrottle`. Each rate is a constant in
`apps/core/constants.py`.

| Scope | Routes | Rate |
|---|---|---|
| `auth` | `POST /api/auth/register`, `POST /api/auth/login`, per client address (D-26), since D-137 `POST /api/auth/password-reset` and `POST /api/auth/password-reset/confirm`, and since CallReady's S2-4 `POST /api/auth/device-token`, one budget per address across all five | 20/min |
| `ask` | `POST /api/ask` | 10/min |
| `ingestion` | `POST /api/documents`, `POST /api/meetings`, `POST /api/documents/{id}/reprocess`, since FR-10 `POST /api/documents/{id}/classify` (D-105), and since FR-16 `POST /api/meetings/{id}/summary` (D-125), one shared budget | 60/hour |
| `conversation_create` | `POST /api/conversations` | 10/min, its own budget |
| `search` | `GET /api/search`, since D-79's note of 10 November 2026 | 30/min |
| `knowledge_map` | `GET /api/knowledge-map` and `GET /api/knowledge-map/evidence`, one budget for the map's two views, since 17 November 2026 (D-138) | 30/min |
| `tagging` | `POST /api/documents/{id}/tags`, since D-79's note on tagging of the same night; checked before the document is looked up, so past the rate the `429` comes before the `404` and the `403`. Since D-128 also `POST /api/tags`, the Administrator's add, checked after its `401` and `403`; one budget per user across both routes. Since D-129 also `POST /api/departments`, on the same budget | 30/min |
| `transcription` | `POST /api/transcriptions`, one recording segment per request, and `GET /api/transcriptions/status`, which asks FLM each time (D-123; see "Recording transcription" below) | 60/min |
| `action_items` | FR-16's `POST /api/meetings/{id}/action-items` and `PATCH` and `DELETE /api/meetings/{id}/action-items/{item_id}`, one budget (the security review of 12 November 2026, D-125's third note); checked before the meeting is looked up, so past the rate the `429` comes before the `404` and the `403` | 30/min |
| `password_change` | `POST /api/auth/change-password` (D-137), per user across all their sessions, wrong current passwords included; checked after the `401` and a CSRF `403`, before the body is read (see "FR-04 — account self-service" at the end of this file) | 10/hour |
| `picture` | `POST /api/users/me/picture` (D-137), per user, refused uploads included; checked after the `401` and a CSRF `403`, before the body is read. Not its `DELETE`, and not `GET /api/users/{id}/picture` (see "Profile pictures" at the end of this file) | 10/hour |
| `devices` | CallReady's `DELETE /api/devices/{id}` (CR-06, S2-4), per user, refused requests included; checked after the `401` and a CSRF `403`, before the lookup (see "CallReady — CR-06 device tokens" at the end of this file). CallReady's `applications` scope (CR-01, S2-2) is listed in its own section | 30/min |
| `sync` | CallReady's `GET /api/sync` (CR-06, S2-5), per user and not per token, so two phones of one account share it; checked after the `401`, so a request refused there spends nothing, and before the method is looked at, so a `405` for another method spends one and past the rate is the `429` instead (see "CallReady — CR-06 sync" at the end of this file) | 10/min |

A request over its rate is answered with DRF's 429, `{"detail": "Request was throttled. Expected
available in N seconds."}`, and a `Retry-After` header in seconds. The rate is checked before the
body is validated, so a rejected request counts as well. `X-Forwarded-For` is not trusted
(`NUM_PROXIES = 0`), so the `auth` limit is keyed on the connecting address.
[CallReady, 6 December 2026, C-21: in the hosted stack (`deploy/compose.yml`) Waitress takes the
connecting address from the proxy alone, by the proxy's fixed address, and Django still trusts no
header. On Docker Desktop that address was the proxy network's gateway for every request sent from
the machine itself, so the `auth` limit is one bucket there; that the phone's routes arrive from
the same address is inferred (C-21, the note under ruling 3). No route or response changes.]

**One ask in flight per user (D-79).** While a user's question is being answered, another
`POST /api/ask` from the same user answers at once:

```json
{"detail": "Your previous question is still being answered.", "code": "ask_in_flight"}
```

That 429 carries no `Retry-After`, because an answer can take a long time: about 46 minutes in the worst case, since the question's embedding has no timeout of its own (D-79's note). The client tells
the two 429s apart by `code`, and does not parse `detail`. The check runs after validation and the
conversation check, so a 400 or a 404 is returned as before, and a rejected ask writes no
`QueryLog` row.

**One ingestion in flight per user (D-85, Stage 5 item 6).** The three ingestion routes,
`POST /api/documents`, `POST /api/meetings` and `POST /api/documents/{id}/reprocess`, and since
21 November 2026 FR-10's `POST /api/documents/{id}/classify`, share one slot per user, as they
share the `ingestion` rate. Classify holds it by Benjamin's decision of that day (D-139's further
choices), which reverses D-105's "no in-flight slot" for that route: since D-139 one
classification of a long document is up to `MAXIMUM_SUMMARY_SECTIONS` + 1 provider requests. While
one of the four is being processed for a user, another from the same user, on any of the four,
answers at once:

```json
{"detail": "Your previous upload is still being processed.", "code": "ingestion_in_flight"}
```

- **Nothing is stored.** No document, meeting, file or chunk is written, a document sent to
  reprocess or to classify is left as it was, and no provider is called.
- **No `Retry-After`**, because how long an ingestion takes depends on the file. Retrying once the
  earlier request has answered is enough.
- **Every refusal comes first.** The check runs after every rejection a route decides before
  ingesting: the upload's 400, 403, 409, 413 and 415, the meeting's 400 and 403, reprocess's
  404, 409 and the 422 for a missing original, and classify's 404 and 403. Those are answered as
  before. The one exception is reprocess while another request holds the document's row (a
  reprocess running, a deletion, or a classification, a tag or a summary being written to the
  document): it then asks for the slot
  before it waits for the row, so this 429 comes first, and no thread waits on the row for a
  request the slot would refuse (D-145). A 422 for content stored but not indexed is ingestion's own outcome, reached inside the
  slot, and so is classify's 422 for no extracted text: while the slot is held, a classify of a
  document with no text is this 429 too. The rate is checked before the slot, so this 429 counts
  against the rate.
- **It is separate from the ask's slot.** A user may have a question and an ingestion in flight
  at once, and since D-123 a recording segment in transcription as well.
- The client tells the kinds of 429 apart by `code`: none for the rate, `ask_in_flight`,
  `ingestion_in_flight`, on the transcription route `transcription_in_flight` and
  `transcription_busy` (D-123), and on the picture upload `picture_busy` (D-137; the review of 17
  November 2026, PIC-1). It does not parse `detail`.

**The conversation list leaves out empty threads (D-80).** `GET /api/conversations` returns only
threads with at least one turn, answered or not. It never filters on the title, or on what a turn
renders, so a thread whose every turn is re-scoped stays listed. An empty thread is not deleted:
`GET /api/conversations/{id}` still returns it, and the Ask screen reuses it by its address (D-77).

**PDF extraction bounds (D-81).** A PDF that trips any of D-81's bounds is refused with that
bound's own sentence, which says whether splitting the file would help. The bounds are the stored
and decoded size of one stream, the page count, the drawing operators across the document, and
the text ceiling.

- **On `POST /api/documents` and reprocess** the answer is `422` with status "Too large to index".
  The `detail` is "The document was stored but not indexed." followed by the sentence. The original
  stays stored.
- **On `POST /api/meetings`, with a PDF file,** the answer is `400 {"file": ["..."]}` with the
  sentence alone. Nothing is stored.
- **The text ceiling keeps its existing wording on both routes.**

## Stage 5 item 9 — one origin for the SPA and the API, and JSON 400 and 500

The alpha serves the production build of `frontend/` and `/api` from one origin, Django under
Waitress, on loopback (D-64). `docs/alpha-deployment.md` is the runbook.

| Path | Answer |
|---|---|
| `/api/...` | as every section above states; an unmatched one is `404 {"detail": "Not found."}` |
| `/api` | `301` to `/api/` |
| `/api/` | DRF's API root, from the router `apps/api/urls.py` keeps for viewsets, none of which is registered: `GET` from a session is `200 {}`, and without one `401`, as on every protected route; an `Accept` that excludes JSON is `406`, so there is no browsable API. No screen calls it |
| a file in the build, such as `/assets/index-<hash>.js` or `/favicon.svg` | `200` the file. Under `/assets/`, `Cache-Control: max-age=315360000, public, immutable`, because Vite puts a content hash in every name there; anything else, `max-age=60, public` |
| `/assets/...` naming no file in the build | `404 {"detail": "Not found."}`, never `index.html` |
| any other path, for `GET` or `HEAD` | `200` the build's `index.html`, `Cache-Control: no-cache`, so the React router answers a reload or a typed address on a client route |
| any other path, another method | `405`, and nothing is read. Until D-124, Django's CSRF check ran first: it could answer its `403` page, and it parsed a multipart body to look for a form-field token. The catch-all is exempt now, because it makes no write |
| any path outside `/api/`, with no build in `SPA_DIST_DIR` | `404 {"detail": "Not found."}`, as before item 9 |

- **`/media/` is a client route like any other.** It answers `index.html` and never a stored file.
  An original leaves only through FR-15's scoped download.
- **Under `DEBUG=False`, two errors that were Django's HTML pages are JSON under `/api/`:**
  - an unhandled exception is `500 {"detail": "A server error occurred."}`. The body never
    carries the exception; the traceback goes to the error file (D-75).
  - a `Host` header outside `ALLOWED_HOSTS` is `400 {"detail": "Bad request."}`.

  Both carry D-76's never-cache headers like every other `/api/` response. Outside `/api/` both
  stay Django's own HTML pages. Under `DEBUG=True` Django shows its debug pages instead, which is
  one reason the alpha runs with `DEBUG=False`.
- **Since S3-2c (6 December 2026), a `Content-Type` or `Accept` header that is too long or cannot be
  read, or a charset that is not UTF-8,** is a JSON `400` on every path, inside or outside `/api/`,
  answered by `config/wsgi.py` before Django builds the request (the note at the top of this file).
- **Nothing outside `/api/` is marked never-cache** by D-76's middleware: `index.html` is
  `no-cache` (stored, but revalidated on every load) and the assets are cached as above.

## NIT3004 — FR-10 document classification (D-104, D-105)

FR-10's server side, 8 and 9 November 2026. The AI operation is `AIService.classify_document`
(D-104). What becomes of its suggestions is application code in `apps/documents/classification.py`
(D-105, D-128, D-129). Each value is compared with the classifying model's confidence threshold for
its kind: `confidence_threshold` for the type and the tags (0.72 on Haiku), and `department_threshold`
for the department (0.30 on Haiku, D-129; a model it does not list uses its shared value).

- **The type:** **applied** at or above the threshold, **provisional** below it.
- **The department:** likewise, against its own threshold, and **discarded** outside the established
  scheme, which since D-129 is the department list an Administrator keeps on the Tags page.
- **A tag in the scheme:** linked `applied_by: "ai"`, provisional below the threshold.
- **A value outside the scheme,** Objective 05's clause 3 as written, with two recorded literal
  departures (the long Topic and the value that cannot be stored, below):
  - **a Topic** is **proposed** in `proposed_tags`, at any confidence, for a person to confirm (which
    creates it) or reject. The classifier never creates, links or reactivates one. **A Topic longer
    than a tag name's 255 characters** (once normalised) is **discarded** instead, at any confidence,
    because no tag can hold it: a literal departure from clause 3's wording, recorded in D-134
    (15 November 2026). So every proposal a run makes can be confirmed. From D-129 until D-134 such a
    Topic was proposed: until D-133 it could be neither confirmed nor rejected, and from D-133 it
    could only be rejected;
  - **a Project or Process value** is **discarded**;
  - **a value that cannot be stored,** one holding U+0000 or a lone surrogate, is discarded too, with
    U+FFFD in its place (for a Topic, the other literal departure, D-129). No discard is exposed;
  - **a value this document's readers removed or rejected** is neither linked nor proposed again.

  For one day (12 November, D-128) the classifier created values at or above the threshold. D-129
  reversed it.

The scheme is built for the document's own audience, so the classifier is never shown a value that
exists only on material some reader of the document may not see (invariant 1). A value outside the
scheme gets the same treatment whether no Tag has it, a grown Tag carried only by restricted
material has it, or a retired Tag has it, so no reply tells a reader which (D-105, D-129). A person's
decision (`user_edited`, a confirmed or removed link) is never overwritten by a later run; the
machine's values are recorded alongside it.

Every route below: a session; the document resolved through the caller's scope **first**, so an
unknown id and one outside the scope are the same `404 {"detail": "No Document matches the given
query."}` (D-46); then `contribute_content`, held by both roles (D-105), `403` without it, checked
after the 404 as D-73 orders it; then the body. No body says more than the 404 would: a link, a
proposal or an analysis that is not this document's gets that same 404, word for word. Two of the
routes are rate limited per user: classify, in the `ingestion` scope, and applying a tag, in
`tagging` (D-79 and its note on tagging). The rate is checked after the session and before the
document is looked up, so past it the `429` comes before the `404` and the `403`, and is the same
for every id.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| POST | `/api/documents/{id}/classify` | session + `contribute_content` | `200 {"classification": ..., "tag_details": [...], "department": "Finance"}` after one `classify_document` operation and the apply rules, in one transaction. Since D-139 that operation is one provider request for a text within `CLASSIFICATION_INPUT_TOKENS`, and otherwise one request per section, at most `MAXIMUM_SUMMARY_SECTIONS`, then a final one, each with `MAXIMUM_CLASSIFY_ATTEMPTS` attempts. A second classify updates the one analysis. The classification object carries the `summary`, `key_points` and `summary_truncated` this run wrote (D-139), replacing any earlier summary, on a `user_edited` analysis too. `department` is the document's `department` column after the classification, re-read from the row: an applied in-scheme suggestion fills a blank department, and a different department already there is kept, with the suggestion held as `department_outcome: "provisional"` (D-105's note of 10 November) | `401`; `404`, also for a document deleted while it is being classified, or after that and before the reply is built: the same body, word for word (the review of 21 November 2026; until then an unhandled `500`), while one deleted after the lookup and before its text is read gets the `422` for no extracted text instead, with no provider call (D-139, "Named and not fixed"); `403`; `422 {"detail": "..."}` no extracted text (FR-10: "where insufficient text was extracted"), before any provider call; `503 {"detail": "..."}` any one of those requests failed after its own `MAXIMUM_CLASSIFY_ATTEMPTS` attempts, or the provider refused it at once with a `4xx` other than a rate limit (NFR-19, D-118): no later request is made and nothing is written; `429` past the ingestion rate, one budget with upload, meeting ingest, reprocess and, since FR-16, `POST /api/meetings/{id}/summary` (D-79, D-125); `429 {"detail": "...", "code": "ingestion_in_flight"}` while another upload, transcript, reprocess or classify of this user's is still being processed, answered at once after the `404` and the `403`, with no provider called and nothing written (D-85; Benjamin's decision of 21 November 2026, D-139's further choices, which reverses D-105's "no in-flight slot" for this route) |
| POST | `/api/documents/{id}/classification` | session + `contribute_content` | `200 {"classification": ..., "department": "Finance"}`, where `department` is the document's `department` column after the confirm or edit, so the client need not infer it from the outcome. Body `{"doc_type"?: string, "department"?: string}`: both omitted confirms as it stands (a provisional type is applied; a provisional department is written to `department`); `doc_type` must be one of `DOCUMENT_TYPES`; `department` may be blank, which clears it; `null` means omitted | `401`; `404`, also when the document has no classification yet; `403`; `400 {"doc_type": ["..."]}` or `{"department": ["..."]}`; a `doc_type` outside the four is "Not one of the allowed values." since S3-2c, which repeats nothing |
| POST | `/api/documents/{id}/tags/{content_tag_id}/confirm` | session + `contribute_content` | `200` the `tag_details` entry, now `confirmed: true, provisional: false`, `applied_by` unchanged | `401`; `404`, also when the link is not this document's or has been removed; `403` |
| DELETE | `/api/documents/{id}/tags/{content_tag_id}` | session + `contribute_content` | `204` no body: the tag is removed (FR-10: "accepted or removed in a single action"). The link is **kept, marked removed**, a person's (`applied_by: "user"`) as well as an AI link (`applied_by: "ai"`, held or applied, confirmed or not, with the confidence the machine gave it), and no read lists it again; a later classify, reprocess or `classify_documents` run neither links it again nor alters it, and a removed value is neither proposed, created nor reactivated again on this document, in any dimension (D-128; a removed Topic until then). Applying the tag again restores it (`200` on the POST below). A person's link was deleted until the requirements re-audit of 10 November 2026 (D-105). The `Tags` row stays | `401`; `404`, also when the link is not this document's or has already been removed; `403` |
| POST | `/api/documents/{id}/tags` | session + `contribute_content` | A person applies a tag (D-105's dated note of 10 November 2026, night). Body, exactly one of: `{"tag_id": "uuid"}`, an existing tag from the detail's `tag_options`; or `{"dimension": "Topic", "tag_name": string}`, a new Topic, matched after normalisation (trimmed, single spaces, lower case). `201 {"tag_details": [...]}` when a new link was made: `applied_by: "user"`, `confirmed: true`, `provisional: false`, `confidence: null`. `200` with the same shape when the tag was already on the document: a held AI link is confirmed, a removed one is restored and confirmed (its `applied_by` and confidence kept), and an applied or confirmed one is left as it is. `tag_details` is the document's whole current list | `401`; `404`; `403`; `400 {"tag_id": ["Choose a tag from this document's tag options."]}` for a `tag_id` that is unknown, inactive, a Department tag or not offered for this document, **one body for all of them**; `400 {"dimension": ["..."]}` a dimension other than `Topic` in the name form, or none given with `tag_name` (one outside the four dimensions is "Not one of the allowed values." since S3-2c, which repeats nothing); `400 {"tag_name": ["..."]}` blank, over 255 characters or missing; `400 {"tag_id": ["..."]}` not a UUID; `400 {"non_field_errors": ["..."]}` neither form, or both; `409 {"detail": "A Topic with this name is already offered for this document. Choose it from the tag options.", "tag_id": "uuid"}` the name is a Topic already in `tag_options`, whose id this is; `429` past `TAGGING_THROTTLE_RATE` (30 a minute per user), with DRF's body and `Retry-After`, nothing written, and answered before the document is looked up, so the same for every id (D-79's note on tagging) |
| POST | `/api/documents/{id}/proposed-tags/confirm` | session + `contribute_content` | `200 {"classification": ..., "tag_details": [...]}`. Body `{"dimension": "Project"\|"Process"\|"Topic", "value": string}`, both required; the value is matched after normalisation (lower case, single spaces) within that dimension. The tag is created or reused, and linked `applied_by: "ai", confirmed: true`. A retired tag is reactivated only through a document every role can read; through any other it is linked and stays retired, and the reply is the same (D-128's security review, finding 1). A tag it creates or reactivates is grown, and an active one it reuses keeps its state, so a vocabulary value stays vocabulary (D-105). The proposal leaves `proposed_tags`. Replaces `/proposed-topics/confirm`, which took Topics only (D-128) | `401`; `404`, also when that value is not proposed under that dimension on this document; `403`; `400 {"dimension": ["..."]}` missing or not one of the three ("Not one of the allowed values." since S3-2c, which repeats nothing); `400 {"value": ["..."]}` blank or over 255 characters: confirming creates a tag, whose name the column limits, so a proposal longer than that can only be rejected (D-133). Since D-134 no run proposes one, so only a proposal stored before D-134 can be that long |
| POST | `/api/documents/{id}/proposed-tags/reject` | session + `contribute_content` | `200 {"classification": ..., "tag_details": [...]}`: the proposal is dropped and no tag is created. **The rejection is kept** on the document (`rejected_tags`, not exposed, with the machine's confidence; the requirements audit of 13 November, D-128). A later classify, reprocess or `classify_documents` run then neither proposes, creates nor links that value for this document, in any dimension, even after the value has entered the scheme (FR-10's correction clause). A person may still apply it themselves. Same body, except that `value` may be longer than a tag name: up to `MAXIMUM_PROPOSED_TAG_LENGTH`, 100,000 characters, since a rejection writes no tag, and from D-129 until D-134 a run proposed a Topic whatever its length (D-133). Since D-134 a run proposes none longer than 255 characters, so the longer bound serves proposals stored before D-134. Replaces `/proposed-topics/reject` (D-128) | `401`; `404`, also when that value is not proposed under that dimension on this document; `403`; `400 {"dimension": ["..."]}` missing or not one of the three ("Not one of the allowed values." since S3-2c, which repeats nothing); `400 {"value": ["..."]}` blank or over 100,000 characters. **Not** over 255: until D-133 (15 November 2026) this route refused a value over 255 characters as confirm does, so a longer Topic proposal could be neither confirmed nor rejected |

The classification object (`null` for a document never classified):

```json
{"doc_type": "Policy", "doc_type_outcome": "applied", "department_outcome": "provisional",
 "department_applied_by": "user",
 "machine_doc_type": "Policy", "machine_doc_type_confidence": 0.9,
 "machine_department": "Finance", "machine_department_confidence": 0.6,
 "user_edited": false,
 "proposed_tags": [{"dimension": "Topic", "value": "budget planning", "confidence": 0.6},
                   {"dimension": "Project", "value": "harbour upgrade", "confidence": 0.5}],
 "classified_at": "2026-11-09T10:00:00+11:00", "model": "gemma3:4b", "input_truncated": false,
 "summary": "A short paragraph.", "key_points": ["First point.", "Second point."],
 "summary_truncated": false}
```

- **`summary`, `key_points` and `summary_truncated`** (D-139, 21 November 2026) are FR-10's "short
  summary and a list of key points", the machine's words, which the interface marks as AI content
  (NFR-15).
  - `summary` is `""` and `key_points` is `[]` for an analysis with no summary: a document
    classified before `documents 0016`, until a run or the backfill writes one.
  - `summary_truncated` is `true` where the summary covers only part of the document: text lay
    past the first `MAXIMUM_SUMMARY_SECTIONS` sections, or a section was cut at
    `CLASSIFICATION_INPUT_CHARACTERS`. It is not `input_truncated`, which says the classifier read only the opening of the
    text.
  - `summary_model` and `summarised_at`, the model that wrote the summary and when, are not
    exposed.
  - The three keys are in the object wherever the object is, as `department_applied_by` is. They
    travel only with a document the caller's scope resolved, like the rest of the object.
  - `GET /api/search` carries the same three on each document result (FR-12 — keyword search,
    above).
  - **Who writes it.** Every classification run writes the summary, the key points and
    `summary_truncated` with the classification, from the same single request (FR-10's
    Server-End): the upload, `POST /api/documents/{id}/reprocess`,
    `POST /api/documents/{id}/classify` and `manage.py classify_documents`. Each run replaces the
    summary before it, on a `user_edited` analysis too: a person's edit protects the type and the
    department from reprocessing, not the summary (D-139). A summary or key point holding U+0000
    or a lone surrogate is stored with U+FFFD in its place, as a discarded tag value is, although
    the parser already refuses such a reply. `manage.py summarise_documents` (below) writes the
    summary alone, for a document classified before `documents 0016`. Nothing else writes it: the
    confirm and proposed-tag routes leave it as it is and carry it as stored, and the tag routes
    do not touch it.
  - When the classification fails, so does the summary: the upload's and the reprocess's 201
    carry `classification: null`, and the document is stored and indexed with no summary
    (invariant 8). The classify route's 503 writes nothing and leaves the earlier summary, if any,
    in place.

- **The effective department is the document object's `department`** (D-72); `department_outcome`
  says how the machine's suggestion was disposed of. `doc_type` is `null` while the type is
  provisional. The outcomes are `applied`, `provisional`, `discarded` and `confirmed`
  (`docs/schema-v1.md` §3). Confidences are numbers to three places. `discarded_suggestions` is not
  exposed: it is a record for the Objective 05 measurement (D-106). It holds the out-of-scheme
  Project and Process suggestions, a value that cannot be stored (U+0000 or a lone surrogate)
  with U+FFFD in its place (D-129), and an out-of-scheme Topic longer than 255 characters (D-134).
  `rejected_tags`, the proposals a person rejected, is not exposed either.
- **`proposed_tags`** (D-128, replacing `proposed_topics`) lists the out-of-scheme Topic values held
  for a person, at any confidence, each `{dimension, value, confidence}` with `dimension` "Topic". It
  is deduplicated by value and replaced by each run. Since D-134 no value a run proposes is longer
  than 255 characters. A longer one was stored before D-134, and can be rejected but not confirmed.
  - **D-129:** the shape carries a dimension because, for one day (D-128), Project and Process values
    below the threshold were proposed too.
- **`department_applied_by`** says whose value the document's department is, in the tags'
  provenance vocabulary (D-119 finding 10; D-105's dated note of 10 November 2026, night):
  - `"user"`: a person gave it, typed at upload or written through the confirm route. With
    `department_outcome: "applied"` this is a department a person supplied that the machine's
    suggestion **matched**: show it as the person's, not as "Suggested by AI".
  - `"ai"`: a classification run wrote its suggestion into a blank department, and no person has
    written the department since. A person who confirms that value as it stands keeps it `"ai"`,
    with `department_outcome: "confirmed"`, as a confirmed AI tag keeps `applied_by: "ai"`.
  - `null`: the document has no department, or its classification was recorded before
    `documents 0009` and no run or confirmation has set the field since. Treat it as before the
    field existed.

  It is in the object wherever the object is: the detail, the classify and confirm replies, the
  proposed-tag replies and the upload's and reprocess's 201 bodies.

A `tag_details` entry, one per `ContentTags` link in Project, Process or Topic, provisional
included and removed excluded, sorted by dimension then name:

```json
{"content_tag_id": "uuid", "dimension": "Project", "name": "bridge maintenance",
 "applied_by": "ai", "confirmed": false, "provisional": true, "confidence": 0.6}
```

**The detail** `GET /api/documents/{id}` carries both, `classification` and `tag_details`, beside
FR-15's fields. `tags` is unchanged in shape and lists **applied** links only.

**The detail also carries `tag_options`** (D-105's dated note of 10 November 2026, night): the tags a
person may apply to this document, which are the document's own classification scheme, each
dimension sorted by name and always present:

```json
"tag_options": {
  "Project": [{"tag_id": "uuid", "tag_name": "bridge maintenance"}],
  "Process": [{"tag_id": "uuid", "tag_name": "purchasing"}],
  "Topic":   []
}
```

- **It discloses nothing to anyone who may read the document.** A tag is offered if it is **not
  grown**, whatever its links, or if every role in the document's audience can read a source
  carrying it. A caller reaches the detail only if their role reads the document, so every grown
  value offered is on material the caller could open (D-105's dated note of 10 November 2026,
  night: the security review).
  - A tag that is not grown is vocabulary, offered to every reader: the Project, Process and Topic
    values a database is seeded with, and since D-128 those an Administrator adds with
    `POST /api/tags`. Its being offered says nothing about any source.
  - A grown tag is one of three kinds:
    - a Topic a person's name created or brought back from retirement, typed on this route;
    - a Topic that a person's confirmation of a proposal created or brought back (D-105). For one
      day, D-128 also had the classifier create values; D-129 reversed it;
    - a value that only material some role cannot read carried when the database was seeded, or
      when `documents 0011` ran.
  - An inactive tag never is.
- **What can appear or disappear.** Nothing here moves because a link on material the caller cannot
  read was made or destroyed.
  - A grown tag appears when a source every role in the audience reads comes to carry it, and
    disappears only when the last such source is deleted, or the tag is retired: a removed link is
    kept and still counts.
  - A tag that is not grown never moves while it is active: no link anyone makes or destroys changes
    whether it is offered, a person confirming a proposal of its name made before it was vocabulary
    included. It leaves only when an Administrator retires or deletes it. A retired value comes
    back grown only through a person, on a document every role can read: a Topic a person names
    again, or a value a person confirms from a proposal (D-128's security review, finding 1). The
    classifier never brings one back (D-129); for one day D-128 let it reactivate a value it
    suggested at or above the threshold.
- **It includes tags already on the document,** held, applied or removed: applying one of those
  is the `200` above.
- **A `409` names a tag in this list:** the interface can select it rather than create a duplicate.
- **A Topic name that is not in this list but exists** (grown and on no source the document's
  whole audience reads, or inactive) is linked and answered `201` exactly as a new Topic is, unless
  this document already holds a link to it, live or removed: that link is kept, or restored if
  removed, and the answer is `200`. Either answer depends only on this document's own links, so it
  never tells the caller that a value they cannot see exists. After that the Topic is
  in this document's list, and it stays there after a person removes it, since the removed link is
  kept: a person who applies a new Topic, removes it and applies it again by name gets `201`, `204`,
  `409`, whatever exists elsewhere, and the `409` names the Topic, which its id restores (`200`).

**The 201 bodies** of `POST /api/documents` and `POST /api/documents/{id}/reprocess` carry
`classification` (section 7.8 line 100): the object, with the summary the same request returned
(D-139), or `null` when classification failed or the provider was unavailable, in which case the
document is indexed and unclassified (invariant 8, D-33 part 1). A 422 body does not carry it, and
neither do the list and browse routes.

**FR-15's reads and provisional links (D-105).** A provisional link is held, not applied: it is not
in the detail's `tags`, not a browse facet value and not a filter hit until it is confirmed.
`tag_details` is where a held suggestion is seen.

**Removed links (D-105's dated note of 10 November 2026, night).** A link a person removed, the
machine's or a person's, is in **no** read: not the detail's `tags` or `tag_details`, not the
classify, confirm or proposed-tag replies' `tag_details`, not a browse facet value and not a
filter hit. Its id answers `404` on the confirm and remove routes, exactly as an unknown id does.
It stays in the database for FR-10's correction clause, for two reasons:

- an AI link, so that the machine's assignment is kept beside the person's decision;
- a person's link, so that a later classify or reprocess neither links the value again nor
  proposes it again ("not overwritten by later reprocessing").

Since D-128 any removed link on the document, the machine's or a person's, keeps a later run from
proposing, creating or reactivating that value for this document, in any dimension.

Applying the tag again restores the link (`200`).

**The management command** `python manage.py classify_documents --all | --document <uuid>...
[--out record.json]` runs the same path per document and writes the Objective 05 record (D-106:
database, commit, per-document values, outcomes, links, seconds or error). It refuses the
databases `kmp` and `callready`. Since D-139 it writes each document's summary too, as every classification run
does.

**The summary backfill** `python manage.py summarise_documents [--force] [--id <uuid>...]
[--out record.json]` (D-139, decision 4) gives a document classified before `documents 0016` its
summary and key points, and stores nothing else: its type, department, outcomes, proposals, tags
and `classified_at` stay exactly as they are, so a person's corrections stand. Re-running
`classify_documents` would write the summaries too, but it applies every classification again.

- **Selection.** By default, every document that has a classification and an empty summary.
  `--force` adds those that already have one. `--id` names documents, repeatable, and the same
  rule applies to them: one that has a summary is skipped unless `--force` is passed.
- **A document with no classification is never summarised.** It is skipped and listed with its
  status, and a line points at `classify_documents`, which classifies and summarises in one
  `classify_document` operation.
- **One document's failure is recorded and the run continues:** `ProviderUnavailable` (a refusal
  included), `InsufficientText`, or a classification deleted while the run was going.
- **The record** (`--out`): the database, the commit, the selection, per document the stored
  summary, key points, `summary_truncated`, `summary_model`, `summarised_at` and the unchanged
  `classified_at`, or the error, and the skipped documents with the reason. **A record is never
  overwritten:** an existing path is refused before anything is summarised.
- It reads every document, whatever its visibility: an operator's command. What it writes to the
  database reaches a reader only through the scoped routes. Its `--out` record holds every
  document's title, summary and key points, an Administrator-only document's included, so it is
  kept with the server's logs and never inside a checkout.
  It refuses the databases `kmp` and `callready`.
- **Cost.** One `classify_document` operation per document: one request, or for a document longer
  than `CLASSIFICATION_INPUT_TOKENS` one per section, up to `MAXIMUM_SUMMARY_SECTIONS`, and a final
  one, each of up to `MAXIMUM_CLASSIFY_ATTEMPTS` attempts.

### Tag administration (D-119 finding 5; D-105's dated note of 10 November 2026, night)

FR-10's taxonomy clause: "Tags are deactivated rather than deleted where content still references
them, preserving historical classification"; its CRUD line gives Tags "Create" and "Delete" (Create since D-128). Every route needs a
session **and** `manage_tags`, which accounts 0008 gives the Administrator alone: `401` without a
session, `403` for a role that lacks the code (invariant 4), checked before anything else on the
request, since nothing on these routes is scoped.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/tags` | session + `manage_tags` | `200` a list of tag entries (below): every Tag in Project, Process and Topic, active or not, ordered by dimension (alphabetically: Process, Project, Topic) then name. `[]` when there are none. No pagination | `401`; `403` |
| POST | `/api/tags` | session + `manage_tags` | **D-128:** an Administrator adds a value to the established scheme. Body `{"dimension": "Project"\|"Process"\|"Topic", "tag_name": string}`, the name trimmed and normalised (single spaces, lower case). `201` the tag entry, `active: true`, `item_count: 0`. The new Tag is **vocabulary** (not grown): offered in every document's `tag_options` and listed in every classification prompt, whatever the document's audience, as a seeded value is | `401`; `403`, before the body is read; `400 {"dimension": ["..."]}` missing or not one of the three (`Department` included; "Not one of the allowed values." since S3-2c, which repeats nothing); `400 {"tag_name": ["..."]}` blank, missing or over 255 characters; `409 {"detail": "...", "tag_id": "uuid"}` a Tag with that normalised name already exists in that dimension, **active or retired** (a concurrent create of the same name included). It is not reactivated, and its `grown` is not changed. `429` past `TAGGING_THROTTLE_RATE`, the `tagging` scope, after the 401 and the 403; `GET` is not throttled |
| DELETE | `/api/tags/{id}` | session + `manage_tags` | `200` the tag entry, now `active: false`, when any `ContentTags` row references the tag, in **any** state (held and removed links included); `200` again for a tag already inactive and still referenced. `204` no body when nothing references it: the tag is deleted | `401`; `403`, before the id is looked at; `404 {"detail": "No Tag matches the given query."}` no tag with that id in Project, Process or Topic (a Department tag included) |

The tag entry, in the list, in the `POST`'s `201` and in the `DELETE`'s `200`:

```json
{"tag_id": "uuid", "dimension": "Project", "tag_name": "bridge maintenance", "active": true,
 "item_count": 3}
```

- **`item_count`** is the number of sources, documents and meetings alike, with a link to the tag
  that is neither provisional nor removed, each source counted once. It is not scoped: an
  Administrator reads every source (D-66), so a count discloses nothing to the one role that may
  ask for it, and a test holds that every role given `manage_tags` has the Administrator's scope.
- **A retired tag** (`active: false`) leaves every document's `tag_options` and cannot be applied
  by `tag_id` (the `400`). The classifier is no longer shown it.
  - **A suggestion of it is treated as a new value:** a Topic one is proposed, and a Project or
    Process one is discarded (D-129, as before D-128). The classifier never reactivates it.
  - **A person's confirmation of a proposed Topic,** or their Topic name form below, reactivates it,
    grown, only through a document every role can read: the security review of D-128, finding 1.
    - Through any other document, it is linked and stays retired. Reactivating it there would put
      the value back in front of every reader of material that already carries it, though nothing
      they read had changed.
    - The readers of such a document are Administrators, who see retired tags in `GET /api/tags`.
  - **It stays on the documents that carry it:** FR-15's reads do not consult `active` (D-72), so
    it is still in their `tags` and `tag_details`, a facet value and a filter.
- **There is no reactivation route,** and `POST /api/tags` answers `409` for a retired name rather
  than reactivating it. A retired Topic comes back in two ways, each only through a document every
  role can read (D-128's security review); through any other document it is linked and stays
  retired:
  - a person types the name of a retired Topic on `POST /api/documents/{id}/tags`, where it is
    linked and reactivated and answered `201` exactly as a new Topic would be. If that document
    already holds a link to it, live or removed, the link is kept or restored: `200`;
  - a person confirms a proposal of it.

  Applying it by `tag_id` is the `400`: an inactive tag is never offered. A retired Project or
  Process tag stays retired (D-129; for one day D-128 let the classifier bring one back).

### Departments (D-129)

The department list an Administrator keeps on the Tags page: FR-10's fourth dimension. The classifier
assigns a department only from it, applied or held for a person (`tag_scheme`'s `departments`), while a document's department stays
the free-text `Documents.department` field that FR-14 and FR-15 read (D-72). Every route needs a session
**and** `manage_tags`: `401`, then `403` for a role without it, before anything else. POST is throttled
in the `tagging` scope, after the `401` and `403`, on one budget with `POST /api/tags` and
`POST /api/documents/{id}/tags`; GET is not.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/departments` | session + `manage_tags` | `200` every department, active or not, ordered by name ignoring case, each `{"department_id", "name", "active", "item_count"}`. `item_count` is the number of documents whose department equals the name ignoring case, as the list's uniqueness does (the security review of D-129, F3). Not scoped: the Administrator reads every source (D-66) | `401`; `403` |
| POST | `/api/departments` | session + `manage_tags` | Body `{"name": string}`, trimmed with internal spaces collapsed, case kept. `201` the entry for a new department, which is vocabulary (not hidden): offered for every document whatever its audience. `200` the entry for a retired name, which is reactivated, keeping its stored spelling and whether it is hidden; a department has no other way back, which is why this differs from `POST /api/tags` | `401`; `403`; `400 {"name": ["..."]}` missing, blank, over 255 characters, or holding a control or format character (Unicode Cc or Cf, NUL included) or ";", the separator the prompt lists departments with (the security review of D-129, F4); `409 {"detail": "...", "department_id": "uuid"}` an active department with that name ignoring case, a concurrent create of it included; `429` past `TAGGING_THROTTLE_RATE` |
| DELETE | `/api/departments/{id}` | session + `manage_tags` | `200` the entry, now `active: false`, when any document's department equals its name ignoring case: it is retired, stays on those documents and in FR-14 and FR-15's filters, and is no longer offered to the classifier; `200` again for one already retired. `204` no body when no document uses it: it is deleted | `401`; `403`; `404 {"detail": "No Department matches the given query."}` |

- **Seeded by `documents 0015`** from the departments in use when it runs. A department carried only by
  documents some role cannot read is seeded **hidden**. A hidden department is offered only for a
  document whose whole audience reads everything, today an Administrator-only document. A document
  an Applicant can read is never offered one, whatever documents carry it, so what an Applicant sees
  never depends on whether a hidden department exists (invariant 1; the security review of D-129,
  finding F1). A department an Administrator adds is not hidden.
- **The upload form and the classification confirm/edit control still take any department** as free
  text. One that is not in the list stays on its document, but the classifier never assigns it.

## NIT3004 — FR-19, Objective 06

### FR-19 — knowledge-gap log

The Administrator's list of "questions the system could not answer and searches returning no
results, grouped by subject with an occurrence count and the ability to mark an entry as
addressed". Decisions: D-107 (the tables, the cycle, the routes, the permission and the dashboard
panel), D-108 (the permission exclusion), D-109 (similarity grouping), D-126 (the exclusion's rule
per embedding model) and D-127 (a follow-up's two strings). Every route needs a
session **and** `review_knowledge_gaps`, which accounts 0007 gives the Administrator alone: `401`
without a session, `403` for a role that lacks the code (invariant 4), checked before anything
else on the request.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/knowledge-gaps` | session + `review_knowledge_gaps` | `200` a list of entry objects (below): Open entries first, by `occurrence_count` descending then `last_seen_at` descending, then Addressed entries in the same order. `[]` before any cycle. No pagination | `401`; `403` |
| POST | `/api/knowledge-gaps/cycles` | session + `review_knowledge_gaps` | `201` the cycle object (below). One aggregation cycle runs synchronously, in one transaction | `401`; `403`; `503 {"detail": "The knowledge service is temporarily unavailable, so the aggregation cycle did not run and nothing was changed. Please try again shortly."}` when embedding fails after `MAXIMUM_EMBED_ATTEMPTS`, at once when a reply cannot be used as a query vector, or at once when the provider refuses the request with a `4xx` other than a rate limit (NFR-19, D-118); the cycle rolls back |
| PATCH | `/api/knowledge-gaps/{id}` | session + `review_knowledge_gaps` | `200` the updated entry object. Body `{"status": "Addressed"}` or `{"status": "Open"}`; only the status changes | `401`; `403`; `404` no entry with that id, checked before the body; `400 {"status": ["..."]}` any other value ("Not one of the allowed values." since S3-2c, which repeats nothing), or none |

The entry object, in the list, in `PATCH`'s reply and in the dashboard's `knowledge_gaps.top`:

```json
{"gap_id": "uuid", "subject": "What is the WFH stipend policy?", "occurrence_count": 6,
 "status": "Open", "first_seen_at": "2026-11-02T09:14:00+11:00",
 "last_seen_at": "2026-11-09T09:25:00+11:00"}
```

The cycle object:

```json
{"cycle_id": "uuid", "started_at": "2026-11-09T21:40:02+11:00",
 "finished_at": "2026-11-09T21:40:05+11:00", "queries_considered": 4,
 "searches_considered": 1, "entries_created": 2, "entries_updated": 1}
```

The dashboard's addition, in `GET /api/dashboard` for a role holding `review_knowledge_gaps`
only:

```json
"knowledge_gaps": {"open_count": 7, "top": [entry object, ...]}
```

- **`subject`** is the first member's wording, verbatim: no model writes it (D-107).
- **`occurrence_count`** is the number of questions and searches grouped into the entry, and
  equals its membership rows. **No payload names who asked, their role, or why a question went
  unanswered**, and none counts the rows left out (D-107, D-108).
- **The cycle's counts are of rows that entered the log:** `queries_considered` and
  `searches_considered` are the `QueryLog` and `SearchLog` rows the cycle added, `entries_created`
  the entries it started, and `entries_updated` the entries that already existed and gained a
  member. A row left out on permission grounds appears in no count.
- **`top`** holds up to `DASHBOARD_GAP_ITEMS` (5) **Open** entries, in the list's order, and
  `open_count` counts every Open entry. The dashboard's `date_from`, `date_to` and `department`
  filters do not narrow either: an entry has no department, and its dates are its own.

**What a cycle does** (D-107 to D-109, D-126, D-127). The scheduled trigger is `python manage.py
aggregate_knowledge_gaps`, which prints the database name, runs one cycle and prints its counts,
and exits 1 on a provider outage. The route runs the same cycle on demand.

1. **The window** is every unanswered `QueryLog` row (FR-13 turns included) and every `SearchLog`
   row with `result_count` 0, timestamped from the previous cycle's start less
   `CYCLE_GRACE_SECONDS` (60) up to this cycle's start, and not already in the log. The first
   cycle takes everything before it.
2. **A row is left out when the asker's role explains it** (D-108, D-126, D-127). A question is
   embedded and ranked over the Administrator's whole scope. A one-off question is decided on its
   own wording. A conversation follow-up is decided first on the string retrieval ranked, its
   earlier turns and then the question as the ask composed them, and then, unless that left it
   out, on its own wording; either can leave it out. A question from a role that reads nothing is
   left out before anything is embedded. Which passage decides is the embedding model's rule
   (`GAP_EXCLUSION_RULE_BY_MODEL`):
   - **rank-one,** for every model the map does not list, EmbeddingGemma included: the top-ranked
     passage, whether or not it clears `RELEVANCE_THRESHOLD`;
   - **threshold-first,** for `voyage-4`: the top passage at or above the model's own relevance
     threshold. If no passage reaches it, nobody could have been answered, and that string does not
     leave the row out.

   If a string's deciding passage is one the asker's role cannot read, the row is left out.
   Otherwise that string does not leave it out, as when no passage of the question's embedding
   model exists. A row that no string leaves out is kept. A search is
   counted again as the Administrator, writing no `SearchLog` row; above zero, it is left out. A
   kept search term longer than `MAXIMUM_QUESTION_LENGTH` is cut to that length before it is
   embedded and stored as a subject. Nothing records a row that was left out.
3. **Kept rows are grouped by similarity** (D-109): in timestamp order, each joins the nearest
   Open entry, embedded by the same model, whose centroid's cosine is at least the model's
   grouping threshold (`GAP_GROUPING_THRESHOLD`, or its own value in
   `GAP_GROUPING_THRESHOLD_BY_MODEL`, D-122), or starts a new entry. A follow-up is grouped, and
   shown as a subject, on its own wording. An Addressed entry is never joined, so a subject that
   recurs after being addressed opens a new one.

## Recording transcription (D-123)

Not in the proposal: §1.9 puts live transcription and native recording capture out of scope, and
FR-09 takes a transcript file or pasted text. The user decided on 10 November 2026 that a person
with a meeting **recording** can have it transcribed into a **draft**, which they review before it
is added. These routes, the status and the segment, turn the recording into the draft's text. **Neither stores anything**:
no meeting, no chunk, no file and no row. The reviewed draft is added through FR-09's
`POST /api/meetings` as `transcript_text`, exactly as pasted text is, which stays the one path
into the index.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/transcriptions/status` | session + `contribute_content` | `200 {"enabled": bool, "available": bool, "segment_seconds": 30, "maximum_segment_seconds": 60}` | `401`; `403` the role lacks `contribute_content`; `429` past `TRANSCRIPTION_THROTTLE_RATE`, one budget with the segments |
| POST | `/api/transcriptions` | session + `contribute_content` | `200 {"status": "transcribed", "text": "...", "model": "whisper-v3:turbo", "duration_seconds": 29.6, "loudest_dbfs": -18.4}`, or `200 {"status": "silent", "text": "", "model": null, "duration_seconds": 30.0, "loudest_dbfs": -61.2}` | `401`; `403` the role lacks `contribute_content`; `429` past `TRANSCRIPTION_THROTTLE_RATE` (DRF's body, with `Retry-After`); `503 {"detail": "...", "code": "transcription_disabled"}` transcription is not enabled on this server; `413` a declared `Content-Length` over 50 MB, or a segment over it; `400 {"audio": ["..."]}` no `audio` part, a segment with no audio frames, or one longer than `MAXIMUM_TRANSCRIPTION_SEGMENT_SECONDS`; `415` not a 16-bit PCM mono WAV at 16 kHz, or a body that is not multipart; `429 {"detail": "...", "code": "transcription_in_flight"}` another segment of this user's is with the provider; `429 {"detail": "...", "code": "transcription_busy"}` with `Retry-After` (5 s), the server is already transcribing `MAXIMUM_TRANSCRIPTIONS_IN_FLIGHT` (2) segments; `503 {"detail": "...", "code": "transcription_unavailable"}` the provider failed after `MAXIMUM_TRANSCRIBE_ATTEMPTS`, or refused the segment (D-118) |

**The request is `multipart/form-data`**, one field, `audio`: one segment of the recording as a
16-bit PCM WAV. The page decodes the recording in the browser, resamples it to 16 kHz mono and cuts
it into segments of at most `segment_seconds`, at the quietest tenth of a second in each segment's
last third (the last may run up to a second longer), then sends them one at a time. The recording itself never reaches the server, so the
50 MB ceiling bounds each segment, not the recording; the page bounds the recording at
`MAXIMUM_RECORDING_BYTES` (500 MB), which only the client enforces. A cross-site multipart POST is
refused for want of the CSRF token, as on the upload.

**The rejection order** is fixed, each before any provider call: `401`, `403`, the `429` rate, the
`503` `transcription_disabled`, the `413` on the declared length, DRF's `415` for a body that is not
multipart, the `400` for no `audio`, the `413` on the bytes received, the `415` for a part that is
not a 16-bit PCM mono WAV at 16 kHz, the `400` for an empty or over-long segment. Then a silent
segment is answered `200` `silent`, then the in-flight `429`, then the busy `429`, then the provider.

**Since D-124 the order is of the reading too.** Nothing reads the body before the declared-length
`413`, so a body refused there or earlier is never parsed.

- **How:** the CSRF check takes its token from the `X-CSRFToken` header and parses nothing.
- **What still bounds receiving:** Waitress's cap, `MAX_REQUEST_BODY_BYTES` (see Stage 2).
- **Corrected 11 November 2026.** Until D-124 this paragraph said, truly, that a session sending its
  CSRF token had its whole multipart body parsed by DRF while authenticating, before any of these
  answers. D-123 recorded that as open, and its dated note records the close.

**Only what the page sends is accepted:** a 16-bit PCM mono WAV at 16 kHz.

**Format is decided by the bytes.** A WAV is a RIFF file whose form type is `WAVE`; the filename
and the part's declared type are never consulted.

**Silence never reaches Whisper.** The server measures the segment's loudest half second, and below
`TRANSCRIPTION_SILENCE_DBFS` (-45 dBFS) answers `silent` without calling the provider: Whisper
invents text from silence. Every reply carries that level as `loudest_dbfs`, rounded to a tenth,
and `null` for digital silence, so the threshold (*tune*) can be checked on real recordings. What is sent to the provider is a WAV rebuilt from exactly the frames
measured, so a header that understates its data cannot carry more audio past the checks.

**The 503s are told apart by `code`.** `transcription_disabled` means paste or upload the
transcript instead; `transcription_unavailable` means nothing was stored and the same segment can
be sent again. The page keeps the recording and the draft through either (invariant 8). After
`transcription_unavailable` it resumes from the failed segment; after `transcription_disabled` there
is nothing to resume until transcription is switched on again.

**`available` means FLM answered, not that its speech model is loaded.** FLM's model list names
its chat catalogue, not `whisper-v3:turbo`, so a server started without `--asr 1` reports
available and fails the first segment, which the page shows as unavailable. No provider detail is
returned: it names an internal address.

**Transcription is off by default** (`TRANSCRIPTION_PROVIDER=none`), so a host without the NPU
offers no control that cannot work (D-114). Such a host still ingests a transcript made elsewhere,
saved from the page as a text file, through FR-09's file option.


## NIT3004 — FR-16 meeting summary and action items (D-125)

"A "Summary" panel on the meeting page", "A "Regenerate Summary" button", and "An "Action Items"
panel [that] lists each extracted item with description, suggested owner and due date, all
editable." One decision, D-125, holds the operation, the schema, the retrieval exposure, the retry
queue and every route below.

**Scope first, permission second, on every route.** The meeting is resolved through the caller's
scope, so a meeting the caller cannot see and one that does not exist are the same
`404 {"detail": "No Meeting matches the given query."}` (invariant 1). Reading needs only a
session. The four writes then need `contribute_content`, which both roles hold (D-30), checked
inside the method after that lookup: `403` for a role without it (invariant 4).

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/meetings/{id}/summary` | session, meeting in scope | `200` the summary state (below) when nothing is pending; **`202`** with the same body while a run is `Processing` or queued for its automatic retry | `401`; `404`; **`422`** the same body plus `detail` when the transcript is under `MINIMUM_SUMMARY_TRANSCRIPT_LENGTH` (200 words) |
| POST | `/api/meetings/{id}/summary` | session + `contribute_content` | **`202`** the summary state, with `status` `"Processing"`. Starts a run, or reports the one already in flight for this meeting. Since D-125's third note, a run the server has no room to start, with `MAXIMUM_SUMMARIES_WAITING` already waiting, is queued at once without reaching the provider, and the `202` then carries `"Unavailable"` with `queued_for_retry` true. No body is read. | `401`; `404`, also for a meeting deleted after the scoped lookup and before the POST locks it, either to request the run or to read the reply, whatever its transcript's length; one deleted while a lock is held waits for it (D-143, D-145); `403`; `422` too short, nothing started; `429` past the "ingestion" rate |
| POST | `/api/meetings/{id}/action-items` | session + `contribute_content` | `201` the action item object. Body `{"description": "...", "owner_id": "uuid" or null, "due_date": "YYYY-MM-DD" or null}`; only `description` is required | `401`; `404`, also for a meeting deleted after the scoped lookup and before the route locks it, whatever the body; one deleted after that waits for the reply (D-143, D-145); `403`; `400 {"description": [...]}` blank, missing or over 1,000 characters; `400 {"owner_id": ["No user has this id."]}`; `400 {"owner_id": ["This person cannot see this meeting, so its action items cannot be theirs."]}` a user whose role cannot read the meeting (D-125's third note; only an Administrator can meet it, on a meeting marked for Administrators only, since every role reads what an Applicant can reach, D-66); `400 {"due_date": [...]}`; `409 {"detail": "This meeting already has 200 action items, the most one meeting can hold. Delete one to add another."}` at `MAXIMUM_ACTION_ITEMS_PER_MEETING`, every item counted, nothing written (D-125's third note); `429` past the `action_items` rate |
| PATCH | `/api/meetings/{id}/action-items/{item_id}` | session + `contribute_content` | `200` the updated item. Body: any of `description`, `owner_id`, `due_date`; a field left out is unchanged, and `null` clears the owner or the date | `401`; `404` the meeting, or an `item_id` that is not one of this meeting's (the same body), also when the meeting or the item was deleted after the scoped lookup and before the route locks them, whatever the body; a deletion after that waits for the edit (D-145); `403`; `400` as above, and `400 {"non_field_errors": ["Send at least one of description, owner_id and due_date."]}` for an empty body; `429` past the `action_items` rate |
| DELETE | `/api/meetings/{id}/action-items/{item_id}` | session + `contribute_content` | `204`, no body | `401`; `404` as PATCH; `403`; `429` past the `action_items` rate |

The summary state, from both summary routes at every status code they answer:

```json
{"status": "Ready",
 "queued_for_retry": false,
 "summary": {
   "summary_id": "uuid",
   "summary_text": "The team reviewed the first quarter. It froze discretionary travel until January.",
   "narrative": [{"text": "The team reviewed the first quarter.", "passages": [1]},
                 {"text": "It froze discretionary travel until January.", "passages": [1, 2]}],
   "decisions": [{"text": "Discretionary travel is frozen until 31 January.", "passages": [2]}],
   "highlights": [{"text": "Travel was twice its budget.", "passages": [1]}],
   "passages": {"1": "Ravi: Thanks, everyone. This is the first-quarter review ...",
                "2": "... So the decision is that discretionary travel is frozen ..."},
   "model": "claude-haiku-5-5",
   "generated_at": "2026-11-11T14:02:11+11:00",
   "input_truncated": false,
   "passages_sent": 2,
   "passages_total": 2,
   "action_items_extracted": 4},
 "action_items": [action item object, ...],
 "can_edit": true}
```

- **`status`** is the latest run's: `"Processing"`, `"Ready"` or `"Unavailable"`, or `null` where
  no summary was ever requested for this meeting (one ingested before FR-16, or one too short).
- **`queued_for_retry`** is NFR-20's flag on that run. `"Unavailable"` with it true means the
  hourly retry will run it again, and the route answers `202`. `"Unavailable"` with it false means
  the retries are spent, and only Generate will try again; the route answers `200`.
- **A run left `"Processing"` for more than `SUMMARY_STALE_AFTER_SECONDS` (2,400 s) is reported
  as `"Unavailable"` with `queued_for_retry` true.** Such a run was left by a server that stopped
  mid-run, and that is what the next scheduled retry makes of it. The page then stops asking and
  offers Generate, and a POST closes the stale run and starts a new one.
- **`summary`** is the meeting's latest **Ready** summary, or `null`. It is never a failed one:
  "in the failed state it is never presented to a user" (UC-04). While a Regenerate runs, and
  after one fails, it is still the previous Ready summary, so `status` and `summary` can differ.
- **`narrative`, `decisions`, `highlights`:** each element's `passages` are numbers into the
  summary's `passages` object, which holds the text of every transcript passage an element names
  (UC-04: "every element of the summary carries a reference to the passage of the transcript it
  was drawn from"). `summary_text` is the narrative's sentences joined. Every reference was
  checked by the application to be a passage that was sent to the model; an element that named
  none is not here (invariant 5).
- **`model`, `generated_at`:** UC-04's "record of the model that produced it and the date".
- **`input_truncated`:** true when the transcript was longer than one request carries
  (`SUMMARY_INPUT_TOKENS`, or `SUMMARY_INPUT_CHARACTERS`, which real speech does not reach). The
  summary then covers the first `passages_sent` of `passages_total` passages, and the page says so.
- **`action_items_extracted`** is how many items that run extracted. 0 is UC-04 A1's meeting
  that raised none, "recorded as empty rather than omitted".
- **`can_edit`** is whether the caller's role holds `contribute_content`: a hint for showing the
  controls. Every write checks the permission itself.

The action item object:

```json
{"action_item_id": "uuid",
 "description": "Reconcile the September card statements",
 "owner": {"id": "uuid", "name": "Alex Morgan"},
 "owner_name": "Alex",
 "due_date": "2026-10-23",
 "due_text": "next Friday",
 "passages": [2],
 "origin": "ai",
 "edited": false,
 "created_at": "2026-11-11T14:02:11+11:00",
 "updated_at": "2026-11-11T14:02:11+11:00"}
```

- **`owner`** is the user the item is assigned to, or `null`: **unassigned**. The server assigns
  an extracted item only where the transcript's name, a full name or a lone first name, matches
  exactly one of the meeting's recorded attendees, and that attendee's role can read the meeting.
  Anything else is unassigned, "rather than attributed to the wrong person". Until the security
  review of 12 November a full name was matched against every user (D-125's third note).
  `GET /api/users/directory` lists the people a person may choose; one whose role cannot read the
  meeting is refused with a `400` keyed on `owner_id`.
- **`owner_name`** and **`due_text`** are the transcript's own words for the owner and the
  deadline ("the facilities team", "next Friday"), blank where it said nothing and on an item a
  person added. An edit does not change them.
- **`due_date`** is the date the server converted `due_text` to, from the meeting's date, or
  `null` where the phrase fixes none ("next week", "before the move"). A date is never invented.
- **`passages`** are numbers into the extracting summary's `passages`; `[]` on an item a person
  added. After a Regenerate, a kept item's numbers still name the transcript's own passages, but
  the current summary's `passages` object holds only the passages *it* cites, so the page shows a
  passage where it has the text and the number alone where it does not.
- **`origin`** is `"ai"` (extracted) or `"user"` (added by a person). **`edited`** is true once a
  person has changed an extracted item. NFR-15's badge reads both: "Suggested by AI",
  "Suggested by AI, edited by a person", and none for `"user"`.
- **Order:** the latest run's extracted items in the model's order, then the items a person
  edited or added, in the order they already had. A Regenerate renumbers them so this stays true.

**What a run does** (D-125). It starts automatically when `POST /api/meetings` stores a transcript
of 200 words or more, and again on `POST .../summary`. One run is in flight per meeting.

1. The transcript's own passages (FR-09's chunks) are sent in one request, up to
   `SUMMARY_INPUT_TOKENS` and `SUMMARY_INPUT_CHARACTERS` (D-125's third note: a whitespace token
   has no length limit). The reply must match `SUMMARY_SCHEMA`, whose every limit the prompt
   states: a malformed reply gets one
   retry, a failed call two (`MAXIMUM_SUMMARY_ATTEMPTS`, three in total), and a `429` is retried
   while any other `4xx` ends the run at once (D-118).
2. Every reference is checked against the passages sent. Owners are matched and dates converted
   by the application.
3. The summary, its action items and its search index entries are written in one transaction.
   The extracted items nobody touched are replaced; **items a person added or edited are kept**.
4. A run that fails is `"Unavailable"` and queued. `python manage.py retry_meeting_summaries`,
   scheduled hourly (`scripts/register_meeting_summary_schedule.ps1`), runs each queued summary
   again, up to `MAXIMUM_SUMMARY_RETRY_RUNS` (3) times; a run that failed because no reply
   conformed is queued once (`MAXIMUM_MALFORMED_RETRY_RUNS`, D-125's third note). A run the server
   has no room to start, with `MAXIMUM_SUMMARIES_WAITING` already waiting, is queued the same way
   without reaching the provider. The transcript is stored and searchable throughout: a summary's
   failure never touches it (invariant 8, NFR-20).

**`POST /api/meetings` is unchanged.** Its `201` body does not mention the summary; the meeting
page asks `GET .../summary`.

### The summary as source material (UC-04, D-125 choice 1)

A Ready summary's narrative, decisions and highlights are indexed as passages of **the meeting
itself**, under the meeting's own `visible_to_roles`, so FR-12 can find and cite them. Its action
items are not indexed. Two existing payloads gain one field each, so that an AI-written passage
is never shown as the transcript's words (NFR-15):

- **`POST /api/ask` and `GET /api/conversations/{id}`:** each object in `sources[].passages`
  gains **`"ai_generated": true | false`**. True for a passage of a meeting's AI-generated
  summary. Such a passage's `text` is the summary's own sentences (the narrative, then each
  decision and highlight, one to a line) with nothing added, so the flag is the only thing that
  says it is AI content. Its source is the meeting, as for any other passage of it.
- **`GET /api/search`:** each result gains **`"snippet_ai_generated": true | false`**. True where
  the snippet shown comes from the meeting's AI-generated summary, which happens only when the
  term occurs in the summary and nowhere in the transcript. A meeting found through its summary
  alone is still one result, in the meetings group, counted once.

## NIT3004 — FR-03 account lockout interface (D-130)

FR-02 enforces the lock (D-25). FR-03 adds:

- the warning;
- the countdown;
- an Administrator's release;
- the `LoginAttempts` record;
- the policy as `.env` configuration, with a route that gives it to the sign-in page.

Benjamin's eight decisions, of 13, 14 and 15 November 2026, are D-130's. Every code below is quoted from FR-03's
Responses clause unless marked *convention*.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/auth/lockout-policy` | none | `200 {"lockout_threshold": 5, "lockout_duration_seconds": 900, "registration_open": false}`: the running policy, from `.env` (decision 7), and since CallReady's S3-3 (7 December 2026) whether `POST /api/auth/register` is open, a JSON boolean, `false` on a hosted instance wherever the start-up check runs (`hosted.E007`; C-21's S3-5 item 8 records two deliberate ways around it); until then the two numbers alone. The same for every caller. Read-only and not throttled | `405` for POST, PUT, PATCH and DELETE (*convention*), and since 6 December 2026 (S3-2c) for OPTIONS too, with `Allow: GET, HEAD`; until then OPTIONS answered `200` with DRF's metadata, which named the view and quoted its docstring. HEAD answers as GET |
| POST | `/api/users/{id}/unlock` | Administrator (`release_account_locks`) | `200` the user as `GET /api/users` lists it, now with `"lock": null`. `locked_until` is cleared and `failed_attempts` is reset to 0, the state natural expiry reaches, and a release row is written to `LoginAttempts`. No body is read | `401` no session; `403 {"detail": "Your role does not hold the 'release_account_locks' permission."}`, given before any lookup, so an Applicant cannot probe user ids; `404 {"detail": "No User matches the given query."}` for an unknown id; `403 {"detail": "You cannot release a lock on your own account."}` where the target is the requester, locked or not; `409 {"detail": "This account is not locked."}` where `locked_until` is empty or already past |

**The release touches nothing else.**

- **Never touched:** the password, the role and any session. The Administrator never sees, sets or
  resets the password (FR-03).
- **Who may release a lock:** an Administrator may release another Administrator's lock, but never
  their own.
- **No throttle,** as FR-05's role change has none.

**`GET /api/users` gains `lock`** for a requester holding `release_account_locks`. Only
Administrators hold it. A requester without it gets the plain user object.

```json
{"id": "uuid", "name": "Jane Doe", "email": "jane.doe@company.com", "role": "Applicant",
 "created_at": "2026-09-20T10:00:00+10:00", "picture": null,
 "lock": {"locked_until": "2026-11-13T10:42:00+11:00",
          "locked_at": "2026-11-13T10:27:00+11:00", "source_ip": "203.0.113.42"}}
```

- **`lock` is `null` unless the lock is active.** A `locked_until` already past reads as unlocked.
- **`locked_at` and `source_ip`** come from the `LoginAttempts` lockout row that set this lock,
  matched on its `locked_until`. Both are `null` for a lock that has no such row.
- **Every other route's user object is unchanged,** and never carries `lock`, `failed_attempts` or
  `locked_until`. The one exception is the unlock route's `200` above, which is the user as this
  list gives it. (The exception was written down on 22 November 2026, D-142; the route has answered
  so since it was built.)

**The login `403` gains `retry_after`:**
`{"detail": "This account is temporarily locked after repeated failed sign-ins. Try again later, or ask an administrator to unlock it.", "code": "account_locked", "retry_after": 812}`.

- **What it is:** whole seconds until the lock ends, rounded up, at least 1, read from the account row
  under lock.
- **Who gets it:** only a request whose password matched, within D-26's notice ceiling (twice the running threshold), as before
  (D-26).
- **Never on a `401`.** No `Retry-After` header is sent with either.
- **The `401` is unchanged:** byte-identical for an unknown address, a wrong password, and a locked
  account given a wrong password or given the right one past the ceiling.

**The policy is `.env` configuration** (D-130 decision 7).

- **The variables:** `LOCKOUT_THRESHOLD` and `LOCKOUT_DURATION_MINUTES`, which default to five and 15.
  The policy may only be tightened (decision 8): a threshold from 1 to 5 and a duration from 15
  minutes to 365 days. Any other value, or one that is not a whole number, stops the server
  starting with `ImproperlyConfigured`.
- **Who reads them:** login reads them at request time, and D-26's notice ceiling is twice the
  threshold.
- **When a change applies:** after a server restart, with no front-end rebuild, because the sign-in
  page reads the policy from `GET /api/auth/lockout-policy`.

**The warning and the countdown use no account's state from the server** (D-130 decision 1).

- **The count is the sign-in page's own:** consecutive `401`s for the address typed, held in memory.
- **The policy:** after the first failed attempt the page asks `GET /api/auth/lockout-policy`, once,
  and works out the remaining attempts from its threshold. Until it arrives, or if it cannot be had,
  the page shows no warning and no lock of its own.
- **At the threshold** the page disables Sign in and counts down the policy's duration.
- **On a `403`** it counts down `retry_after` instead, or the policy's duration where the `403` gave
  none.
- **Nothing in any response tells a stranger whether an address is registered or locked** (UC-02
  E1). The policy route is the same reply for everyone: the two numbers and, since CallReady's S3-3,
  `registration_open`, which is a setting and not an account's state. The cost is in D-130.

**`LoginAttempts`** (`login_attempts`, `docs/schema-v1.md` §1) gets one row for each lockout and one
for each release, and nothing for an ordinary attempt (D-130 decision 5). No route lists it. Its Read
is the `lock` object above.

## NIT3004 — FR-20 knowledge map (D-132)

### FR-20 — knowledge map

The documents, meetings, tags and contributors the caller's role may see, and how they relate:
"Assembles nodes and edges from existing tables (ContentTags for classification links,
Documents.uploaded_by for authorship, MeetingAttendees for participation) rather than maintaining
a separate relationship store." Decision: D-132. The route needs a session **and**
`view_knowledge_map`, which accounts 0011 gives **both** roles: `401` without a session, `403` for a
role that lacks the code (invariant 4), checked before anything else on the request. Nothing on
the route is a single scoped object, so the `403` has no `404` to precede. Since 17 November 2026
it is rate limited in the `knowledge_map` scope, one budget for each user across the map's two
views (D-138): `429` past it, as every rate limit answers. Until then it was not throttled.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/knowledge-map` | session + `view_knowledge_map` | `200` the map object (below): the overview. `200` from a permitted session within the rate limit, the empty map included | `401`; `403`; `429` |
| GET | `/api/knowledge-map?focus_type=<type>&focus_id=<uuid>` | session + `view_knowledge_map` | `200` the map object: the walk from that node. A focus that is not in the caller's own map gets the empty map object, whatever the reason | `401`; `403`; `429`; `400 {"<parameter>": ["..."]}` a `focus_type` outside the vocabulary ("Not one of the allowed values." since S3-2c, which repeats nothing), a `focus_id` that is not a UUID, or one given without the other, keyed on the missing one (*convention*: FR-20 lists only `200`; D-65) |

`focus_type` is one of `document`, `meeting`, `tag`, `contributor`, matched exactly. `focus_id` is
a UUID in any spelling a UUID has. **Both or neither**: with neither the request is the overview,
and an empty value for either is the same as leaving it out. Both are validated for shape only.
No value is looked up to decide a status code, so an identifier that names nothing and one that
names something the caller cannot read get the same answer.

```json
{
  "focus": {"type": "document", "id": "0b7c..."},
  "nodes": [
    {"id": "document:0b7c...", "type": "document", "item_id": "0b7c...", "label": "Employee Leave Policy 2026", "dimension": null, "connection_count": 2},
    {"id": "tag:9e01...", "type": "tag", "item_id": "9e01...", "label": "people", "dimension": "Topic", "connection_count": 1},
    {"id": "contributor:77f2...", "type": "contributor", "item_id": "77f2...", "label": "Jane Doe", "dimension": null, "connection_count": 2},
    {"id": "meeting:51aa...", "type": "meeting", "item_id": "51aa...", "label": "Q3 Planning Sync", "dimension": null, "connection_count": 1}
  ],
  "edges": [
    {"source": "document:0b7c...", "target": "tag:9e01...", "relationship": "tagged"},
    {"source": "contributor:77f2...", "target": "document:0b7c...", "relationship": "uploaded"},
    {"source": "contributor:77f2...", "target": "meeting:51aa...", "relationship": "attended"}
  ],
  "truncated": true,
  "truncated_by": "depth",
  "maximum_node_count": 50,
  "maximum_traversal_depth": 2
}
```

The empty map object, for an empty database, a role with nothing in scope, and a focus that is not
in the caller's map (UC-11 E1: "an empty map or table rather than an error"):

```json
{"focus": null, "nodes": [], "edges": [], "truncated": false, "truncated_by": null,
 "maximum_node_count": 50, "maximum_traversal_depth": 2}
```

- **The body has exactly these seven keys,** every node the same six and every edge the same
  three. The same request gives the same bytes.
- **`focus`** is `null` for the overview and for a focus that is not one of the returned nodes.
  Otherwise it is that node's `type` and its identifier in canonical form, never the caller's
  spelling. The page marks the selected node from this, not from its own address. A focus that is
  unknown, outside the caller's scope, a tag with no applied link on a source in scope, a person
  with no contribution in scope, or a type that does not match its identifier: each gets the empty
  map object, which holds nothing the caller sent.
- **A node's `id`** is its `type`, a colon and its `item_id`, and is what an edge refers to.
  **`item_id`** is the row's own identifier: a `doc_id`, a `meeting_id`, a `tag_id` or a user's
  `id`. **`label`** is the document's or meeting's title, the tag's name, or the person's name.
  **`dimension`** is a tag's dimension (`Project`, `Process` or `Topic`) and `null` for the other
  three types. A tag's name is unique only within its dimension, so the page shows both.
- **`type`** is one of `KNOWLEDGE_MAP_NODE_TYPES`. A document or a meeting is a node in every
  status, as the repository and the meetings list show them. **A tag or a contributor is a node
  only when a link reaches it from a source in the caller's scope**: a tag through an applied
  link, a contributor as the uploader of a document or an attendee of a meeting. One known only
  through material outside the scope is absent, with no placeholder and no zero-count node.
- **An edge** reads "source, relationship, target", and `relationship` is one of
  `KNOWLEDGE_MAP_RELATIONSHIPS`:

  | `relationship` | `source` | `target` | From |
  |---|---|---|---|
  | `uploaded` | contributor | document | `Documents.uploaded_by` |
  | `attended` | contributor | meeting | `MeetingAttendees` |
  | `tagged` | document or meeting | tag | `ContentTags` |

  A `tagged` edge is an applied link, by FR-15's rule: not provisional, not removed, in Project,
  Process or Topic, matched on the source's type and identifier together. A retired tag still
  linked is a node. Department is a column, not a tag (D-72), and is neither a node nor an edge.
  Duplicate link rows are one edge. Both ends of every edge are in `nodes`.
- **`connection_count`** is the number of returned edges touching the node: the connections shown
  in this view. It is taken last, so the same node can show a different count in another view. An
  unconnected meeting is returned with `0`.
- **`truncated`** is `true` when a returned node has a connection in the caller's scope that was
  not returned, or, in the overview, when a source in scope was not returned. **`truncated_by`**
  is one of `KNOWLEDGE_MAP_TRUNCATION_REASONS`: `"node_count"` if and only if a node within reach
  was left out because `maximum_node_count` was reached, otherwise `"depth"`; `"node_count"` when
  both apply; `null` when `truncated` is `false`. Within reach means within
  `maximum_traversal_depth` hops of the focus. In the overview every node is one hop from a
  source, so every node is within reach and a truncated overview always reports `"node_count"`.
- **`maximum_node_count`** and **`maximum_traversal_depth`** are `MAXIMUM_NODE_COUNT` (50) and
  `MAXIMUM_TRAVERSAL_DEPTH` (2), so the page words its notice from the response and holds no copy
  of either.

**Which nodes a view holds, and in what order** (D-132). Every step below runs over the caller's
own scoped map and nothing wider, so the caps come after the scope and never before it
(invariant 1).

1. **The stable orders.** Documents and meetings are one list, newest first by when they were
   added (`uploaded_at`, `created_at`), then by identifier. Tags by dimension, name, identifier.
   Contributors by name without regard to case, then identifier.
2. **The overview** takes each source in turn, newest first, with one hop: the source, then its
   tags, then its contributors, those not yet included. A source is included only when it and all
   of those fit under `maximum_node_count`. One that does not fit is skipped and the walk carries
   on with the next, so a source with as many connections as the cap is never in the overview. A
   source left out is reached by selecting one of its connections, where the overview shows one.
   Where it shows none (an older source with no tag and no contributor, or none among those
   shown) the map gives no way to it: `truncated` says the view is partial, and the source is
   still in the repository or the meetings list. If no source fits at all, the newest is
   returned with as many of its neighbours as fit, tags before contributors. The depth cap does
   not limit the overview: every node is one hop from a source.
3. **A selection** starts from the focus and takes up to `maximum_traversal_depth` hops, ring by
   ring. Each ring is the not-yet-included neighbours of the ring before it, ordered as a whole:
   sources, then tags, then contributors. Nodes are added in that order until
   `maximum_node_count` is reached. The walk passes only through nodes that are in the caller's
   scope.
4. **`nodes` is in walk order.** `edges` holds every edge whose two ends are both returned, in the
   order of its source's place in `nodes`, then its target's.

**What is never returned.** A source outside the caller's scope; a tag or a person known only
through one; an email, a role or any other field of a user; `Tag.active` and `Tag.grown`; a link's
provenance (`applied_by`, `confidence`, `confirmed`); a transcript or extracted text; any total,
"N of M" or count of what was left out, and any count taken before the scope. Attendance never
admits a meeting: an attendee of a meeting the caller's role cannot read does not see it, and
their own node does not count it (invariant 3). The Applicant's bytes are the same whether or not
restricted material exists.

**Read only.** The route's own code runs SELECT statements and nothing else, the same number
whatever the corpus holds. The session row is still saved on every request by FR-04's sliding
expiry. It reads `documents`, `meetings`, `content_tags`, `tags`, `users` and `meeting_attendees`,
and through FR-06 `roles`, `permissions` and `role_permissions`. The scope is the role re-read
from the users table on each request, and nothing is cached between requests, so a change of role
takes effect on the next one.

### FR-20 — knowledge map, the second view: claims and passages (D-138)

The same screen's second view, after the proposal's Evidence mock-up (Figure 8.7). A **claim** is
a verified statement of an answered question; the same statement admitted in several answers is
one claim. A **passage** is the chunk a statement cites. Behind the first view's permission, and
in its rate limit: the `knowledge_map` scope, one budget for the two views, `429` past it.

| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| GET | `/api/knowledge-map/evidence` | session + `view_knowledge_map` | `200` the map object (below): the overview. `200` from a permitted session within the rate limit, the empty map included | `401`; `403`; `429` |
| GET | `/api/knowledge-map/evidence?focus_type=<type>&focus_id=<id>` | session + `view_knowledge_map` | `200` the map object: the walk from that node. A focus that is not in the caller's own map gets the empty map object, whatever the reason | `401`; `403`; `429`; `400 {"<parameter>": [...]}`; a `focus_type` other than `claim` or `passage` is "Not one of the allowed values." since S3-2c, which repeats nothing |

`focus_type` is `claim` or `passage`, matched exactly. A passage's `focus_id` is its chunk's UUID,
in any spelling a UUID has. A claim has no row of its own: its `focus_id` is a keyed hash of its
text (HMAC-SHA-256 under the server's secret), 64 hexadecimal digits in either case. The page
never computes one; it sends back a node's `item_id`. **Both or neither**, and an empty value is an absent
one, as in the first view. Both are validated for shape only, so an identifier that names nothing
and one that names something the caller cannot read get the same answer.

```json
{
  "focus": {"type": "claim", "id": "5f2c..."},
  "nodes": [
    {"id": "claim:5f2c...", "type": "claim", "item_id": "5f2c...", "label": "Annual leave is twenty days.", "dimension": null, "connection_count": 1,
     "detail": {"answer_count": 3, "passage_count": 1, "first_admitted_at": "2026-10-01", "last_admitted_at": "2026-10-14"}},
    {"id": "passage:0b7c...", "type": "passage", "item_id": "0b7c...", "label": "Staff Handbook · passage 2", "dimension": null, "connection_count": 1,
     "detail": {"source_type": "document", "source_id": "91d0...", "source_title": "Staff Handbook", "position": 2, "ai_generated": false}}
  ],
  "edges": [
    {"source": "claim:5f2c...", "target": "passage:0b7c...", "relationship": "cites", "weight": 3}
  ],
  "truncated": false,
  "truncated_by": null,
  "maximum_node_count": 50,
  "maximum_traversal_depth": 2
}
```

The seven keys, `focus`, `connection_count`, `truncated`, `truncated_by` and the two maximums mean
what they mean in the first view, and the empty map object is the same one. What differs:

- **A claim node.** `label` is the statement, with runs of whitespace made one space. `detail`:
  - `answer_count`: how many answers admitted this claim;
  - `passage_count`: how many passages it cites. It is of every row the caller may see, so on a
    capped view it can be more than the passages returned;
  - `first_admitted_at` and `last_admitted_at`: the calendar day the first and the last of
    those answers were given, as `YYYY-MM-DD` in the project's time zone. Never a time: every
    statement of one answer shares its moment, and the moment would tie them back together.
- **A passage node.** `label` is its source's title and its place in the source, counted from 1.
  `detail`: `source_type` (`document` or `meeting`), `source_id`, `source_title`, `position`, and
  `ai_generated`, true for a passage of a meeting's AI-written summary (NFR-15).
- **An edge** reads "claim, cites, passage". `weight` is how often that pairing was admitted: the
  number of citation rows that join the two.
- **`dimension`** is always null.

**Which rows a caller sees.** A citation row is read only when all three hold, and a claim, a
passage, an edge, a count and a date are made from those rows and nothing else:

1. its cited chunk is one of the passages its answer was generated from. A row whose list of
   supplied passages is empty, or does not hold its own citation, is not read;
2. every one of those passages is a chunk in the caller's scope, and so the cited one is. A
   statement cites one passage, but the model wrote it with every supplied passage in front of
   it, so a statement from an answer that drew on a restricted passage is not shown to a role
   that cannot read that passage, whatever it cites. A supplied passage that no longer exists
   is not in scope;
3. the cited chunk's own source is in the caller's scope.

**The walk** is the first view's, with a claim in a source's place and a passage in a tag's.
Without a focus: each claim, newest first by the day it was last admitted and then by
identifier, with its passages. With a
focus on a claim: its passages, then the other claims that cite one of them. On a passage: the
claims that cite it, then their other passages. Passages are ordered by source title and then
position.

**What is never returned.** The question, who asked it, the whole answer, a query's identifier,
the time of day an answer was given, and a passage's text. A statement that failed citation verification is never stored, so it is
never a claim (invariant 6). The caller's bytes are the same whether or not rows outside those
three rules exist.

**Read only.** Three SELECT statements of the route's own, whatever the log and the corpus hold.
It reads `answer_citations`, `query_log`, `content_chunks`, `documents` and `meetings`.

## FR-04 — account self-service (D-137)

D-137 records Benjamin's decisions of 16 November 2026, which give PR #119's account screens a
server. Each part is recorded here as it is built.

### "Remember me" on sign-in

`POST /api/auth/login` takes one more field, `remember`:

```json
{"email": "ada@example.com", "password": "...", "remember": true}
```

- **`remember` is optional, and `false` when absent.** It is read as DRF's `BooleanField` reads a
  value: JSON `true` and `false`, and the strings and numbers that field accepts for them, such as
  `"true"` and `1`.
- **Anything else is a `400`,** `null` included: `{"remember": ["Must be a valid boolean."]}`, or
  `["This field may not be null."]` for `null`. It is checked with `email` and `password`, before
  any account is read, so like their `400`s it is the same for every address and is not a failed
  attempt.
- **`true` gives the session `REMEMBERED_SESSION_DAYS` (7) days without use,** for both roles,
  instead of FR-04's 60 minutes. The `sessionid` cookie's `Max-Age` is `604800`, and the
  `django_session` row's `expire_date` is seven days ahead.
- **The seven days slide.** Every request restarts them, as it restarts the 60 minutes, and the
  refreshed cookie carries `Max-Age` `604800` again. (Django saves no session and sends no cookie
  with a `5xx`, for either kind of session.) Seven days without a request end the session, and the
  next request is `401`.
- **`false`, or no `remember`, is FR-04's session exactly:** 60 minutes without use, `Max-Age`
  `3600`.
- **The latest sign-in decides.** A sign-in without `remember`, from a browser that already holds a
  remembered session for the same user, ends the seven days. That browser holds a session, so the
  sign-in carries `X-CSRFToken`.
- **Logout destroys a remembered session** server-side, as it does any other (D-10).
- **Nothing else about login changes:** the `200` user object, the `401`, the `403` with
  `retry_after`, the lockout and the `auth` throttle.

D-137 supersedes FR-04's "Sessions also expire automatically after 60 minutes of inactivity", and
NFR-06's "User authentication sessions must expire after 60 minutes of inactivity", for a session
started with "Remember me" ticked, and for no other session. NFR-06 was named on 17 November 2026.

### Changing one's own password

A signed-in user changes their own password, under FR-01's rules. No FR enumerates these codes;
each is D-137's, or a rule this contract already has.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/auth/change-password` | session, both roles, no permission code | `200 {"detail": "Your password has been changed."}`. Body `{"current_password": "...", "new_password": "..."}`. Sets a new `sessionid` cookie: the session continues under a new key | `400` with field errors, below; `401` no valid session, including a session a logout ended while the change ran, below; `403 {"detail": "CSRF Failed: ..."}` without `X-CSRFToken`; `429` past `PASSWORD_CHANGE_THROTTLE_RATE`, with DRF's body and `Retry-After`, nothing changed |

**The `400`s.** Every refusal is a `400` with field errors, never a `401`, because the front end treats
every `401` as an expired session and signs the user out (D-137). Nothing is changed by any of them.

- **A wrong current password:** `{"current_password": ["Your current password is incorrect."]}`.
- **A new password registration would refuse:** `{"new_password": [...]}`, carrying exactly the
  messages `AUTH_PASSWORD_VALIDATORS` give for it, as registration's `400` carries them for
  `password`. The validators run against the signed-in user, so a password too like their own name
  or address is refused.
- **A new password equal to the current one:**
  `{"new_password": ["Your new password must be different from your current password."]}`.
- **A field missing, blank or null:** DRF's own messages, `["This field is required."]`,
  `["This field may not be blank."]` or `["This field may not be null."]`, for each such field.
- **Errors in both fields come in one `400`.** A wrong current password and a weak new one are
  named together. The unchanged-password check is the exception: it runs only once both fields
  pass, so a new password equal to a wrong current one draws only the `current_password` error.
- **A current password that stopped being current while the request ran** (the final review of
  17 November 2026, CHG-1): the same
  `{"current_password": ["Your current password is incorrect."]}`. The password typed is checked
  against the account as the request found it. Just before the new one is saved, the account's row
  is locked and read again, and its stored password must still be the one checked. If a reset or
  another change was committed in between, the password typed is no longer the account's, and
  nothing is changed. Two changes at once from two sessions of one account take turns: the first is
  made, and the second gets this `400`. **One session sending the change twice** gets other
  answers for the second request, because the first change gives that session a new key and
  deletes the old one (the final requirements audit of 17 November 2026, CHG-3):
  - if the second request was read before the first committed, Django's `400
    {"detail": "Bad request."}`, with no cookie;
  - if it arrives after, the `401` for no session, with the `sessionid` cookie cleared. A browser
    that receives this after the first change's `200` has lost the new key, so the page keeps its
    submit disabled, and sends nothing else, until the change has answered.

**The `401` for a session that ended while the change ran** (LOG-1, from the security review of PR
#119, and Benjamin's answer of 18 November 2026): `{"detail": "Authentication credentials were not
provided."}`, the `401` for no session, with the `sessionid` cookie cleared. Nothing is changed and no
session is created. Just before the new password is saved, the server checks that the session the
request came in on still exists, because a logout processed meanwhile, from another tab for example,
may have deleted it, and a change that went on would then answer `200` with a new key that no logout
has ended. A logout that lands after this check, in the few queries before the change commits, still
loses to the new key. Within one tab the page covers that case: it sends Log out only once a change in
flight has answered, or after 15 seconds at most. If a change still answers `200` after those 15
seconds, the page sends one more Log out, on a best-effort basis, to end the new key's session too.

**The order** is fixed: `401` for no session, then the CSRF `403`, then the `429`, then the body, then
the check that the current password is still the account's, and last the check that the session still
exists. The password is checked before the session so that, when one session sends the change twice,
the second request still gets Django's `400` with no cookie, above, and the browser keeps the first
change's new key.

**What a change does to sessions.**

- **The session that made it stays signed in,** under a new key. The response's `sessionid` cookie
  carries the key, and the old key names nothing. The session keeps its expiry: `Max-Age` `604800`
  if it was remembered, `3600` if not.
- **Every other session of the user ends.** Each still holds the old password's hash, so its next
  request is `401`, remembered sessions included.
- **Other users' sessions are not touched.**
- **The `csrftoken` cookie is not rotated,** so the page's next unsafe request carries the same
  `X-CSRFToken`.

**What a change does not touch.**

- **A wrong current password is not a failed sign-in.** It never touches `failed_attempts` or
  `locked_until`, so it can neither lock the account nor count towards a lock. The `password_change`
  throttle, 10 an hour per user across all their sessions, is the bound on guessing.
- **A change leaves FR-03's lock and count as they were.** A locked account stays locked, and the
  new password meets the lock's `403` at sign-in, as D-137 has a completed reset leave the lock.
- **Only the password column is written.** A role change committed while the request runs is kept.

### Profile pictures

Every signed-in user sees every profile picture, wherever users are listed (D-137). No FR
enumerates these codes; each is D-137's, or a rule this contract already has.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/users/me/picture` | session, both roles, no permission code | `200` the user object, its `picture` the new address. Multipart, one file part, `picture`: a PNG, JPEG or WebP of at most 5 MB | `400 {"picture": ["No picture was submitted."]}` with no file part named `picture`; `401` no valid session; `403 {"detail": "CSRF Failed: ..."}` without `X-CSRFToken`; `413 {"detail": "Picture exceeds the maximum permitted size of 5 MB."}` for a body declaring more than 5 MB plus 64 KiB, refused unread, or for a file over 5 MB; `413 {"detail": "This picture's dimensions are too large. Choose a picture of at most 25 megapixels."}` for a header declaring more than 25,000,000 pixels, refused before a pixel is decoded, and for a WebP before it is opened; `415 {"detail": "Choose a PNG, JPEG or WebP picture. This file is not one, or it is damaged."}` for any other format, under any name, for a corrupt or truncated picture, and for a JPEG of more than 100 scans, refused before it is opened, one body for all; `415` with DRF's own body for a request that is not multipart; `429` past the `picture` rate, with DRF's body and `Retry-After`; `429 {"detail": "The server is busy with other pictures. This picture was not saved and nothing was changed; it can be sent again in a few seconds.", "code": "picture_busy"}` with `Retry-After: 5` while `MAXIMUM_PICTURE_DECODES_IN_FLIGHT` (2) pictures are being decoded, anyone's. Nothing is stored for any of them |
| DELETE | `/api/users/me/picture` | session, both roles, no permission code | `200` the user object, `picture` null. Idempotent: a user with no picture gets the same `200`. No body is read | `401`; `403` CSRF |
| GET | `/api/users/{id}/picture` | session, both roles, no permission code | `200` the picture as PNG bytes, with `Content-Type: image/png`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline; filename="picture.png"` and the API's never-cache headers. The `Accept` header is not consulted, except that since S3-2c an `Accept` that cannot be read, or that is longer than 2,048 characters, gets `config/wsgi.py`'s `400` before the route runs, as on every path (the note at the top of this file) | `401`; `404 {"detail": "No User matches the given query."}` for an unknown id, a user with no picture, and a stored file gone from disk alike |

**The order on `POST`** is fixed: the `401`, the CSRF `403`, the rate's `429`, the declared-length
`413` (the body is not read), DRF's `415` for a body that is not multipart, the `400`, the file's
`413`, the `picture_busy` `429` (Pillow reads
nothing of the picture). Then, before Pillow opens the file, the pixel `413` for a WebP, read from its
first 30 bytes, or its first 25 if it is lossless (the final review of 17 November 2026, PIC-1R), and
the `415` for a JPEG of more than 100 scans. Then the `415` for content that is not a PNG, JPEG or
WebP, the pixel `413` for a PNG or JPEG, and the `415` for a picture that cannot be decoded.

**How many at once** (the review of 17 November 2026, PIC-1). Decoding a picture at the 25-megapixel
cap touches hundreds of megabytes, so the server decodes at most `MAXIMUM_PICTURE_DECODES_IN_FLIGHT`
(2) at once, across every user. An upload past that is answered at once with the `picture_busy`
`429`, which counts against the `picture` rate as every upload does. The client tells it from the
rate's `429` by `code`, and waits out its `Retry-After` before sending the picture again.

**How many scans** (the final review of 17 November 2026, JPG-1). A JPEG of more than 100 scans is
refused with the one `415`, before Pillow opens it. libjpeg decodes every scan over the whole picture,
however few bytes the scan takes, so a 5 MB file repeating one small scan could hold a decode place
for most of an hour. The scans are counted as the file's FF DA byte pairs: every scan begins with
one, and no scan's coded data holds one, so the count is never short. FF DA pairs in a JPEG's
metadata count too, so a JPEG carrying more than its scans leave room for is refused the same way;
an ordinary picture comes nowhere near. The progressive JPEGs libjpeg's own scripts write have at
most 18 scans. A PNG's or a WebP's bytes are not counted.

**What is stored.**

- **The format is read from the content,** never from the filename or the declared type. Pillow
  tries PNG, JPEG and WebP and nothing else, so no GIF and no SVG.
- **Only the pixels are kept.** The first frame is decoded and turned upright by its EXIF
  orientation. It is converted to RGB, or to RGBA when it has transparency, and scaled down to fit
  512 × 512, keeping its shape and never scaled up. Then it is rebuilt from its pixels alone.
- **A 16-bit greyscale PNG is scaled to 8 bits,** each sample divided by 257 and rounded, and a
  16-bit transparency key becomes its alpha (the review's COR-1). Until 17 November 2026 every sample
  above 255 was stored as white.
- **It is stored as a PNG under a new random name,** with no text, ICC profile, EXIF or
  transparency key, so a photo's location is not kept.

**Replacing and removing.**

- **One change at a time per account.** The user's row is locked for the change, so two uploads
  for one account take turns.
- **The previous file is deleted once the change has committed,** never before. A file the storage
  cannot delete is logged, and the request still succeeds.
- **Nothing serves `MEDIA_ROOT`.** A picture leaves only through the `GET` above.

**`picture` wherever a user is returned:** `/api/users/{id}/picture?v=<version>`, or `null`.

- **`v` is `picture_updated_at` in whole microseconds** since the Unix epoch, so a replaced picture
  has a new address. The server does not read `v`: any value, or none, gets the current picture.
- **Where it appears:**
  - the user object: `/api/auth/me`, login, registration, `GET /api/users`, the role change's and
    the unlock route's `200`s, and the picture routes' own `200`s;
  - every `GET /api/users/directory` entry.
- **A meeting's attendees.** `GET /api/meetings/{id}` gains `attendee_people`,
  `[{"email", "name", "picture"}]`, in the order of `attendees`, which is unchanged. The meeting
  list and the dashboard do not carry it.

**Who sees what.** Every signed-in session may fetch every user's picture. The directory already
lists every user to every session (D-34), and shows which of them have a picture. An unknown id and
a user with no picture get the same `404`.

### Resetting a forgotten password

D-137 overrules the proposal's §1.9, which listed "Self-service password reset flow" as out of
scope. FR-03 is unchanged. No FR enumerates these codes; each is D-137's, or a rule this contract
already has. Both routes are anonymous, as login is.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/auth/password-reset` | none | `200 {"detail": "If an account uses this address, an email with a link to reset its password is on its way. The link works once, within 60 minutes."}`. Body `{"email": "..."}`. The same status and body for every well-formed address, whether or not an account uses it | `400 {"email": [...]}` with DRF's messages, for an address missing, blank, null, not a valid format or longer than 254 characters, decided from the text alone; `403 {"detail": "CSRF Failed: ..."}` only from a browser holding a session that sends no `X-CSRFToken`, as on login; `429` past the `auth` rate, with DRF's body and `Retry-After` |
| POST | `/api/auth/password-reset/confirm` | none | `200 {"detail": "Your password has been reset. Sign in with your new password."}`. Body `{"uid": "...", "token": "...", "new_password": "..."}`, the first two copied from the link | `400` for a field missing, blank or null, with DRF's own messages for each such field; `400 {"detail": "This password reset link does not work. It may have expired or been used already; ask for a new one."}` for every link that does not work, below; `400 {"new_password": [...]}` with exactly the messages `AUTH_PASSWORD_VALIDATORS` give for the password and this account, as registration's `400` carries them for `password`; `403` CSRF, as above; `429` past the `auth` rate |

**The order on `confirm`** is fixed: the CSRF `403` (only from a session), the `429`, the field
errors, the link, then the new password. A link that does not work is refused before the new
password is judged, because the validators compare the password with the account's own name and
address.

**Asking for a link.**

- **Nothing in the answer depends on the account (D-25).** Every well-formed address gets the same
  `200` and the same body, an account's, a retired account's and an unknown one's, inside the
  cooldown or not, whether the email is sent or fails. The address is trimmed, lower-cased and
  matched exactly against the stored ones, as login matches it (D-02).
- **The request does the same work either way.** It looks nothing up. It hands the address to a
  background thread and answers. The thread finds the account and sends the email, so a registered
  address takes no longer to answer than an unknown one. A send that fails is logged in the error
  file and nothing else happens.
- **Only an account is emailed:** one plain-text email, to its stored address, never to the address
  as typed:

  ```text
  Subject: Reset your CallReady password

  Someone asked to reset the password of your CallReady account.

  To choose a new password, open this link:

  http://127.0.0.1:8000/reset-password?uid=<uid>&token=<token>

  The link works once, within 60 minutes of this email.

  If you did not ask, you can ignore this email: your password is unchanged.
  ```

  - The email names CallReady (`PLATFORM_NAME` in `apps/accounts/password_reset.py`), the web app's
    page title, since S7-1e (C-17). Until then it named the Organisational Knowledge Platform.
  - `uid` is the account's id, URL-safe base64 with no padding; `token` is a Django password reset
    token whose time is read in UTC (`apps.accounts.password_reset.token_generator`). The page at
    `/reset-password` posts both, with the new password, to `confirm`.
  - **The link's address is `PUBLIC_BASE_URL`, never the request's `Host` header** (D-137). A link
    built from the `Host` header could be mailed to a victim pointing at someone else's site.
    `PUBLIC_BASE_URL` defaults to the alpha's address, `http://127.0.0.1:8000`.
- **Not emailed, silently:** an address no account uses; an account retired with an unusable password
  (D-89), since a reset would bring it back; and an account for which a send was attempted in the
  last 300 seconds (`PASSWORD_RESET_COOLDOWN_SECONDS`), whether or not that send succeeded. **A locked account is emailed:** FR-03's lock does not stop a
  reset.
- **At most 4 emails are worked on at once** in one server process
  (`MAXIMUM_PASSWORD_RESET_EMAILS_IN_FLIGHT`). A request past that is answered the same, sends
  nothing, and is logged.
- **If the server stops before the email is sent,** it is not sent, and nothing retries it. The person
  can ask again at once, because the cooldown is kept in the server's memory, which a restart
  clears. An email the mail server had already accepted is delivered.
- **Delivery.** By default each email is a file in the `outbox/` folder (`EMAIL_FILE_PATH`), and
  nothing is sent. With `EMAIL_HOST` set it goes by SMTP, on port 587 with STARTTLS by default
  (`.env.example` lists the variables). `EMAIL_USE_TLS` and `EMAIL_USE_SSL` both true stop the server
  starting, and so does a `PUBLIC_BASE_URL` that is not an absolute `http://` or `https://` address
  with a host, or that carries a query or a fragment.

**Using the link.**

- **One answer for every link that does not work:** a `uid` that is not URL-safe base64 of an account
  id, an id no account has, a retired account, and a token that is wrong, is another account's, has
  been used, or is more than 60 minutes old.
- **A link works for 60 minutes and once.** It still works 3,600 seconds after it was made, and not a
  second later (`PASSWORD_RESET_LINK_MINUTES`). The seconds are counted in UTC, so a daylight-saving
  change neither lengthens nor shortens a link's life. A completed reset changes the password hash its token
  was made from, so the link works once, and of two confirms sent with one link at once only the
  first to commit sets a password. A successful sign-in also ends the link. A failed sign-in and
  FR-03's lock do not.
- **A refused new password does not use the link.** It still works.
- **What a reset does:**
  - The new password is hashed with bcrypt (FR-01). Only the password column is written, so a role
    change committed meanwhile is kept.
  - **Every session of the account ends, remembered ones included.** Each still holds the old
    password's hash, so its next request is `401`. Other users' sessions are not touched.
- **What a reset does not do:**
  - **It signs nobody in.** The `200` sets no session cookie.
  - **It leaves FR-03's lock and count as they were** (D-137: "No, the lock stays"). A locked account
    stays locked, and the new password meets the lock's `403` at sign-in until the lock ends or an
    Administrator releases it.

## CallReady — CR-01 applications (S2-2, C-13)

CallReady's routes, not the platform's: CR-01 in the repository root's `docs/SPEC.md`, the data
model in `docs/decisions/2026-12-01-C-13-applications-data-model.md` (also at the root) and the
tables in `docs/schema-v1.md` §1. No FR enumerates these codes; each is Benjamin's ruling for S2-2,
C-13's, or a rule this contract already has. The views are `apps/api/application_views.py` and
the serializers `apps/api/application_serializers.py`.

**A session from either role, and owner only** (Benjamin's ruling). Every route needs a signed-in
session (`401` without one) and no permission code. An application belongs to the user who created
it, and every route reaches only the caller's own: an Administrator gets no wider view. **Someone
else's application is `404`, never `403`**, with exactly the body an id that names nothing gets,
`{"detail": "No Application matches the given query."}`, and so is a `contact_id` that is not one
of the application's in the path, whoever owns the application it is really on. Nothing in a reply
or an error tells "exists but not yours" from "does not exist".

**The order on every write** is fixed: the `401`, the CSRF `403`, the `applications` rate's `429`,
the `404`, a count cap's `409`, then the `400`s, the body bound's (below) first. The application's
row is locked before the body is read, so the `404` comes before any `400`, and two writes to one
application take turns. `POST /api/applications` names no application, so it has no `404`; its
`409` comes before its body is read.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/applications` | session, both roles, owner only | `200 [application object, ...]`, the caller's own, newest first by `created_at`, then by `application_id` for two created in one instant. No contacts or history. Not paginated: `MAXIMUM_APPLICATIONS_PER_OWNER` bounds it | `401` |
| POST | `/api/applications` | session, both roles | `201` the application detail, its `documents` and `meetings` empty. Body: any of the editable fields (below); `role_title` and `employer` are required, and `status` may be given, `"Draft"` when it is not, and never `"Applied"` (S2-3, below). The caller is the owner: an `owner` or `owner_id` in the body is ignored, as is any other key that is not a field. Writes the first status event, `sequence` 1, from `""` to the status created with, by the caller | `409 {"detail": "You already have 2000 applications, the most one account can hold. Delete one to add another.", "code": "too_many_applications"}` when the caller already holds `MAXIMUM_APPLICATIONS_PER_OWNER` (2,000), before the body is read; `400` in DRF's shape, keyed on the field: a missing or blank `role_title` or `employer`, a text field over its length (255 characters; `notes` 10,000; `next_step` 1,000), `null` for a text field, a `status` or `source` outside its list (exact spelling; the message is `"Not one of the allowed values."`, which repeats nothing), a `source_url` that is not an `http`, `https`, `ftp` or `ftps` address or is over 2,048 characters, a date not written `YYYY-MM-DD`, a NUL or a lone surrogate in any text; `400 {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}` for a body that is not an object; then, since S2-3, `400 {"detail": "An application cannot be created as Applied, because it links no job ad yet. Create it with another status, link the job ad, then mark it Applied. Nothing was saved.", "code": "job_ad_required"}` for a valid body whose `status` is `"Applied"`; `401`; `429` past the `applications` rate. Nothing is written for any of them |
| GET | `/api/applications/{id}` | session, owner only | `200` the application detail: the application with its `contacts`, each with its `phone_numbers`, its `status_events` in `sequence` order and, since S2-3, the `documents` and `meetings` linked to it that the caller's role reads (below) | `401`; `404` |
| PATCH | `/api/applications/{id}` | session, owner only | `200` the application detail. Body: any of the editable fields; one left out is unchanged. `""` clears an optional text field and `null` an optional date; `null` for a text field is a `400`. Writes no status event; the status is never written by an edit | `400 {"detail": "The status is not changed by an edit. Send it to POST /api/applications/{id}/status, which records the change. Nothing was saved.", "code": "use_status_route"}` for a body holding a `status` key, whatever its value, the stored status included; `400 {"non_field_errors": ["Send at least one field to change."]}` for a body naming no editable field; `400` keyed on the field, as `POST`; `401`; `404`; `429`. Nothing is saved for any of them |
| DELETE | `/api/applications/{id}` | session, owner only | `204`, no body. The application goes with its contacts, their numbers, its status events and, since S2-3, its links to documents and meetings; the documents and meetings themselves stay, and since S2-3b stay narrowed to the owner's role as linking left them | `401`; `404`; `429` |
| POST | `/api/applications/{id}/status` | session, owner only | `200` the application detail. Body `{"status": "Applied"}`. Through `Application.change_status()` only: the status and one status event are written in one transaction, the event from the stored status to the new one, by the caller, numbered one past the application's last. The status already stored is the same `200` and writes nothing, neither an event nor `updated_at`, `"Applied"` included | `409 {"detail": "This application's status history already has 200 entries, the most one application can hold, so its status cannot be changed again. Nothing was changed.", "code": "too_many_status_changes"}` when the application already holds `MAXIMUM_STATUS_EVENTS_PER_APPLICATION` (200) status events, the first one written on create included, counted under its row lock after the `404` and before the body is read, so a full application answers it for every body, the status already stored included, and an invalid one; `400 {"status": [...]}` missing, null, blank or not one of the eight, exact spelling, `"Not one of the allowed values."` for a value outside the list; then, since S2-3, `409 {"detail": "Applied needs the job ad's text. Link the job ad as a document of kind job_ad, once its text has been extracted, then mark the application Applied. Nothing was changed.", "code": "job_ad_required"}` for `"Applied"` from any other status unless the application links a job ad with text that the caller's role reads (below); `401`; `404`; `429`. Nothing is written for any of them |
| POST | `/api/applications/{id}/contacts` | session, owner only | `201` the contact object. Body: any of `name`, `organisation`, `role`, `email` and `phone_numbers`, a list of `{"number": "...", "label": "..."}` with `number` required. The contact and its numbers are written in one transaction, on the application in the path: an `application` or `application_id` in the body is ignored, and so are an entry's `e164` and `contact`. A missing, blank, whitespace-only or `null` `name` is stored as `"Hiring Panel"` | `409 {"detail": "This application already has 50 contacts, the most one application can hold. Delete one to add another.", "code": "too_many_contacts"}` when the application already holds `MAXIMUM_CONTACTS_PER_APPLICATION` (50), counted under its row lock; `400` keyed on the field: `name`, `organisation`, `role` or a `label` over 255 characters, an `email` that is not an address or is over 254, a NUL or a lone surrogate in any text; `phone_numbers` in one of three shapes: `400 {"phone_numbers": ["This field may not be null."]}` for `null`, `400 {"phone_numbers": {"non_field_errors": ["Expected a list of items but got type \"str\"."]}}` for a value that is not a list (the type named is the one sent) and `400 {"phone_numbers": {"non_field_errors": ["Ensure this field has no more than 10 elements."]}}` for more than 10 entries (`MAXIMUM_PHONE_NUMBERS_PER_CONTACT`), and `400 {"phone_numbers": {"1": {"number": [message]}}}` for an entry refused: without a `number` (`"This field is required."`), or a number refused, below, keyed on its place in the list, counted from 0, and holding only the entries refused, as DRF 3.18 keys a list's item errors; `401`; `404`; `429`. Nothing is written for any of them |
| PATCH | `/api/applications/{id}/contacts/{contact_id}` | session, owner only | `200` the contact object. Body: any of the same fields. **`phone_numbers` replaces the contact's numbers** with the list sent, `[]` removing them all, in the same transaction as the rest of the edit; leaving the key out leaves the numbers alone. Every entry needs its `number`, in a `PATCH` as in a `POST`. A blank or `null` `name` is stored as `"Hiring Panel"` | `400` as `POST`, with the same three shapes for `phone_numbers`, including `{"phone_numbers": {"0": {"number": ["This field is required."]}}}` for an entry without a `number`; `400 {"non_field_errors": ["Send at least one field to change."]}` for a body naming no field; `401`; `404` the application, or a `contact_id` not on it; `429`. Nothing is saved for any of them: the whole body is validated before anything is written, so a refused number leaves the old numbers and every other field as they were |
| DELETE | `/api/applications/{id}/contacts/{contact_id}` | session, owner only | `204`, no body. The contact goes with its numbers; the application and its other contacts stay | `401`; `404` as `PATCH`; `429` |

**The caps bound every list, since nothing here is paginated** (Benjamin's ruling on the security
review of S2-2): at most 2,000 applications per owner, 50 contacts per application, 10 numbers
per contact and, since the review's second round, 200 status events per application, the first
one written on create included. The contact and status caps are counted under the application's
row lock, so two requests cannot both take the last place. The status cap is these routes', not
the model's: `Application.change_status()` itself writes any number of events. The application cap is counted without a lock, so two creates sent at once by
one owner each holding 1,999 may both succeed, leaving 2,001; a strict count would need a lock on
the owner's row, which no other route here takes. The `409` is the status FR-16 gives its 201st
action item; the `code` is added here.

**A number** is sent as typed and stored in E.164, normalised as the phone normalises it
(libphonenumber, default region AU; `apps/applications/phone_numbers.py`). What was typed is not
kept, and an extension (`"ext. 23"`, `"x23"`, `"extension 23"`, `"#23"`) is dropped. Each refusal
is keyed on the number's place in the list, `{"phone_numbers": {"2": {"number": [message]}}}`, and
its message never repeats the number:

- **`"Enter the whole phone number, with its area code or country code."`** (code
  `invalid_phone_number`): blank; not a number at all; not a possible length; a landline without
  its area code; an Australian number whose significant part starts with 0, such as `"0061 ..."`.
- **`"Letters in this number would be read as keypad digits. Type the number in digits; an
  extension such as "ext. 23" may follow it."`** (code `letters_in_phone_number`), on the server
  only (Benjamin's ruling for S2-2): letters libphonenumber would turn into digits, which it does
  when the number, its extension taken off, holds three or more of them. `"0491 570 156 mob"` and
  `"0491 570 156 (mobile)"` are refused, and so is `"0491 5P0 1JM"`, though the keypad spells the
  right number with it: the rule is about letters being read as digits, not about which digits
  they make. Letters the library does not read as digits are not refused by this rule; the library
  drops them, and what is left is judged like any other number. A label before the number
  (`"Mob: 0491 570 156"`) is dropped and the number stored is the one typed. One or two letters
  after it (`"0491 570 156 mb"`) are dropped and lose nothing. One or two letters inside it are
  dropped and the digits they stood for are lost: what remains is usually no longer a possible
  number and is refused with `invalid_phone_number`, as `"0491 5P0 156"` is, and only when it is
  still possible is it stored, short, with `valid` `false`, as `"0491 570 1JM"` is stored as
  `"+614915701"`. (On a keypad, each example with letters in place of digits, `"0491 5P0 1JM"`,
  `"0491 5P0 156"` and `"0491 570 1JM"`, spells the fiction mobile `0491 570 156`.) The phone has
  no such rule and needs none: an incoming call's number has no letters.
- **`"This number is already in this contact's list."`** (code `duplicate_phone_number`), on the
  second of two entries that are the same number once normalised, such as `"0491 570 156"` and
  `"+61 491 570 156"`. The same number may be on any number of other contacts and applications.

The codes are the errors' own (`ErrorDetail.code`); like every `400` in DRF's shape, the body
carries the messages and not the codes. The `use_status_route` refusal is a `detail` body, so it
carries its `code`, as the platform's other coded refusals do.

**A number that is possible but not valid is stored, and flagged.** `"0491 570"`, a mobile typed
short, is a possible Australian number and is stored as `"+61491570"`, as the phone would store it
(C-13, "Known and accepted"). Its `valid` is `false`, and the web page may warn about it. Every
number on the phone's fiction-number allow-list is valid.

**The application object** (the list's items), and **the application detail** (every other route
that returns an application), which adds the last four keys; `documents` and `meetings` are
S2-3's, and the next section describes them:

```json
{"application_id": "uuid",
 "role_title": "Graduate Data Analyst",
 "employer": "Example Logistics Pty Ltd",
 "role_type": "Graduate",
 "source": "Seek",
 "source_url": "https://jobs.example.com/listing/12345",
 "status": "Applied",
 "applied_on": "2026-11-20",
 "closes_on": null,
 "next_step": "Phone screen with the recruiter.",
 "next_step_due": "2026-12-05",
 "resume_version_label": "Graduate v3",
 "notes": "",
 "created_at": "2026-11-20T09:15:00+11:00",
 "updated_at": "2026-11-21T14:02:11+11:00",
 "contacts": [contact object, ...],
 "status_events": [{"status_event_id": "uuid", "sequence": 1, "from_status": "",
                    "to_status": "Draft", "changed_at": "2026-11-20T09:15:00+11:00"},
                   {"status_event_id": "uuid", "sequence": 2, "from_status": "Draft",
                    "to_status": "Applied", "changed_at": "2026-11-20T09:20:41+11:00"}],
 "documents": [linked document object, ...],
 "meetings": [linked meeting object, ...]}
```

- **The editable fields** are every key from `role_title` to `notes` except `status`. `status` is
  one of `"Draft"`, `"Applied"`, `"Contacted"`, `"Interview"`, `"Offer"`, `"Rejected"`,
  `"Withdrawn"` and `"Closed"`, spelled as the phone stores them; any may follow any other.
  `source` is one of `"Seek"`, `"LinkedIn"`, `"direct"`, `"uni"` and `"other"`, or `""` for not
  recorded. A text field not recorded is `""` and a date not recorded is `null`: `""` clears an
  optional text field, `null` clears an optional date, and `null` for a text field is a `400`.
  `notes` holds at most 10,000 characters (`APPLICATION_NOTES_MAX_LENGTH`) and `next_step` at most
  1,000 (`APPLICATION_NEXT_STEP_MAX_LENGTH`); every other text field 255, and `source_url` 2,048.
- **A date** is written `YYYY-MM-DD` and nothing else: `20261120`, `2026-W47-5` and `2026-1-5`,
  which Python would read, are a `400` with DRF's message, `"Date has wrong format. Use one of these
  formats instead: YYYY-MM-DD."`.
- **`created_at`** orders the list: a random id cannot say which application is newer (C-12).
- **`status_events`** are the history, in `sequence` order, never `changed_at` order: two changes
  can carry one timestamp. `from_status` is `""` on the first. An event carries no `changed_by`,
  which through these routes is always the owner.
- **Never `owner`.** Every application a caller can reach is their own, so the field would only
  echo the requester, as `conversation` objects never carry `user`.

**The contact object:**

```json
{"contact_id": "uuid",
 "name": "Pat Placeholder",
 "organisation": "Example Talent Partners",
 "role": "Recruiter",
 "email": "pat.placeholder@example.com",
 "phone_numbers": [{"phone_number_id": "uuid", "e164": "+61370102481", "label": "desk", "valid": true},
                   {"phone_number_id": "uuid", "e164": "+61491570156", "label": "mobile", "valid": true}]}
```

- **Order.** An application's contacts by `name`, then `contact_id`; a contact's numbers by `e164`,
  then `phone_number_id`. Neither has a time of its own to order by, and ids are random.
- **`valid`** is libphonenumber's judgement of the stored number, computed on every read and never
  stored. It is never a reason to refuse a number.

**Throttled.** Every `POST`, `PATCH` and `DELETE` above shares the `applications` scope, per user,
at `APPLICATION_THROTTLE_RATE` (30 a minute), refused requests included, since the rate is checked
before the body is read. A `429` carries DRF's body and `Retry-After`, and writes nothing, however
valid the request. One user's budget is not another's. The two `GET`s are not throttled.

**CSRF.** A write from a session needs the `X-CSRFToken` header, as every unsafe request of this
contract does (D-21): without it, `403 {"detail": "CSRF Failed: ..."}` and nothing is written.

**A JSON body is bounded before it is parsed.** A body declaring more than Django's
`DATA_UPLOAD_MAX_MEMORY_SIZE` (2.5 MiB) is `400 {"detail": "Bad request."}`, refused unread,
nothing written, as on every JSON route of this contract.

**Nothing is logged** by these routes: no phone number, name or note reaches a log. Django's request
log records a `4xx` or `5xx` with its method and path, which carry only ids.

**Out of scope here:** setting `applied_on` automatically; device tokens (S2-4, "CallReady — CR-06
device tokens" below); the phone's sync (S2-5, "CallReady — CR-06 sync" below), which sends these
same fields under these same names, a blank text as `null`. The rule that `"Applied"` needs the job
ad's text, and linking documents and meetings to an application, are S2-3's, in the next section.

## CallReady — CR-02 snapshot (S2-3, C-05, C-13)

CR-02 in the repository root's `docs/SPEC.md`: "Documents and Meetings can be linked to an
Application. Marking an application Applied requires the job ad text and records which resume and
cover letter were sent." Benjamin's four rulings of 1 December 2026 settle it, with a fifth on the one exception named
below: **(1)** the job ad is
a linked document of kind `job_ad`, not a field on the application, and "has the job ad text" means
that document has stored extracted text that is not blank; **(2)** a link of kind `job_ad`, `resume`
or `cover_letter` is removed only while the application is a Draft, a missing one can be added at
any status, and an `other` link or a meeting link is removed at any status; **(3)** deleting a
document or meeting through the platform's routes removes its links, the application keeps its
status, and that reply says nothing about applications; **(4)** only `"Applied"` needs the ad. The
tables are `docs/schema-v1.md` §1's `ApplicationDocuments` and `ApplicationMeetings`. The views and
serializers are the CR-01 section's modules.

**Two access rules, and linking narrows** (S2-3b, C-15). The application is owner only, as in the
CR-01 section. A document or a meeting stays scoped by role (invariants 1 and 3), read here only
through the platform's `scoped_documents` and `scoped_meetings` for the caller's role, re-read on
every request (D-53). Until S2-3b a link neither widened nor narrowed who could read its target.
Since then, Benjamin's ruling C-15 ("everything CallReady creates is visible to the owner role only
by default ... any Document or Meeting created through or linked to an application"):

- **Linking narrows the document or meeting to the owner's role.** A successful link sets its
  `visible_to_roles` to the owner's role alone (the caller's), in the same transaction as the link,
  and re-stamps every chunk of it, a meeting's summary passages included (invariant 2). A document
  or meeting already visible to exactly that role is not rewritten, but its chunks are re-stamped
  to match it all the same, so after any link every chunk carries the owner's role even where a
  write outside the platform's cascade had left them wider. **Nothing widens it back**: removing
  the link, or deleting the application, leaves it narrowed, and there is no route that widens it
  (sharing is P-14's). **A refused link narrows nothing**: the narrowing is the last step, after
  every refusal below.
- **A link never widens, and that is checked.** Under the item's row lock the stored list is read
  again, and a narrowed list that some role in the `roles` table would read, where it does not
  read the stored one, is refused with nothing written: no visibility change, no chunk change, no
  link. The route answers that with the scope's own `404`, the body an unknown id gets. With the
  shipped roles a route cannot reach it, because of the next point; it is the backstop, and the
  refusal a loader gets for linking, say, an Administrator-only item to an Applicant owner's
  application.
- **The caller's role is read once per link request**, id and name together, from the users row,
  right after the application's lock. That one value decides the scope's `404`, the narrowed list
  and the permission below. A role changed by someone else during the request cannot give those
  three different answers: the request is decided wholly on the role as it was read.
- **Who still reads it** is the platform's effective roles (D-66): narrowed to an Administrator
  owner's role, only Administrators; narrowed to an Applicant owner's role, Applicants and
  Administrators, since an Administrator reads everything marked for Applicants (C-15: "the owner
  role only" cannot shut out an Administrator).
- **The permission.** When the narrowing takes read access from any role, worked out from the
  platform's effective roles for every role in the `roles` table, the caller's role, as read once,
  must hold the permission deleting the item needs in `role_permissions`: `manage_documents` for a
  document, `manage_meetings` for a meeting. Since C-19 an uploader may also delete their own
  document with `delete_own_documents`; that code does not satisfy this check, even on the caller's
  own upload. Without it the reply is `403 {"detail": "Your role does not hold the 'manage_documents'
  permission."}` (or `manage_meetings`), the platform's delete's own refusal, and nothing is
  written. When it takes access from no role, as when an Applicant owner narrows a document visible
  to both roles, no further permission is asked. The shipped seed gives the Administrator both
  permissions, and an Applicant's narrowing never takes access from a role, so the `403` is reached
  only by changing `role_permissions`. The `403` is decided from the item's `visible_to_roles`,
  which the platform's own document and meeting replies already show the caller, and only after
  the item has passed the scope's `404`: it says nothing the `404` rule hides.
- **Consequences, not designed away.** A document or meeting can be on the applications of two
  owners whose roles differ; the second owner's link narrows it to their role and so can hide it
  from the first, whose link then behaves as any hidden link does (below, the named exception
  included). The uploader of a document, and every reader of a meeting, loses it the same way when
  their role loses access. A document or meeting linked to several applications of one owner is
  narrowed by the first link and not rewritten by the rest. Anyone who still reads a narrowed item
  sees its new `visible_to_roles` in the platform's replies, and so that it was narrowed, though
  not why.
- **What an Applicant can still infer about an Administrator owner's material:** FR-08's upload
  answers `409` to bytes already stored in any scope (D-33's accepted existence oracle), so an
  Applicant who uploads the same file learns that it exists. The platform's upload route is outside
  C-15's scope and unchanged. A conversation turn an Applicant asked before the narrowing reopens as
  a never-answered turn, the platform's re-scoped state (FR-11), which a user who remembers the
  answer can tell from a deleted source.

- **Linking needs both.** The caller owns the application, and the document or meeting is in the
  caller's role scope now. **Either failure is one `404` with one body**,
  `{"detail": "No Application matches the given query."}`, the body an application id naming
  nothing gets: an unknown document or meeting id, one outside the caller's scope, someone else's
  application and an unknown application are the same reply, byte for byte.
- **A link whose document or meeting the caller's role cannot read is, to that caller, not there.**
  It is left out of the detail, with no stub and no count; it is not counted against the caps; it
  does not satisfy the rule for `"Applied"`; and removing it is the same `404` as removing a link
  that does not exist, and leaves it in place. A `204` there would say the document or meeting
  still exists, since deleting one deletes its links.
- **One exception, named.** A hidden link of `job_ad`, `resume` or `cover_letter` still holds its
  kind's one place. In a Draft, linking another document of that kind replaces the hidden link, and
  the reply is the one an application that held none gets. Outside Draft the hidden link is
  locked (ruling 2), and the second link is the same `409 <kind>_already_linked` a visible holder
  gets, while the detail shows none: the owner learns that a link of that kind they can no longer
  read is still there. Benjamin accepted this as built (his ruling 5, in
  `docs/decisions/2026-12-01-C-14-snapshot-links.md` at the repository root).
- **No platform reply gains an application field.** `GET /api/documents/{id}`, `GET /api/meetings/{id}`
  and every other document or meeting reply carry no application field and say nothing about links.
  What they do show, since S2-3b, is the narrowing a link made: the item's `visible_to_roles`, and
  its absence from every reply to a role that lost it.

**The order on every write** is the CR-01 section's: the `401`, the CSRF `403`, the `applications`
rate's `429`, the application's `404`, a cap's `409` (the two `POST`s, counted under the
application's row lock before the body is read), the body's `400`s, then the document's or meeting's
`404`, then, on the two `POST`s, the narrowing's permission `403`, then the link's own `409`s. The
`403` comes after the item's `404`, scope first and permission second, as the platform's deletes
order them (D-73), and before the link's `409`s, as the platform's FR-16 writes put their permission
before their own `409`.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/applications/{id}/documents` | session, both roles, owner only; the document in the caller's role scope | `201` the linked document object (below), as the detail lists it. Body `{"document": "uuid", "kind": "job_ad"}`, both required; `kind` is one of `"job_ad"`, `"resume"`, `"cover_letter"` and `"other"`, exact spelling. Any other key is ignored. Any status may link a document, so a resume or cover letter left out can be added after `"Applied"`. In a Draft, when `kind` is `job_ad`, `resume` or `cover_letter` and the application already holds a link of that same kind whose document the caller cannot read, that one link is replaced by this one; no link of another kind is touched. **The document is narrowed to the owner's role** in the same transaction, its chunks re-stamped (above) | `409 {"detail": "This application already links 50 documents, the most one application can hold. Remove one to link another.", "code": "too_many_documents"}` when the application already links `MAXIMUM_DOCUMENTS_PER_APPLICATION` (50) documents the caller reads, before the body is read; `400` keyed on the field: `document` missing, `null`, not text, or not an id (`"Not a valid id."`, which repeats nothing; a JSON number or `true` is refused, though DRF's own field would read either as an id), `kind` missing or not one of the four (`"Not one of the allowed values."`); `400 {"non_field_errors": [...]}` for a body that is not an object; `404` the document unknown or outside the caller's scope, and the same `404` for a narrowing the guard refuses as a widening (above); `403 {"detail": "Your role does not hold the 'manage_documents' permission."}` when narrowing the document would take read access from a role and the caller's role lacks `manage_documents` (above); `409 {"detail": "This document is already linked to this application. Nothing was changed.", "code": "document_already_linked"}`, whatever `kind` is sent; `409 {"detail": "This application already links a document of kind job_ad, and holds one at most. Remove that link first; outside Draft it cannot be removed. Nothing was changed.", "code": "job_ad_already_linked"}`, and the same with `resume_already_linked` or `cover_letter_already_linked`, the message naming the kind, for a second link of a snapshot kind; `401`; `404` the application; `429`. Nothing is written, and nothing is narrowed, for any of them |
| DELETE | `/api/applications/{id}/documents/{document_id}` | session, owner only | `204`, no body. The link goes; the document stays, and stays narrowed | `404` no link to that document on this application, or one to a document the caller cannot read, which stays; `409 {"detail": "This link records what was sent with the application, and is removed only while the application is a Draft. Nothing was changed.", "code": "snapshot_locked"}` for a `job_ad`, `resume` or `cover_letter` link while the status is anything but `"Draft"`; `401`; `404` the application; `429`. Nothing is written for any of them |
| POST | `/api/applications/{id}/meetings` | session, both roles, owner only; the meeting in the caller's role scope | `201` the linked meeting object (below). Body `{"meeting": "uuid"}`, required. Any status. A meeting may be linked to any number of applications, each owner's own. **The meeting is narrowed to the owner's role** in the same transaction, its transcript's chunks and its summary passages re-stamped (above) | `409 {"detail": "This application already links 100 meetings, the most one application can hold. Remove one to link another.", "code": "too_many_meetings"}` at `MAXIMUM_MEETINGS_PER_APPLICATION` (100) meetings the caller reads, before the body is read; `400 {"meeting": [...]}` missing, `null`, not text or not an id; `400 {"non_field_errors": [...]}` for a body that is not an object; `404` the meeting unknown or outside the caller's scope, and the same `404` for a narrowing the guard refuses; `403 {"detail": "Your role does not hold the 'manage_meetings' permission."}` when narrowing the meeting would take read access from a role and the caller's role lacks `manage_meetings`; `409 {"detail": "This meeting is already linked to this application. Nothing was changed.", "code": "meeting_already_linked"}`; `401`; `404` the application; `429`. Nothing is written, and nothing is narrowed, for any of them |
| DELETE | `/api/applications/{id}/meetings/{meeting_id}` | session, owner only | `204`, no body, at any status. The link goes; the meeting stays, and stays narrowed | `404` no link to that meeting on this application, or one to a meeting the caller cannot read, which stays; `401`; `404` the application; `429`. Nothing is written for any of them |

**The linked document object**, in the detail's `documents` and the document link's `201`:

```json
{"document_id": "uuid",
 "title": "Synthetic job ad: Graduate Data Analyst",
 "file_type": "pdf",
 "status": "Indexed",
 "kind": "job_ad",
 "linked_at": "2026-11-20T09:18:02+11:00"}
```

- `title`, `file_type` and `status` are the document's own, as `GET /api/documents/{id}` gives them;
  `status` is one of `DOCUMENT_STATUS_VALUES`. Only `"Indexed"`, `"Partially indexed"` and
  `"Indexing failed"` documents have stored text, so a job ad in any other status does not satisfy
  the rule for `"Applied"`. Never `file_path` or `content_hash`, for the reasons the document object
  gives, and never the extracted text.
- `kind` is the link's own, as stored. The link route stores only the four kinds, but the model and
  the database accept any text, as for every fixed list here (C-13, "Known and accepted", says so of
  the status and the source), so a link written another way can hold a blank kind, sent as `""`,
  or one outside the four, sent as it is. Such a link is tolerated, never a `500`, on every route
  that returns the detail (Benjamin's ruling, C-12, "Addition, S2-5", "Ruled after the reviews");
  no code in the repository writes one.
- **Order:** by kind, `job_ad`, `resume`, `cover_letter`, then `other`, then any blank or unknown
  kind; then by `linked_at`, then by `document_id`, since two links can share an instant. The
  phone's sync lists them in the same order ("CallReady — CR-06 sync").

**The linked meeting object**, in the detail's `meetings` and the meeting link's `201`:

```json
{"meeting_id": "uuid",
 "title": "Synthetic phone screen",
 "meeting_date": "2026-11-25",
 "linked_at": "2026-11-25T16:40:00+11:00"}
```

- Never the transcript, the attendees or the summary, which `GET /api/meetings/{id}` gives a reader
  of the meeting. **Order:** oldest `meeting_date` first, as the status history reads, then
  `linked_at`, then `meeting_id`.

**The rule for `"Applied"`** (rulings 1 and 4). `POST /api/applications/{id}/status` with
`"Applied"`, from any other status, is the `409 job_ad_required` above unless the application links
a document of kind `job_ad` that the caller's role reads and whose stored extracted text, the newest
row as the document detail shows it, is not blank once whitespace is stripped. The reply is the same
whatever the reason: no job ad, one without text, or one the caller can no longer read. Applied
already stored is the `200` that writes nothing, never refused. `POST /api/applications` with
`"Applied"` is the `400 job_ad_required` above: a new application links nothing. Every other status
is reached and created without an ad. The rule is checked when the status is written: a job ad
deleted afterwards takes its link with it and the application stays `"Applied"`.
`Application.change_status()` holds the same rule, so a loader that goes through the model meets it
too (`apps/applications/models.py`).

**The caps** bound the detail's two lists, which are not paginated: 50 documents and 100 meetings an
application, counting only the links whose document or meeting the caller reads. Links the caller
cannot read are not counted, so a role narrowed and widened again can show more than the cap.

**Deleting a linked document or meeting** through `DELETE /api/documents/{id}` or
`DELETE /api/meetings/{id}` removes its links with it, on every application, and answers exactly as
it did before S2-3. A link being written at the same moment either waits for the delete and is then
the `404`, or goes first and is removed by the delete (the views' docstring, "Locks"). Since C-19
(S3-0d) the document's uploader may delete it too, and a link that goes first and narrows the
document out of the deleter's scope makes the delete the `404`, which removes nothing (see "FR-15 —
document repository").

**Throttled and CSRF-checked** as the CR-01 section's writes are: the four routes spend from the one
`applications` budget per user, and a write from a session needs `X-CSRFToken`. Nothing is logged.

**Out of scope here:** pasting an ad's text into an application, creating a meeting from an
application (S6-4), and the prep card (CR-04).

## CallReady — CR-06 device tokens (S2-4, C-02)

CR-06 in the repository root's `docs/SPEC.md`: "Token sign-in". The design is
`docs/decisions/2026-11-29-C-02-device-token-sign-in.md` at the root, "Addition, S2-4": Benjamin's
nine rulings of 1 December 2026 and the design review's four constraints. The phone sends the
account's email and password once and gets a token, which it sends as `Authorization: Bearer
<token>`. The web app keeps the session cookie (D-21), unchanged. The views are
`apps/api/application_devices.py`, the tokens `apps/applications/device_tokens.py`, and the table
`docs/schema-v1.md` §1's `DeviceTokens`.

**Which way in each route takes** (ruling 2). A route accepts a token only if it names the token's
authenticator, and none does by default: `DEFAULT_AUTHENTICATION_CLASSES` is the session alone. No
route accepts both a token and a session. `apps/api/tests/test_configuration.py` compares the routes
that accept a token, a subclass of its authenticator included, with a list written by hand in
`apps/api/tests/cr06_routes.py` (`TOKEN_ROUTES`), presents a valid token, with no cookie, to every
other protected route and expects `401`, and presents a session to each token route and expects `401`.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| POST | `/api/auth/device-token` | none: anonymous, and never a session in place of the password | `201 {"token": "…43 characters…", "device": {"id": "uuid", "name": "Pixel 8", "created_at": "2026-12-01T20:15:00+11:00"}}`. Body `{"email", "password", "device_name"}`, JSON only. The token is in this reply and nowhere else, ever. Creates no session of its own and sets no cookie itself; what a request that carries a session cookie gets back is under "Cookies", below | `400` in DRF's shape for `email` or `password` exactly as login's (missing, blank, an address that is not an address, over 254 characters), and for `device_name`: missing; `null` (DRF's `"This field may not be null."`); a JSON number, boolean, list or object rather than a string (`"A device name must be text."`, which repeats nothing: `8` is refused, never stored as `"8"`); blank once trimmed; over 100 characters once trimmed; a NUL or a lone surrogate; or, anywhere in it, a character of Unicode's control (Cc), format (Cf), line separator (Zl, U+2028), paragraph separator (Zp, U+2029), private-use (Co) or unassigned (Cn) categories (`"A device name may not contain control characters, line breaks, invisible formatting characters, or private-use or unassigned characters."`). Format characters include the zero-width joiner, so a name holding an emoji sequence joined by one is refused; `401 {"detail": "Invalid email or password."}` and `403 {"detail", "code": "account_locked", "retry_after"}` exactly as login's, below; `409 {"detail": "This account already has 10 signed-in devices, the most one account can hold. Sign one out from the device list in the web app, then sign in again. No token was issued.", "code": "too_many_devices"}`; `415` a body that is not JSON; `429` past the `auth` rate |
| POST | `/api/auth/device-token/revoke` | a device token, and no session | `204`, no body: the calling token's own row is deleted, the phone's sign-out. The body is never read, so an id in it changes nothing, and another token of the same account is untouched | `401` (below) |
| GET | `/api/devices` | session, both roles, owner only; no token | `200 [device object, ...]`: the caller's own tokens, newest first by `created_at`, then by `id`, live and dead alike. Not paginated: an account holds at most 10 (below) | `401` |
| DELETE | `/api/devices/{id}` | session, both roles, owner only; no token | `204`, no body: that token is deleted, and its next request is the `401` | `401`; `403` CSRF; `429` past the `devices` rate; `404 {"detail": "No DeviceToken matches the given query."}` for another user's device and for an id that names nothing, the same body |

**The device object**, exactly these five keys:

```json
{"id": "uuid",
 "name": "Pixel 8",
 "created_at": "2026-12-01T20:15:00+11:00",
 "last_used_at": "2026-12-03T08:02:41+11:00",
 "valid": true}
```

- `name` is what the phone sent, trimmed: a label, never a hardware identifier (C-02, S4-2's row).
- `last_used_at` is the time a request with the token was last recorded, at most once an hour, so up
  to an hour behind the true last use. It equals `created_at` until then.
- `valid` is whether the token would be accepted now (below), worked out on every read and never
  stored. A dead token stays listed, with `valid` `false`, until it is deleted here or by the next
  sign-in.
- Never the token, its hash or the password fingerprint.

**The token** is 32 random bytes written as 43 characters of URL-safe base64. Only its SHA-256 is
stored, and a request's token is found by hashing it. Nothing logs a token, its hash or an
`Authorization` header, and no reply but the sign-in's `201` carries a token.

**Presenting a token.** `Authorization: Bearer <token>`, the scheme in any case, and nothing else: a
token in the query string, the body, a cookie or another header is not read. On a token route:

- **No `Authorization` header, or another scheme** (`Basic`, `Token`...): `401 {"detail":
  "Authentication credentials were not provided."}`, as for any request without credentials.
- **A Bearer value that is not a live token:** `401 {"detail": "This device is not signed in, or its
  sign-in has ended. Sign in again."}`, one body for a value that is malformed, the wrong length, not
  ASCII, unknown, revoked, expired, issued under an earlier password, or held by an account whose
  password is unusable. Nothing is written.
- **Both carry `WWW-Authenticate: Bearer`.** A session, with no token, is the first of the two.

The phone answers any `401` from a token route by deleting its token and asking for a sign-in, and
never treats a `403` as a sign-out (C-02, S4-2's row).

**What a token reaches.** `POST /api/auth/device-token/revoke` and, since S2-5, `GET /api/sync`
("CallReady — CR-06 sync", below). S6-4 adds the after-call note, on purpose as S2-5 added sync
(C-02, "What later tickets pick up"). Every other protected
route answers a token without a session with the session's `401`: a stolen token cannot list or
revoke devices, change a password, upload, ask, link, or generate a prep card (ruling 3). **A token
is its user and nothing more** (C-15): the user and their role are loaded with the token on every
request, as a session's are, so a role or permission changed between two requests decides the second.

**When a token stops working.** It is judged on its stored values before anything is written:

- **90 days without use** (ruling 4), counted from `last_used_at`. Because that is written at most
  once an hour, and never moved backwards, a token can stop up to an hour early, never late.
- **365 days after it was issued** (ruling 5), however much it is used.
- **Any change to the stored password** (ruling 6). Each token records a fingerprint, the SHA-256 of
  the stored password hash it was issued under, and is dead once that is not the account's. So the
  change route, the reset route, `manage.py changepassword` and retiring an account with an unusable
  password (D-89) each end every token on the account, and a token is dead while the password is
  unusable whatever its fingerprint. bcrypt salts each hash, so setting the same password again ends
  them too. So does a sign-in, on either route, that rehashes the stored password because the
  hasher or its work factor changed, as it ends the account's other sessions: over-cautious, not
  unsafe. The fingerprint does not use `SECRET_KEY`, so rotating the key ends no token.
- **Revoked**: by the phone itself, or through `DELETE /api/devices/{id}` with a session. The web
  app's Devices page, at `/devices`, lists the account's devices and revokes one through that
  route (S7-1f). A password change ends every token on the account.

**The sign-in shares login's decision** (ruling 7). The credential and lockout decision is login's
own code, `LoginView.decide_credentials`, run for both routes, so every refusal is login's reply for
the same cause, byte for byte, and **one failure counter serves both routes**: failures on either
count toward one lock, a lock set through either refuses both, and a success on either clears it.

- **`401`** for an unknown address, a wrong password, a locked account whose password was also wrong,
  and a locked account past the notice ceiling whatever the password. **`403 account_locked`** only for
  the right password on a locked account within the ceiling, with `retry_after`. An unknown address
  writes nothing. A lockout writes its `LoginAttempts` row; an attempt during a live lock is counted
  and never extends it (FR-02, FR-03, D-25, D-26, D-130).
- **A lock stops new sign-ins, on both routes, and nothing else**: a phone already signed in keeps
  working while its account is locked (C-02's design).
- **The password must still be the one checked** (the design review's third constraint). If a
  password change commits after the password was verified and before the account's row is locked,
  no token is issued and the reply is the ordinary `401`, with nothing counted and nothing cleared.
- **A device sign-in does not write `last_login_at`**, which only the web login's session start
  writes; so it also leaves a pending password-reset link working, unless that sign-in upgrades
  how the password is stored, which ends the link as it ends the tokens.

**At most 10 live tokens on an account** (`MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT`). Under the account's
row lock the sign-in deletes the account's dead tokens, then counts the rest; at 10 it is the `409`
and no token is issued. The `409` comes only after the password and the lock have passed, so only
the right password on an account that is not locked meets it, and it clears the failure counter as a
success does. Because dead tokens go first, a password change, which ends every token, never fills
the limit. Two sign-ins at once take turns on the row, so the limit is never passed.

**The order of refusals.** On the sign-in: the `auth` rate's `429`, the `415`, the `400`s (every field,
the device name included, before any password is checked, so a bad name never costs a failed
attempt), login's `401` and `403`, the third constraint's `401`, then the `409`. On the self-revoke:
the `401`. On the device list: the `401`. On the device delete: the `401`, the CSRF `403`, the
`devices` rate's `429`, then the `404`.

**Cookies.** Neither the sign-in nor the self-revoke creates a session of its own, calls anything
that sets a cookie, or reads or writes `request.session` in its code. The project's session
middleware (`config/middleware.py`, Django's with two changes since S3-2b; `SESSION_SAVE_EVERY_REQUEST`)
still acts on a session cookie a request carries, and on these two routes there are four cases:

- **No cookie**, as the phone sends: no `Set-Cookie` on any reply, and no session query.
- **A cookie naming a live session:** that session's cookie comes back refreshed, under the same
  key. It is the session the browser already held; neither route signs anyone in or out.
- **A cookie naming no live session** (made up, expired, or ended by a sign-out): the cookie is
  deleted (`Set-Cookie` with an empty value and `Max-Age=0`) and no session row is written, as on
  every session-authenticated `/api/` route. The sign-in still answers on the password alone. It
  costs one query, the read of the row the cookie names. Until S3-2b, Django's own middleware wrote
  a new, empty, signed-out session row here and sent its cookie under a new key, because neither
  route loads the session; since S3-2b the middleware loads the session a cookie names before it
  decides whether to save, on every route, the sync, the web app's pages and an unmatched path
  included (C-02, the S3-2 row).
- **A cookie that cannot be a session key:** anything but 32 characters, each a lower-case ASCII
  letter or a digit, the shape of every key the database engine makes. It is treated as no cookie:
  deleted, with no query. Before S3-2b such a value of 8 characters or more was looked up, and one
  holding a NUL made the lookup fail with a `500` (`security-reviewer`, S3-2b).
- **On a `5xx` reply** the middleware saves nothing, as Django's does: no row is written, and a
  well-shaped cookie naming no live session is left as it was, not deleted.

**CSRF.** A token request carries no cookie, and a browser never adds an `Authorization: Bearer`
header by itself, so the token routes run no CSRF check. The device delete, a session's unsafe
request, needs `X-CSRFToken` as every other one does (D-21).

**Throttled.** The sign-in is counted in `auth`, per client address, on the budget login,
registration and the two reset routes share (Stage 5 item 5's table), refused requests included.
The device delete is counted in `devices`, per user, at `DEVICE_THROTTLE_RATE` (30 a minute). The
self-revoke and the device list are not throttled.

**Every reply is never cached** (D-76), the sign-in's `201` included.

**Out of scope here:** sync (S2-5, the next section); the after-call note (S6-4); the web app's page that lists and
revokes devices (the front end's, built in S7-1f at `/devices`; the `409`'s "device list in the web app" is that page);
the phone's storage, sign-out and handling of a `401`
(S4-2); and, for hosting (S3), the proxy count the
`auth` rate depends on, keeping the `Authorization` header out of the proxy's access log, and
deleting every device token after a database restore (C-02, "What later tickets pick up").

## CallReady — CR-06 sync (S2-5, C-12)

CR-06 in the repository root's `docs/SPEC.md`: "pull of every application with its contacts and
numbers, and the prep cards of live applications, into Room (C-12)". The design is
`docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md` at the root, "Addition, S2-5": Benjamin's
rulings before the build, **one reply with no paging** and **the titles of linked documents and
meetings**; what was decided within the plan and in the build; his rulings after the reviews, that
**one reply stands with its size corrected** and that **a link with a blank or unknown kind is
tolerated**; and what is known and accepted. The phone replaces its read cache from the reply in one
write transaction (C-12, "The cache"). The view is `apps/api/application_sync.py`.

| Method | Path | Auth | Success | Failures |
|---|---|---|---|---|
| GET | `/api/sync` | a device token, and no session; both roles; owner only | `200 [application, ...]`: every application the token's user owns, each with its contacts and their numbers, the titles of the documents and meetings linked to it that the user's role reads now, and its prep-card state (below). A JSON list, `[]` for an account with none. Not paginated: `MAXIMUM_APPLICATIONS_PER_OWNER` and the other caps of the CR-01 and CR-02 sections bound it | `401 {"detail": "Authentication credentials were not provided."}` with no `Authorization: Bearer` header, a session alone included; `401 {"detail": "This device is not signed in, or its sign-in has ended. Sign in again."}` for a Bearer value that is not a live token (the CR-06 device tokens section's one body); both with `WWW-Authenticate: Bearer`; `429` past the `sync` rate, whatever the method; `429 {"detail": "A sync for this account is already running. Nothing was sent; try again in a moment.", "code": "sync_in_flight"}` with `Retry-After: 60` while a sync of the same user is still running; `429 {"detail": "The server is busy with another sync. Nothing was sent; try again in a moment.", "code": "sync_busy"}` with `Retry-After: 60` while another user's sync holds the server's one slot (below, "One sync at a time"); `405 {"detail": "Method \"POST\" not allowed."}` (naming the method sent), with `Allow: GET`, for any other method once the token and the rate have passed, `HEAD` and `OPTIONS` included |

**A device token, and no session** (C-02, rulings 2 and 3). `Authorization: Bearer <token>` is the
only way in. A signed-in browser session is the first `401` above, and a request carrying both a
session cookie and a token is answered for the token's user: the session is never read. A token is
its user and nothing more (C-15): the user and their role are read on every request.

**Owner only, whatever the role** (C-13, C-15). The reply holds the token's user's own applications
and nothing of anyone else's. No permission code is checked; an Administrator's token returns that
Administrator's applications and no more.

**The order of refusals:** a `401` (no credentials, or a token that is not live), then the rate's
`429`, then the `405` for any method but `GET`, then the slots' `429`s (`sync_in_flight`, then
`sync_busy`), then the `200`. The rate is counted once the token has passed and before the method
is looked at: a request refused with the `401` spends nothing of it, every other request spends
one, a `405` and a slot's `429` included, and past the rate a refused method gets the rate's `429`,
not the `405` (C-12, "Addition, S2-5", "Known and accepted").

**One sync at a time** (S3-2b; C-21, ruling 5; C-12, "Addition, S3-2b", and Benjamin's rulings on
the measurement). A user has at most one sync in flight, and the whole server at most one
(`MAXIMUM_SYNCS_IN_FLIGHT`), across every user. Past either, the request is refused at once, before
any read:

- **`429` with `code` `sync_in_flight`**: a sync of this user's is still running, from this phone or
  another of the account's.
- **`429` with `code` `sync_busy`**: another user's sync holds the server's slot.
- Both carry `Retry-After: 60` (`SYNC_REFUSED_RETRY_SECONDS`) and the body `{"detail", "code"}`; the
  rate's `429` has DRF's body, `detail` alone, so a client tells the three apart by `code`. Both codes
  are server constants (`SYNC_IN_FLIGHT_CODE`, `SYNC_BUSY_CODE` in `apps/core/constants.py`).
- **Neither is a sign-out.** Nothing changed and nothing was sent; the phone keeps its cache and its
  token and tries again later (S4-3 builds that side).
- A sync's slots are held until its reply has been handed to the server, not only until the reply
  is built: past the rendering, until the WSGI server has taken the bytes and closed the response.
  Under Waitress that is once the reply sits in Waitress's own buffer, before the client has read
  it all. At the account limits, measured through the proxy, the server's slot was free again
  between 9.7 and 14.5 s after the request in three runs on the working tree's code, one of them
  with a client whose last byte came 63.9 s after the request. It was free again between 10.2 and
  13.7 s on the second rebuilt image on mains power, and between 26.3 and 31.7 s in one run on the
  first rebuilt image with the laptop on battery. A client that gave up after 3 s did not free it
  sooner, since the reply is still built (C-12, "What S3-2b built").

**The application in the reply.** The detail route's fields under the detail route's names (the
CR-01 section's application object), then four keys of the sync's own:

```json
{"application_id": "uuid",
 "role_title": "Graduate Data Analyst",
 "employer": "Example Logistics Pty Ltd",
 "role_type": "Graduate",
 "source": "Seek",
 "source_url": "https://jobs.example.com/listing/12345",
 "status": "Contacted",
 "applied_on": "2026-11-20",
 "closes_on": null,
 "next_step": "Phone screen with the recruiter.",
 "next_step_due": "2026-12-05",
 "resume_version_label": null,
 "notes": null,
 "created_at": "2026-11-20T09:15:00.123456+11:00",
 "updated_at": "2026-11-21T14:02:11.654321+11:00",
 "contacts": [{"contact_id": "uuid",
               "name": "Pat Placeholder",
               "organisation": "Example Talent Partners",
               "role": "Recruiter",
               "email": null,
               "phone_numbers": [{"phone_number_id": "uuid", "e164": "+61370102481", "label": "desk"},
                                 {"phone_number_id": "uuid", "e164": "+61491570156", "label": null}]}],
 "documents": [{"document_id": "uuid", "title": "Synthetic job ad: Graduate Data Analyst", "kind": "job_ad"}],
 "meetings": [{"meeting_id": "uuid", "title": "Synthetic phone screen", "meeting_date": "2026-11-25"}],
 "prep_card": null}
```

- **Every level carries exactly these keys**, and nothing else at any depth.
- **A blank text field is `null`, never `""`**, at every level, `source` above all (C-13, which was
  written when the phone failed to read an empty source; since S4-1 (8 December 2026) it reads an
  empty or null source as not recorded, and the sync still sends `null`). This is where the sync
  differs from the detail route, which sends `""`. The values that may be `null`:
  - on the application, `role_type`, `source`, `source_url`, `next_step`, `resume_version_label` and
    `notes` when not recorded, and the dates `applied_on`, `closes_on` and `next_step_due`;
  - on a contact, `organisation`, `role` and `email`; on a number, `label`.
  - The texts the routes require are never `null` through them: `role_title`, `employer` and
    `status`; a contact's `name`, stored as `"Hiring Panel"` when given none; a number's `e164`; a
    linked document's `kind`. A write that does not pass through the routes, such as a loader, a
    shell or one of the bypasses `apps/applications/models.py` names, can leave one of them `""`:
    the routes refuse a blank there, but not every model write does, and the database refuses none.
    The sync then sends it as `null`, by the same rule. A linked document's or meeting's `title` is
    the same: required by the platform's routes, `null` only if a write outside them left it blank.
    No code in the repository writes any of them blank.
  - Never `null`: the ids, `created_at`, `updated_at`, `meeting_date`, and the three lists, which are
    `[]` when empty. `prep_card` is always `null` for now (below).
  - Only the empty string is blank. The routes trim what they store, so a text of spaces alone never
    reaches the database through them.
- **The same values as the detail route, written the same way:** ids in the hyphenated form, never
  holding a colon (C-12 relies on that to tell a demo id apart); a date `YYYY-MM-DD`; a time ISO
  8601 in the server's time zone, as DRF writes it. `status` and `source` are sent as stored: the
  routes store only the eight statuses and the five sources, spelled as the CR-01 section lists
  them, and `source` is `null` when not recorded. A value written around the routes, which the model
  and the database do not refuse (C-13, "Known and accepted"), is sent as it is, `null` when blank.
- **`created_at`** is what the phone uses for "most recent" in place of the random id: its
  application lists, and its choice among several applications matching one caller, break their
  ties on `created_at`, and the id comes only last (C-12, "The cache", the bullet "'Most recent' no
  longer comes from the id").
- **`documents`**: each linked document the user's role reads now, read through the platform's
  `scoped_documents` exactly as the detail route reads them (C-14, C-15): its `document_id`, `title`
  and `kind`. The routes store only `"job_ad"`, `"resume"`, `"cover_letter"` and `"other"`, but the
  model and the database accept any text, as for every fixed list here (C-13, "Known and accepted",
  says so of the status and the source): a link whose kind is not one of the four is sent with its
  kind as stored, and one whose kind is blank with `null`, and either sorts after the four (below). Such a link is tolerated rather than a `500` by Benjamin's ruling
  (C-12, "Addition, S2-5", "Ruled after the reviews"); no code in the repository writes one. A link
  whose document the role cannot read is left out with no stub, no count and no other trace, and so
  is a meeting link likewise. A role changed between two syncs decides the second.
- **`meetings`**: each linked meeting the role reads now, by role and never by attendance: its
  `meeting_id`, `title` and `meeting_date`.
- **`prep_card`** is `null` on every application until S6-2, which fills it for live applications
  (C-12, "Addition, S2-5", "Decided within the plan": the key is in the reply from the start so the
  phone's reader does not change).

**Order.** The applications newest first by `created_at`, then by `application_id` for two created in
one instant, as `GET /api/applications` orders them. Under each, the detail route's orders, by the
detail route's own key functions: contacts by `name`, then `contact_id`; a contact's numbers by
`e164`, then `phone_number_id`; documents by kind (`job_ad`, `resume`, `cover_letter`, `other`, then
any blank or unknown kind), then by when each was linked, then `document_id`; meetings by
`meeting_date`, then by when each was linked, then `meeting_id`. Names compare by Unicode code point,
so `"Bea"` comes before `"alex"`, the same on every database.

**Never sent, at any depth:** the owner, or any user's id, name or email; `changed_by` and the whole
status history, `status_events` (C-12, "Addition, S2-5", "Decided within the plan": the phone has
no table for it in the first release); a number's `valid` flag, which the detail route computes and
the phone does not hold; a linked
document's extracted text, stored file, path, `file_type`, `status`, `content_hash` or
`visible_to_roles`; a meeting's transcript, summary or attendees; the time a link was made;
anything of a device token. A test scans the whole reply for these keys and for the owner's email,
the extracted text, a stored file's path, the transcript and the token's values.

**One snapshot.** The reply is one state of the data, never part before and part after a write that
lands while it is being read: its reads run in one transaction opened for them, whose first
statement is `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`, so every read sees the
database as it stood at the first, and the sync can write nothing. The reads take no row locks: no
write waits for a sync, and a sync waits for no write. A write committed while a sync is being read
is in the next sync, whole; for the same reason a document or meeting narrowed while a sync is being
read can still be in that reply, which is the state when its reads began. The token is judged once,
before that transaction opens, in its own autocommitted statements (the CR-06 device tokens
section's hourly `last_used_at`), and not again: so a token revoked while a sync is being read does
not stop that sync (C-12, "Addition, S2-5", "Known and accepted", has both). The route relies on
requests not being wrapped in a transaction
(`ATOMIC_REQUESTS` is off, and a test pins it): nested in any other transaction it refuses, a `500`,
rather than read without its snapshot, and a test turns `ATOMIC_REQUESTS` on and gets that refusal.

**Throttled** in its own scope, `sync`, per user, at `SYNC_THROTTLE_RATE` (10 a minute): two phones of
one account share one budget, and another account's budget is its own. A `429` carries DRF's body and
`Retry-After`.

**No cookie and no CSRF.** A token request carries no cookie and gets none back; a browser never adds
an `Authorization: Bearer` header by itself, so the route runs no CSRF check. What the session
middleware does with a cookie a request does carry is the same here as on the device token routes
(the CR-06 device tokens section, "Cookies"): since S3-2b a cookie naming no live session is
deleted and writes no row.

**Every reply is never cached** (D-76), the `200` included. **Nothing is logged.**

**The size of the reply**, measured at S3-2b through the proxy (C-12, "Addition, S3-2b"). The whole
reply is built in memory before it is sent. At the caps (2,000 applications, 50 contacts each, 10
numbers each), with every optional text empty and nothing linked, it is 108,814,001 bytes of JSON:
each number's entry is 93 bytes and a comma when its E.164 form has 12 characters and it has no
label. Building and rendering it raised the server process's memory by about 1 GB. On one laptop
it took 12.2 to 14.2 s to the first byte on the image before S3-2b, 10.9 to 12.7 s with S3-2b's
code (mounted from the working tree, and on the second rebuilt image on mains power), and 26.9 to
28.9 s on the first rebuilt image with the laptop on battery. The proxy does not compress it.
Benjamin kept one reply (C-12, "Addition, S2-5", "Ruled after the reviews"), set the whole-server
figure at one sync at a time ("One sync at a time", above), and left the caps to be decided at
S3-4b (C-12, "Benjamin's rulings on the measurement"). Only the account's owner, signed in with a
session, can add applications, contacts or numbers; a token cannot. The number of database queries
is fixed, whatever the number of applications, contacts, numbers or links.

**Out of scope here:** generating and filling prep cards (S6-2); the phone's cache tables and its
replacement of them (S4-1, S4-3); the after-call note (S6-4).
