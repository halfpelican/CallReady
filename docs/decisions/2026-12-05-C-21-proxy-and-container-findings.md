# C-21: the proxy and the containers: what Caddy, Docker, Django and Waitress do (S3-2)

Date: 2026-12-05
Decided by: Benjamin, on the points under "Benjamin's rulings". Researched by `docs-researcher` for S3-2
Status: Findings for S3-2, with Benjamin's rulings of 5 December 2026 on S3-2's plan, and his note of 6 December under ruling 3. The findings themselves decide nothing. "What S3-2a built and measured", at the end, records what S3-2a built and ran
Affects: CR-07; C-02, C-03, C-10, C-12, C-13, C-16, C-20; S3-2a, S3-2b, S3-2c, S3-3, S3-4a, S3-4b, S3-4c, S3-4d, S3-5, S3-6, S4-2, S4-3. The research itself changed no code and installed, started or provisioned nothing. S3-2a's code and its runs on this machine are recorded in "What S3-2a built and measured"

## What was asked

S3-2 builds a Linux container for the server and a Compose file with three services: the server (Django 5.2 under Waitress 3.0.2), the database (PostgreSQL 16 + pgvector) and an HTTPS reverse proxy. It runs on Benjamin's Windows 11 machine first, then on a VM (C-03, "Addition, S3-1"; C-20). The questions:

1. Caddy as the proxy: version, image tag, timeouts, buffering, the upload cap, long requests, a large reply, forwarded headers and whom it trusts.
2. Caddy's access log: off by default or not, and whether it hides `Authorization`, `Cookie` and `Set-Cookie`.
3. Certificates: a public domain on a VM; Caddy's local CA on this machine; one Caddyfile for both.
4. Published ports on Docker Desktop: loopback binding, the client address the proxy sees, unpublished services.
5. Django behind a proxy that ends TLS, and DRF's `NUM_PROXIES`.
6. The Compose instance and the development servers on one machine: cookies, HSTS, and which local hostname to use.
7. Waitress in a container: its proxy settings, and how it stops.
8. The images to pin, and a non-root user with writable volumes.

## Benjamin's rulings (5 December 2026)

Benjamin ruled on S3-2's plan the same day, in two rounds: the first before these findings were in, the second on them.
This section is the orchestrator's record. Quoted text is his own. The backlog lines for S3-2a, S3-2b, S3-2c, S3-4c, S4-2
and S4-3 carry his approved wording.

**1. S3-2 is three tickets.** S3-2a: the container, the Compose file, the proxy, the settings and a start-up check.
S3-2b: the sync caps and their measurement (C-12), and the session-row fix (C-02). S3-2c: the three faults C-13 found across
the platform. His addition: "S3-2a must also settle C-13's fourth item: rate-limit counters are per process, so the WSGI
server's worker count is chosen and recorded with that in mind." His addition to the S3-2a line: "Only the proxy's port is
published, never Django's own (C-03)."

**2. HTTPS only, on this machine as at go-live.** The proxy serves HTTPS from its own local certificate authority, and
plain HTTP only redirects. His conditions: "docs-researcher confirms certificate transparency on Android 17 with a locally
issued certificate before S4-2 relies on it; the local authority's key and certificates are never committed, and release
builds trust no local authority; the local proxy sends no HSTS header, because the other checkout serves plain HTTP on the
same host names."

**3. How the server learns the client's address: Waitress trusts the proxy.** Waitress is started with `--trusted-proxy`
and `--trusted-proxy-headers` (finding 7 below). Django sets no `SECURE_PROXY_SSL_HEADER`. His conditions: "NUM_PROXIES
stays explicitly 0, with a test, because an unset value keys the rate limit on a header the client controls; the proxy is
trusted by a fixed address where Compose allows, and a wildcard only on a network holding the proxy and the server alone;
the smoke check sends a forged X-Forwarded-For through the proxy and the login record shows the real address."

[6 December 2026, Benjamin, after S3-2a's run and its two reviews. The last condition cannot be met on this machine. Docker
Desktop gives the proxy the address of its own network gateway for every client, so the client's real address never reaches
the container. Benjamin's ruling: "Accept locally, re-test in S3-4c." Locally the condition is taken as met by this: the
forged value is ignored, and the address the proxy saw is recorded. That address is the gateway's, not the client's. He
added: "The dated note under ruling 3 also says what this means while the instance runs on Docker Desktop: every client
shares one sign-in rate bucket and the login record stores the gateway's address. S3-4a's runbook states that, and S3-4d
reviews it before real data goes in." Only requests from this machine were tried; that the phone's routes arrive from the
same address is inferred.]

This corrects three earlier records, which said the proxy count goes to 1: the comment on `NUM_PROXIES` in
`backend/config/settings.py`, C-02's row for S3-2, and C-20's "What S3-2 to S3-5 need from this". S3-2a corrects the comment
and adds a dated line to C-02 and C-20.

**4. The local address is `https://callready.localhost:<port>`.** A name under `.localhost` keeps the instance's cookies
apart from the development servers at `localhost` and `127.0.0.1` (finding 6 below). How the phone reaches the instance
stays with S3-4a.

**5. A second sync is refused with 429 (S3-2b).** "429 with Retry-After for both. Two named codes in the body, as
transcription has (in flight for this user; busy for the whole server), defined as server constants so the phone's copy can
be pinned by the agreement test. The whole-server figure is set after the measurement. The phone treats neither as a
sign-out." His wording for the session-row fix names the routes: "On the device sign-in, the self-revoke and sync, the
routes that never load the session, a request whose session cookie names no live session writes no session row (C-02), with
a test for each."

**6. The demo set is not in the image.** It is "mounted read-only by a one-off command in the runbook. Conditions: valid
only before S3-6, while the server holds no real material; loaded into one of the two accounts, never a further one; the
command shares the server's media volume, and S3-2a confirms whether it needs the provider keys and spends embedding
credit."

## For later tickets (6 December 2026)

These items come from S3-2a's two reviews (`security-reviewer` and `requirements-auditor`) and from Benjamin's rulings
above. Where an item is a reviewer's proposal and not a ruling, the ticket's plan puts it to Benjamin. An item is closed in
one of two ways: it is done and the evidence is named, or Benjamin's dated word says it is not to be done. The backlog lines
for S3-2b, S3-3, S3-4a, S3-4b, S3-4c, S3-4d, S3-5 and S4-2 point here. The lists are what the two reviews raised, not a full list of each
ticket's work.

**S3-2b**

1. The sync reply at the account limits is sent through the proxy, not only to the server, when it is measured (C-12).
   [6 December 2026: done. C-12, "Addition, S3-2b", has the runs.]

**S3-3**

1. With `CALLREADY_HOSTED` on, the start-up check refuses a configuration that leaves registration open, and a test shows
   the refusal.
   [7 December 2026: done in S3-3. The check is `hosted.E007` in `backend/apps/core/checks.py`. The tests of the refusal
   are `test_registration_open_is_refused`, `test_manage_py_check_refuses_registration_open_in_the_hosted_configuration`
   and `test_the_wsgi_application_refuses_to_load_with_registration_open` in
   `backend/apps/core/tests/test_hosted_check.py`. They run in the test process; no container was started. C-06,
   "Addition, S3-3", has the rest.]

**S3-4a**

1. Before the two accounts are created, `backend/deploy/.env` holds new secrets and the database volume is new. No user,
   session or application from S3-2a's smoke check exists in it.
2. The runbook states that while the instance runs on Docker Desktop every client shares one sign-in rate bucket, and that
   the login record stores the gateway's address (Benjamin's note under ruling 3). The bucket is the `auth` scope, 20 a
   minute, shared by sign-in, registration, both password-reset routes and the device sign-in. Any client that can
   reach the port can use the bucket up and keep every other client's sign-in at 429, the phone's device sign-in
   included. Sessions and device tokens already issued keep working.
3. The runbook's step that opens the port to the home network comes after S3-3 and does all of these: binds the machine's
   LAN address, never every interface; leaves the plain-HTTP port on 127.0.0.1; adds one inbound Windows Firewall rule for
   the HTTPS port alone, on the Private profile, limited to the phone's address; and disables Docker Desktop's own two
   inbound rules, or narrows them so that they do not admit the HTTPS port. On 6 December 2026 those two rules allowed
   any port from any address on the Public profile. A stack left running restarts when Docker starts, on whatever network the
   machine has joined, and another network can hand the machine the same address. S3-4d confirms the rules.
   [7 December 2026, Benjamin's rulings in S3-4a (C-22): the LAN address is added beside 127.0.0.1 for the HTTPS
   port, not put in its place, so the browser on this machine and the USB way keep working; and the step is written
   and its files built in S3-4a, but the port is not opened and no firewall rule is made until S4-2 can test it.]
4. The local authority's root certificate is handled in one of two ways, and the runbook says which. Either it is replaced
   by a root limited to the instance's own names, or it is trusted only where the trust reaches this instance alone (a
   browser's own certificate store; the phone's debug build). The root S3-2a's run created is valid until October 2036 and
   has no name limits.
5. The backup job leaves out the proxy's data volume, which holds the authority's key, or keeps its copy encrypted on this
   machine.
6. The commands the server needs on a schedule are set up for the Compose instance and listed in the runbook:
   `retry_meeting_summaries` hourly, `aggregate_knowledge_gaps` daily, and the clearing of expired sessions daily (C-02).
   Nothing in the stack runs them.
7. From a browser, once the root is trusted: a sign-in at the instance's address succeeds; signed in there and at the
   development front end together, both stay signed in; and the browser reaches the instance although the name also
   resolves to `::1` and the proxy binds 127.0.0.1 only. S3-2a tried none of these.
8. Until item 4 is settled, the root certificate is not imported into the Windows certificate store.
9. Before the stack is started, the runbook prints the published ports from Compose's own `config` output. A bind
   variable left set in the shell outranks `deploy/.env`.
10. The runbook's statement in item 2 says that a refused registration counts too. With registration closed,
    `security-reviewer` sent 20 registrations from one address through an in-process Waitress in S3-3, each answered
    with the closed 403, and the 21st, a sign-in and a device sign-in from that address then answered 429. By
    reading, the open route counted against the same bucket before S3-3: S3-3 left `RegisterView`'s `throttle_scope`
    as it was.
11. The runbook says that nothing but the Compose stack is ever reachable beyond this machine. The start-up refusals,
    `hosted.E007` among them, guard only a process with `CALLREADY_HOSTED` on; a server started from `backend/.env`,
    as the alpha's Waitress is, has none of them unless that file turns the flag on, which `backend/.env.example`
    does not (`security-reviewer`'s proposal in S3-3).
12. With `REGISTRATION_OPEN=True` in `deploy/.env`, the stack is shown to refuse to start, then the line is removed.
    S3-3 established that refusal in the test process and in processes started by `security-reviewer`, and not in a
    container: how Compose's `env_file` reads quotes, `export`, a `$` in a value or a bare name was not run (the
    orchestrator's item, from the review's list of what it did not check).

[7 December 2026, where each S3-4a item stands after S3-4a's build and proving run. C-22 has the rulings, what was
built and the run; section numbers are `docs/deployment.md`'s. "His step" means a step only Benjamin can take, not
yet taken when this was written.
1. Open until his real run. The runbook's section 3 checks for a fresh start and `make-env` refuses an existing
   `deploy/.env`. The orchestrator removed the proving run's stack, its six volumes, its `deploy/.env` and its
   scratch secrets by Benjamin's label-check procedure before S3-4a was committed (C-22, "The proving run");
   section 3 stops him if anything of the kind is there.
2. Done: section 13 states it.
3. Open, deferred to S4-2 by Benjamin's ruling 2 (C-22). Written and built, not run: section 16 and
   `compose.lan.yml`. By Benjamin's rulings the LAN address is added
   beside 127.0.0.1 and the port stays shut until S4-2. The mechanism was shown with 127.0.0.2.
   Three things changed later the same day (C-22, rulings 2, 6 and 8). Docker Desktop's two broad inbound
   rules are disabled by a step of Benjamin's own before the real run's first start (section 3), not only in
   the home-network step. His phone's USB port is broken, so the first way used is wireless debugging with
   `adb reverse`, once he has tried it, and the home Wi-Fi way is the fallback. And the profile of the rule,
   which this item words as Private, is not decided: this machine's network is classed Public, and he rules
   only if the Wi-Fi way is needed.
4. Ruled: Caddy's own root, trusted narrowly (C-22, ruling 1; section 9). Importing it into the Firefox profile is
   his step.
5. Done: a backup copies the database, the uploaded files and the logs, and no proxy volume
   (`test_hosted_operations.py`; the proving run's backup).
6. Open until his step. Written and built: section 17, `register_schedules.ps1` and `ops.py run`. Each command ran once in the proving
   run. Registering the tasks is his step.
7. His step: section 11. Not run.
8. Stands: by ruling 1 the root is never imported into the Windows certificate store (section 9).
9. Done: `ops.py ports` prints the published ports from Compose's `config` output and nothing else (section 5),
   and `ops.py up`, the only way the runbook starts the stack, runs the same check first.
   The runbook shows no bare `config` command, because that prints the database password (C-22, A2).
10. Done: section 13 states it.
11. Done: section 14 states it and gives the listing. The proving run ran it filtered to CallReady's processes
    and none appeared (run 12c); run 12b's listing printed no row and is not evidence; run 24 ran the command
    as written and listed 19 rows, none of them a python, node or Docker backend process. `requirements-auditor`
    ran the section's command as written while the throwaway stack ran: it listed Windows' own listeners and
    no python, node or Docker backend process.
12. Done on the throwaway stack: C-22, "The proving run". Not repeated on the real instance.]

[8 December 2026, after Benjamin's real run; C-22, "Benjamin's own steps and his phone test", has his report
and what the orchestrator saw. The runbook was renumbered in the same commit: the two accounts are now its
section 11 and the browser checks its section 12; the numbers in the block above are those of 7 December.
1. Closed, by his report: section 3's fresh-start check is among the steps he reported done, and the
   orchestrator had removed the throwaway stack and its `deploy/.env` before S3-4a's first commit (C-22,
   "The proving run").
3. The home Wi-Fi way is not in use. His phone test passed, and he accepted `adb reverse tcp:8443 tcp:8443` as
   the phone's way in (C-22, ruling 11). The step stays written and built, the port shut and no firewall rule
   made; the rule's profile is not decided because it is not needed. He reported Docker Desktop's rules step
   done; the orchestrator saw the file that step saves and did not read the rules themselves.
4. Done, by his report: the root is in a dedicated Firefox profile.
6. Done: the four tasks are registered, and the hourly one has run once with result 0. The first nightly
   backup had not run when this was written.
7. Done, by his report, with the accounts made first.]

**S3-4d**

1. The users table of the local instance holds exactly the two accounts.
2. The shared sign-in bucket and the gateway address in the login record (S3-4a, item 2) are reviewed, and accepted or
   refused, before real data goes in.
3. If the port is open to the home network, a second device on that network is shown to be refused.
4. Whether the local authority's root is in the Windows certificate store, and under which limit.
5. The server container can reach ports that the Windows host publishes on loopback only, through `host.docker.internal`.
   `security-reviewer` showed it for this stack's own port and inferred it for the development database. S3-4d records
   whether that is accepted.
6. Through the proxy on the running local instance, `GET /api/auth/lockout-policy` says `"registration_open": false`
   and `POST /api/auth/register` answers the 403 with `registration_closed` (`security-reviewer`'s proposal in S3-3,
   which ran neither in a container nor through the proxy).

Items 7 to 12 are `security-reviewer`'s, from its two rounds on S3-4a (7 December 2026).

7. Docker Desktop's two broad inbound Allow rules are off: Benjamin's step in the runbook's section 3 (C-22,
   ruling 6). The same reading of this machine's rules found inbound Allow rules on the Public profile, for any
   port from any address, for `adb.exe`, `node.exe`, `code.exe` and `studio64.exe`. They are reviewed against the
   runbook's section 14, which says that nothing but the Compose stack is reachable beyond this machine.
   [8 December 2026: by Benjamin's report, pairing, connecting and the reverse all worked with `adb.exe`'s two
   rules disabled, and he left them off (C-22).]
8. `deploy/.env` holds only the names `.env.example` has and the two provider keys, each value on one line.
9. No root certificate of Caddy's is in any Windows certificate store, and the copy kept for Firefox is the
   `.pem` file under `%LOCALAPPDATA%\CallReady` (C-22, ruling 1).
10. Recorded before real data: whether the system drive is encrypted (the reviewer read BitLocker as on for C:),
    who can read `%LOCALAPPDATA%\CallReady` (it read the user, SYSTEM and Administrators), that no backup
    destination is under a OneDrive folder, and whether the unencrypted local backups are accepted (C-22,
    ruling 4).
11. After the first nights, each scheduled task's last result is read, and one real backup set is verified in
    full.
12. `backend/deploy/.env` joins the files that agents never read: it will hold the real `SECRET_KEY`, database
    password and provider keys. The rule is Benjamin's to word.

[8 December 2026, S3-4d: each of the twelve items is closed in C-25, which has the review, the output of the
three commands Benjamin ran, and his five rulings. Done with evidence: 1, 4, 6, 8, 9, 10 and 12. Partly done: 11. Accepted
by his ruling: 2 and 5. Does not apply, because the port is not open to the home network: 3. Item 7: Docker
Desktop's rules and `adb.exe`'s are off; `studio64.exe` keeps its rules; and Benjamin ruled that he
disables `node.exe`'s and `code.exe`'s, which was not yet done when C-25 was written (S4-2, item 11). Item 11: the set made when
Benjamin started the backup task by hand is verified in full, and that task and the hourly one ran with
result 0; no scheduled night had passed and the two other daily tasks had not run. The rest is carried to
S4-2, item 12. Item 3: if the port is ever opened, its check is made then (S4-2, item 8).]

**S3-4b**

1. With the machine size chosen, decide whether the account limits come down (C-13: 2,000 applications, 50 contacts each,
   10 numbers each) or the sync reply is streamed, from the figures in C-12, "Addition, S3-2b". Benjamin deferred this
   here on 6 December 2026. C-12's measured figures are the floor case: every optional text empty and nothing linked.
   With every text at its longest the reply at the limits is about 490 MB by `security-reviewer`'s arithmetic, not
   measured, and one such sync may exceed the machine's memory by itself. An out-of-memory kill restarts the server
   and empties its rate counters and slots. The limits are decided against that case, measured or with the arithmetic
   stated.
2. On the chosen machine, 30 syncs at the account limits in a row, one at a time, leave the server's peak memory
   flat. S3-2b stopped the growth in the peak over twelve in a row on this machine; the memory left after a sync
   still rose under that peak, by about 12 to 18 MB a sync on average over the series measured (single steps ran from 5 to 35 MB), and
   Benjamin accepted that on 6 December 2026 with this check.
3. The machine's size is chosen with S3-2b's figures in hand (C-12, "What S3-2b built"): the memory one sync at the
   limits needs with the two-arena setting, the memory the server keeps afterwards, and the reply held in Waitress's
   spool file until the proxy closes the connection.
4. What the two-arena setting (`MALLOC_ARENA_MAX=2` in `deploy/compose.yml`) costs other routes under load was not
   measured. Measured, or accepted unmeasured.
5. With one sync slot for the whole server, one account at or near the limits can keep every other account from
   syncing for as long as it likes, within its own rate (`security-reviewer`, S3-2b). Benjamin accepted this on
   6 December 2026 while one account syncs: the Administrator account signs no phone in (C-19). Before a second syncing account exists, the limits, the
   cap or a fairness rule are revisited.

**S3-4c**

1. On the VM, a sign-in from a known external address shows that address in the login record, and a forged
   `X-Forwarded-For` sent through the proxy does not change it. This is ruling 3's last condition, carried here by Benjamin
   on 6 December 2026.
2. Before the demo set is loaded on the server, the database holds no application, document or meeting, and the owner is
   one of the two accounts. Today the loader refuses two things: an owner account that has been used (it holds an
   application or a device token, or has uploaded a document its role reads), and a load whose demo documents are already stored on
   the server, in any account. Neither checks that the database holds nothing else. Whether the loader or the runbook
   makes the check is for the plan. The same question holds for the local instance once real data is in it.
3. The VM's `deploy/.env` is a new file. `SECURE_HSTS_SECONDS` is above 0 there; ruling 2 keeps it at 0 on this machine
   only.
4. An IPv6 client is not recorded under the gateway's address: the proxy publishes IPv4 only, or its network has IPv6. The
   reviewer inferred the risk and did not test it.
5. The provider's own firewall limits the open ports. The reviewer says ports published by Docker bypass the host's UFW
   rules; that is to be confirmed from Docker's documentation.
6. Through the proxy on the VM, `GET /api/auth/lockout-policy` says `"registration_open": false` and
   `POST /api/auth/register` answers the 403 with `registration_closed` (the same check as S3-4d's item 6, on the
   server).

Items 7 to 10 are `security-reviewer`'s, from its two rounds on S3-4a (7 December 2026).

7. Every backup set that leaves the machine has authenticated encryption, with the key not stored beside it,
   and its authenticity is checked before the set is read (C-22, ruling 4). A set's hashes are not a signature:
   whoever can write to a set can rewrite its manifest to match, and a restore runs the SQL in the dump as a
   database superuser (C-22, F3; the reviewer's reading, not a run).
8. On Linux, `deploy/.env`, the backup sets, the logs and a restore's temporary copies are readable by their
   owner only. The reviewer read `make-env`'s file and the sets as mode 0644 there.
9. The scheduled commands as cron jobs, log rotation, and the place of the backup's pause marker under the cron
   user's own folder.
10. For S3-6's restore onto the server: only an authenticated set is restored, after `restore --check-only`; the
    target has a new `SECRET_KEY` and database password; a target whose restore failed is never started; and
    `ops.py up` cannot run while a restore runs.

Items 11 to 13 are `security-reviewer`'s, from S3-4d (8 December 2026; C-25).

11. The server is deployed from a fixed tag or a clean checkout, and its scheduled commands run with the
    system's Python. On Benjamin's machine the tasks run `ops.py` from the working tree and the proxy mounts
    the working tree's `Caddyfile`, so whatever is in the tree runs against real data at the next task or the
    next start.
12. Backups run from a scheduler that does not depend on a desktop session. On his machine no backup is made
    on a night when Docker Desktop is not running or he is not logged on; the task's last run time shows it.
13. `host.docker.internal` does not exist by default on Linux; nothing adds it.

**S3-5**

1. Request bodies sent slowly or at full size by signed-out clients are measured and limited. The reviewer proposes a
   smaller body cap outside the upload routes and a time limit on reading a body. It read the limits and did not load-test.
   [7 December 2026, S3-3: the closed register route answers without reading the body, and Waitress still takes the
   body in. Through an in-process Waitress on loopback, `security-reviewer` sent a body of 10,000,000 bytes and one of
   54,525,951 bytes, and each got the closed 403, in 51.9 ms and 373.1 ms (`probe_waitress_closed.log`; an earlier
   run whose log was overwritten gave 28.3 and 250.6 ms). At 54,525,952 bytes the client's connection was aborted
   with no reply. It proposes a
   cap of a few kilobytes at the proxy for the open routes that take small bodies.]
2. The access log on the VM is decided, on or off. If it is on, `Authorization` shows as redacted, the reset token is
   removed from the logged query string, and the `Referer` header is removed, because the reset page's own requests carry
   the token there.
3. The database container's privileges, and a read-only file system for the proxy, are decided.
4. The image's supply chain is decided: tags or digests, `pip` without hashes, and the test libraries that
   `requirements.txt` puts in the image.
5. Whether the start-up check also refuses: an http or wildcard entry in `CSRF_TRUSTED_ORIGINS`; SMTP with neither TLS nor
   SSL; an `ALLOWED_HOSTS` entry that starts with a dot.
6. The plain-HTTP port's redirect repeats whatever `Host` header it is sent. Accepted or changed.
7. A rate limit for each address at the proxy (C-02's row for S3-5).
8. Two deliberate ways to serve without the start-up check remain, and `security-reviewer` ran both in round 2: the flag
   forced off on the command line (`-e CALLREADY_HOSTED=False`), and a WSGI application built without `config/wsgi.py`
   (`waitress-serve --call django.core.wsgi:get_wsgi_application`). Each needs a command written for the purpose.
   Accepted, or closed by a refusal in the app's start-up. [6 December 2026, S3-2c: the second way now also
   skips the header check that `config/wsgi.py` wraps round Django ("What S3-2c built", below).]
   [7 December 2026, S3-3: both ways also skip `hosted.E007`, the refusal to start with registration open (C-06,
   "Addition, S3-3"). `security-reviewer` started the second way with the flag on and `REGISTRATION_OPEN=True`, and
   its log records only that the server listened. It also read, and did not run, that a start that skips
   `compose.yml`, such as `docker run --env-file deploy/.env`, has the flag off and so none of the refusals, and it
   proposes `ENV CALLREADY_HOSTED=True` in the image's final stage.]
9. Waitress keeps each sync's reply in an unlinked file in the server container's `/tmp` until its connection to the
   proxy closes: at least until the client has read it, and in S3-2b's runs about 60 s after the last byte, which is
   the proxy's keepalive. The file is 108.8 MB at the floor case of the limits. The one-sync cap does not bound these
   files, because a slot is freed once Waitress holds the bytes; `security-reviewer` held two at once from one
   account in S3-2b's review. A client that keeps reading slowly keeps its file: by the reviewer's reading, Waitress
   closes a connection only after 120 s with nothing sent, and Caddy sets no write timeout. Today's bounds are the
   sync rate (10 a minute for each user), the disk, and Waitress's default limit of 100 connections, at which it
   accepts no new connection on any route. Decided: a write timeout or minimum read rate at the proxy, a size limit
   on `/tmp`, or accepted while one account syncs. Slow readers of any route are part of the same check.
10. A held sync slot is a cache entry, and under pressure the cache can drop it, which would let two syncs run at
    once (inferred by `security-reviewer`, not tested; it needs most of the cache's 100,000 places filled with live
    entries, which takes many client addresses). Considered with the rate limit for each address in item 7.
11. When `ReleaseSyncSlotsMiddleware` frees a failed sync's slots, the sync's reply is not freed with them; it stays
    until Python's collector runs (C-12, "What S3-2b built"; measured in S3-2b's security review). Benjamin ruled on
    6 December 2026 that it is recorded and carried here. Fixed, by cutting the same references the normal close
    cuts, or accepted.
12. A NUL byte elsewhere in a request, for example in a query parameter that reaches a database filter, may also
    answer 500 (`requirements-auditor`'s observation in S3-2b; not looked at). Looked at here or in S3-2c.
    [6 December 2026: looked at in S3-2c. The only 500 found was in the `Content-Type` charset, and it is fixed
    ("What S3-2c built", below).]
13. None of S3-2c's refusals was run through the proxy; no hosted stack was started for that ticket. The header
    refusals of `config/wsgi.py` were run through Waitress in the test suite, all but the two for length, which
    the suite calls directly; `security-reviewer` ran the one for `Accept` through Waitress in its second round.
    The others (OPTIONS, the nested JSON body, the choice fields, the multipart part header) were run through
    Django's test client only. What Caddy does
    with a NUL in a header or request line, with a header parameter in RFC 2231's form, or with a header longer
    than the wrapper's cap is not established. Run through the proxy on the hosted instance, or accepted unrun.
    [7 December 2026, S3-3: the closed register route's replies and the new `registration_open` field were not run
    through the proxy either; S3-4d's item 6 and S3-4c's item 6 run the two plain cases.]
14. The 400 that `config/wsgi.py` answers for a header it refuses is sent before Django runs. It carries the
    headers the wrapper sets itself (`Content-Type`, `Content-Length`, the never-cache headers and `nosniff`)
    and none that Django's middleware adds, and it is sent before the host name is checked (read in the code by
    S3-2c's builder). Reviewed with the hosted instance's headers, or accepted.
15. A HEAD request is answered with a body through Waitress: the wrapper's 400 arrives with its `Content-Length`
    and the JSON body, and so does Django's own reply to HEAD on `/api/auth/lockout-policy`
    (`security-reviewer`'s run in S3-2c; by its reading of the code the second was so before S3-2c). Through
    Caddy it was not run. Checked
    through the proxy, or accepted.
16. On the open routes that carry the `auth` rate limit, every method counts against it, OPTIONS included
    (run by S3-2c's builder on login and read in DRF's code by `security-reviewer`; S3-2c did not change it).
    While every client shares one address on Docker Desktop (ruling 3's note), signed-out requests of any method
    use up the sign-in budget for everyone. It locks no account. Considered with item 7.
17. Some refusals still repeat the `Content-Type` header as it was sent: DRF's 415 ("Unsupported media type
    ...") and Django's multipart errors, which DRF copies into its 400 (`security-reviewer`, S3-2c). The reply is
    JSON with `nosniff`. Accepted, or replaced by fixed sentences.
18. An upload whose file name is 304 characters long was accepted on this Windows machine (`security-reviewer`,
    S3-2c). Whether the container's Linux file system, by the reviewer's account limited to 255 bytes for a
    name, accepts it or answers 500 is not established. Run in the container, or bounded in the upload check.
19. The depth at which a JSON body is refused as nested too deeply is CPython's, and differs by platform: about
    3,000 levels on Windows, where S3-2c measured it, and 10,000 by the interpreter's header on Linux, where it
    was not run. S3-2c's guard test finds the depth at run time and checks that a value that deep reaches the
    views and gets an ordinary 400. Confirmed from a run of the suite on Linux (CI or the container), or the
    parser given a fixed depth.

Items 20 to 22 are `security-reviewer`'s, from its two rounds on S3-4a (7 December 2026).

20. The database role the server uses, and the role a restore uses, are not superusers: the extension is made
    first by a superuser. Today both are `POSTGRES_USER`, which is one (C-22, F3). Considered with item 3.
21. The server's start-up check also refuses settings that send data elsewhere or weaken a check and that no
    hosted check covers today, by the reviewer's reading of `config/settings.py`: a `VOYAGE_BASE_URL` that is
    not https, mail sent without TLS, and `CSRF_TRUSTED_ORIGINS` (with item 5). S3-4a's pre-start check looks
    at `deploy/.env` only, and the server's own check does not look at these.
22. Items 1 and 9 of this list, a signed-out client's large or slow requests, are settled before any way in
    from the home network or the phone is used. While a reverse stands, the phone passes other devices'
    requests to this machine's HTTPS port (C-22, E5, by adb's source).
    [8 December 2026, S3-4d: not settled, while C-22's ruling 11 makes the phone's reverse the way in.
    `security-reviewer` asks for Benjamin's word on this before S4-2 relies on that way (S4-2, item 9).]
23. The proxy advertises HTTP/3 (`Alt-Svc`) while only TCP is published. Whether UDP 443 is published on the
    VM is decided (`security-reviewer`, S3-4d).

**S4-2**

1. The local authority's certificate reaches the debug build from outside the repository. No certificate or key file is
   committed (ruling 2).
   [9 December 2026, S4-2: built in `android/app/build.gradle.kts` via `GenerateDebugLocalCaConfig`, registered only for
   `debug` variants when `-Pcallready.debugLocalCaCertPath` is non-blank. The task rejects missing/non-regular files,
   canonical paths inside the repository root, files lacking `-----BEGIN CERTIFICATE-----` and files containing
   `PRIVATE KEY`, and writes only into generated build resources (`raw/callready_local_root.pem` and
   `xml/network_security_config.xml`). Proved with a throwaway self-signed PEM outside the repository: `app-debug.apk`
   bundled `res/raw/callready_local_root.pem` and `app-release-unsigned.apk` bundled no `raw/` resources; a second
   throwaway PEM containing `PRIVATE KEY` failed `:app:generateDebugLocalCaConfig`.]

Items 2 to 8 are `security-reviewer`'s, from its two rounds on S3-4a (7 December 2026), after Benjamin said his
phone's USB port is broken (C-22, rulings 2, 8 and 9).

2. Benjamin's phone test of wireless debugging with `adb reverse` (the runbook's section 15) is run and recorded
   in C-22 before S4-2 relies on that way. If it shows `tcp:localhost:8443` listening on the phone's loopback
   only, that form is the one used; `tcp:8443`, which by adb's source listens on every interface of the phone,
   is used only with his acceptance.
   [8 December 2026: run and recorded (C-22, "Benjamin's own steps and his phone test"). adb 37.0.1 refused
   the loopback form, and he accepted `tcp:8443` (ruling 11). The test from outside the home network was not
   run. `security-reviewer` sees the result before S4-2 relies on the way.]
3. Wireless debugging is off between sessions, "Always allow on this network" is not ticked, old pairings are
   forgotten, and adb is never started with `-a`.
4. The debug build trusts the local root in a `<domain-config>` for the exact hosts, in the debug source set
   only. Not in `<debug-overrides>`, whose anchors are added to every configuration (C-22, E3), and never from
   the user store.
   [8 December 2026, S4-2: built. `android/app/src/main/res/xml/network_security_config.xml` sets
   `<base-config cleartextTrafficPermitted="false">` and an explicit `<domain-config cleartextTrafficPermitted="false">`
   for `localhost`, `127.0.0.1` and `ip6-localhost` (`includeSubdomains="false"`) with system trust anchors only (no
   `<debug-overrides>`, no `"user"` store). When `-Pcallready.debugLocalCaCertPath` is set on a debug build,
   `GenerateDebugLocalCaConfig` generates debug `res/xml/network_security_config.xml` trusting `@raw/callready_local_root`
   solely for the configured `backendBaseUrl` host (`cleartextTrafficPermitted="false"`) and `system` for remaining
   loopback names. `aapt2 dump xmltree` verified both `app-debug.apk` and `app-release-unsigned.apk`.]
5. The token is sent only to the exact https origin that is configured, no redirect is followed for a request
   that carries it, and the app never falls back to `http://localhost`.
   [8 December 2026, S4-2: built in `NetworkModule.kt` and `CallReadyRequestInterceptor.kt`. `OkHttpClient` sets
   `ConnectionSpec.MODERN_TLS`, `followRedirects(false)`, `followSslRedirects(false)`, `Authenticator.NONE`,
   `CookieJar.NO_COOKIES` and no `HttpLoggingInterceptor`. `CallReadyRequestInterceptor` enforces `scheme == "https"`
   and exact `host` and `port` match against `configuredOrigin`, and attaches `Authorization: Bearer` only to
   `@RequiresDeviceToken` methods. `CallReadyApiAndInterceptorTest` verified origin enforcement and 302 redirects to
   `http://localhost:8443/`, another port and another host over HTTPS `MockWebServer`.]
6. Decided: whether the phone that holds real data runs a debuggable build. By the reviewer's reading, whoever
   holds a paired adb key can then read the app's private files, the cached applications and the token among
   them.
   [8 December 2026: ruled. The phone runs the debug build while the server is on this machine, and the
   question is put to Benjamin again at go-live (C-24, ruling 4).]
7. A new proxy data volume makes a new root certificate (S3-4a's proving run), so the debug build is built
   again with it.
   [8 December 2026, S4-2: noted in `GenerateDebugLocalCaConfig` KDoc in `android/app/build.gradle.kts`.]
8. The home Wi-Fi way, if it is ever used, is opened for a test session and undone the same day. The profile of
   its firewall rule is Benjamin's to rule then (C-22, ruling 8). Before it is used, `security-reviewer` shows a
   second device on the home network refused (S3-4d, item 3, which did not apply while the port was shut).

Items 9 and 10 are `security-reviewer`'s, from S3-4d (8 December 2026; C-25).

9. Benjamin says whether S3-5's item 22, a signed-out client's large or slow requests, must be settled before
   the phone's reverse is relied on with real data in the instance.
   [8 December 2026, S4-2: Benjamin ruled **Option A** (leave S3-5 item 22 to S3-5 before go-live): accept the
   home-Wi-Fi-only exposure while `adb reverse` stands — keeping mobile data off per C-25 ruling 4 and removing the
   reverse after each session — keep S4-2 Android-only, and settle S3-5 item 22 at S3-5.]
10. The test from outside the home network is run once: with a reverse standing and the phone's mobile data
    on, port 8443 at a global IPv6 address of the phone is tried from a device elsewhere. Until then his
    ruling 4 in C-25 keeps mobile data off while a reverse stands.
11. `node.exe`'s and `code.exe`'s inbound Allow rules on the Public profile are read again. Benjamin ruled on
    8 December 2026 that he disables them (C-25, ruling 5); the four rules still read as enabled when C-25
    was written. [8 December 2026, after S3-4d's commit: he ran the command, and the orchestrator read the four rules
    as disabled. Read again at S4-2, since whether an update of either program turns them back on is not known.]
    [9 December 2026, S4-2: re-read via `Get-NetFirewallApplicationFilter` / `Get-NetFirewallRule` (logged in
    session scratch `s4-2-host-checks.log`); all four Public-profile inbound Allow rules for `code.exe` and
    `node.exe` remain `Enabled: False`.]
12. On Benjamin's machine, after their first scheduled runs, each of the four tasks' last result and last run
    time is read (S3-4d, item 11's remainder; C-25). Benjamin placed it here on 8 December 2026.
    [9 December 2026, S4-2: read via `Get-ScheduledTaskInfo` (logged in session scratch `s4-2-host-checks.log`):
    `CallReady hosted backup` (`LastRunTime: 8/12/2026 12:51:16 PM`, manual run, `LastTaskResult: 0`, next run
    `9/12/2026 3:30:00 AM`) and `CallReady hosted meeting summary retry` (`LastRunTime: 9/12/2026 12:03:13 AM`,
    `LastTaskResult: 0`, next run `9/12/2026 1:03:12 AM`) succeeded; `CallReady hosted knowledge-gap aggregation`
    (`NextRunTime: 9/12/2026 2:00:00 AM`) and `CallReady hosted session clearing` (`NextRunTime: 9/12/2026 4:00:00 AM`)
    had not yet run (`LastTaskResult: 267011`), and the first scheduled 03:30 backup had not yet run. Carried until
    after the first scheduled night.]

## How this was read

- Every page was read on 5 December 2026. Where a page shows a date or version, Sources gives it.
- Quotes are short and exact. Where a documentation page was silent, the source code of the pinned version was read: Waitress 3.0.2, Django's `stable/5.2.x` branch and DRF 3.18.1. Source code is marked "(source)". It is the project's own, but it is not documentation.
- Caddy's documentation was also read in its Markdown source on GitHub (`caddyserver/website`), which is what the site renders.
- A few points rest on a search excerpt, a community post or a bug tracker. Each is marked so, and none is treated as confirmed.

## The finding that changes the plan most

**Waitress 3.0.2 deletes the forwarded headers before Django sees them.** C-02, C-20 and the comment on `NUM_PROXIES` in `backend/config/settings.py` all assume that setting `NUM_PROXIES` to 1 is enough behind the proxy. It is not.

- Waitress's documentation: `clear_untrusted_proxy_headers` "tells Waitress to remove any untrusted proxy headers ("Forwarded", "X-Forwared-For", "X-Forwarded-By", "X-Forwarded-Host", "X-Forwarded-Port", "X-Forwarded-Proto") not explicitly allowed by trusted_proxy_headers". Default: True. "Changed in version 3.0.0: In this version default value is set to True".
- The code does it even when no proxy is trusted (source). `server.py` wraps the application when `if adj.trusted_proxy or adj.clear_untrusted_proxy_headers:`. `adjustments.py` sets `clear_untrusted_proxy_headers = True`. In `proxy_headers.py` all six headers count as untrusted unless `trusted_proxy == "*" or remote_peer == trusted_proxy`, and untrusted ones are removed from the WSGI environment.
- Today's command line (`backend/docs/alpha-deployment.md`) sets no trusted proxy. So behind Caddy, Django would receive no `X-Forwarded-For` and no `X-Forwarded-Proto`.
- **What follows for DRF.** `get_ident` returns `REMOTE_ADDR` when `if num_proxies == 0 or xff is None:` (source). With the header gone, `NUM_PROXIES = 1` still yields Caddy's container address for every client. That is the "one bucket for everyone" C-02 warns about, and the login record would store Caddy's address.
- **What follows for Django.** `SECURE_PROXY_SSL_HEADER` would never find its header. Django then falls back to `wsgi.url_scheme`, which is `http`, so `request.is_secure()` would be False.
- **The fix is on Waitress's command line.** See finding 7 for the two ways and which is documented.

## Findings

### 1. Caddy as the proxy

**Version and image**

- **Current stable: v2.11.9.** Caddy's GitHub releases page marks it "Latest", released "05 Nov"; the page shows no year. The official image's Dockerfile pins `ENV CADDY_VERSION=v2.11.9`.
- **Tags.** Docker Hub's official `caddy` image lists `2.11.9-alpine`, `2.11-alpine`, `2-alpine`, `alpine`, the shared tags `2.11.9`, `2.11`, `2`, `latest`, and `-builder` variants.
- **Pin `caddy:2.11.9-alpine`.** Docker's best-practices page adds: "To fully secure your supply chain integrity, you can pin the image version to a specific digest." It also says a digest pin opts out of automatic security fixes.
- **What the image is.** Its Dockerfile has `FROM alpine:3.24`, `ENV XDG_CONFIG_HOME=/config`, `ENV XDG_DATA_HOME=/data`, `EXPOSE 80`, `443`, `443/udp` and `2019`, and `CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]`.
  - It has no `USER` line, so Caddy runs as root. The binary is given `cap_net_bind_service`.
  - It has no `VOLUME` line. Docker Hub says: "This image provides for two mount-points for volumes: `/data` and `/config`."
- **The 2.11.9 release notes** list security fixes for FastCGI, Windows file paths, path matchers with encoded slashes, HTTP/2 Host handling for FastCGI, TLS client-authentication merging, and a go-jose update.

**Default timeouts**

Server side, the global `servers` > `timeouts` option:

| Timeout | Default, as written |
|---|---|
| `read_body` | "Defaults to no timeout." |
| `read_header` | "Defaults to `1m`." Headers only |
| `write` | "Defaults to no timeout." |
| `idle` | "Defaults to 5 minutes to help avoid resource exhaustion." The wait for the next request on a kept-alive connection |

`reverse_proxy`, `http` transport:

| Setting | Default |
|---|---|
| `dial_timeout` | `3s` |
| `response_header_timeout` | "No timeout." |
| `read_timeout` | "No timeout." |
| `write_timeout` | "No timeout." |
| `expect_continue_timeout` | "No timeout." |
| `keepalive` (idle connections to the upstream) | "Default: `2m`." |
| `stream_timeout` (long-lived streams such as WebSockets) | "Default: no timeout." |

- **(b) A request of up to 2,775 s is not cut by any default.** Nothing above limits how long the upstream may take to answer. Do not set `response_header_timeout`, `read_timeout` or the server's `write` timeout below 2,775 s. If one is set for hardening, set it above that.
- **Waitress does not cut it either.** Its `channel_timeout` (120 s) closes only channels with no request in progress: `if (not channel.requests) and channel.last_activity < cutoff:` (source).
- **One mismatch to fix: Caddy's keepalive equals Waitress's idle timeout.** Caddy keeps idle upstream connections for 2 minutes. Waitress closes inactive ones after `channel_timeout`, "Maximum seconds to leave an inactive connection open", default 120, checked every `cleanup_interval` (30 s). Caddy's page warns:
  - "Requests to HTTP/1.1 upstreams may fail due to "connection reset by peer" errors if the keepalive duration exceeds"
  - "the upstream server's keepalive timeout. Idempotent requests will be retried by Go's HTTP transport,"
  - "but Caddy will respond with status code 502 in other cases."
  - With equal values there is no margin. Set Caddy's `keepalive` below 120 s, or raise Waitress's `--channel-timeout`. Whether the race shows in practice was not tested.

**Buffering**

- **Requests are not buffered by default.** `request_buffers` is opt-in: it "will cause the proxy to read up to <size> amount of bytes from the request body into a buffer before sending it upstream. This is very inefficient and should only be done if the upstream requires reading request bodies without delay". The page does not say "streamed" in words; that the body streams is inferred from the option being opt-in. Waitress itself spools any input over 512 KB (`inbuf_overflow`) to a temporary file.
- **Responses are partly buffered.** "By default, the proxy partially buffers the response for wire efficiency." `response_buffers` is opt-in and "should be avoided if at all possible". "By default, no periodic flushing is done", and responses are flushed at once when the Content-Length is unknown.

**(a) The upload cap**

- **The directive.** `request_body` with `max_size`. Per its page, a declared Content-Length over the limit is refused with 413 before later handlers run; an undeclared body gets 413 once the read passes the limit. C-20 already says this.
- **The units decide the number.** `max_size` takes "all size values supported by go-humanize". go-humanize: `ParseBytes("42 MB") -> 42000000` and `ParseBytes("42 mib") -> 44040192`.
  - Waitress's cap of 54,525,952 bytes is exactly 52 MiB (52 x 1,048,576). So write `max_size 52MiB`.
  - **`52MB` would be wrong.** It is 52,000,000 bytes, below `MAX_UPLOAD_BYTES` (52,428,800), so Caddy would refuse uploads the server accepts.
  - Whether a bare byte count such as `54525952` is accepted is not stated on the pages read. Use `52MiB`, or test.
- **What the user sees does not change.** Caddy's 413 is not the API's JSON error. But bodies up to 54,525,952 bytes still reach the server, which refuses a file over `MAX_UPLOAD_BYTES` with its own 413. Above that Waitress already refuses today, also without JSON.

**(c) A JSON reply of about 110 MB**

- No limit on response size was found in Caddy's pages. With no `write` timeout and partial buffering, the reply passes through as it is sent.
- On Waitress's side, output over `outbuf_overflow` (1 MB) goes to a temporary file, and the application's iterator pauses above `outbuf_high_watermark` (16 MB).
- Not measured. S3-2 measures the sync reply (C-03, "What later tickets carry from this").

**Forwarded headers, and whom Caddy trusts**

- Caddy passes incoming headers, `Host` included, to the upstream unchanged, with three exceptions: "It sets or augments the X-Forwarded-For header field." "It sets the X-Forwarded-Proto header field." "It sets the X-Forwarded-Host header field."
- **The client's own values are not trusted.** "For these `X-Forwarded-*` headers, by default, the proxy will ignore their values from incoming requests, to prevent spoofing."
- **`trusted_proxies`: "By default, no proxies are trusted."** Nothing sits in front of Caddy here, so leave it unset. `X-Forwarded-For` then carries one address: the peer Caddy saw.
- `client_ip_headers`: "By default, only `X-Forwarded-For` is considered." It matters only with trusted proxies.
- `max_header_size`: "By default, the limit is `16KiB`", answered with 431.
- **For Django and DRF, Caddy's side is right.** It overwrites a client's `X-Forwarded-Proto`, which Django's warning requires (finding 5). The last `X-Forwarded-For` entry is the client, which is what `NUM_PROXIES = 1` picks. The headers just have to survive Waitress (finding 7).

### 2. Caddy's access log and secrets

- **Off unless the `log` directive is in the site block.** The options page speaks of "access logs (enabled with the [`log` directive])". The directive's page: "When configured, by default all requests to the site will be logged."
- **Credentials are redacted by default.**
  - "By default, headers with potentially sensitive information (`Cookie`, `Set-Cookie`, `Authorization` and `Proxy-Authorization`) will be logged as `REDACTED` in access logs."
  - "This behaviour can be disabled with the [`log_credentials`] global server option."
- **How to be sure.** Never set `log_credentials`. Add an explicit filter as a second guard; the `filter` format supports `delete`, `rename`, `replace`, `ip_mask`, `query`, `cookie`, `set_cookie`, `regexp` and `hash`. Then send one request with a dummy `Bearer` value and read the log line.
- **The URL is not redacted, and the reset link carries its token in the query string.** `apps/accounts/password_reset.py` builds `{PUBLIC_BASE_URL}/reset-password?uid=<...>&token=<token>`. With the access log on, the browser's GET of that page would put a live reset token in the log.
  - Caddy's `query` filter: "Marks a field to have one or more actions performed, to manipulate the query part of a URL field." "Most commonly, the field to filter would be `request>uri`."
  - Its syntax is `<field> query { delete <key> / replace <key> <replacement> / hash <key> }`.
- **Where it goes.** The output default is "`stderr`", which Docker stores. Docker's json-file driver: `max-size` "Defaults to -1 (unlimited)". Set log rotation in the Compose file, or log to a Caddy file output, which rolls by default (`roll_size` 100MiB, `roll_keep` 10, `roll_keep_for` 2160h).
- "As of Caddy v2.7, both `remote_ip` and `client_ip` are logged."

### 3. Certificates

**(a) On a VM with a public domain**

- **Requirements.** The domain's A/AAAA records point to the server; ports 80 and 443 are open from outside; "your data directory is writeable and persistent".
- **Where things are stored.** "Caddy stores TLS certificates, private keys, OCSP staples, and other necessary information to the data directory." If `XDG_DATA_HOME` is set, the data directory "is `$XDG_DATA_HOME/caddy`". The image sets it to `/data`, so it is `/data/caddy`.
  - "The data directory must not be treated as a cache."
  - The configuration directory "persists the last active configuration"; in the image it is under `/config`.
  - Put a named volume on `/data` and one on `/config`.
  - The pages read do not name where the ACME account key is kept. It is inside the data directory by the sentence above, which a volume on `/data` covers.
- **Port 80.** "HTTP is redirected to HTTPS" on the HTTP port, and port 80 also answers the ACME HTTP challenge. The pages do not say port 80 serves nothing else. A Caddyfile with only the HTTPS site defines nothing else there. Test with a plain-HTTP request to an `/api/` path: expect a redirect, never a Django reply.
- **Renewal.** "Caddy keeps all managed certificates renewed."

**(b) On this machine: Caddy's local CA**

- **Which names get a local certificate.** Names under `localhost`, `.localhost`, `.local`, `.internal` and `.home.arpa`, and IP addresses, cannot get a public certificate. Caddy's address table: `localhost` gets "HTTPS with a locally-trusted certificate", and `127.0.0.1` gets "a locally-trusted IP certificate".
- **`tls internal`** means "to use Caddy's internal, locally-trusted CA to produce certificates for this site". The global `local_certs` option "Causes all certificates to be issued internally by default".
- **Lifetimes.** A leaf certificate lasts "`12h`" by default. The intermediate lasts "`7d`", and "It is _not recommended_ to change this". The root's lifetime is not on the pages read. Its default name is "`Caddy Local Authority`".
- **Can it name `localhost`, `127.0.0.1`, `10.0.2.2` and a LAN address?** Each can be a site address; IP addresses get IP certificates, as `127.0.0.1` does. The pages read do not say whether several names share one certificate.
- **The catch for IP addresses: no server name is sent.**
  - RFC 6066: "Literal IPv4 and IPv6 addresses are not permitted in "HostName"." So a client that opens `https://10.0.2.2:<port>/` or `https://<LAN address>:<port>/` sends no server name, and Caddy must choose a certificate without one.
  - Caddy's `default_sni` "Sets a default TLS ServerName for when clients do not use SNI in their ClientHello." It takes one value.
  - Community posts, not official documentation, report what happens otherwise. Without `default_sni`, Caddy uses the connection's local address, which inside a container is the container's own address, so the certificate for `10.0.2.2` or the LAN address is not chosen.
  - **So only one IP-addressed way can work at a time:** the one `default_sni` names. Test each way C-20 lists.
  - A name such as `localhost` is sent as the server name by browsers. Whether Android's TLS stack sends one for a name with no dot was not found. Test it.
- **Where the root certificate is.** The root and intermediate are stored "at `pki/authorities/local`" in the data directory, which in the image is `/data/caddy/pki/authorities/local/`. The file name `root.crt` is not on the pages read, so list the folder first.
  - Copy it out with `docker compose cp`: "Copy files/folders between a service container and the local filesystem", usage `docker compose cp [OPTIONS] SERVICE:SRC_PATH DEST_PATH|-`.
- **Caddy cannot install it for you here.** Installing the root automatically "isn't guaranteed to work, especially if containers are being used". Inside the container it could only reach the container's own trust store. Set `skip_install_trust`, which "Skips the attempts to install the local CA's root into the system trust store".
- **A Windows browser.** Microsoft's `Import-Certificate` has the example `CertStoreLocation = 'Cert:\CurrentUser\Root'`, which "imports the certificate from the file into the root store of the current user".
  - Its `-FilePath` lists ".sst, .p7b, and .cert" as acceptable formats, and Caddy's file is a `.crt`. Test the import.
  - That Chrome and Edge on Windows trust the Windows store was not read in official documentation.
  - For Firefox, a search excerpt of Mozilla's support page says that by default Firefox on Windows "will search for and make use of third-party CAs that have been added to the operating system's certificate store". The page itself refused the request.
  - Check each browser once.
- **An Android debug build.** See C-20, "The defaults that follow from target SDK 37" (trust anchors in a debug-only network security configuration). Two points from this side:
  - Trust the root, never the leaf or the intermediate, which last 12 hours and 7 days.
  - A new `/data` volume makes a new root. The Windows import and any CA bundled into the debug build would then have to be redone, so the local `/data` volume must be kept too.

**(c) One Caddyfile for both cases**

- **Substitution happens first.** `{$ENV}` is substituted "before Caddyfile parsing begins". It can expand to an empty value, part of a token, a whole token, or several tokens and lines.
- **A default is written after a colon:** `{$DOMAIN:localhost}`.
- **It works in site addresses:** `{$DOMAIN:localhost} { ... }`. Runtime placeholders do not: "Placeholders **cannot** be used in addresses."
- **Several addresses** may share a site block, "separated with spaces and commas (at least one space is necessary)".
- **So one file can serve both cases:**
  - one variable holds the site addresses: the domain on the VM; `callready.localhost:<port>` and the phone's names locally;
  - another variable fills the global block: `local_certs`, `skip_install_trust` and, if needed, `default_sni` locally, and nothing on the VM.
- **Ports in a default value.** The page does not say how a colon inside a default is handled. Set the variables explicitly rather than rely on a default that contains a port.
- **Check the result before starting.** `caddy adapt` "Adapts a configuration to Caddy's native JSON config structure and writes the output to stdout". `caddy validate` "Validates a configuration file, then exits"; `--adapter` "is required if the provided config file is not in Caddy's native JSON format".

### 4. Published ports on Docker Desktop for Windows

- **Loopback binding.**
  - Compose: a port's host address "If it is not set, it binds to all network interfaces (`0.0.0.0`)".
  - Docker engine docs: with the localhost address, "only the Docker host can access the published container port", and "publishing a port to an address on the loopback interface means remote hosts cannot access it".
  - Docker Desktop: "Docker Desktop's backend process listens on the specified host port", and a port can be limited to "`127.0.0.1` (`localhost`) or a particular network adapter".
- **IPv6 loopback.** Docker's own example publishes both `-p 127.0.0.1:8080:80 -p '[::1]:8080:80'`. Browsers resolve `*.localhost` to "`127.0.0.1`/`::1`" (Microsoft, finding 6). `backend/README.md` already records that Vite answers on IPv6 loopback only. Test whether the browser needs the `[::1]` mapping too.
- **The client address Caddy sees: not documented.**
  - Docker Desktop "forwards the connection into the Linux VM where the container is running over a shared-memory channel". That describes a connection re-made inside the VM.
  - Community reports, not official, say the container sees a gateway address rather than the real client.
  - Test it: log one request and read `remote_ip`, or read the login record after one sign-in.
  - If confirmed, every local client shares one address for the rate limits and the login record: the browser, the emulator, the USB phone and a Wi-Fi phone. S3-4d should know.
  - On a Linux VM with Docker Engine, the firewall page's own examples filter published traffic on its external source address, which implies the address arrives unchanged. It is not stated. Test at S3-4c.
- **A service with no `ports:` entry.**
  - "By default, for both IPv4 and IPv6, the Docker daemon blocks access to ports that have not been published."
  - On Linux, for bridge networks, unpublished ports are "accessible from the Docker host and other containers connected to the same network". So on the VM, a process on the VM itself can reach Waitress by its container address. Nothing outside can.
  - On Docker Desktop, "the Docker `bridge` network is not reachable from the host". So the server and the database without `ports:` are unreachable from Windows.
  - `expose` publishes nothing: "These ports must be accessible to linked services and should not be published to the host machine."
- **The Compose project name can collide with the development database.**
  - Precedence, highest first: the `-p` flag, then `COMPOSE_PROJECT_NAME`, then the top-level `name:`, then the directory name.
  - `backend/.env` sets `COMPOSE_PROJECT_NAME=callready` for the development database (C-10), and Compose reads it when run from `backend/` (C-10, step 1).
  - So a new Compose file run from `backend/` joins the project `callready`, whatever its own `name:` says. A service called `db` there would be the development database's container.
  - Keep the stack in its own folder, or pass `-p` on every command. Check the name with `docker compose config` before the first `up`.

### 5. Django behind a proxy that ends TLS

- **`SECURE_PROXY_SSL_HEADER`.** It is "A tuple representing an HTTP header/value combination that signifies a request is secure", and "controls the behavior of the request object's `is_secure()` method". The example is `("HTTP_X_FORWARDED_PROTO", "https")`.
  - The warning: "Make sure ALL of the following are true before setting this":
    - "Your Django app is behind a proxy."
    - "Your proxy strips the `X-Forwarded-Proto` header from all incoming requests, even when it contains a comma-separated list of protocols."
    - "Your proxy sets the `X-Forwarded-Proto` header and sends it to Django, but only for requests that originally come in via HTTPS."
    - "If any of those are not true, you should keep this setting set to `None`".
  - **Caddy meets the first two.** It replaces the client's value. On the third: Caddy also sets the header on plain-HTTP requests, to `http`. Django compares the first value with `https`, so `http` counts as not secure. And port 80 only redirects, so no plain-HTTP request reaches Django.
- **How Django decides the scheme (source).** If the header named in `SECURE_PROXY_SSL_HEADER` is present, its first comma-separated value decides. Otherwise Django uses `wsgi.url_scheme`: `return self.environ.get("wsgi.url_scheme")`. So if Waitress sets `wsgi.url_scheme` to `https` (finding 7), `is_secure()` is True without the setting.
- **`CSRF_TRUSTED_ORIGINS` for `https://name:port`.**
  - The docs: "For requests that include the `Origin` header, Django's CSRF protection requires that header match the origin present in the `Host` header."
  - The code (source) builds `good_origin` from `"https" if request.is_secure() else "http"` and `request.get_host()`, and `get_host()` keeps the port. Next it tries an exact match against the list, then the wildcard subdomain entries.
  - Caddy passes `Host` unchanged, so for `https://callready.localhost:8443` the check passes with no entry, provided `is_secure()` is True.
  - If `is_secure()` is False, Django expects `http://...`. It refuses unless the list holds the exact string `https://callready.localhost:8443`, scheme and port included.
  - For an HTTPS request without `Origin`, the `Referer` must match the host, port included (source).
- **The platform's own CSRF check needs nothing extra.** C-20 left this open. The check in `backend/apps/api/authentication.py` (D-124) is DRF's own `enforce_csrf`, shown the request without its body. Its docstring: "Everything else Django checks is unchanged: the CSRF cookie, the token's match against it and the Origin header." So the rule above is the only one.
- **`ALLOWED_HOSTS`** is matched after the port is removed (`split_domain_port`, source).
- **`USE_X_FORWARDED_HOST`** defaults to False, and "This should only be enabled if a proxy which sets this header is in use." It is not needed, because Caddy passes `Host` through.
- **The cookie flags.** `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` both default to False. True means "browsers may ensure that the cookie is only sent under an HTTPS connection". The deployment checklist: "Set this to `True` to avoid transmitting the session cookie over HTTP accidentally."
- **HSTS.**
  - `SECURE_HSTS_SECONDS` defaults to 0, and "Setting this incorrectly can irreversibly (for some time) break your site."
  - The middleware "will set this header for you on all HTTPS responses if you set the `SECURE_HSTS_SECONDS` setting to a non-zero integer value".
  - Start small: "it's a good idea to first use a small value for testing, for example, `SECURE_HSTS_SECONDS = 3600`".
  - "The HSTS policy applies to your entire domain".
  - `settings.py` does not read it from the environment today.
- **The redirect.** `SECURE_SSL_REDIRECT` defaults to False. The checklist: "Your web server must redirect all HTTP traffic to HTTPS, and only transmit HTTPS requests to Django." Caddy does that.
- **The proxy should check the host too.** The checklist: "You should also configure the web server that sits in front of Django to validate the host." Caddy does this for named site addresses: "If you specify a hostname, only requests with a matching `Host` header will be honored."
- **`manage.py check --deploy`.** "The following checks are run if you use the [`check --deploy`] option". Among them:

  | Check | What it reports |
  |---|---|
  | W004 | `SECURE_HSTS_SECONDS` not set |
  | W008 | `SECURE_SSL_REDIRECT` not True |
  | W009 | a weak `SECRET_KEY` |
  | W012 | `SESSION_COOKIE_SECURE` not True |
  | W016 | `CSRF_COOKIE_SECURE` not True |
  | W018 | `DEBUG` True |
  | W020 | empty `ALLOWED_HOSTS` |
  | W021 | HSTS preload not set |
  | W022 | no `SECURE_REFERRER_POLICY` |

  The checklist says to "run it against your production settings file". Run it inside the container with the Compose environment.
- **DRF's `NUM_PROXIES`.**
  - "This setting should be an integer of zero or more."
  - "If set to non-zero then the client IP will be identified as being the last IP address in the `X-Forwarded-For` header, once any application proxy IP addresses have first been excluded."
  - "If set to zero, then the `REMOTE_ADDR` value will always be used as the identifying IP address."
  - The code picks `addrs[-min(num_proxies, len(addrs))]` (source).

### 6. The Compose instance and the development servers on one machine

**(a) Cookies collide on `localhost`**

- **Cookies are not kept apart by port.** RFC 6265, section 8.5: "Cookies do not provide isolation by port." "If a cookie is writable by a service on one port, the cookie is also writable by a service running on another port of the same server."
- **Both servers would set the same cookies on `localhost`.**
  - In development the browser is at `http://localhost:5173`, and Vite forwards `/api` to `http://127.0.0.1:8000` (`backend/frontend/vite.config.js`). Django's cookies have no Domain attribute, so they belong to the host `localhost`. MDN: "If omitted, the cookie is returned only to the host that sent it".
  - A Compose instance at `https://localhost:<port>` would set `sessionid` and `csrftoken` on the same host and path. Each sign-in overwrites the other's cookie.
- **The "leave secure cookies alone" rule may not help on localhost.**
  - The draft that will replace RFC 6265 (draft-ietf-httpbis-rfc6265bis-22, section 5.7, step 16) says: "If the cookie's secure-only-flag is false, and the request-uri does not denote a "secure" connection," then "ignore the cookie entirely" if the store holds one with the same name, "Their secure-only-flag is true", a matching domain and path.
  - But "secure" is "defined by the user agent" (section 4.1.2.5). MDN: "The `https:` requirements are ignored when the `Secure` attribute is set by localhost."
  - So on `localhost` either the development server overwrites the Compose instance's cookie, or its own sign-in cookie is silently refused. Both are bad. Which one each browser does was not tested.
  - Status: the draft is in the RFC Editor queue, "blocked: Final Approval Pending". It is not yet an RFC.

**(b) HSTS on `localhost` covers every port**

- **RFC 6797 applies a policy to every port of a host.** Section 8.3: the steps "ensure that the HSTS Policy applies to HTTP over any TCP port of an HSTS Host". An explicit port other than 80 "MUST be preserved", and the scheme becomes `https`.
- **So it would break Vite.** If a browser recorded HSTS for `localhost`, then `http://localhost:5173` would become `https://localhost:5173`, which Vite does not serve.
- **IP addresses are exempt.** If the host is an IP literal, "the UA MUST NOT note this host as a Known HSTS Host" (section 8.1.1).
- **Chrome may ignore it.** Chromium's "Intent to Ship: Ignore Strict-Transport-Security for localhost" (blink-dev, October 2024) names Chrome 132. No release note confirming it shipped was read. Nothing was found for Firefox.
- **What sends HSTS here.** Django sends it only when `SECURE_HSTS_SECONDS` is above 0, and only on HTTPS responses; today it is 0. Whether Caddy adds HSTS by default is not on the pages read. Check the response headers once.

**(c) The plainest safe choice: a name under `.localhost`**

- **Browsers resolve such names themselves.** Microsoft Learn (updated 3 November 2026): "Modern evergreen browsers already automatically resolve any `*.localhost` name to the IP loopback address (`127.0.0.1`/`::1`)".
  - Different names give "better separation of some domain-name-associated website assets (for example, cookies)".
  - Firefox hard-codes localhost names to loopback from version 84 (Mozilla bug 1220810). The bug quotes MDN: "Firefox 84 and later allow loading of mixed content on http://localhost/ and http://*.localhost/ URLs, as these are now mapped to loopback addresses."
- **Other programs may not.** Microsoft again: "Some client apps other than Safari and evergreen web browsers treat `*.localhost` names as regular domain names and attempt to resolve them via their corresponding DNS stack. If your DNS configuration doesn't resolve `*.localhost` names to an address, they fail to connect."
  - Whether the Windows resolver answers `*.localhost` is not documented on the pages read. Test with `Resolve-DnsName`.
  - **curl** resolves `localhost` itself: "Starting in curl 7.77.0, curl uses loopback IP addresses for the name `localhost`". A curl pull request merged on 11 August 2022 does the same for names ending in `.localhost`; a later curl issue names 7.85.0. curl's own changelog was not checked for it. Check Windows' `curl.exe --version`.
  - **Docker** does not resolve the browser's hostname. A published port binds an address; the name matters only to clients.
- **Cookies.** `callready.localhost` gets host-only cookies of its own, never sent to `localhost`, and `localhost`'s are never sent to it.
- **HSTS.** Even if it were ever set on `callready.localhost`, `includeSubDomains` "applies to this HSTS Host as well as any subdomains of the host's domain name". That never reaches the parent `localhost`.
- **The other way: different cookie names.** `SESSION_COOKIE_NAME` defaults to `'sessionid'` and `CSRF_COOKIE_NAME` to `'csrftoken'`; "This can be whatever you want (as long as it's different from the other cookie names in your application)".
  - The session cookie's name could change through the environment.
  - But the SPA reads the CSRF cookie by a fixed name: `const CSRF_COOKIE_NAME = 'csrftoken'` (`backend/frontend/src/api/client.js`). Renaming it is a front-end change in Gemini's area, plus a case in the front-end constants agreement test.
  - HSTS would still be shared.
- **Recommendation: open the Compose instance at `https://callready.localhost:<port>/`.** What it costs:
  - The name goes into `ALLOWED_HOSTS` and `PUBLIC_BASE_URL`, and into `CSRF_TRUSTED_ORIGINS` if that is used (finding 5).
  - Caddy's root has to be trusted in Windows.
  - Programs other than browsers and a recent curl may need `localhost` or a hosts-file entry.
  - The phone cannot use this name. It uses the addresses in C-20.
  - If Caddy also serves `localhost` for the USB phone, do not open `https://localhost:<port>` in the same browser.

### 7. Waitress in a container

**The proxy settings (see "The finding that changes the plan most")**

- **`trusted_proxy`.** "IP address of a remote peer allowed to override various WSGI environment variables using proxy headers." Default None.
  - "The value * (wildcard) may be used to signify that all remote peers are to be trusted."
  - The warning: "Using the wildcard is a security issue if Waitress is receiving connections from untrusted locations as well as trusted locations." "Make sure that waitress is adequately deployed behind an additional layer of security, such as a firewall only allowing traffic from known proxies."
- **`trusted_proxy_headers`.** Either "forwarded" or one or more of "x-forwarded-host", "x-forwarded-for", "x-forwarded-proto", "x-forwarded-port", "x-forwarded-by". "It is an error to set this value without setting trusted_proxy."
- **`trusted_proxy_count`.** "How many proxies we trust when chained." It becomes 1 once a trusted proxy is set (source).
- **What Waitress does with trusted headers (source).**
  - `x-forwarded-for` sets `REMOTE_ADDR` (and `REMOTE_HOST`) to the oldest of the last `trusted_proxy_count` entries; with 1, the last entry. `HTTP_X_FORWARDED_FOR` is rewritten to those entries.
  - `x-forwarded-proto` sets `wsgi.url_scheme`, for `http` or `https` only, and leaves the header in place.
- **The command line accepts every setting (source).** Long options are built from the settings list. A boolean gets `--name` and `--no-name`; others take `--name=value`. So `--trusted-proxy=`, `--trusted-proxy-headers=` and `--no-clear-untrusted-proxy-headers` all exist, though the runner's page does not list them.
- **Way A: Waitress trusts Caddy.** This is the documented way.
  - Add `--trusted-proxy=<Caddy's address>` and `--trusted-proxy-headers=x-forwarded-for x-forwarded-proto`.
  - Then `REMOTE_ADDR` is the client Caddy saw, and `wsgi.url_scheme` is `https`.
  - Django's `is_secure()` is True without `SECURE_PROXY_SSL_HEADER`.
  - DRF gives the client address with `NUM_PROXIES` at 0 (`REMOTE_ADDR`) or at 1 (the last `X-Forwarded-For` entry).
  - **Caddy's address.** Compose assigns addresses "dynamically from the network's subnet each time a container starts", "not persisted across restarts or recreations". Either fix Caddy's address with `ipv4_address` on a network with an `ipam` subnet, or use `*` behind a network that only Caddy and the server share. The database can sit on a second network; Compose's `internal: true` "lets you create an externally isolated network".
- **Way B: Django trusts the headers.** Add `--no-clear-untrusted-proxy-headers` and set `SECURE_PROXY_SSL_HEADER` and `NUM_PROXIES = 1`.
  - Waitress's page says of `clear_untrusted_proxy_headers`: "It is an error to set this value without setting trusted_proxy."
  - 3.0.2's code does not enforce this. That warning sits beside the stale note that the default is False.
  - Way B relies on behaviour the documentation calls an error. Not advised.
- **`--url-scheme=https`** is offered on Waitress's proxy page for when all generated URLs use one scheme. It fixes the scheme only, not the client address.
- **Either way relies on C-03's rule:** only Caddy can reach Waitress. The server's port is never published.

**Listening and the existing flags**

- Inside a container Waitress must listen on an address Caddy can reach. `--host` defaults to "'0.0.0.0'"; today's runbook uses `--listen=127.0.0.1:8000`, which inside a container is the container's own loopback. Nothing is published either way.
- Keep `--threads=24 --max-request-body-size=54525952` (D-85, D-124).
- Waitress is still 3.0.2, released 16 November 2024, on PyPI. It "supports HTTP/1.0 and HTTP/1.1" and "Does not support TLS natively".

**Stopping the container**

- **`docker stop` sends SIGTERM, then SIGKILL.** Compose's `stop_grace_period`: "Default value is 10 seconds for the container to exit before sending SIGKILL." Its `stop_signal`: "If unset containers are stopped by Compose by sending `SIGTERM`."
- **PID 1 is special.** Docker: "A process running as PID 1 inside a container is treated specially by Linux: it ignores any signal with the default action." It "doesn't terminate on `SIGINT` or `SIGTERM` unless it's coded to do so."
- **Waitress has no SIGTERM handler.** `server.py` catches only `SystemExit` and `KeyboardInterrupt` (source). Python's own defaults: "`SIGPIPE` is ignored ... and `SIGINT` is translated into a `KeyboardInterrupt` exception".
- **So `waitress-serve` as PID 1 ignores `docker stop`'s SIGTERM** and is killed after 10 s.
- **Way 1: `stop_signal: SIGINT`.** Python's handler raises `KeyboardInterrupt`, and Waitress runs its own shutdown, `shutdown(cancel_pending=True, timeout=5)` (source).
  - It waits up to 5 s for worker threads and cancels queued tasks.
  - The workers are daemon threads (`t.daemon = True`), so the process then ends.
- **Way 2: `init: true`.** It "runs an init process (PID 1) inside the container that forwards signals and reaps processes".
  - With SIGTERM, Waitress then ends at once: Python installs no SIGTERM handler, so the system's default applies. That is an inference; Python's page does not say it.
- **The two can be combined.**
- **Use exec form.** Shell form "starts your `ENTRYPOINT` as a subcommand of `/bin/sh -c`, which does not pass signals", and "your executable doesn't receive a `SIGTERM` from `docker stop <container>`". In a start-up script, end with `exec`.
- **Long requests are cut either way.** A request longer than about 5 s is cut on stop. Summaries are picked up by the hourly retry (D-125). [6 December 2026, S3-2a: only where `retry_meeting_summaries` runs on a schedule. The Compose stack runs no scheduled command, so inside it a summary cut off by a stop is not picked up until S3-4a sets the schedule up ("For later tickets", S3-4a, item 6).] [7 December 2026: S3-4a built the schedule; it runs once Benjamin registers the tasks (`docs/deployment.md`, section 17).]

### 8. The images, and a non-root user

- **Python.** Docker Hub lists `3.12.16-slim-trixie`, `3.12-slim-trixie`, `3.12.16-slim` and `3.12-slim` (the unsuffixed slim tags are trixie), plus `-slim-bookworm` tags.
  - Python 3.12 is in "security" status, with end of life "2028-10" (Python developer's guide). `backend/.python-version` is `3.12`.
  - On slim, `pip install` may fail for a package that has to be built from source.
  - Pin `python:3.12.16-slim-trixie`.
- **Node.** `backend/frontend/package.json` has no "engines" field.
  - `.github/workflows/backend.yml` uses `node-version: 24`; its comment says jsdom "requires Node ^22.22.2 or ^24.15.0".
  - Docker Hub lists `24.23.0-trixie-slim`, `24-trixie-slim`, `24-slim` and `krypton-*` tags.
  - nodejs.org lists v24 "Krypton" as LTS, latest 24.23.0; v26 "Lithium" is the "Latest LTS".
  - Pin `node:24.23.0-trixie-slim`, in a build stage only (`npm ci`, `npm run build`). The built `dist/` is copied into the Python image, and WhiteNoise reads it at start-up.
- **pgvector.** Docker Hub has `0.8.7-pg16`, `0.8.7-pg16-bookworm`, `0.8.7-pg16-trixie`, `pg16`, `pg16-bookworm` and `pg16-trixie`, pushed 23 days before reading.
  - pgvector's changelog: 0.8.7 (2026-10-01) fixes "a buffer overflow during IVFFlat index builds".
  - Its README lists unsuffixed tags as bookworm. That was seen for pg19 and not checked for pg16.
  - `backend/docker-compose.yml` and CI use the floating `pgvector/pgvector:pg16`.
  - Pin `pgvector/pgvector:0.8.7-pg16-<suite>`, naming the Debian suite, so the base cannot change silently.
  - For PostgreSQL 16: "Mount the data volume at `/var/lib/postgresql/data` and not at `/var/lib/postgresql`".
- **Caddy.** `caddy:2.11.9-alpine` (finding 1).
- **A non-root user.**
  - Docker's best practices: "If a service can run without privileges, use `USER` to change to a non-root". Their example is `RUN groupadd -r postgres && useradd --no-log-init -r -g postgres postgres`.
  - Compose's `user`: "If it's not set, then `root`."
- **Volume ownership is not documented.**
  - Docker says a new volume is initialised "with any data that exists at the specified location within the base image", and files there "are propagated (copied) into the volume by default".
  - Neither page says whether ownership and permissions are copied.
  - For bind mounts, "Docker Desktop has built-in mechanisms that transparently handle bind mounts", with no word on ownership.
- **So:** create the media, log and outbox folders in the image, give them to the application's user, mount named volumes there, and check ownership on the first start.
  - `settings.py` creates each log file's folder when it is imported (`mkdir(parents=True, exist_ok=True)`), so those paths must be writable by that user.
  - The paths come from the environment: `MEDIA_ROOT`, `EMAIL_FILE_PATH`, `AUDIT_LOG_PATH`, `ERROR_LOG_PATH`, `WAITRESS_LOG_PATH`, `ATTEMPTS_LOG_PATH` and `SPA_DIST_DIR`.
  - Where the volumes live is S3-4a's decision (C-03). [7 December 2026: C-03, "Addition, S3-4a".]

## Where this differs from C-02, C-20 and settings.py

1. **`NUM_PROXIES` alone does not work.** The comment in `settings.py` ("if Stage 5 item 9 puts a reverse proxy there, it makes this 1"), C-20 ("`NUM_PROXIES` goes from 0 to 1 behind the proxy. The proxy must set X-Forwarded-For") and C-02's row for S3-2 assume the header reaches Django. With Waitress 3.0.2's defaults it never does. Under way A, `NUM_PROXIES` may stay 0 or become 1; Benjamin rules, and the comment changes either way.
2. **C-20: "Set the proxy's timeouts longer than the ask slot (2,775 s)".** Caddy's defaults have no timeout that would cut it, so nothing needs setting. The one setting that needs attention is Caddy's upstream `keepalive` against Waitress's `channel_timeout`.
3. **C-20: "Set `request_body` `max_size` at or just above 54,525,952 bytes".** Right, with a unit trap: `52MiB` is exact, and `52MB` is too small.
4. **C-20: "For a bare IP address it serves a self-signed certificate".** Caddy's page calls it "a locally-trusted IP certificate", issued by its local CA. Also new: clients send no server name for an IP address, so in a container only one IP address can be served, through `default_sni`.
5. **C-02: "The proxy's access log must not record the Authorization header."** Caddy redacts it by default, but the access log would record password-reset tokens from the query string unless filtered.
6. **C-02: "Port 80 only redirects."** On the VM, port 80 also answers Let's Encrypt's HTTP challenge. That is expected, and nothing else should be there.
7. **C-20 left open whether the platform's CSRF check needs the new origin listed.** It does not: it is Django's own check (finding 5).
8. **The runbook's `--listen=127.0.0.1:8000`** cannot stay inside a container (finding 7).

## What could not be verified

1. **The client address Caddy sees through Docker Desktop's published port.** It is not documented; community reports say it is a gateway address. The same question on a Linux VM with Docker Engine is also not stated in Docker's documentation.
2. **Caddy's certificate choice when no server name is sent.** The fallback to the connection's local address, and so the need for `default_sni`, comes from community posts.
3. **Whether Android's TLS stack sends a server name for `localhost`.**
4. **Whether `max_size` accepts a bare byte count.**
5. **Whether Caddy sends HSTS by default.** Also the root certificate's lifetime and file name, the ACME account key's path, and how a colon inside a `{$VAR:default}` default is parsed.
6. **What browsers do on `localhost`.** Whether each browser treats `http://localhost` as secure for the "leave secure cookies alone" rule. Whether Chrome 132's change to ignore HSTS on localhost shipped. Firefox's behaviour.
7. **Resolving `*.localhost` outside browsers.** Whether the Windows resolver answers it, and which curl release first resolved it internally; the curl changelog was not checked.
8. **Trust stores on Windows.** Whether Chrome and Edge use the Windows root store. Whether Firefox does by default, which rests on a search excerpt because Mozilla's page refused the request. Whether `Import-Certificate` accepts Caddy's `.crt` file.
9. **Volume ownership** for a non-root user, on Docker Desktop and on Linux.
10. **The race between Caddy's 2-minute keepalive and Waitress's 120-second idle timeout.** Inferred from both pages; not observed.
11. **Whether `pgvector/pgvector:pg16` without a suffix is bookworm.**
12. **The year of Caddy 2.11.9's release.** The page shows "05 Nov" only.

## What S3-2's builder needs from this

Each item is a proposal for Benjamin's ruling, not a decision.

**The Compose file**

- [ ] **A project name of its own.** Keep the file in its own folder, or pass `-p` every time. Never let `COMPOSE_PROJECT_NAME=callready` from `backend/.env` apply. Run `docker compose config` and read the name before the first `up`.
- [ ] **The images:** `caddy:2.11.9-alpine`; `python:3.12.16-slim-trixie`, built from a `node:24.23.0-trixie-slim` build stage; `pgvector/pgvector:0.8.7-pg16-<suite>`. Pin by digest as well if Benjamin wants it.
- [ ] **Ports: the proxy only.**
  - Locally: `127.0.0.1:<port>:<port>`, plus `[::1]:<port>:<port>` if the test shows the browser needs it.
  - On the VM: `80:80` and `443:443`.
  - The server and the database: no `ports:` at all.
- [ ] **Volumes:** a named volume on Caddy's `/data` and one on `/config`, kept locally too. The database at `/var/lib/postgresql/data`. Media, logs and the outbox wherever S3-4a decides. [7 December 2026: named volumes, as built; C-03, "Addition, S3-4a".]
- [ ] **Log rotation** for every service. The json-file default size is unlimited.
- [ ] **Stopping:** the server in exec form, with `stop_signal: SIGINT`; `init: true` if wanted.
- [ ] **Networks:** if Waitress trusts one address, give Caddy a fixed `ipv4_address` on a network with an `ipam` subnet. Otherwise put only Caddy and the server on Waitress's network and use `*`.

**The server's command**

- [ ] `waitress-serve --listen=0.0.0.0:8000 --threads=24 --max-request-body-size=54525952 --trusted-proxy=<Caddy's address or *> "--trusted-proxy-headers=x-forwarded-for x-forwarded-proto" config.wsgi:application`, in exec form. Check that it starts without a `ValueError`, and that the space-separated list is read as two headers.

**The Caddyfile**

- [ ] **Site addresses from `{$...}`.** Locally `callready.localhost:<port>`, plus the phone's names if HTTPS is used for the phone (C-20). On the VM, the domain.
- [ ] **A global block from `{$...}`.** Locally: `local_certs`, `skip_install_trust`, and `default_sni <the one IP address in use>` if a phone way connects by IP. Empty on the VM.
- [ ] `request_body { max_size 52MiB }`.
- [ ] `reverse_proxy <server>:8000`, with the `http` transport's `keepalive` below 120 s (for example 60s), or Waitress's `--channel-timeout` raised. Leave every other timeout at its default. If one is set, set it above 2,775 s.
- [ ] Leave `trusted_proxies` unset. Never set `log_credentials`.
- [ ] **If an access log is on:** a `filter` that deletes `request>headers>Authorization`, and `request>uri query { delete token }`, and `delete uid` if Benjamin wants it.
- [ ] Run `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile` in the container before `up`.

**The Django environment for the Compose instance**

- [ ] `ALLOWED_HOSTS=callready.localhost`, plus `10.0.2.2`, `localhost` or `<LAN address>` for each phone way in use.
- [ ] `PUBLIC_BASE_URL=https://callready.localhost:<port>`.
- [ ] `SESSION_COOKIE_SECURE=True` and `CSRF_COOKIE_SECURE=True`.
- [ ] **`CSRF_TRUSTED_ORIGINS`: one of two choices.**
  - Leave the HTTPS origin out, so that a wrong scheme fails loudly at the first sign-in.
  - Or list exactly `https://callready.localhost:<port>`.
- [ ] **`SECURE_PROXY_SSL_HEADER`:** not needed under way A. Setting it would be a change to `settings.py`.
- [ ] **`SECURE_HSTS_SECONDS`:** 0 locally. On the VM later, starting at 3600. Reading it from the environment is a change to `settings.py`.
- [ ] **`NUM_PROXIES`:** 0 or 1 under way A. Benjamin rules, and the comment in `settings.py` is updated.
- [ ] Run `python manage.py check --deploy` in the container, and record each warning with its reason.

**Tests on this machine**

- [ ] **Sign-in and an unsafe request** from the browser through Caddy succeed. That proves the scheme and the CSRF Origin check.
- [ ] **The client address** in the login record, and the address Docker Desktop shows, recorded once.
- [ ] **A spoofed header does nothing:** a request that sends its own `X-Forwarded-For` does not change the recorded address.
- [ ] **The upload cap:** a body declared at 54,525,952 bytes passes Caddy, and one at 54,525,953 gets 413 from Caddy.
- [ ] **The sync reply** at the account limits passes through Caddy, measured as C-12 asks.
- [ ] **`docker compose stop`** of the server takes under 10 s, and Waitress's log shows its shutdown.
- [ ] **The access log,** if on, shows `REDACTED` for `Authorization` and no `token=` value.
- [ ] **Cookies stay apart:** signed in at `https://callready.localhost:<port>` and at `http://localhost:5173` together, both stay signed in.
- [ ] **Outside the browser:** `Resolve-DnsName callready.localhost` and `curl.exe -v` against it, with `curl.exe --version` recorded.
- [ ] **The root's import** into Windows, and each browser's trust of it.
- [ ] **Each phone way in C-20** over HTTPS, if HTTPS is used, including whether a server name is sent.

## Sources

Every page below was read on 5 December 2026. Where a page shows a date or a version, it is given; the others show none.

Caddy:

- `reverse_proxy` directive: https://caddyserver.com/docs/caddyfile/directives/reverse_proxy, and its Markdown source https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/directives/reverse_proxy.md
- Global options (`servers` timeouts, `trusted_proxies`, `client_ip_headers`, `log_credentials`, `max_header_size`, `local_certs`, `skip_install_trust`, `default_sni`, `pki`): https://caddyserver.com/docs/caddyfile/options, and https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/options.md
- `request_body` directive: https://caddyserver.com/docs/caddyfile/directives/request_body
- `log` directive: https://caddyserver.com/docs/caddyfile/directives/log, and https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/directives/log.md
- `tls` directive: https://caddyserver.com/docs/caddyfile/directives/tls
- Automatic HTTPS: https://caddyserver.com/docs/automatic-https, and https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/automatic-https.md
- Conventions (data and configuration directories, placeholders): https://caddyserver.com/docs/conventions
- Caddyfile concepts (addresses, environment variables): https://caddyserver.com/docs/caddyfile/concepts
- Command line (`adapt`, `validate`, `trust`): https://caddyserver.com/docs/command-line
- Releases: https://github.com/caddyserver/caddy/releases and https://github.com/caddyserver/caddy/releases/tag/v2.11.9 ("Latest", "05 Nov", no year shown)
- Official image: https://hub.docker.com/_/caddy, and its Dockerfile https://raw.githubusercontent.com/caddyserver/caddy-docker/master/2.11/alpine/Dockerfile (v2.11.9)
- go-humanize `ParseBytes`: https://pkg.go.dev/github.com/dustin/go-humanize#ParseBytes
- Community posts on IP certificates without SNI in Docker (not official): https://caddy.community/t/docker-with-tls-internal-only-allows-a-single-ip-address-default-container-ip-all-other-ip-addresses-considered-insecure-certificates/9758

Docker:

- Port publishing: https://docs.docker.com/engine/network/port-publishing/
- Docker Desktop networking: https://docs.docker.com/desktop/features/networking/ and https://docs.docker.com/desktop/features/networking.md
- Docker Desktop networking how-tos: https://docs.docker.com/desktop/features/networking/networking-how-tos/
- Packet filtering and firewalls: https://docs.docker.com/engine/network/firewall-iptables/
- Compose container specification (`init`, `stop_grace_period`, `stop_signal`, `user`, `read_only`): https://docs.docker.com/reference/compose-file/container-spec/
- Compose workload specification (`ports`, `expose`, `healthcheck`, `depends_on`): https://docs.docker.com/reference/compose-file/workload-spec/
- Compose services reference (`restart`): https://docs.docker.com/reference/compose-file/services/
- Compose networks (`internal`, `ipam`): https://docs.docker.com/reference/compose-file/networks/
- Networking in Compose (static addresses, dynamic assignment): https://docs.docker.com/compose/how-tos/networking/
- Project names: https://docs.docker.com/compose/how-tos/project-name/ and https://docs.docker.com/reference/compose-file/version-and-name/
- Environment variables in Compose: https://docs.docker.com/compose/how-tos/environment-variables/envvars/
- `docker compose cp`: https://docs.docker.com/reference/cli/docker/compose/cp/
- `docker container run` (`--init`, PID 1): https://docs.docker.com/reference/cli/docker/container/run/
- `docker container stop`: https://docs.docker.com/reference/cli/docker/container/stop/
- Dockerfile reference (exec and shell form, `USER`, `VOLUME`, `STOPSIGNAL`): https://docs.docker.com/reference/dockerfile/
- Building best practices (`USER`, digests, `exec`): https://docs.docker.com/build/building/best-practices/
- Volumes: https://docs.docker.com/engine/storage/volumes/
- Bind mounts: https://docs.docker.com/engine/storage/bind-mounts/
- json-file logging driver: https://docs.docker.com/engine/logging/drivers/json-file/
- Images: https://hub.docker.com/_/python (3.12.16), https://hub.docker.com/_/node (24.23.0), https://hub.docker.com/r/pgvector/pgvector/tags?name=pg16, https://hub.docker.com/_/postgres (16.16)

Django 5.2, DRF and Waitress:

- Django settings: https://docs.djangoproject.com/en/5.2/ref/settings/ (`CSRF_TRUSTED_ORIGINS`, `CSRF_COOKIE_*`, `SECURE_PROXY_SSL_HEADER`, `SECURE_HSTS_*`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_*`, `USE_X_FORWARDED_HOST`, `USE_X_FORWARDED_PORT`)
- Django CSRF: https://docs.djangoproject.com/en/5.2/ref/csrf/
- Django system checks: https://docs.djangoproject.com/en/5.2/ref/checks/
- Django deployment checklist: https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/
- Django middleware (HSTS, SSL redirect): https://docs.djangoproject.com/en/5.2/ref/middleware/
- Django source, branch `stable/5.2.x`: https://raw.githubusercontent.com/django/django/stable/5.2.x/django/middleware/csrf.py, https://raw.githubusercontent.com/django/django/stable/5.2.x/django/http/request.py and https://raw.githubusercontent.com/django/django/stable/5.2.x/django/core/handlers/wsgi.py
- DRF throttling ("How clients are identified"): https://www.django-rest-framework.org/api-guide/throttling/, and the source at 3.18.1: https://raw.githubusercontent.com/encode/django-rest-framework/3.18.1/rest_framework/throttling.py
- Waitress 3.0.2 documentation: https://docs.pylonsproject.org/projects/waitress/en/stable/ (sidebar "waitress 3.0.2 documentation"), https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html, https://docs.pylonsproject.org/projects/waitress/en/stable/reverse-proxy.html and https://docs.pylonsproject.org/projects/waitress/en/stable/runner.html
- Waitress 3.0.2 source: https://raw.githubusercontent.com/Pylons/waitress/v3.0.2/src/waitress/server.py, .../adjustments.py, .../proxy_headers.py, .../task.py and .../runner.py
- Waitress on PyPI: https://pypi.org/project/waitress/ (3.0.2, released 16 November 2024)
- Python `signal` module: https://docs.python.org/3.12/library/signal.html

Browser rules and local names:

- RFC 6265, section 8.5: https://www.rfc-editor.org/rfc/rfc6265.html
- draft-ietf-httpbis-rfc6265bis-22, sections 4.1.2.5 and 5.7: https://www.ietf.org/archive/id/draft-ietf-httpbis-rfc6265bis-22.html; status: https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/ ("RFC Ed Queue", "blocked: Final Approval Pending")
- RFC 6797 (HSTS), sections 6.1.2, 8.1, 8.1.1 and 8.3: https://www.rfc-editor.org/rfc/rfc6797.html
- RFC 6066, section 3 (SNI): https://www.rfc-editor.org/rfc/rfc6066.html
- MDN `Set-Cookie`: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie (last modified 1 September 2026)
- Microsoft Learn, the `.localhost` top-level domain: https://learn.microsoft.com/aspnet/core/test/localhost-tld (updated 3 November 2026)
- Microsoft Learn, `Import-Certificate`: https://learn.microsoft.com/en-us/powershell/module/pki/import-certificate
- Chromium, "Intent to Ship: Ignore Strict-Transport-Security for localhost" (blink-dev, 24 October 2024): https://groups.google.com/a/chromium.org/g/blink-dev/c/WJnjKYY2iSs
- Mozilla bug 1220810 (Firefox 84, localhost names to loopback): https://bugzilla.mozilla.org/show_bug.cgi?id=1220810
- Mozilla support, CAs in Firefox: https://support.mozilla.org/en-US/kb/setting-certificate-authorities-firefox (refused the request; the quote is from a search excerpt)
- curl URL syntax (`localhost`): https://curl.se/docs/url-syntax.html; curl pull request 9296 (`.localhost` names, merged 11 August 2022): https://github.com/curl/curl/pull/9296

Versions and releases:

- Python versions: https://devguide.python.org/versions/
- Node.js releases: https://nodejs.org/en/about/previous-releases
- pgvector changelog and README: https://github.com/pgvector/pgvector/blob/master/CHANGELOG.md and https://github.com/pgvector/pgvector/blob/master/README.md (0.8.7)

Repository files read:

- `docs/decisions/2026-12-05-C-20-hosting-priced.md`, `2026-11-29-C-03-hosting-on-one-vm.md`, `2026-11-29-C-02-device-token-sign-in.md`, and `2026-11-29-C-10-local-database-port-and-name.md` (the `COMPOSE_PROJECT_NAME` lines)
- `backend/config/settings.py`, `backend/apps/api/authentication.py`, `backend/apps/accounts/password_reset.py` (the reset link's form)
- `backend/docs/alpha-deployment.md` (the Waitress command line only), `backend/README.md` (the development addresses), `backend/docker-compose.yml`, `backend/.python-version`, `backend/requirements.txt` (versions), `backend/frontend/package.json`, `backend/frontend/vite.config.js`, `backend/frontend/src/api/client.js`, `.github/workflows/backend.yml`

## What S3-2a built and measured (5 December 2026)

Recorded by the S3-2a builder (`django-backend`). Only what was run or read for this ticket is here. There were two rounds: the first build and run, and a second after `security-reviewer` and `requirements-auditor` failed the first. Both ran on 5 December 2026 in UTC, already 6 December in Melbourne, so the server's own log lines show 6 December. Each claim names its log; the logs are in the session's scratch folder, outside the repository. A claim from the first round that has no saved log says so.

The machine: Windows 11, Docker 29.9.3, Compose v5.7.0 (`r2-versions-and-tags.log`).

### What was built

- **The image.** `backend/Dockerfile` and `backend/.dockerignore`. A `node:24.23.0-trixie-slim` stage builds the web app. The final stage is `python:3.12.16-slim-trixie`, run as user `callready` (uid 10001). The server code is owned by root and read-only to that user. The image is `callready-hosted-server:latest`.
- **What the image holds.** The build context lets in only `manage.py`, `requirements.txt`, `config`, `apps` without its tests, `frontend` without `node_modules`, `dist` and its tests, the entrypoint, and one file of `scripts/`, `measurement_record.py`.
  - **Why that one file.** `classify_documents`, `summarise_documents` and `summarise_meetings` import `scripts.measurement_record` at module level, for C-10's protected-database guard. With `scripts/` hidden by an empty tmpfs, those three failed to import (`ModuleNotFoundError`); with only `measurement_record.py` mounted, every project command imported and `manage.py help classify_documents` worked (`r2-scripts-needed.log`). Nothing else in `scripts/` is in the image.
  - **What is not in it.** A listing of the rebuilt image found no `.env`, no `node_modules`, no `.venv`, no `demo-data`, no `conftest.py` and no tests folder (`r2-image-listing.log`).
  - **Built from the final tree.** The image was rebuilt once more after the last edit of a file it holds. All 175 files under `config/`, `apps/`, `scripts/`, the entrypoint and `manage.py` in that image have the same SHA-256 as in the working tree (`r3-image-vs-final-tree.log`).
  - **What the last rebuild changed.** Against the second round's image, two files differ: `apps/core/checks.py`, whose docstring changed, and `config/wsgi.py`, whose comment changed (`r3-image-vs-final-tree.log`). No code changed, so the smoke checks below, which ran on the second round's image, were not run again.
- **The stack.** `backend/deploy/`: `compose.yml` (project `callready-hosted`), `Caddyfile`, `.env.example`, `.gitignore`, `server-entrypoint.sh` and `README.md`.
- **The untracked environment file.** `backend/deploy/.env` held generated throwaway values, with both provider keys empty. `git check-ignore` reports it ignored and `.env.example` not ignored.
- **Settings.** `CALLREADY_HOSTED`, default False, and `SECURE_HSTS_SECONDS`, default 0, are read from the environment. `NUM_PROXIES` stays 0, and its comment no longer says a proxy makes it 1. No `SECURE_PROXY_SSL_HEADER` is set.
- **The check.** `apps/core/checks.py`, tag `hosted`: hosted.E001 to hosted.E006, one for each refusal in the S3-2a brief.
- **The flag cannot be turned off from `deploy/.env`.** `compose.yml` writes `CALLREADY_HOSTED: "True"` and `DEBUG: "False"` into the server's `environment`, which overrides `env_file`. The first round passed the flag through `deploy/.env` alone, so a missing or misspelt line there turned every refusal off (`security-reviewer`).
- **Privileges.** Every service has `cap_drop: ALL` and `no-new-privileges`. The server adds no capability. The proxy adds `NET_BIND_SERVICE`. The database adds `CHOWN`, `DAC_READ_SEARCH`, `SETGID` and `SETUID`.
- **Two bind addresses.** HTTPS and the plain-HTTP redirect port each have their own (`CALLREADY_HTTPS_BIND_ADDRESS`, `CALLREADY_HTTP_BIND_ADDRESS`), both 127.0.0.1 by default.
- **Certificates and keys** (`*.crt`, `*.pem`, `*.key`, `*.cer`, `*.der`, `*.p12`, `*.pfx`, `*.csr`) are ignored by the root `.gitignore` for the whole repository, and also by `backend/deploy/.gitignore`. Before the root lines were added, `git ls-files` found no tracked file matching any of them; a test checks one path or more for each extension.
- **The tags.** `docker manifest inspect` found each one: `caddy:2.11.9-alpine`, `python:3.12.16-slim-trixie`, `node:24.23.0-trixie-slim` and `pgvector/pgvector:0.8.7-pg16-trixie`; `-bookworm` also exists (`r2-versions-and-tags.log`). The trixie database image was chosen to match the server image's suite.

### The worker count

- **One Waitress process, with 24 threads.** The rate-limit counters, the in-flight slots and the password-reset cooldowns live in that one process's memory: `CACHES` is a per-process LocMemCache, and `backend/apps/api/ask_slot.py` explains why. This settles C-13's point that rate-limit counters live in each process's own memory.
- **A second process or replica would keep counters of its own** and multiply every limit by the number of processes.
- **So the worker count is one process, and it stays one until a shared cache exists.** `compose.yml` and the Dockerfile say so in comments.
- **Waitress has no worker-process setting.** It runs one process with threads.
- **Waitress is the container's first process.** `/proc/1/cmdline` read `/usr/local/bin/python3.12 /usr/local/bin/waitress-serve --listen=0.0.0.0:8000 --trusted-proxy=172.16.84.10 --trusted-proxy-headers=x-forwarded-for x-forwarded-proto --threads=24 --max-request-body-size=54525952 config.wsgi:application` (`r2-stack-privileges.log`).

### How the start-up check runs

- **`config/wsgi.py` runs it.** Waitress runs no Django system check. With `CALLREADY_HOSTED` on, `config/wsgi.py` runs the `hosted` checks once the application is built and raises `ImproperlyConfigured` on an Error, so no WSGI server is handed an application. This was added in the second round: the first relied on the entrypoint alone, and `security-reviewer` started the server without it.
- **The entrypoint runs `manage.py check` first,** when the command is `waitress-serve` by name or by a path ending in it. It prints every warning and error before Waitress starts.
- **Other commands.** In Django 5.2.17 as installed, `migrate`, `createsuperuser` and `load_demo_data` keep Django's default and run every check before they act, `check` runs them itself, and `test` runs them through its test runner (`DiscoverRunner.run_tests`). `shell`, `dbshell` and `changepassword` run none (`r3-command-checks.log`).

### The smoke checks

The proxy was reached with `curl.exe` and `--resolve callready.localhost:8443:127.0.0.1 --cacert root.crt`. The root certificate was copied out of the proxy's data volume into the scratch folder, not into the repository. Checks 2, 3, 4, 5 and 8 were run again on the rebuilt image of the second round.

1. **The project name and the ports.**
   - `docker compose config` prints `callready-hosted`.
   - Run from `backend/` with `-f deploy/compose.yml` and no `-p`, it also printed `callready-hosted`, so on Compose 5.7.0 the `COMPOSE_PROJECT_NAME=callready` in `backend/.env` was not applied in that form. Run from `backend/` on the development file alone, the name was `callready`. `--project-directory deploy` alone found `deploy/compose.yml` (`r2-project-name-from-backend.log`). Finding 4 says Compose reads `backend/.env` when run from `backend/`; that was seen for the development file, not for this stack's.
   - A `COMPOSE_PROJECT_NAME` set in the session named the project when `-p` was left out, and `-p` overrode it (`r3-session-variables.log`). The documented commands pass `-p`, the folder and the file.
   - Of this stack's containers, only `callready-hosted-proxy-1` publishes ports, `127.0.0.1:8080` and `127.0.0.1:8443`. The server's and the database's `PortBindings` are `{}` (`smoke1.log`, `r2-smoke5.log`). The same `docker ps` also lists the development database's own published port; it is not this stack's.
2. **`manage.py check --deploy` in the server container: three warnings** (`r2-smoke2.log`).
   - ai.W001: no provider keys, as intended for this run.
   - security.W004: `SECURE_HSTS_SECONDS` is 0, under Benjamin's ruling 2.
   - security.W008: `SECURE_SSL_REDIRECT` is off. The proxy redirects plain HTTP with a 308, and Django receives HTTPS only.
   - No W009 (key), W012 or W016 (cookies), W018 (`DEBUG`) or W020 (`ALLOWED_HOSTS`).
3. **Sign-in and unsafe requests over HTTPS** (`r2-smoke3.log`, kept script `smoke3-r2.sh`).
   - Registration answered 201 and sign-in 200.
   - `POST /api/applications` with the session, `X-CSRFToken` and `Origin` answered 201.
   - Without the token: 403 "CSRF token missing". From another `Origin`: 403 "Origin checking failed".
   - `CSRF_TRUSTED_ORIGINS` was empty, so Django recognised the https origin from the scheme Waitress set.
   - **Windows' curl needed `--ssl-revoke-best-effort`.** Without it, Schannel refused with "the revocation status is unknown", because Caddy's local authority publishes no revocation information.
   - **The chain was still checked.** Without `--cacert` the answer was `SEC_E_UNTRUSTED_ROOT`.
   - **An address instead of the name gets no certificate.** At `https://127.0.0.1:8443` the client sends no server name. Caddy ended the handshake, and curl reported `SEC_E_INTERNAL_ERROR`; it never received a certificate to check.
4. **A forged forwarded address is ignored, and the login record shows Docker Desktop's gateway, not the client's address** (`r2-smoke4.log`, kept script `smoke4-r2.sh`).
   - The requests: a registration, five wrong passwords and one right one, every one carrying `X-Forwarded-For: 203.0.113.99`, `Forwarded: for=198.51.100.7;proto=https` and `X-Real-IP: 192.0.2.44`.
   - The lockout row's `source_ip` was `172.16.84.1`: the gateway of the network the proxy is on, not the forged value and not the proxy's own address (`172.16.84.10`). The first round's lockout row shows the same address (`smoke4.log`). That round's log shows only `X-Forwarded-For` being sent, so only the second round shows the other two headers ignored.
   - Docker Desktop delivers a connection to a published port from that gateway, so the client's real address never reaches the containers, and it cannot be shown on this machine. Waitress took the address from the proxy alone.
   - Benjamin's note of 6 December under ruling 3 accepts this locally, and S3-4c re-tests it on the VM.
   - Only requests from this machine were sent. That the emulator, a USB phone and a Wi-Fi phone also arrive from the gateway, and so share one sign-in bucket, is inferred, not tested.
5. **Cookies, HSTS and unreachable ports** (`r2-smoke5.log`).
   - Both cookies carried `Secure`. The session cookie also carried `HttpOnly`, and both carried `SameSite=Lax`.
   - No `Strict-Transport-Security` header, compared without regard to case, on any response saved: Django's replies, Caddy's 308 and Caddy's own 413.
   - From Windows, `127.0.0.1:8000` was refused. The server container's `172.16.84.2:8000` timed out, and the database container's port at `172.21.0.2` was not reachable within 5 s.
6. **The upload cap** (first round, `smoke6.log`).
   - **54,525,952 bytes** passed Caddy. Waitress answered 413 "exceeds max_body of 54525952 (generated by waitress)", with `Server: waitress` and `Via: 1.1 Caddy`. Waitress refuses a body at its cap, not only above it.
   - **54,525,953 bytes** got Caddy's own 413: `Server: Caddy`, an empty body, after curl had sent 32,600 bytes.
   - **54,525,951 bytes** passed both, and Django answered 401 in JSON.
7. **Stopping the server.**
   - `docker compose stop server` took 0.90 s in the first round (`smoke7.log`) and 0.73 s in the second (`r2-final-objects.log`). The exit code was 0 both times; a kill would have been 137.
   - Waitress 3.0.2 wrote nothing to `waitress.log` at the stop. Its shutdown logs only when threads are still busy after 5 s or tasks are still queued (`task.py`). The evidence is the exit code and the time, not a log line.
8. **The hosted flag refuses unsafe values, however the server is started** (`r2-smoke8.log`, kept script `smoke8-r2.sh`).
   - The server's own command, given `-e DEBUG=True` for one run: hosted.E001, exit 1, and Waitress never started.
   - Given `-e CSRF_COOKIE_SECURE=False`: hosted.E002, "CSRF_COOKIE_SECURE is off ...", exit 1. Given an http `PUBLIC_BASE_URL` and `SESSION_COOKIE_SECURE=False`: hosted.E002 and hosted.E006, exit 1.
   - `/usr/local/bin/waitress-serve` through the entrypoint: the entrypoint's check refused, exit 1.
   - `python -m waitress` and `/usr/local/bin/waitress-serve` with the entrypoint skipped: `config/wsgi.py` raised `ImproperlyConfigured` "... will not serve ...", exit 1.
   - With no `CALLREADY_HOSTED` or `DEBUG` line in `deploy/.env`, and with each of `CALLREADY_HOSTED=Ture`, `CALLREADY_HOSTED=`, `CALLREADY_HOSTED=False` and `DEBUG=True` added in turn, the server's environment and the process both had the flag on and `DEBUG` off. The lines were removed again, and `deploy/.env` hashed the same before and after.
   - **A refused server keeps restarting.** One `up` with `SESSION_COOKIE_SECURE=False` in `deploy/.env`: the restart count went 2, 4, 6 in 18 s, `docker compose ps` showed it as "Up 1 second" or "Restarting (1)", and each start logged hosted.E002. Put right, it served again (`r2-restart-loop.log`).
9. **Names and curl** (first round, `smoke9.log`).
   - `Resolve-DnsName callready.localhost` answered `::1` (AAAA) and `127.0.0.1` (A).
   - `curl.exe --version`: curl 8.23.0 (Windows), Schannel, released 2026-10-14.

### Privileges, as run

- **The database on a new data folder** (a tmpfs, no volume), with the stack's capabilities: initialised and accepted connections. PostgreSQL ran as uid 999 with no effective capability and `NoNewPrivs: 1` (`r2-db-capabilities-fresh.log`). On the stack's existing volume it restarted and accepted connections (`r2-up.log`).
- **Each database capability is needed** (`r2-db-capability-removals.log`):
  - without `DAC_READ_SEARCH`, the entrypoint's `find`, as root, cannot enter a data folder the postgres user owns with mode 700, as on every restart;
  - without `CHOWN`, a new data folder owned by root cannot be given to the postgres user;
  - without `SETUID` or `SETGID`, `gosu` cannot switch to the postgres user.
  - The entrypoint's `chmod` of `/var/run/postgresql` is refused for lack of `FOWNER` in every case. The entrypoint ignores that failure by design (`|| :`).
- **The proxy, in a throwaway container** with the stack's privileges, an empty `/data` and `/config`, and the stack's Caddyfile on ports 80 and 443: it bound both ports, obtained a certificate from a new local authority, and wrote `/data` and `/config`. It ran as root with `NET_BIND_SERVICE` as its only effective capability (`r2-proxy-capabilities-throwaway.log`).
- **The stack's proxy** started and served with the same privileges. It rewrote `/config/caddy/autosave.json` and `/data/caddy/locks` at that start (`r2-stack-privileges.log`, `r2-proxy-data-listing.log`); the existing certificates were still valid and were not reissued.
- **The server** ran as uid 10001 with no effective capability and `NoNewPrivs: 1` (`r2-stack-privileges.log`).

### Also run

- **Migrating with empty provider keys** (first round, `migrate.log`). All 58 migrations were applied, with one warning, ai.W001. The server then started with empty keys and served sign-in.
- **Volume ownership** (first round, `volumes.log`). On Docker Desktop, new named volumes took the owner of the image's folders: `callready:callready`, mode 755. As uid 10001, `test -w` passed for the media, logs and outbox folders, and Waitress wrote `waitress.log`.
- **The Caddyfile.** `caddy validate` in the pinned image printed "Valid configuration" (first round, `caddy-validate.log`).
- **Plain HTTP.** `http://callready.localhost:8080/api/auth/me` answered 308 to `https://callready.localhost:8443/api/auth/me` (`r2-smoke3.log`).
- **The demo mount** (first round, on the first image, `demo-mount.log`; not run again). The README's PowerShell command, run with `manage.py shell` calling the loader's `resolve_data_directory()` and `read_demo_set()`, found `/app/demo-data`, with 9 applications, 6 documents and 6 calls. The mount was read-only. No load was run.
- **Caddy's local authority** (`r2-proxy-data-listing.log`).
  - `/data/caddy/pki/authorities/local/` holds `root.crt`, `root.key`, `intermediate.crt` and `intermediate.key`, owned by root, mode 600, in a folder of mode 700.
  - The root is "Caddy Local Authority - 2026 ECC Root", valid from 5 December 2026 to 13 October 2036 (first round, read with `openssl x509`; not logged).
- **HTTP/3.** Every response carried `Alt-Svc: h3=":8443"`. No UDP port is published, so HTTP/3 cannot be reached. This was left as it is.
- **An inline comment in `deploy/.env`.** In a throwaway project, Compose 5.7.0's `env_file` passed `True # hosted` as `True`, and `True#hosted` as `True#hosted`: a `#` after a space ends the value, and one with no space before it is kept (`r2-envfile-inline-comment.log`). `deploy/.env.example` says so and keeps each comment on its own line.
- **A variable left set in the session outranks `deploy/.env` for what `compose.yml` interpolates** (`r3-session-variables.log`). With `CALLREADY_HTTPS_BIND_ADDRESS=0.0.0.0` set in a PowerShell session, `config` showed HTTPS published on `0.0.0.0` although `deploy/.env` said 127.0.0.1; `CALLREADY_DB_NAME` set there replaced the database's name. `SESSION_COOKIE_SECURE=False` set there did not reach the server, which takes that value from `env_file` as written.
- **`config --quiet` checks only what `compose.yml` requires** (`r3-config-quiet.log`). With `CALLREADY_DB_PASSWORD` or `CALLREADY_SITE_ADDRESS` empty it named the variable and exited 1; with `SECRET_KEY` emptied in `deploy/.env` it printed nothing and exited 0. `deploy/.env` was restored and hashed the same as before.
- **Development is unchanged.** Under the development settings, `manage.py check --tag hosted` found no issue and `config.wsgi` loaded with the flag off (`r2-development-unaffected.log`).
- **No scheduled command runs in the stack.** Nothing runs `retry_meeting_summaries`, `aggregate_knowledge_gaps` or the clearing of expired sessions ("For later tickets", S3-4a, item 6).

### What the demo load needs (read in the code, not run)

- **By default, both keys.**
  - The load first asks the provider's `health()`, which needs `ANTHROPIC_API_KEY` and reaches Claude.
  - Each document and call note is then embedded through Voyage, which needs `VOYAGE_API_KEY` and spends embedding credit.
  - Each document is classified through Claude, which spends Anthropic credit.
  - No demo call note is long enough to be summarised.
- **`--allow-unindexed`** skips `health()` and loads anyway. Without `VOYAGE_API_KEY`, every item is stored with its text but not indexed. Without `ANTHROPIC_API_KEY`, each document is left unclassified, which never fails a load.
- **No code change was needed.** The image's `BASE_DIR` is `/app/backend`, so the loader looks for `/app/demo-data`, where the one-off command mounts it.

### Open questions in this note that the run settled

- **Whether Caddy sends HSTS by default** ("What could not be verified", 5). It sends none.
- **The root certificate's name and lifetime** (5). The file is `root.crt`, and it lasts about ten years.
- **Volume ownership** (9). On Docker Desktop, a new named volume took the owner of the image's folder. Linux was not tried.
- **The client address through Docker Desktop** (1). It is the gateway of the Compose network the proxy is on, `172.16.84.1` here, for every request this machine sent. For the phone's routes it is inferred.
- **Resolving `*.localhost` outside browsers** (7). The Windows resolver answers `callready.localhost`, and curl.exe is 8.23.0.
- **Whether `max_size 52MiB` is the byte count it should be** (finding 1). Caddy refused 54,525,953 bytes and passed 54,525,952. Whether a bare byte count is accepted (4) was still not tried.
- **The space-separated `--trusted-proxy-headers` value** ("What S3-2's builder needs from this"). Waitress reads it as two headers. In the run, the forwarded address took effect (smoke check 4) and so did the scheme (smoke check 3). In the test suite, the installed Waitress, given `compose.yml`'s own command line, took `REMOTE_ADDR` and the scheme from the trusted peer and removed both headers from any other (`apps/core/tests/test_hosted_deployment_files.py`).
- **Stopping with SIGINT** (finding 7). The server stopped in under a second, with exit code 0.

### What stays unverified

- **Browser trust of the local authority.** No root was imported into Windows, which is Benjamin's step, and no browser opened the site.
- **IPv6 loopback.** Windows resolves `callready.localhost` to `::1` as well, and the proxy binds `127.0.0.1` only. curl was given `--resolve`. Whether a browser falls back from `::1` to `127.0.0.1` was not tried.
- **The phone's routes.** How the phone reaches the server, a server name for an IP address, and `default_sni` are S3-4a's. [7 December 2026: written in `docs/deployment.md`, sections 15 and 16; nothing was tried on a phone (C-22).]
- **The keepalive race** ("What could not be verified", 10). It was not observed either way.
- **The sync reply through Caddy.** That is S3-2b's measurement.
- **A demo load**, with or without the keys.
- **The access log.** It is off, so redaction was not tested.
- **Cookies at two addresses.** Whether cookies stay apart between `callready.localhost` and `localhost:5173` needs a browser, and was not tried.
- **A Linux VM.** The client address, the firewall, and the proxy binding 80 and 443 on a real VM were not tried; the throwaway container above bound them inside Docker Desktop.
- **The database's capabilities on a new named volume.** A new data folder was tried on a tmpfs, owned by root, not on a named volume, whose folder the image gives to the postgres user.

### Where this run differs from the brief or the notes

- **The S3-2a brief expected Waitress to log its shutdown.** Waitress 3.0.2 logs nothing at a clean stop (smoke check 7).
- **C-03, "What later tickets carry from this", first item,** said "Behind a proxy the server trusts one forwarded address (`NUM_PROXIES`)". It rests on the premise ruling 3 corrected; the orchestrator has since added a dated note to it.
- **Finding 7's "Summaries are picked up by the hourly retry"** holds only where `retry_meeting_summaries` runs on a schedule; a dated note there says so.
- **The second round's fix list said a value written `True # hosted` in `deploy/.env` turned the flag off.** In Compose 5.7.0's `env_file` it arrives as `True` (`r2-envfile-inline-comment.log`). The flag no longer comes from `deploy/.env` either way.

## What S3-2c built (6 December 2026)

The orchestrator's record. S3-2c fixed the three faults in C-13's row for S3-2 and S3-5 that S3-2a left, and two
things left over from S3-2b. The figures are from the builder's runs on this machine with Python 3.12.13,
Django 5.2.17, DRF 3.18.1 and Waitress 3.0.2; the logs are kept outside the repository. Nothing was run through the
proxy, and no hosted stack was started for this ticket. The replies themselves are set out in
`backend/docs/api-contract.md`, in its note dated 6 December 2026 (S3-2c).

### Benjamin's rulings (6 December 2026)

1. **OPTIONS answers 405**, not 200 with an empty description. The `Allow` header on that 405 is either stripped of
   OPTIONS or recorded as accepted. The orchestrator chose to strip it.
2. **S3-2c takes two things left over from S3-2b.** A NUL byte in a query parameter, path segment, JSON string or
   header answers no 500, and the fix is in one place. The socket warning in S3-2a's Waitress test is fixed in the
   test, with no server setting changed.
3. **The choice fields are fixed S2-2's way, field by field.** The refusal repeats nothing, for an ordinary wrong
   value as well.
4. **The one place also refuses a charset that is not UTF-8.**
5. **Two more faults of the same root, with no NUL in them, are fixed here too:** an `Accept` header and a
   multipart part's header whose parameter names an unknown encoding.
6. **The one place refuses a `Content-Type` or `Accept` that is too long, before parsing it.** He ruled this
   after the security review measured what parsing a long one costs ("What was found", below).
7. **The one place refuses a `Content-Type` or `Accept` with a parameter that cannot be encoded as UTF-8.** The
   orchestrator had this built after both reviews found the multipart boundary's 500, without asking first;
   Benjamin accepted it as built after the second review round.

### What was found

- **A deeply nested JSON body.** DRF's JSON parser catches `ValueError` only, and `json.load` raises
  `RecursionError` once the nesting passes CPython's C recursion limit. On this Windows machine, on
  `POST /api/auth/login`, 2,932 levels decoded and 2,933 answered 500, a body of a few kilobytes. Every route
  that reads a JSON body did the same, the five open ones included. On Windows, nothing after the parser
  recursed on the deepest value the parser accepts. The limit is higher on Linux, where CI and the container
  run: 10,000 by the interpreter's header against 3,000 on Windows. Nothing was measured on Linux (S3-5
  item 19, above). `requirements-auditor` found that the first tests would have failed there, and they were
  rewritten to hold at any limit.
- **OPTIONS.** Of 189 cases, each route asked signed out, as an Applicant and as an Administrator, 120 answered 200
  with the view's name and a description, which is the view's class docstring where it has one: 112 of the 120
  had one, and 8 were empty. The open routes gave it to anyone; login's description was 1,876 characters. The
  other 69 answered 401 (57, signed out on a protected route), 403 (10, an Applicant on an Administrator's
  route) or 405 (2, the sync route), with no description.
- **A lone surrogate.** Eleven choice fields in `apps/api/serializers.py` kept DRF's message, which repeats the
  value sent, and the reply then could not be encoded: a 500. The value arrives in a JSON body as a `\ud800` escape.
  It also arrives in a query parameter or a multipart text field when the request's `Content-Type` names the charset
  `raw_unicode_escape`, because Django decodes those with the charset the request names. By the same way a lone
  surrogate reached the search route's database query, a 500 from the database driver. `security-reviewer`
  found one more way in after the first build, and ran it: a multipart `Content-Type` whose boundary is written
  in RFC 2231's form in an encoding that can produce a surrogate (`boundary*=raw_unicode_escape''%5Cud800`;
  `unicode_escape` and `utf-7` too). Django's multipart error repeats the boundary, DRF copies it into its 400,
  and that reply could not be encoded: a 500 for any signed-in user on a multipart route.
- **A NUL byte.** One kind of request answered 500: a `Content-Type` whose charset holds a NUL, raw or written in
  RFC 2231's form (`charset*=utf-8''utf-8%00`), on every route and for every caller. Django reads that header while
  it builds the request, before any middleware, so the error left Django and Waitress answered with its own 500
  page. No 500 was found for a NUL in a JSON string, a query parameter, a path segment or any other header.
  Waitress refuses a raw NUL in a header value with its own 400 before the application is called, so the raw form
  reaches Django only from the test client; the RFC 2231 form is plain ASCII and passes.
- **The same root without a NUL.** A header parameter in RFC 2231's form that names an encoding Python does not
  know raised `LookupError`: in `Content-Type` on every route, in `Accept` on every DRF route that negotiates, and
  in a multipart part's `filename*` on `POST /api/documents`.
- **The Waitress test.** The test closed the server's sockets from the main thread while the server's thread could
  be inside `select()`, and Windows then raised `OSError [WinError 10038]` in that thread. Repeated in one process
  before the fix, 4 of 300 calls of S3-2a's helper and 15 of 900 runs of the platform's body-ceiling test, which
  has the same pattern, failed with it.
- **The cost of a long header.** Django's parser for header parameters takes time that grows with the square of
  the header's length for some shapes. `security-reviewer` measured 11.7 s, by the clock, for one call of the
  first build's check with an `Accept` of about 260,000 characters; the check runs first on any request, signed
  out included, and uses one processor throughout. No log of that run was kept. The builder measured 1.82 s for
  102,400 characters. Django parses `Content-Type` the same way on every request, and did before S3-2c; the
  first build added the same parse of `Accept` on every path.

### What was built

- **OPTIONS.** `DEFAULT_METADATA_CLASS` is `None`, so every DRF view answers OPTIONS with 405 after the
  authentication, permission and throttle checks that every method gets. `AllowWithoutOptionsMiddleware`, third in
  `MIDDLEWARE`, takes OPTIONS out of the `Allow` header of every reply under `/api/`.
- **Nested JSON.** `apps/api/parsers.py` holds a `JSONParser` that answers 400 for a body nested too deeply.
  `DEFAULT_PARSER_CLASSES` names it. The configuration test now pins the class itself, where it pinned a name that
  DRF's own class shares, and a test fails if any view names DRF's own `JSONParser` or `MultiPartParser`. The
  parser has no depth of its own: the bound is the interpreter's.
- **Choice fields.** Each of the eleven answers "Not one of the allowed values.", the sentence CallReady's own
  fields have used since S2-2. A guard test fails on a choice field whose message repeats the input.
- **Headers.** `RefuseUnreadableHeaders` in `config/wsgi.py` wraps Django's handler. It answers a JSON 400, reading
  no body, for a `Content-Type` or an `Accept` that is longer than 2,048 characters, that cannot be read, or that
  holds a parameter which cannot be encoded as UTF-8, and for a `Content-Type` naming a charset that is not
  UTF-8. It refuses a charset name Python does not know as well, and an empty one; that choice was the
  builder's, under ruling 4. This is the one place of ruling 2. It closes the search route's 500 and the
  multipart boundary's too. A header over the length is refused before it is parsed; at the length, the
  builder measured the parse at about 1.2 ms for the shape the reviewer used. The Django test client does not
  pass through the wrapper, so its tests call the WSGI application directly and through Waitress, and a
  test-client request with one of these headers still raises.
- **Multipart.** A `MultiPartParser` in the same module answers 400 when a part's header names an unknown encoding.
- **The Waitress test.** Both tests now close the server from inside its own loop, through Waitress's trigger.
  Repeated in one process afterwards, 0 of 600 and 0 of 1,800 failed. `pytest.ini` now turns an exception
  left unhandled in a thread into a test failure, so the fault coming back fails the suite.

### Replies that changed for requests that were answered before

- OPTIONS on a route the caller may use: 200 with a description becomes 405. `Allow` under `/api/` no longer lists
  OPTIONS on any reply.
- An ordinary wrong value in one of the eleven choice fields: DRF's sentence that quoted the value becomes
  "Not one of the allowed values.". The status stays 400.
- A request whose `Content-Type` names a charset other than UTF-8, such as `utf-16` or `latin-1`, was read in that
  charset, or in UTF-8 when Django did not know the name. It is now refused with 400, on every path.
- A request whose `Accept` cannot be read was a 500 on DRF routes that negotiate. It is now a 400 on every path,
  which includes paths that answered it before: the document download, run before the fix, and by their code the
  picture route and the web app's pages.
- A request whose `Content-Type` or `Accept` is longer than 2,048 characters was served. It is now refused with
  400, on every path.
- A request whose `Accept` has a parameter that cannot be encoded as UTF-8 was served: 200 on a route that
  negotiates, in `security-reviewer`'s run against the first build. It is now refused with 400. So is a
  `Content-Type` that is not multipart and has such a parameter, which by the code was read as usual before;
  that was not run.

### Not established, and not fixed

- What Caddy does with any of these requests (S3-5 item 13, above).
- How long a browser's own `Accept` on a page load is, and the multipart `Content-Type` it writes for an upload,
  against the 2,048 characters. Neither was captured from a browser. `security-reviewer` sent values it wrote
  out as typical of Chrome and Firefox, a 135-character page-load `Accept` among them, and each passed. The
  web app's own requests send `application/json` for both headers.
- Anything on Linux: the JSON depth (S3-5 item 19) and the long file name (item 18).
- DRF's `FileUploadParser` has the same unguarded parse. No view uses it.
- Two front-end test stubs, in `tags.test.jsx` and `applicationDetail.test.jsx`, restate DRF's old sentence as
  the server's reply. They still pass, being stubs, and are left to the front end's owner.
