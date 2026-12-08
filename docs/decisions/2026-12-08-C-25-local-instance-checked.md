# C-25: the local instance checked before real data (S3-4d)

Date: 2026-12-08
Decided by: Benjamin (five rulings, by dialog, 8 December 2026)
Status: Settled for the local instance. Benjamin may load real data into it. What the review could not establish is listed at the end
Affects: CR-07; C-21, C-22; S3-4d, S3-4c, S3-5, S4-2; root `CLAUDE.md`, `AGENTS.md` and `GEMINI.md`; `docs/deployment.md`, its opening status, section 15 and section 16 step 7

## What was asked

S3-4d: `security-reviewer` checks the local setup before Benjamin loads his real resume, job ads and contacts into it: where the database volume, the backups, the media and the keys live; that registration is switched off; and that nothing is reachable beyond this machine and his home network. It carries C-21's twelve items for this ticket.

The instance is the Compose stack `callready-hosted` on Benjamin's machine, which he started from `docs/deployment.md` on 8 December 2026 (C-22, "Benjamin's own steps and his phone test").

## How it was checked

- **A fresh `security-reviewer`** ran read-only commands only, on 8 December 2026. It changed nothing but the log lines its requests left, read neither `.env` file, printed no container's environment, and opened no backup set's dump or tars. To the instance it sent one registration request, nineteen GETs (one over plain HTTP) and three TLS handshakes, two of them refused, made only to see what certificate is offered, all over loopback; a fourth connection, to IPv6 loopback, found nothing listening. Its logs are outside the repository and are not committed.
- **Benjamin ran three commands** that the rules keep from agents, and pasted what they printed to the orchestrator: the count of accounts by role, `ops.py ports`, and `ops.py verify` on the first backup set, after starting the backup task by hand.
- This note rests on the reviewer's report and on those three outputs. The orchestrator's own reads were `docker ps`, the scheduled tasks' state, the names in the backup folder, and the firewall rules of two programs (ruling 5). Three statements below rest on the reviewer's report and not on its logs: the counts in the backup set's manifest, what the two task logs hold, and that the search of history covered every branch.

## What was found

Nothing needs a code fix.

### Where the data lives

- **The database, the uploaded files, the logs, the email outbox and the proxy's data** are in the six volumes named `callready-hosted_...`, all six created on 8 December 2026 (local time). The development database's volume, `callready_kmp_pgdata`, belongs to the development stack and is not one of them. The server container mounts nothing from the working tree; the proxy mounts the `Caddyfile` from it, read-only.
- **Docker Desktop's disk image** is at its default location, with no setting that moves it.
- **`%LOCALAPPDATA%\CallReady`** holds the backups, the task logs, the copy of the root certificate and the saved firewall-rule file. It is readable by Benjamin's user, SYSTEM and Administrators and nobody else; no item in it is a link; and it is under no OneDrive folder. The repository, and so `deploy/.env`, is not under a synced folder either.
- **The system drive reads as encrypted** (BitLocker on), by a shell property read without elevation. The elevated status was not read.
- **One backup set exists,** `20261208T015118Z`, made when Benjamin started the task by hand. Its manifest shows 2 users, 2 roles and no application, document, contact, phone number, meeting or device token. So no real data was in the instance when it was checked.

### Where the keys live

- **`backend/deploy/.env`** is ignored by git twice over, has never been tracked, and is readable by the same three principals. Neither the reviewer nor the orchestrator opened it.
- **No secret was found** in tracked files or in the history of any branch: no key of Anthropic's or Voyage's shape, no private key or certificate, and no `.env`, `.pem`, `.crt`, `.key`, `.dump` or `.tar` file ever added. The two task logs hold times, counts and names only.

### Registration is switched off

Through the proxy, `GET /api/auth/lockout-policy` said `"registration_open": false`, and the one `POST /api/auth/register` answered 403 with `registration_closed` (C-21, S3-4d item 6).

### Nothing is reachable beyond this machine

- **Of this stack, only the proxy publishes a port, and only on 127.0.0.1** (8443 and 8080), by the containers' settings and by the listeners. The LAN file is not in use.
- **Every TCP listener beyond loopback belongs to Windows itself.** None is a python, node, adb, editor or Docker process. On UDP, read on the ports of interest only, adb held port 5353 (mDNS) on every interface while it ran; its two inbound rules are off, and ruling 3 stops adb's server after each session. The development servers were not running.
- **The firewall.** The network is classed Public and inbound is blocked by default. Docker Desktop's two broad inbound Allow rules are disabled, as the runbook's section 3 has Benjamin do, and so are `adb.exe`'s two. `node.exe`, `code.exe` and `studio64.exe` each had two enabled inbound Allow rules on Public for any port, as did several other programs in the reviewer's log; none of them listened beyond loopback on TCP. The reviewer recommended disabling `node.exe`'s and `code.exe`'s rules (ruling 5).
- **A request without the site's name gets no certificate,** plain HTTP answers 308, and an anonymous caller got the web app's shell, a 401, or for `/api/schema/` a 404. None of the four paths tried under `/media/` served a file: each returned the web app's shell.
- **The stack restarts whenever Docker Desktop starts,** on any network. With loopback bindings and Docker's rules off, that exposes nothing new.

### C-21's twelve items

1. **Exactly two accounts:** done. Benjamin's query printed one Administrator and one Applicant.
2. **The shared sign-in bucket and the gateway address:** accepted (ruling 2).
3. **A second device refused if the port is open to the home network:** does not apply; the port is not open. While an `adb reverse` stands the phone passes other devices through, which Benjamin accepted in C-22's ruling 11. If the port is ever opened, the check is made then (C-21, S4-2 item 8; the runbook's section 16, step 7).
4. **The root in the Windows store:** done. No certificate of Caddy's is in any Windows store. The root is valid to October 2036 and has no name limits.
5. **`host.docker.internal`:** accepted (ruling 3).
6. **Registration through the proxy:** done, above.
7. **The inbound Allow rules:** Docker's and `adb.exe`'s are off; `node.exe`'s and `code.exe`'s are ruling 5; `studio64.exe` keeps its rules.
8. **`deploy/.env` holds only the example's names and the two keys, one line each:** done. `ops.py ports` passed and printed no warning about a name the example lacks, and the backup's own check of the file's lines passed.
9. **No root in a Windows store, and the copy is the `.pem`:** done, as item 4.
10. **Encryption, readers, OneDrive, unencrypted backups:** done, above. C-22's ruling 4 already accepts unencrypted backups while they stay on this machine.
11. **Each task's last result, and one real set verified:** partly done. The backup task, which Benjamin started by hand, and the hourly task have each run with result 0. `ops.py verify` called the set whole: three files matching their hashes, a dump of 36 tables with 34 tables' data that parses to its end, and tars of plain files and folders only. No scheduled night had passed, and the two other daily tasks had not yet run; the rest is C-21, S4-2 item 12, where Benjamin placed it.
12. **`deploy/.env` among the files agents never read:** done by `CLAUDE.md` and `AGENTS.md` as committed on 8 December 2026 (`d503457`), and widened by ruling 1.

## Benjamin's rulings (8 December 2026)

1. **No agent reads the instance's data or its environment.** The rules forbade destroying the instance and reading `deploy/.env`, and allowed "read-only" Docker commands. Three such commands leak: `docker inspect` of the server prints its environment, which holds the real secrets; `docker compose config` prints the database password; and `docker exec` can read real rows. So on `callready-hosted` no agent runs `docker exec`, `cp` or `logs`, `docker inspect` without a `--format` that names the fields it wants and never the environment, or `docker compose config` other than `--quiet`; and no agent opens anything under `%LOCALAPPDATA%\CallReady\backups` except a set's `manifest.json`. He had the reviewer's wording added to `CLAUDE.md` and `AGENTS.md` in this ticket's commit, to reword himself later. `AGENTS.md` also says that its own sentence "read-only commands are always allowed" does not cover these. `requirements-auditor` then found that `GEMINI.md` still let `security-reviewer` run any read-only command against the instance, and with his word a clause was added to that sentence too.
2. **The shared sign-in bucket and the gateway address in the login record are accepted on this machine,** and re-tested on the VM (C-21, S3-4c item 1). While the instance runs on Docker Desktop, anyone who can reach port 8443 can hold sign-in at 429 for everyone, and anyone who knows an account's address can lock it for 15 minutes at a time; they cannot read data. The port is reachable from this machine only, and from devices that can reach the phone while a reverse stands.
3. **`host.docker.internal` is accepted on Docker Desktop, with `adb kill-server` at the end of every phone session.** By the reviewer's inference, which it did not run, the server container can reach ports this machine publishes on loopback only: the development database and adb's own server among them. It matters only if the server's own code were compromised. The development database keeps synthetic data only.
4. **While an `adb reverse` stands, the phone is on the home Wi-Fi only and its mobile data is switched off, until the test from outside the home network has been run once.** The phone had two global IPv6 addresses on mobile-network interfaces, and while a reverse stands it listens on every interface; whether port 8443 could then be reached from the internet was not tested. Each session ends with the reverse removed, the connection closed, adb's server stopped and Wireless debugging switched off. The runbook's section 15 says so.
5. **He disables the inbound firewall rules of `node.exe` and `code.exe`.** A development server started with a host flag, or a file server started in the checkout, would otherwise be reachable from the network and could serve `deploy/.env`. The step is his own, in an elevated window; the orchestrator wrote the command out, with a file that saves the rules' state first. When this note was written the orchestrator still read the four rules as enabled, so the step was not yet done; it is C-21's S4-2 item 11, and it does not hold up loading data. [8 December 2026, after S3-4d's commit: done. Benjamin ran the command and pasted its read-back, and the orchestrator then read the four rules as disabled and saw the file that saves their earlier state.]

## The verdict

By the review, with the three commands' output and rulings 1 to 3 above, which are the three decisions the reviewer set as conditions, Benjamin may load real data into the local instance. Nothing real goes in the repository.

## Carried to later tickets (in C-21's lists)

- **S4-2:** whether S3-5's item on large or slow requests from signed-out clients must be settled before the phone's way in is relied on, which is Benjamin's to say (item 9); the test from outside the home network (item 10); reading `node.exe`'s and `code.exe`'s rules again after ruling 5 (item 11); and the four tasks' last results after their first scheduled runs, the rest of item 11 above (item 12). The reviewer adds that C-21's S4-2 items 4, 6 and 7 stand, giving as its reason that the root has no name limits and a ten-year life and that its key is in the proxy's volume.
- **S3-4c:** deploy from a fixed tag or a clean checkout and run the scheduled commands with the system's Python, because on this machine the tasks run whatever is in the working tree against real data at their next run (item 11); a scheduler that does not depend on a desktop session (item 12); and that `host.docker.internal` does not exist by default on Linux (item 13).
- **S3-5:** the proxy advertises HTTP/3 while only TCP is published (item 23).

## Not established

- By the rules of the check: the contents of `deploy/.env`, of the containers' environments, of the volumes and of the backup set's dump and tars.
- The drive's encryption status as an elevated command reports it.
- What the scheduled tasks do on their own: no scheduled night had passed.
- That the server container reaches host loopback ports (inferred).
- The phone's own state, the Firefox profile and its certificate store, the router, and whether a Docker Desktop update turns its firewall rules back on.
- Relied on Benjamin's report: that the Firefox profile holds the root, that the Administrator's address is not one on a resume, that `localhost` is in the two `.env` lines, and every result of his phone test.
- The firewall rules' present state was read; when and by whom they were changed was not.
