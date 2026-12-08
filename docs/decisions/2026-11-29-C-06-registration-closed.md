# C-06: registration is closed in every deployment reachable from the internet

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: CR-07, S3-3, every hosted deployment

## Decision

Registration is disabled by a setting in every deployment reachable from the internet. The single account is created from the command line (`manage.py createsuperuser`, as `backend/README.md` describes).

[5 December 2026, C-19: there are two accounts, both Benjamin's, and both are created from the command line. The second one's role is then set to Applicant on the role-management page by the first. `docs/SPEC.md`'s row for this decision now says "Both accounts". Registration stays closed; nothing else in this decision changes.]

## Why

CallReady is a single-user product (SPEC section 3). The platform's `/api/auth/register` is open by design (FR-01) and gives every registration the Employee role. On an internet-facing server that would let anyone who finds it create an account and read whatever Employees can see.

## Constraints on the build

- The switch is built and tested in S3-3: tests prove `/api/auth/register` refuses when closed.
- [Stage 2 audit, 2 December 2026, for S3-3.] Registration is open in code today, and every registration becomes an Employee. Since Stage 2 such an account can own applications, sign a phone in and sync. S3-3 decides what the setting does when it is unset, closed or open; this note says only that there is a setting. The switch also changes the open-route lists in `backend/apps/api/tests/test_rbac.py` and the web app's register page. [7 December 2026: S3-3 built the switch, and registration is closed in code unless `REGISTRATION_OPEN` is on; "Addition, S3-3", below.]
- FR-01's code and tests stay. The server remains multi-role in code; the setting closes the route, it does not remove it.
- Anything that could reopen registration goes to `security-reviewer`.

## Addition, S3-3 (7 December 2026): the switch as built

S3-3 meets the first constraint above, and the second except for the web app's register page, which is S7-1g's. What follows records Benjamin's rulings and what `django-backend` built. Where a sentence rests on the builder's report and not on the orchestrator's own reading of the code, it says so.

### Benjamin's rulings (7 December 2026)

1. **Unset means closed.** The setting is `REGISTRATION_OPEN`, read from the environment. It is off when unset, empty or unreadable, and only a recognised true value opens it.
2. **Closed, `POST /api/auth/register` answers 403 with a fixed sentence and a named code, `registration_closed`.** The code is a server constant beside the sentence. The web app reads `code`, never `detail`.
3. **A hosted instance cannot open it.** With `CALLREADY_HOSTED` on, the start-up check refuses a configuration with registration open (C-21's item for S3-3).
4. **S3-3 is server-only.** The web app's half is its own ticket, S7-1g: the register page and the three links to it (navigation, home page, sign-in page), done before S3-4c.
5. **There is no test settings module.** The suite turns registration on with a fixture in `backend/conftest.py`, and the setting is read per request.
6. **`deploy/compose.yml` never passes `REGISTRATION_OPEN`,** with a test of that.
7. **The web app learns that registration is closed from a new field, `registration_open`, on `GET /api/auth/lockout-policy`.** He ruled this the same day, after the orchestrator reported that a signed-out page reads nothing today that says it: `GET /api/auth/me` answers 401, and the lockout-policy reply held two numbers. The alternatives put to him were to remove the three links for everyone, to leave them and show the refusal only after the form is sent, or a new open route.

### What was built

- **The setting** (`backend/config/settings.py`). `REGISTRATION_OPEN` is `True` only when the environment's value is ASCII throughout and, once any space, tab, carriage return, line feed, vertical tab or form feed around it is removed, is one of `true`, `on`, `ok`, `y`, `yes` or `1` in any letter case. Every other value, and no value, gives `False`. As first built, the value was trimmed with `str.strip()`, which removes all white space, before it was tested for ASCII, so a true word padded with a no-break space, another non-ASCII white-space character or one of the ASCII separators 0x1C to 0x1F opened registration (`security-reviewer`'s run); in the fix round, at the orchestrator's request, the ASCII test moved before the trim and the trim was limited to the six characters named above. The builder chose the six spellings, which are the ones django-environ lists as true, and chose not to use `env.bool`; by its report, django-environ 0.14.0's `env.bool` reads any whole number other than 0 as true and follows a value starting `$` to another variable.
- **One reader** (`backend/apps/core/registration.py`, `registration_is_open()`), used by the register route, the lockout-policy route and the start-up check. It reads the setting at each call and counts only the boolean `True` as open.
- **The closed reply.** `403 {"detail": "Registration is closed on this server. No account was created.", "code": "registration_closed"}`. The check is the first statement of `RegisterView.post`, before the body is read. The constants are `REGISTRATION_CLOSED_CODE` and `REGISTRATION_CLOSED_MESSAGE` in `backend/apps/core/constants.py`. The sentence's wording is the builder's. The route stays open to anyone and in the `auth` rate scope, so a refused request still counts against that budget and a spent budget still answers 429 first.
- **The start-up check.** `hosted.E007` in `backend/apps/core/checks.py`, tested through the check function, `manage.py check` and a fresh load of `config/wsgi.py`.
- **The field.** `GET /api/auth/lockout-policy` answers `{"lockout_threshold", "lockout_duration_seconds", "registration_open"}`; the third is a JSON boolean from the same reader. A hosted instance says `false` wherever the start-up check runs, because `hosted.E007` refuses to start one with registration open; C-21's S3-5 item 8 records two deliberate ways around that check. It tells any caller whether registration is open, which the closed 403 tells them too.
- **The suite.** An autouse fixture, `registration_open` in `backend/conftest.py`, opens registration for every test, so FR-01's tests stay as they were. A new file, `backend/apps/api/tests/test_cr07_registration_switch.py`, tests the closed route and proves the default without the fixture: `config/settings.py` executed afresh with the variable absent, and a new Python process, each give `False`.
- **`test_rbac.py`.** Register stays in `OPEN_ROUTES`, and a second map, `OPEN_ROUTE_STATUS_REGISTRATION_CLOSED`, holds the closed state's replies.
- **The deployment files.** `test_compose_never_passes_registration_open` and `test_neither_the_example_nor_the_readme_sets_registration_open` in `backend/apps/core/tests/test_hosted_deployment_files.py`.

### `deploy/.env` can still carry the value to the container

The server service in `deploy/compose.yml` loads the whole of `deploy/.env` through `env_file`. So a line `REGISTRATION_OPEN=True` there reaches the server although `compose.yml` never names the variable. By the code, `hosted.E007` then stops it: the entrypoint's `manage.py check` exits before Waitress starts, and a WSGI server that imports `config.wsgi:application` gets `ImproperlyConfigured`. This was not run in a container. [7 December 2026: S3-4a's proving run ran it in a container; C-22, "The proving run".] The two ways around the start-up check that C-21's S3-5 item 8 already records get around this one too.

### Other ways an account is created

By the builder's search of the code, no route other than `POST /api/auth/register` creates an account for an anonymous caller. `createsuperuser`, `shell` and `loaddata` create accounts from the command line and are not covered by the switch; both accounts are made with `createsuperuser` (C-19). The demo loader, the password-reset routes and the device sign-in use existing accounts only, and Django's admin is not installed. `security-reviewer` confirmed this by its own search in S3-3: in non-test code only `RegisterView.post` creates a user, no signal is connected, none of the project's seven management commands creates one, and only `UserRoleView` changes a role. [7 December 2026: S3-4a added two management commands, `deployment_fingerprint` and `after_restore`; neither creates a user (`requirements-auditor`'s reading in S3-4a).]

### The web app until S7-1g

Nothing under `backend/frontend/` changed. By the builder's reading of `Register.jsx` and `utils/fieldErrors.js`, which was not run, a visitor who sends the form to a closed server sees "Could not create your account" with "You do not have permission to do that." The three links to the page are still shown. S7-1g changes both. [8 December 2026: it has; "Addition, S7-1g", below.]

## Addition, S7-1g (8 December 2026): the web app's half

Built by a `react-frontend` subagent, by Benjamin's word of 8 December 2026 and root `CLAUDE.md` as it stands since that day. This section rests on the builder's report and test runs, on `security-reviewer`'s reading of the code and on `requirements-auditor`'s two rounds, except where it says what Benjamin approved, was told or ruled, which rests on the orchestrator's exchanges with him; the orchestrator read the reports and ran one thing itself, the eleven server test files that read front-end files, after the first audit round's fixes (364 passed).

- **How the web app learns.** The app asks `GET /api/auth/lockout-policy` once per load, when it first finds nobody signed in, in one place (`src/auth/RegistrationProvider.jsx`), and the sign-in page uses that same reply for its lockout numbers. Only the JSON boolean `true` in `registration_open` counts as open. A signed-in user makes no such request.
- **The three links** to `/register` (the navigation, the home page, and "Create one" on the sign-in page) are shown only when the server has said registration is open. They are not shown while the request is pending, when it says closed, when the field is missing or is anything but `true`, or when the request fails.
- **The register page.** Closed, it says so and offers no form: the heading "You cannot create an account here" and the sentence "Accounts on this server are created by its administrator." While the answer has not arrived it shows a loading line. If the request fails it says it could not check and offers "Try again"; it shows no form and does not say registration is closed. Open, it shows the form as before. Benjamin approved the wording on 8 December 2026.
- **A submit refused as closed.** If the form was shown and the server answers 403 with the code `registration_closed`, the page replaces the form with the closed notice. It compares the code with its own copy and never reads or shows the server's sentence. A 403 without that code behaves as before.
- **The copy of the code** is `REGISTRATION_CLOSED_CODE` in `src/constants.js`. Two server tests hold it equal to the server's: `test_front_end_constants_agreement.py`, and `test_in_flight_codes_agreement.py`, which now also looks in `apps/core/constants.py`, where this code is defined.
- **One behaviour of the platform changed with it.** Until now the sign-in page asked for the lockout policy only after a first failed attempt (D-130). Each load of the app with nobody signed in now makes one request to that open, unthrottled route, and asks again only when the user acts: "Try again" on the register page, or a failed sign-in when no usable reply has arrived yet. When he made ruling 7 above, Benjamin was told that the navigation and the home page would ask the route too, one extra request per signed-out page; ruling 7's text does not record it. As built, the request is made once per load and shared by every page. D-130 carries a dated note. One consequence, from `security-reviewer`'s reading: the sign-in page's warning now uses the numbers read when the app loaded, so a tab left open across a server restart that changes the lockout warns by the old numbers until it is reloaded. The server enforces the real lock either way.
- **The API contract** has two sentences that S7-1g made out of date: that the web app "restates neither yet", and that the page asks for the policy "after the first failed attempt". `backend/docs/api-contract.md` was being edited by another lane, so by Benjamin's word of 8 December 2026 that lane adds the two dated notes, from text the orchestrator gave him.
- **Tests.** 32 new front-end tests in `tests/registrationSwitch.test.jsx`. 24 existing test files and the shared test helper `tests/fakeApi.js` changed, most of them because every signed-out page now makes the policy request. The builder broke seven behaviours in turn, in eight runs, saw tests fail for each, and restored the files each time: a link shown while the request is pending; the form shown on the closed page, in two ways; the server's sentence shown; any truthy value read as open; the page closing on the server's sentence instead of its code; the sign-in page not asking again after its policy read was refused; and the page requiring the server's sentence as well as its code. The two before the last were added after `requirements-auditor`'s first round found that no test proved them, and the last after its second.
