# C-10: the local database port and name are configurable

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: `backend/docker-compose.yml`, `backend/.env.example`, `backend/README.md`, every local run of the backend suite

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
- The platform's commands and scripts that refuse the database named `kmp` (D-84) still refuse it. A database named `callready` is not covered by that rule. Whether it should be is open: Benjamin to decide (raised by the S1-8 audit).
- Every platform document that says port 5432 and database `kmp` is still true for a machine that sets nothing.
