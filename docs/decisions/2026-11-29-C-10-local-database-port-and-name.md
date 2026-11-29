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

## Addition, S1-8c: the snapshot script finds this checkout's own container

Found by the S1-8b builder; Benjamin decided on 2026-11-29 that it should be fixed.

**The hazard.** `backend/scripts/snapshot_measurement_db.py` runs every one of its subcommands inside a container named by `--container`, and the default was `kmp_prototype-db-1`. On Benjamin's machine that is the other checkout's container. Without `--container`, `create` ran `createdb` there, `snapshot` ran `pg_dump`, `restore --into` ran `createdb` and `pg_restore` (and `dropdb` if the restore failed), and `restore`, the destructive one, ran `dropdb --if-exists --force` before recreating the database. The name guard stopped `kmp` and `callready`, but any other database name would have been created, dumped or dropped on the other checkout's server.

**The fix.** There is no default container name any more. Without `--container`, the script does two things before it runs anything:

1. It asks Docker Compose for this checkout's database container (`docker compose ps --quiet db`, run from `backend/`). Normally `COMPOSE_PROJECT_NAME` in `backend/.env` decides which that is. If Compose cannot name exactly one running container, the script refuses.
2. It checks that the container was created from this checkout's `backend/` folder, by reading the label Compose puts on every container it creates (`com.docker.compose.project.working_dir`). If the folder is another one, or the label is missing, the script refuses.

A refusal exits with code 2 and runs nothing. An explicit `--container NAME` is used as given, with neither step. Every refusal that came before docker was reached still does.

Step 2 was added after the S1-8c audit showed that step 1 alone was not enough: `COMPOSE_PROJECT_NAME` or `COMPOSE_FILE` set in the shell overrides `backend/.env`, and with `COMPOSE_PROJECT_NAME=kmp_prototype` Compose names the other checkout's container. Checked for real on 2026-11-30 with the script's own resolution function, which only lists and inspects: with no override it returned `callready-db-1`, and with that override it refused, naming the other checkout's folder.

What follows from it:

- The container is found from where the script file is, not from the current folder. Each checkout's copy of the script finds that checkout's container.
- When the container is found through Compose, the `container` field of `snapshot.json` holds its full ID, not a name.
- The folder check compares the path as text (ignoring case and separator style on Windows). A database started through a junction or symlink to `backend/` is refused; pass `--container` in that case.
- Two clones that both lack a `.env` share the project name `backend`. The folder check tells them apart.

## Still open

The capstone's own instructions still name the capstone's machine layout:

- `backend/docs/measurement-runbook.md` sets `$repo` and `$py` to the other checkout's folder (`...\KMP_Prototype\KMP_Prototype`), and two commands in its section 0 give the same folder in full. Followed as written on Benjamin's machine, its steps run the other checkout's copy of the scripts, which this fix never reaches, against the other checkout's database. Since S1-8c a warning at the top of its section 1 says so and points here; the paths themselves are unchanged.
- `backend/docs/alpha-deployment.md` names the old alpha worktree in the same way, and sets `DATABASE_URL` to `127.0.0.1:5432` in two places, which on this machine is the other checkout's server.
- One usage example in `backend/scripts/seed_objective02_tags.py` gives a database address on port 5432.

Until these are rewritten or marked as the capstone's record, do not follow them on a machine that has both checkouts. Benjamin to decide where that is handled (S1-9 is the natural place).
