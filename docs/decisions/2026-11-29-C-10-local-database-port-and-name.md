# C-10: the local database port and name are configurable

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: `backend/docker-compose.yml`, `backend/.env.example`, `backend/README.md`, every local run of the backend suite; since S1-8b also `backend/scripts/measurement_record.py`, `backend/scripts/snapshot_measurement_db.py` and the classify and summarise commands

## Problem

`backend/docker-compose.yml` bound `127.0.0.1:5432` and created a database named `kmp`. On Benjamin's machine a separate checkout of the platform already runs its own container on that port, with the same database names (`kmp`, and pytest's `test_kmp`). The two could not run together, and pointing CallReady at the other server would have mixed their data.

## Decision

The Compose file takes the host port and the database name from the environment, and defaults to what it always was:

- `CALLREADY_DB_PORT`, default `5432`
- `CALLREADY_DB_NAME`, default `kmp` (used for `POSTGRES_DB` and the health check)

A machine with the conflict sets these in its untracked `backend/.env`, which Docker Compose reads when run from `backend/`:

```
COMPOSE_PROJECT_NAME=callready
CALLREADY_DB_PORT=5433
CALLREADY_DB_NAME=callready
DATABASE_URL=postgres://kmp:kmp@127.0.0.1:5433/callready
```

That gives a container (`callready-db-1`), a volume (`callready_kmp_pgdata`) and a database (`callready`, with pytest's `test_callready`) of its own.

## Why the name as well as the port

If `DATABASE_URL` is ever pointed at port 5432 by mistake, there is no `callready` database on that server, so the application's connection fails (`runserver`, `migrate`, `check`) instead of reading or writing the other checkout's data.

The protection is narrower for `pytest`. Django creates a test database through the server's `postgres` maintenance database, so a suite pointed at the wrong port would create its own `test_callready` on that server and run there. That still leaves the other checkout's `kmp` and `test_kmp` untouched, which a shared name would not.

## What does not change

- CI does not use the Compose file. The workflow runs a service container on port 5432 with database `kmp`, as before.
- The role and password stay `kmp` / `kmp`: development credentials, bound to loopback only.
- The platform's commands and scripts that refuse the database named `kmp` (D-84) still refuse it.
- Every platform document that says port 5432 and database `kmp` is still true for a machine that sets nothing.

## Addition, S1-8b: `callready` is guarded as `kmp` is

Decided by Benjamin on 2026-11-29, after the S1-8 audit pointed out that the D-84 guard covered the name `kmp` only.

The database named `callready` is refused wherever `kmp` is: by the measurement scripts, by snapshot, restore and create, and by the `classify_documents`, `summarise_documents` and `summarise_meetings` commands. The match is the same as for `kmp`: the exact name, in any case. `test_callready`, like `test_kmp`, is not refused. The one list of protected names is `PROTECTED_REASONS` in `backend/scripts/measurement_record.py`.

Consequences:

- On a machine using the C-10 settings, the backfill commands refuse the working database, exactly as they refuse `kmp` on a machine that sets nothing.
- The hosted database (Stage 3) needs a name other than `callready` or `kmp` if those commands are to run there.

## Known hazard, not fixed here

`backend/scripts/snapshot_measurement_db.py` runs every one of its subcommands inside a container named by `--container`, and the default is `kmp_prototype-db-1`. On Benjamin's machine that is the other checkout's container. Run without `--container callready-db-1`:

- `create` runs `createdb` there.
- `snapshot` runs `pg_dump` there.
- `restore --into` runs `createdb` and `pg_restore` there, and `dropdb` if the restore fails.
- `restore` is the destructive one: it runs `dropdb --if-exists --force`, then `createdb` and `pg_restore`.

The name guard runs first and stops `kmp` and `callready` whatever the container, and `restore` also needs a matching `snapshot.json`. Any other database name would still be created, dumped or dropped on the other checkout's server. Until the default changes, pass `--container callready-db-1` on this machine, every time.

Found by the S1-8b builder. Benjamin decided on 2026-11-29 that the default should change; that is ticket S1-8c.
