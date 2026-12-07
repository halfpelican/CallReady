# backend/deploy: the hosted configuration

The server, its database and an HTTPS proxy as one Docker Compose stack (CallReady S3-2a, CR-07;
C-03, C-21 in the root `docs/decisions/`). It runs on this machine now and on a VM later (C-20).
This is the stack's command reference. The runbook, in order, with Benjamin's own steps marked, is
`docs/deployment.md` at the repository's root (S3-4a): where the volumes and backups live, the two
accounts, the backup and the restore, the scheduled commands, and how the phone reaches the server.
`ops.py` in this folder is what its steps call.

- **Three services.** `db` (PostgreSQL 16 with pgvector), `server` (the image `backend/Dockerfile`
  builds: Waitress, one process with 24 threads, as a user that is not root), and `proxy` (Caddy).
- **Only the proxy publishes a port** (C-03): HTTPS on 8443, and plain HTTP on 8080, which only
  redirects. Each has its own bind address in `deploy\.env`, and both are 127.0.0.1. Neither the
  server's own port nor the database's is published.
- **Registration is closed** (C-06; since S3-3, 7 December 2026). The stack does not set
  `REGISTRATION_OPEN`: `compose.yml` does not pass it and `deploy\.env.example` does not set it,
  and unset it leaves `POST /api/auth/register` refusing every caller with a 403. `deploy\.env`
  reaches the server whole, so a line there that opened registration would reach it too, and the
  hosted check would then refuse to start the server (`hosted.E007` in `apps/core/checks.py`). The
  two accounts are made with `createsuperuser` (C-19). Until S3-3 registration was open in code,
  which is why both ports were kept on 127.0.0.1. They stay there: the runbook's home-network step
  adds HTTPS on the LAN address beside them through `compose.lan.yml`, and is not run before S4-2
  can test it (Benjamin's rulings 2 and 3 of 7 December 2026, C-22; C-21's S3-4a item 3).
- **The hosted check is always on in this stack.** `compose.yml` writes the hosted flag on and
  `DEBUG` off into the server's environment itself; they are not `deploy\.env` choices. The server
  then refuses to start on an unsafe value in `deploy\.env` (`apps/core/checks.py`). [CallReady,
  7 December 2026, S3-3: C-21's S3-5 item 8 records two deliberate ways to serve without the
  check, each needing a command written for the purpose.]
- **The scheduled commands run from the host, not from the stack.** Nothing in the stack runs
  `retry_meeting_summaries`, `aggregate_knowledge_gaps` or the clearing of expired sessions.
  `register_schedules.ps1` registers Windows tasks that run each through `ops.py run`, in the
  running server container, and the daily backup through `ops.py backup` (S3-4a; registering is
  Benjamin's own step, `docs/deployment.md`). Until they are registered, a meeting summary run that
  fails stays queued for a retry that never comes, and one cut off by a restart is never reclaimed.
- **A backup holds the database, the uploaded files and the logs.** It leaves out the reset-email
  outbox, the proxy's two volumes, `deploy\.env`, and the rows of `django_session` and
  `device_tokens`, which are live credentials; a restore finds both tables empty, and signs every
  phone and browser out (`ops.py`; `docs/deployment.md`, sections 18 and 19).
- **The address is `https://callready.localhost:8443`** (Benjamin's ruling 4). The certificate
  comes from Caddy's own local authority, whose key and certificates live only in the proxy's data
  volume. A browser trusts it only once its root certificate is imported, which is Benjamin's step.
- **Its own names.** The project is `callready-hosted`, never `callready`, the development
  database's project (C-10). Its database is `callready_hosted`. `backend\docker-compose.yml` is
  the development database and has nothing to do with this folder.

## Commands

PowerShell, from the repository root. Every command goes through `$dc`, which names this stack's
project, its folder and its file. `-p` makes the project name independent of any `.env` file and
of any variable in the session. At S3-2a, on Compose 5.7.0, a `COMPOSE_PROJECT_NAME` left set in
the session named the project when `-p` was left out, and `-p` overrode it (C-21, "What S3-2a
built and measured").

**A `CALLREADY_...` variable left set in the PowerShell session outranks `deploy\.env`** for the
values `compose.yml` interpolates: the two bind addresses, the two ports, the site address, the
local-certificates line and the three database values. That is Compose's rule for interpolation,
and at S3-2a it was seen for two of them: with `CALLREADY_HTTPS_BIND_ADDRESS=0.0.0.0` set in the
session, `docker @dc config` showed HTTPS published on every interface although `deploy\.env`
said 127.0.0.1, and a session `CALLREADY_DB_NAME` replaced the database's name. The values the
server takes from `deploy\.env` through `env_file` are passed as written: a session
`SESSION_COOKIE_SECURE=False` did not reach the server. Remove such a variable
(`Remove-Item Env:NAME`), or open a new session, before running these commands.

```powershell
$dc = @('compose', '-p', 'callready-hosted', '--project-directory', 'backend\deploy', '-f', 'backend\deploy\compose.yml')
```

**Once: the environment file.** `make-env` copies the example to `deploy\.env` with
`CALLREADY_DB_PASSWORD` and `SECRET_KEY` generated, shows neither, and refuses if the file already
exists. Paste the provider's keys in yourself, or leave them empty to run without the AI features.
`deploy\.env` is never committed. Put each comment on its own line.

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py make-env
```

**Before the first start: the file and the ports.** The first command prints nothing, or names a
missing value among the four that `compose.yml` requires: `CALLREADY_DB_NAME`, `CALLREADY_DB_USER`,
`CALLREADY_DB_PASSWORD` and `CALLREADY_SITE_ADDRESS`. It does not look inside the values the
server reads: an empty `SECRET_KEY` passes it, and the server's start-up check refuses it instead.
The second is the pre-start check, which `ops.py up` also runs before it starts anything: it
prints the ports Compose would publish, from its own `config` output, and refuses anything but the
proxy's two loopback ports, a session variable that outranks `deploy\.env`, a line of
`deploy\.env` not written as `NAME=value` or setting a name the stack never takes from it, and an
unsafe value for the Caddyfile (C-21's S3-4a item 9; `ops.py`'s docstring has the list). Every
`ops.py` subcommand that calls Docker refuses the session variable before any Docker call, and
`backup` and `restore` also refuse the `deploy\.env` lines the pre-start check refuses. Never run
`config` without `--quiet`: its output carries the database password, and `--environment` every
value of `deploy\.env` (C-22, A2). The third command must print nothing: if something already
listens on 8443 or 8080, choose other ports in `deploy\.env` and leave that program alone.

```powershell
docker @dc config --quiet
backend\.venv\Scripts\python.exe backend\deploy\ops.py ports
Get-NetTCPConnection -State Listen -LocalPort 8443, 8080 -ErrorAction SilentlyContinue
```

**Build** the server's image, and check the Caddyfile.

```powershell
docker @dc build server
docker @dc run --rm --no-deps proxy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
```

**Migrate.** A one-off command, never part of the server's start. Run it after every build that
brings a migration, with the server stopped.

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py up db
docker @dc run --rm -T server python manage.py migrate
```

**Start**, and see what runs. The server runs `manage.py check` before Waitress starts, and refuses
to start on an unsafe value in `deploy\.env`. A refused server does not stay down: with
`restart: unless-stopped`, Docker starts it again and again (at S3-2a, six times in 18 seconds),
and `docker @dc ps` shows it as `Restarting`, or as up for a second at a time. Its log says why.
With the provider's keys set, each of those starts also sends the start-up check's probe to the
provider. Correct `deploy\.env`, then run `ops.py up` again. Every start goes through `ops.py up`
(CallReady S3-4a, the security review's item S-M1): it starts nothing unless the pre-start check
passes.

```powershell
backend\.venv\Scripts\python.exe backend\deploy\ops.py up
docker @dc ps
docker @dc logs server
```

**Stop.** `stop` keeps the containers; `down` removes them and the networks. Both keep every
volume: the database, the uploaded files, the logs, the outbox and the local authority. Never add
`-v` to `down`.

```powershell
docker @dc stop
docker @dc down
```

**The server's own log files** are in the `logs` volume: `waitress.log`, `errors.log`,
`audit.log` and `attempts.log`. Waitress writes to `waitress.log`, not to `docker @dc logs`. Reset
emails are files in the `outbox` volume.

```powershell
docker @dc exec server tail -n 50 /srv/callready/logs/waitress.log
```

**The local authority's root certificate**, copied out to a folder outside the repository, for
curl's `--cacert` and for Benjamin to import into a dedicated Firefox profile used for CallReady
alone, and into the phone's debug build. It is never imported into the Windows certificate store
(Benjamin's ruling 1 of 7 December 2026, S3-4a, C-22; C-21's S3-4a items 4 and 8; `docs/deployment.md`).
Its key never leaves the volume. Keep the `caddy_data` volume: a
new one makes a new authority, and every trust store would have to import it again. The copy is
named `.pem`: opening a `.crt` file in Windows shows the certificate viewer with its Install button,
which leads to the Windows store. Files ending in `.crt`, `.cer`, `.der`, `.pem`, `.key`, `.p12`,
`.pfx` or `.csr` are ignored by git anywhere in the repository.

```powershell
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\CallReady" | Out-Null
docker @dc cp proxy:/data/caddy/pki/authorities/local/root.crt "$env:LOCALAPPDATA\CallReady\callready-local-root.pem"
```

The names this stack creates: the image `callready-hosted-server:latest`; the containers
`callready-hosted-db-1`, `callready-hosted-server-1` and `callready-hosted-proxy-1`; the networks
`callready-hosted_edge` and `callready-hosted_data`; and the volumes `callready-hosted_pgdata`,
`callready-hosted_caddy_data`, `callready-hosted_caddy_config`, `callready-hosted_media`,
`callready-hosted_logs` and `callready-hosted_outbox`.

```powershell
docker ps --filter "label=com.docker.compose.project=callready-hosted"
docker volume ls --filter "label=com.docker.compose.project=callready-hosted"
```

## The demo set

The image holds no demo data (Benjamin's ruling 6). This one-off command mounts the repository's
`demo-data\` read-only where the loader looks for it, `/app/demo-data` beside the server's code at
`/app/backend` (the loader reads the folder beside `BASE_DIR` and takes no folder option, S2-6). It
runs as the server does, so it shares the server's media volume, its database and its environment.

Benjamin's conditions:

- **Only before S3-6, while the server holds no real material.**
- **Into one of the two accounts, never a further one.** The loader also refuses an account that
  has been used (`docs/decisions/2026-11-29-demo-data-format.md`, "Addition, S2-6").

```powershell
docker @dc run --rm -v "${PWD}\demo-data:/app/demo-data:ro" server python manage.py load_demo_data --owner <the account's address>
```

What it needs, from the code (`apps/applications/demo_data.py`, `apps/ingestion/documents.py`):

- **The provider's keys, by default.** The load first asks the provider's health check, which
  needs `ANTHROPIC_API_KEY` and reaches Claude, and refuses if it fails. Then each document and
  call note is embedded through Voyage, which needs `VOYAGE_API_KEY` and **spends embedding
  credit**, and each document is classified through Claude, which spends Anthropic credit. No demo
  call note is long enough to be summarised. A load in which any item does not end indexed fails
  and leaves nothing in the database.
- **`--allow-unindexed`** skips the health check, loads anyway and reports each item's status.
  Without `VOYAGE_API_KEY` no item can be embedded, so each is stored with its extracted text but
  not indexed: retrieval cannot find it until it is re-indexed. Without `ANTHROPIC_API_KEY` each
  document is left unclassified, which never fails a load. Not run at S3-2a.
