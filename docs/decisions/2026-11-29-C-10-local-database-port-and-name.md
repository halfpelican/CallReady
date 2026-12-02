# C-10: the local database port and name are configurable

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: `backend/docker-compose.yml`, `backend/.env.example`, `backend/README.md`, every local run of the backend suite; since S1-8b also `backend/scripts/measurement_record.py`, `backend/scripts/snapshot_measurement_db.py` and the classify and summarise commands; since S1-9 also `backend/docs/measurement-runbook.md`, `backend/docs/alpha-deployment.md` and `backend/scripts/seed_objective02_tags.py`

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

## Addition, S1-9: the capstone's runbooks no longer name the capstone's checkout

Decided by Benjamin on 2026-11-30, who approved each changed line. Until S1-9 the capstone's own instructions named the capstone's machine layout, which on Benjamin's machine is the other checkout: followed as written, they ran that checkout's scripts against that checkout's database. The method chosen is **placeholders the reader must set**, so that a block pasted unchanged fails instead of running somewhere.

- **`backend/docs/measurement-runbook.md`.** `$repo` is `'<this checkout>\backend'`, the folder holding `manage.py`, and `$py` is derived from it. The two commands in section 0 use paths relative to that folder. The warning S1-8c put above the block is replaced by a note telling the reader to set `$repo`.
- **`backend/docs/alpha-deployment.md`.** The worktree folders are placeholders: `$main` is the main checkout's root, `$tree` the new worktree beside it, and `$root` the worktree's `backend` folder, so every later `$root\...` path still holds. Both `DATABASE_URL` lines give `<port>`, and one sentence says it is this checkout's own database port. A block at the top says the names the runbook still gives are the capstone alpha's own (its database `kmp_alpha_20261113`, its folder `C:\kmp-demo\2026-11-13`, its deployment record and its two scheduled-task names) and must be changed on a machine that still has that alpha. Step 6 says the script `serve-alpha.ps1` in that folder is the capstone alpha's and is never run for this checkout.
- **`backend/scripts/seed_objective02_tags.py`.** The usage example gives `<port>`. Docstring only.

Checked on 2026-11-30: neither runbook, nor that script, contains the other checkout's path, its container's name or `5432`. Both runbooks keep their Waitress serve command lines, which a platform test requires.

## Still open

Found by the S1-9 audit, outside that ticket's text, and not yet assigned to a ticket:

- **`backend/README.md`, "One database, one provider", step 2,** gives `postgres://kmp:kmp@127.0.0.1:5432/kmp_flm` as the address to put in `.env`. On a machine using the C-10 settings that port is the other checkout's server. It is the same kind of hazard as the three above.
- **`backend/docs/measurement-runbook.md` keeps `$root = "C:\kmp-measurement\$run"`,** the capstone's own folder for a run's database dump, media and logs. It is outside every checkout and keyed by the day of the run, so two checkouts collide only if both measure on the same date. There is no warning beside it.
- **`backend/docs/alpha-deployment.md`, "Before you start", says `docker compose up -d` without a folder.** Run from the alpha worktree's `backend\`, whose `.env` has no `COMPOSE_PROJECT_NAME` or `CALLREADY_DB_PORT`, it would start a second Compose project on the default port instead of using the main checkout's container. It would fail or leave a stray container; it does not touch the other checkout's.

Until the first is fixed, do not copy that address on a machine that has both checkouts.

## Addition, 2026-12-02: C-16

C-16 (`2026-12-02-C-16-capstone-corpus-removed.md`) removes `backend/scripts/seed_objective02_tags.py`, named above, with the capstone corpus and twelve other scripts. Seven of the thirteen called the guard: `ingest_objective02.py`, `conversation_http_check.py`, `seed_objective06_queries.py`, `objective04_run.py`, `objective05_verify.py`, `objective06_verify.py` and `exclusion_dev_check.py`.

What stays: the guard itself (`PROTECTED_REASONS` and `refuse_protected_database` in `backend/scripts/measurement_record.py`), and every caller still in the tree, each with its tests: `measurement_record.py` itself, `citation_harness.py`, `snapshot_measurement_db.py` (snapshot, restore and create), and the `classify_documents`, `summarise_documents` and `summarise_meetings` commands. Two tests went with the HTTP check, the only removed caller that had refusal tests of its own: `test_the_http_check_refuses_kmp_even_unrecorded` and `test_the_http_check_refuses_callready_even_unrecorded`. C-16 lists the kept tests of the guard by name.
