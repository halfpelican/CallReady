# Deploying CallReady's server: the runbook

CallReady S3-4a, CR-07. This is the ordered procedure for the hosted stack in `backend/deploy/` on
Benjamin's Windows 11 machine, which is where it runs until go-live (C-03, "Addition, S3-1"). Where a
step changes on the VM at S3-4c, it is marked, and nothing about the VM that has not been decided is
written here.

- **(B)** marks a step that is Benjamin's own: it needs his secrets, his passwords, his phone, the
  firewall, a certificate store, Task Scheduler or a change to the checkout. No agent runs it.
- **(VM)** marks a step that changes at S3-4c (section 21).
- `backend/deploy/README.md` is the stack's command reference. `backend/deploy/ops.py` is what the
  steps below call for secrets, the pre-start check, starting, backups, restores and the scheduled
  commands; its docstring says what each subcommand refuses.
- Statements about Docker, Compose, Windows, Caddy, browsers, Android and PostgreSQL cite the
  research note C-22 (`docs/decisions/2026-12-07-C-22-local-runbook-research.md`) by section, or
  S3-4a's proving run on a throwaway stack (C-22 records that run; its logs are named here as
  "run 06a" and so on), or say that they are not established.
- Every address here is an example: names under `example.com`, and `192.0.2.x` for a home network.
- **Where S3-4a's run differed from the commands here, on purpose:** its root certificate copy,
  backups and logs went to a scratch folder, not to the folders named below; its two accounts were
  synthetic, made with `createsuperuser --noinput`, and the second one's role was changed through
  the API; the home-network step used the loopback address `127.0.0.2` in place of a LAN address,
  with no firewall change; and to show the D-131 refusal, `AI_PROVIDER` in `deploy\.env` was
  changed for one step and put back, its hash checked (runs 16 and 35b). Runs 01 to 23 started the
  stack with Compose's own `up -d` through `$dc`, before `ops.py up` existed; the runs from 25 on
  use `ops.py up`. Every other command of sections 2 to 19 that the run executed is the command as
  written here, at times with a pipe or a `--format` added that only shortened what it printed.
  Benjamin's own steps were not part of that run.
- **Benjamin's own steps: done, 8 December 2026.** S3-4a was committed with its backlog line left
  unticked, to be ticked in a second commit once these were done (Benjamin's word of 7 December
  2026, C-22). On 8 December 2026 he reported all of them done: Docker Desktop's rules step
  (section 3) and the real run of sections 3 to 10, the real `deploy\.env` and its two keys
  (section 4) among them; the Firefox profile (section 9); the two accounts (section 11); the
  browser checks (section 12); and registering the tasks (section 17). The orchestrator saw the
  stack running; the four tasks registered, the hourly one having run once with result 0 and a
  repetition of one hour; and the root's `.pem` file and the saved firewall-rule file under
  `%LOCALAPPDATA%\CallReady`. So S3-4a's backlog line is ticked in that second commit. The faults he
  found in this runbook on the way are corrected in it, each where it occurs (sections 3, 9, 11, 12
  and 15).
- **Still open, in his words:** "The first nightly backup has not run yet. It is due at 03:30, and
  Docker Desktop must be running and you logged on at that time." And: "Your real data still waits.
  S3-4d, the security check of this local setup, comes before you load your resume, job ads or
  contacts."
- **Since then, the same day (S3-4d, C-25).** He started the backup task by hand, and
  `ops.py verify` called its set whole; the first scheduled nightly run was still to come (03:30 on
  9 December 2026). `security-reviewer` checked the running instance with
  read-only commands; with the output of the three commands he ran and his rulings 1 to 3 in C-25,
  he may load real data into it.
- **The phone test of section 15: done, 8 December 2026, and not part of that tick.** The tick did
  not wait for it; he runs it before S4-2 relies on that way (Benjamin's ruling 9 of 7 December
  2026, C-22). It passed, with the phone's browser, and he accepted `adb reverse tcp:8443 tcp:8443`
  as his phone's way in (his ruling 11 of 8 December 2026, C-22). The first way used, which that
  test tried, is his ruling 8 (of 7 December 2026, C-22).
- **Not part of that tick either: section 1's reading of Docker Desktop's disk-image location.** It
  is for S3-4d's review of where the data lives, and does not hold up the tick.

Contents: 1 What runs where · 2 Before you start · 3 A fresh start · 4 Secrets and the provider ·
5 Check before anything starts · 6 Build · 7 The first migrate · 8 Start and look ·
9 The certificate · 10 Smoke checks · 11 The two accounts · 12 Browser checks ·
13 What Docker Desktop does to client addresses · 14 Nothing but the stack beyond this machine ·
15 How the phone reaches the server · 16 Opening the port to the home network ·
17 Scheduled commands · 18 Backups · 19 Restore · 20 The demo set · 21 Stop, update, and the VM ·
22 Not established

## 1. What runs where

- **Three services, one project.** The project is `callready-hosted`: the database `db`
  (PostgreSQL 16 with pgvector), the `server` (Waitress, one process with 24 threads, not root)
  and the `proxy` (Caddy). Only the proxy publishes ports: HTTPS on 127.0.0.1:8443 and plain HTTP on
  127.0.0.1:8080, which only redirects (C-03; run 07).
- **Six named volumes:** `callready-hosted_pgdata` (the database), `_media` (uploaded files and
  profile pictures), `_logs` (`audit.log`, which is FR-05's record of role changes, D-22; and the
  server's other logs), `_outbox` (password-reset emails as files), `_caddy_data` (the local
  authority's root, its key and the certificates) and `_caddy_config`.
- **Where Docker Desktop keeps them.** By default Docker Desktop stores the WSL 2 engine's data at
  `C:\Users\[USERNAME]\AppData\Local\Docker\wsl`, and Settings → Resources → Advanced → "Disk image
  location" moves it (C-22, B4). That named volumes live inside that disk image follows from the
  engine running in that VM; Docker does not say it in words (B4). **(B)** Read the setting once and
  give it to S3-4d.
- **Not this stack:** the development database, container `callready-db-1`, volume
  `callready_kmp_pgdata`, database `callready` on 127.0.0.1:5433 (C-10). The tests, the agents and
  the development servers use it. Nothing here touches it.
- **On this machine, outside the repository:**
  - backups: `%LOCALAPPDATA%\CallReady\backups\callready-hosted` (Benjamin's ruling 4 of
    7 December 2026, C-22);
  - the scheduled tasks' logs: `%LOCALAPPDATA%\CallReady\logs`;
  - the copied root certificate: `%LOCALAPPDATA%\CallReady\callready-local-root.pem` (section 9);
  - while a backup holds the server paused, or after a backup was stopped during its pause
    (section 18): `%LOCALAPPDATA%\CallReady\ops-pause.json`
    (section 18).
- **Never in the repository:** `backend\deploy\.env`, a provider key, a backup, the root certificate
  or its key, and any real application, document, contact, phone number or call note.

## 2. Before you start

Windows PowerShell 5.1, from the repository's root. Docker Desktop must be running. S3-4a ran on
Docker 29.9.3, Compose 5.7.0 and Windows PowerShell 5.1 (run 22).

```powershell
$dc = @('compose', '-p', 'callready-hosted', '--project-directory', 'backend\deploy', '-f', 'backend\deploy\compose.yml')
Get-ChildItem Env: | Where-Object Name -match '^(CALLREADY_|COMPOSE_)' | Select-Object -ExpandProperty Name
```

- **`$dc` names this stack every time.** `-p` makes the project name independent of any `.env` file
  and of the session (C-21).
- **The last command must print nothing.** It prints names only, never a value. A `CALLREADY_...` or
  `COMPOSE_...` variable set in the session outranks `deploy\.env` for what `compose.yml`
  interpolates, bind addresses included (C-21, item 9). Remove one with `Remove-Item Env:NAME`, or
  open a new window. Every `ops.py` subcommand that calls Docker (`ports`, `up`, `unpause`,
  `backup`, `verify`, `restore`, `run`) refuses while one is set, before any Docker call. In S3-4a's
  security review, `CALLREADY_DB_NAME` set in the session made a backup's fingerprint describe
  another database than its dump; that is now refused (sections 18 and 19).
- **Every start goes through `ops.py up`** (sections 7, 8, 15, 16, 19 and 21). It runs the pre-start
  check of section 5 and then `docker compose ... up -d`, in one process, and starts nothing if the
  check refuses.
- **Never redirect a Docker command's output to a file with `>` in Windows PowerShell 5.1.** It
  treats byte streams as text and corrupts them (C-22, G). That is why the backup and the restore are
  `ops.py`, which is Python.
- **`2>&1` on a Docker command** makes Windows PowerShell 5.1 print Compose's progress lines as a
  `NativeCommandError`, though the command succeeded (run 06b). Leave it off.

## 3. A fresh start (C-21's S3-4a item 1)

Before the two accounts are made, `deploy\.env` holds new secrets and the database volume is new.

```powershell
docker volume ls --filter "label=com.docker.compose.project=callready-hosted"
docker ps -a --filter "label=com.docker.compose.project=callready-hosted"
Test-Path backend\deploy\.env
```

The first two must list nothing and the third must say `False`. If anything is there, stop. It is
left from an earlier run (S3-2a's smoke check, S3-4a's proving run), and removing it is Benjamin's
procedure with its label check, never a step of this runbook.

**(B, elevated) Docker Desktop's broad inbound rules off, before the first start** (Benjamin's word
of 7 December 2026, C-22). The security review of S3-4a found Docker Desktop's two inbound Allow rules
enabled on the Public profile, for any port from any address; only the 127.0.0.1 binding and the
pre-start check stand in front of them. Docker documents nothing about which rules it creates or
when (C-22, B1). Open an elevated PowerShell (Run as administrator) and paste the whole block. It
saves the rules' state, turns off the inbound Allow rules for Docker Desktop's backend program
(never a Block rule), and reads them back:

```powershell
$backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\CallReady" | Out-Null
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Select-Object Name, DisplayName, Enabled, Direction, Action, Profile | Export-Csv "$env:LOCALAPPDATA\CallReady\docker-firewall-before.csv" -NoTypeInformation
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' } | Disable-NetFirewallRule
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Format-List DisplayName, Enabled, Direction, Action, Profile
```

- **The block is whole, and its read-back is a list.** Benjamin's finding of 8 December 2026, in his
  words: "the block loses $backend when moved to an elevated window, and its read-back table
  truncates on a normal-width window". An elevated window is a new session, with none of the
  variables of the window used so far (`$dc` included), and it starts in another folder. So the block
  defines `$backend` on its first line and names every path in full, and every other block in this
  runbook that uses `$backend` defines it on its own first line too.
- `$backend` is this machine's per-user install path, checked on this machine in S3-4a: the file is
  there, and there is none under `%ProgramFiles%` (run 24).
- **What the last command must show:** one group of lines for each of the program's rules, one field
  to a line, so nothing is cut off. Every rule whose `Direction` is `Inbound` and `Action` is `Allow`
  shows `Enabled : False`. The security review of S3-4a found two such rules on this machine on
  7 December 2026, both on the Public profile. Block rules, if any, are left as they were.
- **S3-4d confirms the rules are off before real data is loaded.** Section 10, once the stack is up,
  shows the loopback port still answering; whether it needs any of those rules is not established.
- **To put them back as they were** (elevated):

  ```powershell
  Import-Csv "$env:LOCALAPPDATA\CallReady\docker-firewall-before.csv" | Where-Object { $_.Enabled -eq 'True' } | ForEach-Object { Enable-NetFirewallRule -Name $_.Name }
  ```

- Check them again after every Docker Desktop update (section 21).

## 4. Secrets and the provider

**(B) Generate `deploy\.env`.**

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py make-env
```

- It copies `deploy\.env.example` to `deploy\.env`, generates `CALLREADY_DB_PASSWORD`
  (`secrets.token_hex(32)`) and `SECRET_KEY` (`secrets.token_urlsafe(64)`) into it, and shows
  neither. Neither generator can produce `$` or `#`, which Compose would read as a variable or a
  comment (C-22, A4).
- It refuses if `deploy\.env` exists: a new file is a new set of secrets (run 02).
- Git ignores the file twice (`backend/deploy/.gitignore`, `backend/.gitignore`).

**(B) The provider keys.** Open `backend\deploy\.env` in an editor and paste the values of
`ANTHROPIC_API_KEY` and `VOYAGE_API_KEY`, each from its own console. Nobody but Benjamin reads
`backend\.env`. Copy those two values only: an `EMBEDDING_DIMENSION` line that disagrees with the
provider is refused (ai.E004), a `VOYAGE_MODEL` line changes the embedding model, and a
`DATABASE_URL` line is the development database's. Write each line as `NAME=value`.

**The provider is fixed at the first migrate (D-131).** `AI_PROVIDER=anthropic` is already in the
file. The first `migrate` (section 7) creates both vector columns at `vector(1024)`, voyage-4's
width, and from then on the start-up check refuses this database under any provider of another
width (ai.E005). What that first `migrate` needs:

- for Compose: `CALLREADY_DB_NAME`, `CALLREADY_DB_USER`, `CALLREADY_DB_PASSWORD` and
  `CALLREADY_SITE_ADDRESS`, which `compose.yml` requires;
- for the hosted checks, which run before `migrate`: a strong `SECRET_KEY` (hosted.E003),
  `ALLOWED_HOSTS` (E004), both cookie flags on (E002), an https `PUBLIC_BASE_URL` (E006), a database
  password that is not the development one (E005), and no registration switch (E007);
- for D-131: `AI_PROVIDER=anthropic`, no `EMBEDDING_DIMENSION` and no `VOYAGE_MODEL` line.

**The keys are not needed for `migrate`.** S3-4a's run migrated with both keys empty and got only
the warning ai.W001 (run 07), as S3-2a did. They are needed for indexing, classification, asking,
summaries and the aggregation cycle. **With the keys in place before the first `migrate`,** the
start-up check embeds three words and refuses if the model's vectors are not 1024 wide (ai.E001),
so the width is confirmed before the columns are made. After that, every container start and every
checked command sends that probe: Claude's model list, which is free, and one small Voyage
embedding.

**Never add the registration switch to `deploy\.env`.** The file reaches the server whole, and the
hosted check then refuses to start (hosted.E007, C-06); the pre-start check of section 5 refuses the
line before anything starts. S3-4a tried thirteen ways of writing the line (run 06a; C-22 holds the
table). The server refused, with hosted.E007, for: a plain true value, `yes`, a double-quoted or
single-quoted value, a line starting `export`, a value followed by a space and a comment, a bare
name while the session held a true value of that name, and a `$` reference to a session variable
holding a true value. The server did not refuse, and registration stayed closed, for: a `#` written
straight after the value, a lower-case name, a single-quoted `$` reference, and a bare name or a
`$` reference with nothing in the session. With the switch on, the whole stack started; about 25
seconds later `ps` showed the server up for 1 second with a restart count of 6, and its log held
hosted.E007 (run 06b printed four of those lines). So a session variable of any name can
reach the server through a bare name or an unquoted `$` reference in `deploy\.env`; write every
line there as `NAME=value`, with no bare name and no `$`.

## 5. Check before anything starts (C-21's S3-4a item 9)

```powershell
docker @dc config --quiet
backend\.venv\Scripts\python.exe backend\deploy\ops.py ports
Get-NetTCPConnection -State Listen -LocalPort 8443, 8080 -ErrorAction SilentlyContinue
docker @dc run --rm --no-deps proxy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
```

- `config --quiet` prints nothing, or names a variable `compose.yml` requires that is missing
  (C-22, A2).
- **`ops.py ports` is the pre-start check, and `ops.py up` runs the same check before it starts
  anything.** It refuses, naming variables and never values:
  - a `CALLREADY_...` or `COMPOSE_...` variable in the session;
  - in `deploy\.env`: a bare name, a line starting `export`, a `$` outside single quotes (each
    carries a value from the session to the server, run 06a), a name that is not a plain variable
    name, a line written `NAME: value`, a quote that does not close on its line, the registration
    switch, a `COMPOSE_...` name, `VOYAGE_BASE_URL` or `FLM_BASE_URL` (the provider's address is
    never taken from `deploy\.env`), and a `CSRF_TRUSTED_ORIGINS` that is not empty. Any other name
    that `deploy\.env.example` does not hold is a warning, not a refusal;
  - a value the Caddyfile pastes in as raw text that is not of its one safe form:
    `CALLREADY_CADDY_LOCAL_CERTS` empty or `local_certs`; `CALLREADY_CADDY_DEFAULT_SNI` empty or
    `default_sni <IPv4 address>`; `CALLREADY_SITE_ADDRESS` a list of `host[:port]` joined by `, `,
    with no scheme, brace, newline or other space;
  - any published port but the proxy's HTTPS and plain-HTTP ports on 127.0.0.1 (and, with `--lan`,
    HTTPS on one more address).

  It prints the published ports from Compose's own `config` output, and nothing else: it reads
  `config --format json`, keeps it in memory, and prints one line per published port. Expected,
  exactly: `proxy: 127.0.0.1:8443 -> 8443/tcp` and `proxy: 127.0.0.1:8080 -> 8080/tcp` (run 03).
  It also warns, by name, of a variable in `deploy\.env` that `deploy\.env.example` does not hold.
  This is how item 9 is met.
- **`ops.py backup` and `ops.py restore` run the same `deploy\.env` line check** before any Docker
  call, because each starts one-off server containers whose environment Compose reads from
  `deploy\.env` at that moment: a bare `AI_PROVIDER` line added after the last `ops.py up` would
  give the fingerprint the session's provider (the security review of S3-4a, round 3). `verify` and
  `run` do not: they run their commands with `exec` in containers `ops.py up` created after its
  check, and start none.
- **Never run `config` without `--quiet`.** Its output carries the database password, inside the
  server's `DATABASE_URL` and the database's `POSTGRES_PASSWORD`, and `--environment` would print
  every line of `deploy\.env` (C-22, A2).
- The listener check must print nothing; if a program already listens on 8443 or 8080, choose other
  ports in `deploy\.env` and leave that program alone.
- `caddy validate` prints `Valid configuration` (run 05).

## 6. Build

```powershell
docker @dc build server
```

The image holds the server's code, the built web app and no demo data, `.env`, tests, `ops.py` or
schedule script (S3-2a; runs 04b and 27 compared every Python and shell file in the image with the
working tree, 182 the same). Rebuilt in S3-4a with the dependency and front-end layers cached, it
took 5 to 6 seconds (runs 04 and 27). Build again after any pull that changes `backend/`.

## 7. The first migrate

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py up db
docker @dc run --rm -T server python manage.py migrate
```

A one-off command, never part of the server's start. Run it with the server stopped, after every
build that brings a migration, and only after a backup (section 18). In S3-4a the new database then
recorded 58 applied migrations, all the code holds (run 07).

## 8. Start and look

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py up
docker @dc ps
docker @dc logs server
docker @dc exec -T server python manage.py check --deploy
```

- `check --deploy` gives three warnings and no error: security.W004 (no HSTS on this machine,
  Benjamin's ruling 2 of 5 December 2026), security.W008 (the proxy redirects plain HTTP, Django
  does not), and ai.W001 while the keys are empty (run 07).
- A refused server does not stay down: `restart: unless-stopped` starts it again and again. In S3-4a
  `ps` showed it up for 1 second with a restart count of 6 (run 06b). Its log says why. Correct
  `deploy\.env`, then run `ops.py up` again.

## 9. The certificate (Benjamin's ruling 1 of 7 December 2026, C-22; C-21's S3-4a items 4 and 8)

Caddy issues the stack's certificates from its own local authority, whose root and key live only in
the `caddy_data` volume (C-22, C4). The root lasts 3,600 days and Caddy never renews it (C-22, C3).
A new `caddy_data` volume makes a new root, and every trust below must be redone: after S3-4a's
restore onto new volumes, the old root no longer verified the server (run 20).

**The root is trusted narrowly, and never in the Windows certificate store.** Chrome and Edge trust
roots added to the Windows store (C-22, D2), so a root there would be trusted machine-wide.

```powershell
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\CallReady" | Out-Null
docker @dc cp proxy:/data/caddy/pki/authorities/local/root.crt "$env:LOCALAPPDATA\CallReady\callready-local-root.pem"
```

The file is PEM text either way. It is named `.pem`, not `.crt`, because opening a `.crt` file in
Windows shows the certificate viewer with its Install button, which leads to the Windows store
(the security review of S3-4a). Firefox imports a `.pem` file.

1. **(B) Firefox installed first.** This step assumes Firefox is on this machine; if it is not,
   installing it, from Mozilla, is Benjamin's own step (his finding of 8 December 2026: "assumes
   Firefox is installed; I had to install it").
2. **(B) A Firefox profile for CallReady alone.** **The result must be** a Firefox profile named
   `CallReady`, used for CallReady alone (the instance, and the development front end for section
   12's check), with the file above imported into that profile's own certificate store as an
   authority trusted to identify websites. Firefox keeps a profile's imported trust anchors in that
   profile's `cert9.db` (C-22, D1); that the import reaches nothing else follows from that and is not
   stated in Mozilla's words (D1). **The clicks are not established:** C-22 names only Settings →
   Privacy & Security → Certificates as the place of Firefox's certificate settings (D1, from
   Firefox 120's release notes), and Mozilla's support pages on profiles and on certificate
   authorities did not render when C-22 read them. The usual route, unconfirmed here: create the
   profile in Firefox's profile manager (`about:profiles`), open Firefox in it, then Settings →
   Privacy & Security → Certificates → View Certificates → Authorities → Import. Benjamin made the
   profile on 8 December 2026; the route he took was not recorded.
3. **(B) The phone's debug build** trusts the root from outside the repository (S4-2; C-21's S4-2
   item 1). Release builds trust no local authority (ruling 2 of 5 December 2026).
4. **curl** takes the file each time with `--cacert`, and on Windows also needs
   `--ssl-revoke-best-effort`, because the local authority publishes no revocation information
   (C-21, smoke check 3).

The key never leaves the volume. Files ending in `.crt`, `.pem`, `.key`, `.cer`, `.der`, `.p12`,
`.pfx` or `.csr` are ignored by git anywhere in the repository.

## 10. Smoke checks through the proxy

```powershell
$root = "$env:LOCALAPPDATA\CallReady\callready-local-root.pem"
$curl = @('-sS', '--resolve', 'callready.localhost:8443:127.0.0.1', '--resolve', 'callready.localhost:8080:127.0.0.1', '--cacert', $root, '--ssl-revoke-best-effort')
curl.exe @curl -i https://callready.localhost:8443/api/auth/lockout-policy
curl.exe @curl -i -X POST -H 'Content-Type: application/json' --data '{}' https://callready.localhost:8443/api/auth/register
curl.exe @curl -i http://callready.localhost:8080/api/auth/me
```

Expected (runs 08 and 24):

- `GET /api/auth/lockout-policy`: `200`, with `"registration_open":false`.
- `POST /api/auth/register`: `403`, with `"code":"registration_closed"`.
- Plain HTTP: `308` to the same path over HTTPS.
- No `Strict-Transport-Security` header on any of them: run 24 printed every header of the three
  replies, on the restored throwaway stack, and none had that name.

The same commands are S3-4d's item 6 on the running local instance.

## 11. The two accounts (C-19, items 13 to 15) (B)

Registration is closed, so both accounts are made from the command line, and the second one's role
is then set on the role-management page. This section comes before the browser checks of section
12, whose first step signs in with one of these accounts (Benjamin's finding of 8 December 2026: the
runbook "signs in before section 12 has made the accounts", as the two were numbered then).

```powershell
docker @dc run --rm server python manage.py createsuperuser
docker @dc run --rm server python manage.py createsuperuser
```

1. **The first, the Administrator.** Its email address is not one that appears on a resume. Its
   password is at least as strong as the Applicant's: an Administrator reads everything marked for
   the Applicant role (C-15, C-19).
2. **The second, the daily account.** `createsuperuser` makes it an Administrator too. The prompts
   ask for the address, the name and the password twice, and the password rules run.
3. **In the `CallReady` Firefox profile,** sign in as the first, open the role-management page, and
   set the second account's role to Applicant. The change is audited: `audit.log` gains a
   `role_changed` line from Administrator to Applicant (S3-4a ran the same change through the API,
   run 09). Sign out.
4. **Check that the users table holds exactly these two** (S3-4d item 1). It prints a count for each
   role and no address (run 12b):

   ```powershell
   'SELECT r.role_name, count(*) FROM users u JOIN roles r ON r.role_id = u.role_id GROUP BY r.role_name ORDER BY r.role_name;' | docker @dc exec -T db sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'
   ```

   Expected: `Administrator | 1` and `Applicant | 1`.

**The procedure from now on (C-19, item 14):** the Administrator account owns no applications,
uploads nothing and signs no phone in. The Applicant account is the one for daily use and for the
phone.

## 12. Browser checks (C-21's S3-4a item 7) (B)

In the `CallReady` Firefox profile, once the root is trusted there (section 9) and the two accounts
exist (section 11):

1. Open `https://callready.localhost:8443` and sign in with one of section 11's accounts.
2. **The development front end, beside it.** Start the two development servers, the API and the
   front end, each in its own window, as `backend/README.md` says under "Running the application",
   and open `http://localhost:5173` in the same profile. **The development database is a separate
   database** (section 1: `callready` on 127.0.0.1:5433), so the instance's accounts are not in it:
   this step needs an account of its own there, made with `manage.py createsuperuser` from
   `backend`, as `backend/README.md` says under "First-run accounts". The tests and the agents use
   that database too (section 1), so give that account an example address and put no real data in
   it. Sign in there too. Both must stay signed in: the two names keep their cookies apart (C-21,
   finding 6).
3. Note whether the page opens at all. The name resolves to `::1` as well as `127.0.0.1` (C-21,
   smoke check 9), and the proxy binds 127.0.0.1 only. Whether Firefox falls back is not
   established.

Benjamin's finding of 8 December 2026, for this section as it stood: it "never says how to start
the development servers, or that the development database is separate and needs its own account".
Record each result for C-22 and S3-4d. No agent can run this section.

## 13. What Docker Desktop does to client addresses (C-21's S3-4a items 2 and 10)

While the instance runs on Docker Desktop, every request reaches the proxy from the gateway of the
proxy's Docker network, not from the client's own address (C-21, smoke check 4; Benjamin's note of
6 December 2026 under ruling 3). So:

- **The login record stores the gateway's address,** for every client.
- **Every client shares one sign-in rate bucket.** It is the `auth` scope, 20 requests a minute,
  shared by sign-in, registration, both password-reset routes and the device sign-in. A refused
  registration counts too (C-21, item 10), and so does every method, OPTIONS included (C-21's S3-5
  item 16).
- **Any client that can reach the port can use the bucket up** and hold every other client's
  sign-in at `429`, the phone's device sign-in included. Sessions and device tokens already issued
  keep working.
- Only requests from this machine were tried. That the phone's routes arrive from the same address
  is inferred. S3-4d reviews this before real data goes in; S3-4c tests it again on the VM.

## 14. Nothing but the Compose stack beyond this machine (C-21's S3-4a item 11)

Nothing but this Compose stack is ever reachable from beyond this machine. The start-up refusals,
hosted.E007 among them, guard only a process that runs with `CALLREADY_HOSTED` on, which
`compose.yml` sets. A server started from `backend\.env`, as the development server and the capstone
alpha's Waitress are, has none of them. So those stay on loopback, and the development database
stays on 127.0.0.1:5433 with its development password.

To see what listens beyond loopback, by process:

```powershell
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalAddress -notin '127.0.0.1', '::1' } | Select-Object LocalAddress, LocalPort, @{ n = 'Process'; e = { (Get-Process -Id $_.OwningProcess).ProcessName } } | Sort-Object Process, LocalPort
```

Windows' own services appear in that list. No `python`, `node` or `com.docker.backend` line may
appear while the home-network way is closed. In S3-4a the command as written listed 19 listeners,
all of Windows' own processes (`lsass`, `services`, `spoolsv`, `svchost`, `System`, `wininit`), and
none of those three (run 24).

The server container can reach ports the host publishes on loopback, through
`host.docker.internal` (C-21, S3-4d item 5; Docker does not document it either way, C-22 B2). The
development database is one of them. S3-4d records whether that is accepted.

## 15. How the phone reaches the server

The app cannot reach any server until S4-2 restores its INTERNET permission (C-20). Benjamin's phone
reached the server with its browser on 8 December 2026, by way 1 below (his test); the app's own
request waits for S4-2's debug build. The transport is HTTPS in every way (Benjamin's ruling 2 of
5 December 2026): Caddy ends TLS on this machine with a certificate from its local authority, and
passes the request to Waitress over plain HTTP on the stack's own `edge` network, which never leaves
this machine.

**The way in use: wireless debugging with `adb reverse`, the phone's side `tcp:8443`** (Benjamin's
ruling 8 of 7 December 2026, C-22, and his ruling 11 of 8 December 2026, C-22). His phone cannot use
a cable: its USB port is broken, with no charge and no data (his word of 7 December 2026, after
ruling 2; C-22). His test of 8 December 2026, below, passed with the phone's browser. Ruling 11, in
his words: "I accept adb reverse tcp:8443 tcp:8443, which listens on every interface of the phone,
as my phone's way in. The reverse is removed and Wireless debugging switched off after each
session. The home Wi-Fi way stays built and shut, and no firewall rule is made. localhost stays in
both .env lines." So the home Wi-Fi way (4, and section 16) is not in use and no firewall rule is
made for it, and `localhost` stays in `CALLREADY_SITE_ADDRESS` and `ALLOWED_HOSTS` on his instance.

**adb on this machine.** On 8 December 2026 `adb` was not on PATH here but under the Android SDK's
platform-tools folder (Benjamin's note); on this machine that is
`%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`, Android Studio's default SDK folder, where
`requirements-auditor` saw the file on 8 December 2026.
So every block below defines `$adb` on its first line, as section 2 defines `$dc`, and calls it with
`&`. The second line of this one prints adb's own version information, and fails at once if the
path is wrong:

```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb version
```

**1. Wireless debugging, with `adb reverse`.** Each statement is marked by what supports it.

- **(B) Pairing, once, without a cable** (E5, documentation). Wireless debugging needs Android 11 or
  later on the phone, and the phone and this machine on the same wireless network. On the phone:
  Developer options (tap Build number seven times), then Wireless debugging, then its pairing-code
  dialog, which shows an address, a **pairing port** and a pairing code. The pairing port is for
  `pair` only:

  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb pair <address>:<pairing port>
  ```

  Typing the address and port this way does not need mDNS (E5). After a reconnect, Benjamin's
  phone needed no new pairing (his test, check 2).
- **(B) Connecting, each session** (E5, documentation; Benjamin's test). **The connect port is not
  the pairing port.** The Wireless debugging screen itself shows the address and a different port,
  the **connect port**, and that port changes after a reconnect (his test, check 2). Read it off
  that screen each time:

  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb connect <address>:<connect port>
  & $adb devices
  ```

- **Who connects to whom** (E5). The phone listens and this machine connects out to it (E5,
  documentation); the reverse travels inside that connection, and on this machine it ends at
  127.0.0.1 (E5, source). So this machine needs no inbound firewall rule for it. That follows from the
  protocol as read; no page says it in words (E5). On 7 December 2026 this machine had two inbound
  Allow rules for `adb.exe` on the Public profile, TCP and UDP, any port, any address, made by
  Windows' first-listen prompt (`security-reviewer`, S3-4a). On 8 December 2026 Benjamin turned both
  off, and connecting, the reverse, the phone's page and pairing all still worked, with no prompt from
  Windows (check 5). He is leaving them off.
- **(B) The reverse, each session, after connecting** (E5, source; Benjamin's test, check 1):

  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb reverse tcp:8443 tcp:8443
  & $adb reverse --list
  ```

  `& $adb reverse --remove tcp:8443` takes it away. A connection to port 8443 on the phone is then
  carried to 127.0.0.1:8443 on this machine, where the proxy listens: the adb server on Windows
  connects to 127.0.0.1 only (E5, source). It worked over wireless debugging on his phone (check 1);
  no document says that it does (E5).
- **The loopback-only form was refused, and is not an instruction.**
  `& $adb reverse tcp:localhost:8443 tcp:8443` answered "Invalid source port: 'localhost:8443'" on
  platform-tools 37.0.1 (Benjamin's test, check 3), whatever C-22 E5's reading of adb's source
  suggested. So the phone's side is `tcp:8443`, which listens on every interface, by his acceptance
  (ruling 11).
- **The app** (S4-2), or the phone's browser, at `https://localhost:8443/`. **Type `https://`
  out:** without it, the phone's browser got "Client sent an HTTP request to an HTTPS
  server" (check 1). **(B) The server:** add `localhost:8443` to `CALLREADY_SITE_ADDRESS`
  (`callready.localhost:8443, localhost:8443`) and `localhost` to `ALLOWED_HOSTS`
  (`callready.localhost,localhost`) in `deploy\.env`, then run `ops.py up`. Until they were there,
  the phone's browser said "This site can't provide a secure connection" (check 1). On Benjamin's
  instance both stay (ruling 11). S3-4a served `https://localhost:8443` that way, with the name sent
  and its own certificate, in the same run as the home-network stand-in (run 11c). The phone's
  browser warns about the certificate, because only the debug build is to trust the local authority
  (section 9): it makes the lockout-policy GET only, never a sign-in past the warning, and the root
  is never installed on the phone.
- **The server name.** Android's TLS library sends `localhost` as the server name, and sends none
  for an IP address (C-22, E2; read in its source, not documented). So this way needs no
  `default_sni`.
- **It does not last** (E5, source; Benjamin's test, check 2). On his phone, with the screen locked,
  the connection and the reverse both survived. With Wi-Fi switched off and on, both were lost:
  Wireless debugging switched itself off, the connect port changed, and reconnecting needed no new
  pairing. The old entry then stayed listed as offline for a while, and the reverse failed until it
  had cleared by itself (check 2). After `& $adb kill-server`, both were lost, and adb did not
  reconnect by itself. By the source, a reverse is also gone after any dropped connection, adb's
  own reconnect included, and after a restart of the phone (E5); `& $adb reverse --list`, which asks
  the phone, shows whether it stands. Whether Doze or Wi-Fi power saving drops the connection is not
  established.
- **(B) After Wi-Fi drops, or after adb's server restarts:** turn Wireless debugging on again on the
  phone if it is off; connect to the connect port its screen shows **now**, with no new pairing; then
  issue the reverse again:

  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb connect <address>:<connect port now>
  & $adb devices
  & $adb reverse tcp:8443 tcp:8443
  & $adb reverse --list
  ```

  If the reverse answers "more than one device/emulator", the old entry is still listed as offline.
  Wait, and run `& $adb devices` again until it is gone, then issue the reverse again. In Benjamin's
  test it cleared by itself, and a disconnect of it then answered "no such device" (check 2; seen
  once, and how long it stayed was not measured).

- **While the reverse stands, the phone listens on port 8443 on every interface** (E5, source: adbd
  binds any address for `tcp:PORT`, IPv6 included; Benjamin's test, check 3: `ss -ltn` on the phone
  showed `*:8443`, and the port answered at the phone's Wi-Fi address from this machine). Another
  device on the Wi-Fi, or anywhere that reaches a global IPv6 address of the phone, may then reach
  this machine's sign-in page through the phone. It still needs a credential, and it shares the one
  sign-in bucket (section 13). On 8 December 2026 the phone had no global IPv6 address on Wi-Fi and
  two on mobile-network interfaces; whether the port answers from outside the home network was not
  tried. Once the reverse was removed, nothing listened on 8443 and the port did not answer
  (check 3). Benjamin accepted this exposure for the time the reverse stands (ruling 11).
- **Installing the debug build without a cable is documented** (E5, documentation):
  `& $adb install` over wireless debugging, or Android Studio's "Pair Devices Using Wi-Fi".
- **The local-network permission.** The app's socket goes to the phone's own 127.0.0.1, which is not
  a listed range, and the hop across the Wi-Fi is adbd's, not the app's. That the app needs no
  `ACCESS_LOCAL_NETWORK` for this way is inferred, not stated (E5, E4). Benjamin's phone runs
  Android 16, so Android 17's permission does not apply to it today (check 4).
- **A device token on this way** travels inside the app's own TLS to the proxy, which runs inside
  adb's connection; wireless debugging is TLS over TCP (E5, adb's developer notes).
- **Never open `https://localhost:8443` in a browser on this machine.** Its cookies would collide
  with the development server's at `localhost` (C-21, finding 6).
- **(B) While a reverse stands** (Benjamin's ruling 4 of 8 December 2026, C-25): the phone is on the
  home Wi-Fi only, and its mobile data is switched off, until the test from outside the home network
  (check 3) has been run once. On 8 December 2026 the phone had two global IPv6 addresses on
  mobile-network interfaces, and whether port 8443 answers there from the internet was not tested.
- **(B) After each session** (the security review of S3-4a, round 2; ruling 11; Benjamin's rulings 3
  and 4 of 8 December 2026, C-25): remove the reverse, disconnect and stop adb's server,

  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb reverse --remove-all
  & $adb disconnect
  & $adb kill-server
  ```

  and Wireless debugging switched off on the phone. adb's server is stopped because it listens on
  this machine's loopback, which by the S3-4d review's inference the server container can reach
  (C-25, ruling 3). Do not tick "Always allow on this network";
  forget pairings no longer used; and never start adb with `-a`, which makes the adb server on this
  machine listen on every interface (E5, source).

**Benjamin's test, 8 December 2026: seven checks, with the phone's browser.** E5's five (1 to 5),
and checks 0 and 6 from the security review of S3-4a, round 2. Each result is his observation, as he
reported it (C-22). No address, device name or port of his phone or network is recorded here.

0. **Versions.** Android 16 on the phone; platform-tools 37.0.1 on this machine. The security
   review reads platform-tools 33.0.3 or later as needed, from its release note "Reject unexpected
   reverse forward requests" (E5 quotes the note); that minimum is the security review's statement,
   not C-22's.
1. **Pass.** Over wireless debugging, `& $adb reverse tcp:8443 tcp:8443` was accepted and listed,
   and `https://localhost:8443/api/auth/lockout-policy` in the phone's browser showed
   `"registration_open":false` past the certificate warning. Without `https://` typed out, the phone
   got "Client sent an HTTP request to an HTTPS server". It needed `localhost` in `CALLREADY_SITE_ADDRESS` and
   `ALLOWED_HOSTS`; before that, the phone said "This site can't provide a secure connection".
2. **Screen locked:** the connection and the reverse both survived. **Wi-Fi off and on:** both were
   lost; Wireless debugging switched itself off and had to be turned on again; the connect port
   changed; reconnecting needed no new pairing. In his words: "After the reconnect, the dead entry
   stayed listed as offline for a short while. While it was listed, adb reverse and adb reverse
   --list failed with 'more than one device/emulator'. It then cleared by itself: adb disconnect on
   it answered 'no such device'. How long it stayed was not measured, and this was seen once."
   **`& $adb kill-server`:** both were lost, and adb did not reconnect by itself.
3. **The phone's Wi-Fi side is open while the reverse stands.** With `tcp:8443`, `ss -ltn` on the
   phone showed `*:8443`, and the port answered at the phone's Wi-Fi address from this machine.
   `& $adb reverse tcp:localhost:8443 tcp:8443` was refused: "Invalid source port:
   'localhost:8443'". The phone had no global IPv6 address on Wi-Fi, and two on mobile-network
   interfaces; the test from outside the home network was not run. Once the reverse was removed,
   there was no 8443 listener and the port did not answer.
4. **Does not apply today:** the phone runs Android 16, not 17. The app's own request still waits
   for S4-2's debug build.
5. **Pass.** With both of `adb.exe`'s inbound rules disabled, connecting, the reverse, the phone's
   page and pairing all worked, and Windows showed no prompt. In his words: "I am leaving those two
   rules off."
6. **Pass.** After `& $adb reverse --remove-all` and `& $adb disconnect`, port 8443 at the phone's
   address refused. The phone's paired-devices list shows only this machine.

**What follows: the outcome** (Benjamin's ruling 11 of 8 December 2026, C-22). The reverse carried
requests (check 1), and Benjamin accepted this way (ruling 11). This adb refused the loopback-only
form (check 3), so the instruction is `& $adb reverse tcp:8443 tcp:8443`, with the
exposure of check 3 accepted by Benjamin; the reverse is removed and Wireless debugging switched off
after each session. The home Wi-Fi way stays built and shut, and no firewall rule is made. Left for
S4-2: the app's own request on this way, from the debug build, and check 4 if the phone moves to
Android 17.

**2. A cable, with `adb reverse`: not usable with Benjamin's phone.** Described for an emulator or
another phone.

- **(B)** USB debugging on, the phone on the cable, then `& $adb reverse tcp:8443 tcp:8443`. Check
  with `& $adb reverse --list`; undo with `& $adb reverse --remove tcp:8443`. A connection to port
  8443 on the phone then arrives at port 8443 on this machine (C-20). This machine needs no inbound
  rule for it; the phone listens on port 8443 on every interface while the reverse stands, its
  Wi-Fi included (E5, source; Benjamin's test, check 3, over wireless debugging).
- **The app and the server** are as in way 1: `https://localhost:8443/`, with `localhost` in the
  site address and in `ALLOWED_HOSTS`.
- **Not established:** whether Android 17's local-network permission applies to loopback (C-22,
  E4: loopback is not in the listed ranges). By the source, a reverse is gone once the cable is
  unplugged or the phone restarts, as in way 1 (E5).

**3. The Android emulator.**

- **At `https://10.0.2.2:8443/`,** the emulator's alias for this machine's loopback (C-20). An IP
  address sends no server name, so Caddy serves only the one IP certificate `default_sni` names
  (C-22, C1): this way and the home network cannot both work at once. 10.0.2.2 lies in 10.0.0.0/8,
  a range Android 17's local-network permission lists, so the app may need `ACCESS_LOCAL_NETWORK`
  here; whether the emulator's interface counts is not stated (C-22, E4).
- **With `adb reverse`** instead, as for a cable: not established for an emulator (C-22, E1). S4-2
  tries it first, since it would need no IP certificate.

**4. A phone on home Wi-Fi: the fallback, not in use.** Section 16, built and shut. Benjamin's test
passed and he accepted way 1 (ruling 11 of 8 December 2026, C-22), so this way is not in use, and it
is not opened before S4-2 can test it.

- **The app** is built with `https://<LAN address>:8443/`, for example `https://192.0.2.10:8443/`.
- **The certificate.** The phone sends no server name for an IP address, so `default_sni` names the
  LAN address. S3-4a showed the mechanism with a loopback stand-in: `compose.lan.yml` published
  HTTPS on `127.0.0.2` beside `127.0.0.1`, and curl reached `https://127.0.0.2:8443` with the IP
  certificate that `default_sni 127.0.0.2` chose, while `https://callready.localhost:8443` still
  worked (run 11c).
- **Android 17's local-network permission applies:** a home address is in the listed ranges (C-22,
  E4). The app declares and requests `ACCESS_LOCAL_NETWORK` (S4-2).

**What protects a device token crossing home Wi-Fi.** `security-reviewer` reviews this on paper
(Benjamin's ruling 2 of 7 December 2026, C-22):

- TLS from the phone to the proxy, with the server authenticated by a root that only the debug build
  trusts. Certificate transparency is not checked for custom trust anchors (C-22, E3), and a
  `<debug-overrides>` anchor applies to every domain the debug build calls (C-22, E3).
- The token is sent only as `Authorization: Bearer`, to the configured https address (C-02's row
  for S4-2). It is 32 random bytes, stored only as its hash, and revocable on the Devices page.
- The firewall admits the HTTPS port only, from the phone's address only (section 16). The
  plain-HTTP port never leaves 127.0.0.1, so no plain request from the network reaches the machine.
- **What remains:** anyone with the root's key, in the `caddy_data` volume, can impersonate the
  server to the debug build; a device on the home network that takes the phone's address can reach
  the port, though it still needs a credential, and can use up the shared sign-in bucket
  (section 13).

## 16. Opening the port to the home network (C-21's S3-4a item 3) (B)

**The fallback, not in use, and not before S4-2 can test it** (Benjamin's ruling 2 of 7 December
2026, C-22; his ruling 8 of the same day; and his ruling 11 of 8 December 2026, C-22). His phone
test in section 15 passed on 8 December 2026 and he accepted the `adb reverse` way, so no port is
opened and no firewall rule is made; the steps below stay written for the day he rules otherwise.
Registration is closed first (S3-3). Every change below is Benjamin's own, in an elevated
PowerShell where it says so. In the examples, the machine's LAN
address is `192.0.2.10` and the phone's `192.0.2.20`.

**Before.**

1. **(B) Fixed addresses.** Reserve the machine's and the phone's addresses in the home router, so
   the certificate's address, the firewall rule and the app's build stay right.
2. **Read the current state:** the network's profile, and Docker Desktop's rules:

   ```powershell
   $backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
   Get-NetConnectionProfile | Format-List InterfaceAlias, Name, NetworkCategory
   Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Format-List DisplayName, Enabled, Direction, Action, Profile
   ```

   That is the path of this machine's per-user install, checked on this machine in S3-4a (run 24).
   Docker documents nothing about which firewall rules it creates, under what names, or when
   (C-22, B1). `Format-List` prints one field to a line, so nothing is cut off in a window of
   normal width.

**The step.**

3. **Docker Desktop's own inbound Allow rules are already off,** from section 3's step, whose saved
   file `docker-firewall-before.csv` is the record of how they were. The listing in step 2 must show
   `Enabled : False` for every rule whose `Direction` is `Inbound` and `Action` is `Allow`. If one is
   on again, turn it off with this block, in an elevated PowerShell. The block is whole: it defines
   `$backend` on its first line, and it does not export the rules again, so section 3's file keeps
   the first state:

   ```powershell
   $backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
   Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' } | Disable-NetFirewallRule
   Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Format-List DisplayName, Enabled, Direction, Action, Profile
   ```

   They must be off because Windows lets an explicit Block override an Allow (C-22, B3), while a
   narrower Allow rule, such as step 4's, does not limit a broader one: that is inferred from the
   same page, not stated (B3).
4. **(B, elevated) One inbound rule: the HTTPS port alone, from the phone alone.**

   ```powershell
   $backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
   New-NetFirewallRule -Name CallReady-HTTPS-phone -DisplayName 'CallReady HTTPS from the phone (S3-4a)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -LocalAddress 192.0.2.10 -RemoteAddress 192.0.2.20 -Profile Private -Program $backend
   ```

   **The profile: not needed now.** His phone test passed and he accepted the `adb reverse` way
   (C-22, ruling 11), so no rule is made. If the Wi-Fi way is ever opened, the profile is his to rule
   then, with `security-reviewer`, on these findings. C-21's item 3 names the Private profile, as the
   command above does. A rule on one profile does nothing while the network has the other (C-20).
   The security review of S3-4a found the Wi-Fi network this machine was on, on 7 December 2026,
   classed Public, and Docker Desktop's two "Query User" Allow rules enabled on Public, so a
   Private-profile rule would have done nothing then. The two options:
   - **switch the home network to Private.** Windows 11 recommends Public for home networks (C-20),
     and on this machine Private would turn on 48 other inbound Allow rules (the same review);
   - **keep the network Public, and give this rule `-Profile Public`**, relying on its local and
     remote address limits.
5. **(B) `deploy\.env`.** Set `CALLREADY_LAN_ADDRESS=192.0.2.10`, add `192.0.2.10` to
   `ALLOWED_HOSTS`, add `, 192.0.2.10:8443` to `CALLREADY_SITE_ADDRESS`, and set
   `CALLREADY_CADDY_DEFAULT_SNI=default_sni 192.0.2.10`, unquoted. Compose read that value, space
   included, and Caddy took it as the directive (run 11c, with `127.0.0.2`).
6. **Check, then start with the LAN file.** `ops.py ports --lan` must print three lines: HTTPS and
   plain HTTP on 127.0.0.1, and HTTPS on the LAN address. Compose concatenates the ports of the two
   files, so the loopback ports stay (C-22, A1; run 11c).

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py ports --lan
   backend\.venv\Scripts\python.exe backend\deploy\ops.py up --lan
   ```

7. **Before the way is used,** `security-reviewer` confirms the rules and shows a second device on
   the home network refused (C-21, S3-4d item 3, which did not apply while the port was shut, C-25;
   S4-2 item 8). Check the rules again after every Docker Desktop update (section 21): whether an update
   turns its own rules back on is not established (C-22, B1).

**Undo, in this order.**

1. **(B)** In `deploy\.env`, empty `CALLREADY_LAN_ADDRESS` and `CALLREADY_CADDY_DEFAULT_SNI`, and
   remove the LAN address from `ALLOWED_HOSTS` and `CALLREADY_SITE_ADDRESS`, first, so that the
   start below closes the mapping and the LAN name together. Remove the LAN address only:
   `localhost` stays in both lines, for the `adb reverse` way (Benjamin's ruling 11 of 8 December
   2026, C-22).
2. Start without the LAN file. `ops.py up` recreates the proxy with the two loopback ports only
   (run 11c showed it with the stand-in):

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py up
   ```

3. **(B, elevated)** Remove the rule:

   ```powershell
   Remove-NetFirewallRule -Name CallReady-HTTPS-phone
   ```

4. Docker Desktop's broad rules stay off: they are **not** re-enabled. `docker-firewall-before.csv`,
   from section 3, stays as the record of how they were.
5. **(B)** Release the router reservations if wanted.
6. End with section 14's listing, and the pre-start check, which must print the two loopback lines:

   ```powershell
   Get-NetTCPConnection -State Listen | Where-Object { $_.LocalAddress -notin '127.0.0.1', '::1' } | Select-Object LocalAddress, LocalPort, @{ n = 'Process'; e = { (Get-Process -Id $_.OwningProcess).ProcessName } } | Sort-Object Process, LocalPort
   backend\.venv\Scripts\python.exe backend\deploy\ops.py ports
   ```

**Undo before the machine leaves home.** What Docker Desktop does with a published port on an
address the machine no longer has is not established (C-22, A5), and another network can hand the
machine the same address (C-21, item 3).

## 17. Scheduled commands (C-21's S3-4a item 6)

Nothing in the stack runs them. Four Windows tasks do, each through `ops.py`:

| Task | When | What |
|---|---|---|
| `CallReady hosted knowledge-gap aggregation` | daily, 02:00 | `ops.py run aggregate_knowledge_gaps` (FR-19, D-107) |
| `CallReady hosted backup` | daily, 03:30 | `ops.py backup` (section 18) |
| `CallReady hosted session clearing` | daily, 04:00 | `ops.py run clearsessions` (C-02) |
| `CallReady hosted meeting summary retry` | every hour | `ops.py run retry_meeting_summaries` (FR-16, D-125) |

**(B) Register them, and read the hourly task's repetition back:**

```powershell
.\backend\deploy\register_schedules.ps1
Get-ScheduledTask -TaskName 'CallReady hosted*'
(Get-ScheduledTask -TaskName 'CallReady hosted meeting summary retry').Triggers.Repetition
```

- **The repetition.** The hourly trigger is made without `-RepetitionDuration`. That this means
  "repeat without end" is not established; the last line must show `Interval` `PT1H` and a
  `Duration` that is empty, or long enough. Record what it shows.
- `ops.py run` sends the command to the running server container (`docker compose exec`), as the
  server's own user, with its environment and its checks, and appends what it prints, with the
  time, to `%LOCALAPPDATA%\CallReady\logs\<command>.log`. S3-4a ran each once that way (run 11).
- **The backup pauses the server for a few seconds** (section 18), and a command sent to a paused
  container fails (C-22, A3; run 11b). That is why the backup is at 03:30. `ops.py run` skips its
  command while a backup holds the pause, and the next run tries again; a server it finds paused
  with no backup running, it unpauses, and says so.
- **The tasks run `pythonw.exe -I`.** No password is stored, so they run while Benjamin is logged on
  (C-22, B5). A console program run that way would open a window each time; `pythonw.exe` is
  Python's interpreter without a console, and `ops.py` starts Docker with no window (Python's
  documentation; not shown in a registered task). `-I` keeps `PYTHON...` variables and the user's
  folders off Python's path.
- **What the script asks of Task Scheduler:** start a missed run when the machine is next on, start
  on battery and keep going when unplugged, and never start a second run of a task while one is
  going (`test_hosted_schedule_script.py` pins those settings). That Task Scheduler then does so is
  Microsoft's account of the settings, not shown here.
- **Docker Desktop must be running.** It does not start at sign-in unless its setting says so, and
  that setting is off by default (C-22, B5). What the Docker command returns when Docker Desktop is
  stopped is not established (B5); the task's log shows the failure.
- **Run one now:** `Start-ScheduledTask -TaskName 'CallReady hosted backup'`. **Remove one:**
  `Unregister-ScheduledTask -TaskName '<name>' -Confirm:$false`. Running the script again replaces
  all four.
- **(VM)** Cron runs the same `ops.py` lines with `python3` (C-20, "Cron on the host"); the times,
  the paths and the user are S3-4c's.

## 18. Backups

**What a set holds.** A folder named by the UTC time it was made, in ASCII digits, such as
`20261207T163000Z`:

- `database.dump`: `pg_dump --format=custom --no-owner --no-privileges`, run in the database
  container as its own user, so no password passes through `ops.py` (the image trusts local
  connections, C-22 F3). **It leaves out the rows of `django_session` and `device_tokens`:** a
  session row is a bearer key and a token row a credential's hash (the security review of S3-4a);
- `media.tar`: the uploaded files and profile pictures;
- `logs.tar`: the server's logs, `audit.log` among them;
- `manifest.json`: the set's name; each file's SHA-256 and size; the counts of each tar's members;
  the server's fingerprint (the AI provider, the embedding model, the width of each vector column,
  the model each embedded row came from, the migrations, and every table's row count, the two left
  out included); the database container's own database name and the dump's count of tables; the
  tables whose rows were left out; the `pg_dump` version and the checkout's commit. No address, file
  name or secret.

**What it leaves out:** the reset-email outbox, whose links expire; the proxy's two volumes, which
hold the local authority's key (C-21's S3-4a item 5); `deploy\.env`; and the rows of the two
credential tables. A restore target gets a new `deploy\.env` (section 19).

**Where, how many, and encryption** (Benjamin's ruling 4 of 7 December 2026, C-22):

- `%LOCALAPPDATA%\CallReady\backups\callready-hosted`. `ops.py` refuses a folder inside a git
  checkout, and one under a OneDrive folder (`%OneDrive%`, `%OneDriveConsumer%`,
  `%OneDriveCommercial%`), so that no unencrypted copy leaves the machine; the schedule script
  refuses both too.
- The 14 newest complete sets are kept, and older ones deleted: only folders named like a set and
  holding a `manifest.json`, never the set just written, and never one named later than now, which
  is reported by name and not counted as the newest.
- **Unencrypted while they stay on this machine.** Encryption is required before any copy leaves
  it (S3-4c). S3-4d reviews the local copies. They sit on the same disk as Docker's disk image, so a
  failure of that disk loses both.

**Before it starts,** `backup` refuses, with nothing written and the server not paused, while a
`CALLREADY_...` or `COMPOSE_...` variable is in the session (section 2) or `deploy\.env` has a line
the pre-start check refuses (section 5).

**Consistency.** The server is paused while the fingerprint, the dump and the two tars are taken,
and unpaused in a `finally`. Files are written before their rows commit (`apps/ingestion/documents.py`
lines 138 to 151: the file is saved inside the transaction, before the row, and deleted if the
transaction fails; `apps/accounts/pictures.py` lines 376 to 384) and removed only after a delete
commits (`apps/documents/deletion.py` line 98; `apps/accounts/pictures.py` lines 332 to 350). So a
paused copy never holds a row without its file; at worst a file no row names, which is never served.
The fingerprint inside the pause runs with Django's checks skipped (`--skip-checks`): with the
provider's keys set, the start-up check calls the provider, and nothing calls it while the server is
paused. In S3-4a the server was paused for at most 6.6 seconds, the fingerprint inside the pause
included; that timer started before the pause, and the stack had no provider keys (runs 33c, 33d
and 34c). A request sent while it was paused had no reply within 5 seconds (run 11b).

**If the site hangs.** `docker @dc ps` shows the server as `Paused`. A backup is either running or
was stopped. Every step inside the pause has a time limit, together 95 minutes, under the backup
task's 120. Then:

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py unpause
```

It unpauses the server unless a backup is still within those limits, which it names; if no backup is
running, delete the file it names, `%LOCALAPPDATA%\CallReady\ops-pause.json`, and run it again.
`ops.py up` and `ops.py run` also unpause a server left paused that way.

**The dump goes through a pipe, and is restored from one.** A dump written through a pipe carries no
data offsets, and `pg_restore` then reads it in one pass in the order it was written; it cannot use
`--jobs` from standard input (C-22, F1). Each backup is read back before the set is complete: every
hash, `pg_restore --list`, a full parse of the dump with `pg_restore --file=/dev/null`, and every
tar member. **And the fingerprint must describe the dump:** it must name the database the database
container itself names (its `POSTGRES_DB`, recorded in the manifest), and count as many tables as
the dump's listing has TABLE entries. Otherwise the backup keeps no set and exits 1 (the security
review of S3-4a, round 2, item N1). In S3-4a the dump listed 36 tables and 34 tables' data, none of
them the two credential tables', the fingerprint counted 36 tables and named `callready_hosted` as
the database container did, and `verify` found the set whole (run 34c).

**Make one now, and check it:**

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py backup --destination "$env:LOCALAPPDATA\CallReady\backups\callready-hosted" --log-dir "$env:LOCALAPPDATA\CallReady\logs"
backend\.venv\Scripts\python.exe backend\deploy\ops.py verify --from "$env:LOCALAPPDATA\CallReady\backups\callready-hosted\<set>"
```

`verify` makes every check `restore` makes before it writes anything: the manifest lists exactly the
three files and names its own folder, each file matches its size and hash, each tar is plain files
and folders read to its end, and the fingerprint names the database the container named at backup
time. Then it lists the dump and parses it whole, and the dump's TABLE and TABLE DATA entries must
be what the fingerprint and the manifest count. It needs the stack's database running.

## 19. Restore

A restore puts a set into a **new, empty** server: on this machine after a loss, or on the VM at
S3-6. `ops.py restore` writes nothing unless the target matches the backup.

1. **The target's `deploy\.env`** is a new file (`make-env` and the keys, section 4), with the same
   `AI_PROVIDER` and embedding model as the instance the backup came from (D-131). **(VM)** S3-6
   copies the set to the VM; how is S3-4c's.

   **(B) On this machine, the old `deploy\.env` is deleted first.** `make-env` refuses while it
   exists, and keeping it would keep its `SECRET_KEY`, so a password-reset link issued in the 60
   minutes before the loss would still work (`PASSWORD_RESET_TIMEOUT`, `config/settings.py`).
2. **New volumes.** New `pgdata` and `media` volumes, so that the database holds no table and the
   media folder is empty, and no `logs/restored-<set>` folder in the logs volume. Removing the old
   volumes is Benjamin's procedure, with its label check. Then the database alone:

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py up db
   ```

   The server stays stopped.
3. **The check alone:**

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py restore --from <set> --check-only
   ```

   It refuses, with exit status 2 and nothing written, unless:
   - the manifest is of this format and project, its name is a set name and the folder's, and it
     lists exactly `database.dump`, `media.tar` and `logs.tar`, each matching its size and hash;
   - every member of each tar is a plain file or folder inside its folder, Python reads each tar to
     its end with nothing after it, and the counts match the manifest. Python's reader stops at a
     damaged header where GNU tar skips it and extracts what follows, so data after that end is
     refused (the security review of S3-4a). In S3-4a, from one tar, Python's reader saw one member
     and stopped without an error, while GNU tar listed a link to `/proc/self/environ` and an
     absolute path after the damaged header; `verify` and `--check-only` refused that set, a set
     whose manifest listed no files, and a set in a folder not named as its manifest, each before
     anything was written (run 25f);
   - no `CALLREADY_...` or `COMPOSE_...` variable is set in the session (section 2), and the
     target's `deploy\.env` has no line the pre-start check refuses (section 5);
   - the server container is absent, created or exited: not running, paused, restarting, removing
     or dead. Stop it with `docker @dc stop server`;
   - the database is running;
   - the set describes its own dump: the fingerprint names the database the container named at
     backup time, and the dump, listed and parsed whole, has as many TABLE entries as the fingerprint
     has tables, and as many tables' data as the manifest counts (the security review of S3-4a,
     round 2, item N1);
   - the target database holds no table, the media folder is empty, and `logs/restored-<set>` does
     not exist; and the target's fingerprint names the database `pg_restore` would write into;
   - **the target's AI provider and embedding model are the backup's, its width is the width of each
     vector column the backup holds, and every embedded row the backup holds is the target's model**
     (D-131);
   - the target's code holds every migration the backup has applied, and its PostgreSQL is not
     older.

   A database records its provider only as its vector columns' width and as each embedded row's
   model; the provider and the model themselves are settings (D-131). The manifest carries both from
   the source, and the target's own fingerprint gives the target's. **If the provider or model
   differ, the choice is to re-ingest on the server instead of restoring, and that needs Benjamin's
   word** (S3-6).
4. **The restore:**

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py restore --from <set>
   ```

   After the same checks, in this order, and what is written if a step fails (exit status 1;
   `ops.py` starts nothing):
   1. Python writes a new copy of each tar holding only the members it checked, in a temporary
      folder on this machine; that copy, never the set's own tar, is what is extracted. Fails:
      nothing is written to the target.
   2. `pg_restore --single-transaction` (which implies `--exit-on-error`, C-22 F1). Fails: its
      transaction is rolled back, and nothing is written to the target.
   3. `after_restore --confirm`: every device token and every session deleted (C-02; a default taken
      under Benjamin's go-ahead for S3-4a on 7 December 2026, C-22). A set made by `ops.py backup`
      holds none, so it deletes none; it runs first so that a dump made any other way cannot leave
      one live. Fails: the database is loaded; the media and logs are not written.
   4. The embedding check with warnings as failures, then every table's row count against the
      manifest (the two credential tables: 0). Fails: the database is loaded; the media and logs are
      not written.
   5. The uploaded files. Fails: the database is loaded, and the media folder may hold part of the
      files; the logs are not written.
   6. The logs, into `logs/restored-<set>`. Fails: the database and the media are written, and that
      folder may hold part of the logs.
   7. The count of stored files the database names, and of those missing, against the manifest.
      Fails: everything is written.
   8. `migrate`. Fails: everything is written; the migrations already applied stay applied.

   **After any failure, do not start that server.** Discard the target (new `pgdata` and `media`
   volumes, and no `logs/restored-<set>` folder, by Benjamin's procedure) and restore again: a late
   failure leaves that folder, and the retry is refused while it exists. Restoring the extension needs a superuser,
   which the database's own user is in this stack (C-22, F2 and F3).
5. **Start:**

   ```powershell
   backend\.venv\Scripts\python.exe backend\deploy\ops.py up
   ```

6. **After it:**
   - every browser signs in again, and every phone signs in again with the password; a phone keeps
     its cache when its token is refused (C-02, ruling 8);
   - everything written after the backup is gone. Once the phone signs in again, its next sync drops
     from its cache what the server no longer holds, because the server wins (C-12). Notes still in
     the phone's outbox are kept and sent.

**One restore proved, with the code as committed (S3-4a, runs 34 to 37; C-22, "the proving
run").** On a throwaway stack with synthetic data only: two accounts, the demo set, five voyage-4
chunks and one knowledge-gap entry 1024 wide, and a device token and a session issued just before
the backup, one token and three sessions in all (run 34ab).

- **The backup** (run 34c): no `CALLREADY_...` or `COMPOSE_...` variable in the session; the server
  paused for at most 6.0 seconds, with no provider keys in the stack; a set of manifest format 3,
  naming `callready_hosted` as both the database container and the fingerprint did, with 36 tables
  in both the fingerprint and the dump's listing, and 34 tables' data, none of them the two
  credential tables'. `verify` found the set whole, and the manifest's fingerprint was equal to the
  state captured just before in every field.
- **Then** the stack and its six volumes were removed, the image kept, which matched the tree, 182
  files (run 33a), and the database alone started on a new volume with `ops.py up db` (run 35a).
- **The D-131 refusal on that target** (run 35b): with `AI_PROVIDER=flm` in `deploy\.env` for that
  step only, `restore` refused, exit 2, naming the provider, the embedding model, both vector
  columns' widths and both tables' embedded rows, and the target then held 0 tables, 0 uploaded
  files and 0 log entries. `deploy\.env` was put back, its SHA-256 equal to before.
- **The restore** (run 35c): `--check-only` exit 0, then the restore exit 0 in 29 seconds, in the
  order above. It deleted 0 device tokens and 0 sessions, since the dump held none, passed the
  embedding check, matched every row count, and found no migration to apply. `ops.py up` exit 0.
- **Against the state captured before the backup** (run 36): the fingerprint equal in every field
  but the two credential tables' counts (1 and 3 before, 0 after); 34 of 34 other tables equal in
  row count and in a checksum of their rows, the vector tables included; 6 of 6 uploaded files equal
  in name and SHA-256; and the logs in `logs/restored-<set>`.
- **Through the proxy** (run 37): a new sign-in `200`; the device token issued before the backup
  `401`; the session cookie from before `401`, though `SECRET_KEY` was unchanged; 6 of 6 downloads
  `200`, each SHA-256 equal to the original; registration closed (`"registration_open":false`, and
  `POST /api/auth/register` `403` with no account made); plain HTTP redirected with `308`; and no
  `Strict-Transport-Security` header in any of the three replies.

**Earlier proofs.** Runs 25 to 31 proved the same restore before the set's consistency checks, the
manifest's format 3 and the `deploy\.env` check in `backup` and `restore` were added. Runs 15 to 21
proved the order this script had before the reviews of S3-4a, when sessions and tokens were in the
dump and deleted after the files.

**The session check on the stack** (the security review of S3-4a, round 2, item N1; run 33b). With
`CALLREADY_DB_NAME=postgres` in the session, `backup`, `ports`, `up`, `unpause`, `verify`,
`restore --check-only` and `run` each refused, exit 2, before any Docker call: no backup folder, no
pause marker, no pause or unpause of the server and no container created. A set of an earlier
manifest format, such as run 25d's or run 33c's, is refused (run 33d).

## 20. The demo set

The command is in `backend/deploy/README.md` ("The demo set"). Benjamin's conditions (C-21, ruling
6): only before S3-6, while the server holds no real material, and into one of the two accounts,
never a further one.

- **Only the Applicant account can take it.** The Administrator account owns no applications
  (C-19, item 14), and the demo set is nine applications.
- **On the local instance that will hold real data, loading it is not recommended,** and the choice
  stays Benjamin's when he runs it:
  - the server has no marker for demo rows, so they can be removed only one at a time;
  - the loader refuses an account that has been used, so the demo set would have to go in before
    the first real application, and would then sit beside the real ones;
  - a second load needs the first one's documents deleted (the demo-data note, "Addition, S2-6").
- **It costs credit** unless loaded with `--allow-unindexed`: Voyage embeds each document and call
  note, and Claude classifies each document (`backend/deploy/README.md`).

## 21. Stop, update, and the VM

```powershell
docker @dc stop
docker @dc down
```

`stop` keeps the containers; `down` removes them and the networks. Both keep every volume. Never add
`-v`: removing a volume is Benjamin's procedure, with its label check.

**An update:** a backup (section 18); **(B)** the pull; `docker @dc build server`;
`docker @dc stop server`; the `migrate` of section 7; and `ops.py up`.

**(B, elevated) After every Docker Desktop update,** check Docker Desktop's inbound rules again:
whether an update turns them back on, or makes new ones, is not established (C-22, B1). Read them:

```powershell
$backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Format-List DisplayName, Enabled, Direction, Action, Profile
```

Every rule whose `Direction` is `Inbound` and `Action` is `Allow` must show `Enabled : False`. If
one does not, run this block, elevated. It is whole: it defines `$backend` on its first line, turns
the inbound Allow rules off and reads them back, and does not export them again, so section 3's file
keeps the first state:

```powershell
$backend = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\com.docker.backend.exe"
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' } | Disable-NetFirewallRule
Get-NetFirewallApplicationFilter -Program $backend | Get-NetFirewallRule | Format-List DisplayName, Enabled, Direction, Action, Profile
```

**What changes on the VM (S3-4c).** Nothing about the VM is chosen yet (C-03, "Addition, S3-1").
What this runbook already knows will change:

- a new `deploy\.env` with the domain in `CALLREADY_SITE_ADDRESS`, `ALLOWED_HOSTS` and
  `PUBLIC_BASE_URL`, ports 443 and 80, `CALLREADY_CADDY_LOCAL_CERTS` empty and `SECURE_HSTS_SECONDS`
  above 0 (C-21's S3-4c item 3);
- the provider's firewall limits the open ports (C-21's S3-4c item 5);
- cron instead of Task Scheduler (section 17), and backups copied off the server, encrypted
  (sections 17 and 18);
- a sign-in from a known external address shows that address in the login record (C-21's S3-4c
  item 1), and IPv6 clients are considered (item 4);
- before the demo set is loaded there, the database holds nothing else (C-21's S3-4c item 2);
- the registration and lockout-policy replies through the proxy (C-21's S3-4c item 6).

## 22. Not established

From C-22's "Not established" and S3-4a's run, what this runbook relies on without proof:

- a published port on an address the machine does not have (C-22, A5; not tried, to stay on
  loopback);
- a paused container after Docker Desktop restarts (C-22, A3; not tried). A `run --rm` of the
  server while it is paused worked (run 11b);
- which firewall rules Docker Desktop creates and when, and the Docker command's exit status when
  Docker Desktop is stopped (C-22, B1 and B5); whether the loopback port needs Docker's rules, and
  whether an update turns them back on (sections 3 and 21);
- `adb reverse` over wireless debugging (C-22, E5). **Seen on Benjamin's phone, with its browser,
  on 8 December 2026 (section 15):** the reverse carried requests to the proxy; the phone listened on
  `*:8443` and the port answered at its Wi-Fi address while the reverse stood, and not after it was
  removed; a screen lock left the connection and the reverse in place; Wi-Fi off and on, and
  `kill-server`, lost both; Windows showed no prompt with `adb.exe`'s inbound rules off; and
  `tcp:localhost:8443` as the phone's side was refused on platform-tools 37.0.1, though C-22 E5 read
  adb's source as binding the phone's loopback for it. **Settled by adb's source only:** that on
  Windows the reverse ends at 127.0.0.1, and that it is gone after any dropped connection, adb's own
  reconnect included. **Still open:** whether the port answers from outside the home network through
  a global IPv6 address of the phone (not tried; it had none on Wi-Fi); whether Doze or Wi-Fi power
  saving drops the connection; how long a dead entry stays listed after a reconnect (seen once, not
  measured); whether Windows admits mDNS answers to `adb.exe`; the app's own request on this way
  (S4-2); and that the app needs no `ACCESS_LOCAL_NETWORK` for it on Android 17 (inferred; his phone
  runs Android 16);
- that the hourly task repeats without end, and that no console window opens for a task (section
  17);
- whether Firefox falls back from `::1` to `127.0.0.1` for the instance's name (section 12);
- the rest on the phone: `adb reverse` with an emulator (C-22, E1), the local-network permission for
  loopback and 10.0.2.2, an IP address in the network security configuration, and certificate
  transparency for a debug-only anchor (C-22, E1 to E4);
- that the phone's requests also arrive from Docker Desktop's gateway (section 13).
