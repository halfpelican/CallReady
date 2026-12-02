# C-11: the capstone's measurement outputs and gate-only documents leave the working tree

Date: 2026-11-30
Decided by: Benjamin (plan approved 2026-11-29)
Status: Settled; superseded in part by C-16 on 2026-12-02
Affects: `backend/corpus/`, `backend/docs/`, `backend/README.md`, the root `.gitignore`

**2 December 2026: superseded in part by C-16** (`2026-12-02-C-16-capstone-corpus-removed.md`). This note kept the corpus inputs, `backend/tests/load/` and all of `backend/scripts/`, because tests and scripts read them. C-16 removes the corpus inputs, the load tests, thirteen of the scripts and the management command that only served them, re-points or drops their tests, and takes the four corpus folders out of the root `.gitignore`'s exceptions. The last commit that holds those files is `08e8552`; the outputs this note removed still resolve at `ee5ba12`. The body below is left as written, as the record of what S1-9 decided. Its "What stays, and why" list, its list of citing files and its `.gitignore` section no longer describe the working tree.

## Decision

The rule is: **measurement inputs stay, outputs and demonstration records go.**

The platform arrived in `backend/` with the capstone's whole evidence trail: every measured run's output, the records of the two demonstration screenings, and the documents written for the M6 gate and the final demonstration. CallReady measures nothing against the capstone's objectives and demonstrates nothing from its script, so those 606 files (14.6 MB of them under `corpus/`) are removed from the working tree in S1-9.

Nothing is lost. Git history keeps every file, and the last commit that holds them all is **`ee5ba12`**.

## What was removed

Paths are from the repository root. Counts are files.

| Path | Files | What it was |
|---|---|---|
| `backend/corpus/objective-02/runs/` | 324 | Outputs of the Objective 02 and 03 runs, and of FR-13's |
| `backend/corpus/objective-04/runs/` | 23 | Outputs of the meeting-summary runs |
| `backend/corpus/objective-05/runs/` | 112 | Outputs of the classification runs and sweeps |
| `backend/corpus/objective-06/runs/` | 135 | Outputs of the knowledge-gap runs and sweeps |
| `backend/corpus/demo/screening-2026-11-01.json` | 1 | The screening record of the 1 November demonstration |
| `backend/corpus/demo/screening-2026-11-15-anthropic/` | 4 | The screening record of the Anthropic alpha: `README.md`, `run.log`, `screen_anthropic.py`, `screening.json` |
| `backend/docs/demonstration-script.md` | 1 | The walk of the twelve M6 requirements on the alpha |
| `backend/docs/stage-5-item-8-walk.md` | 1 | The record of the 2 November walk |
| `backend/docs/stage-5-anthropic-alpha-walk.md` | 1 | The record of the 19 November walk |
| `backend/docs/two-week-plan.md` | 1 | The capstone's closing schedule |
| `backend/docs/recording-transcription-trial.md` | 1 | The end-to-end trial of recording transcription |
| `backend/docs/schema-diagram/kmp-schema-v2-update.docx` | 1 | A hand-over document about the schema diagrams |
| `backend/docs/schema-diagram/schema-changes-since-nov5.md` | 1 | The change list that went with it |
| **Total** | **606** | |

The dated folders inside each `runs/`, so that a citation such as `corpus/objective-02/runs/2026-11-08/dev-set-v2.md` can be placed:

| `runs/` of | Dated folders (files) |
|---|---|
| `objective-02` | `2026-11-01` (11), `2026-11-03` (5), `2026-11-07` (41), `2026-11-08` (69), `2026-11-09` (20), `2026-11-10` (59), `2026-11-10-anthropic` (50), `2026-11-11` (28), `2026-11-11-listener-lookup` (3), `2026-11-12-listener-lookup` (8), `2026-11-13-alpha-anthropic` (25), `2026-11-21-d139-twenty-pages` (5) |
| `objective-04` | `2026-11-11` (13), `2026-11-13` (5), `2026-11-15` (5) |
| `objective-05` | `2026-11-09` (3), `2026-11-10` (21), `2026-11-10-anthropic` (31), `2026-11-12` (5), `2026-11-13-tag-threshold` (10), `2026-11-15-alpha-seed-check` (2), `2026-11-15-topic-lengths` (2), `2026-11-21-d139` (38) |
| `objective-06` | `2026-11-08` (6), `2026-11-09` (10), `2026-11-10` (19), `2026-11-10-anthropic` (21), `2026-11-11-anthropic` (36), `2026-11-11-anthropic-draws` (28), `2026-11-12-anthropic` (9), `2026-11-13-kmp-anthropic-gap-column` (6) |

`backend/README.md` loses its one line pointing to the demonstration script.

## How to get a file back

```powershell
# Every removed file, by name
git ls-tree -r --name-only ee5ba12 -- backend/corpus/objective-02/runs

# Read one without restoring it
git show ee5ba12:backend/docs/demonstration-script.md

# Put one file or folder back in the working tree
git restore --source ee5ba12 -- backend/corpus/objective-02/runs/2026-11-08
```

Two cautions:

- **The recovered files are the capstone's records.** Some of them, and the older runbooks in history, name the capstone's own folders and its database on port 5432. Read them; do not run them unchanged on a machine that also has the capstone's checkout (C-10).
- **`backend/docs/schema-diagram/kmp-schema-v2-update.docx` comes back as an ignored file.** It is the only one of the 606 that the root `.gitignore` now blocks, so committing it again would need `git add -f`.

## What stays, and why

- **Everything a test or a script reads.** All of `backend/scripts/`, `backend/tests/load/`, and every corpus file outside `runs/`: the documents, transcripts, manifests, question and thread sets, references, rosters and the development sets. Before the removal, every path above was searched for across `backend/`; no test and no script reads one.
- **`backend/docs/alpha-deployment.md` and `backend/docs/measurement-runbook.md`.** A platform test requires both to exist with their Waitress serve command lines (`apps/api/tests/test_request_body_bound.py`), and two more read the alpha runbook for the scheduled commands.
- **`M6-BUILD-PROMPT.md`, the `stage-4-*.md` documents, and the `.puml` and `.png` schema diagrams** (`scripts/verify_schema_diagram.py` reads the `.puml` files).
- **Benjamin's ruling:** `stage-5-clause-audit.md`, `stage-5-front-end-clauses.md`, `stage-5-item-9a.md` and `usability-findings.md` stay.
- **`backend/corpus/demo/`** keeps its two inputs, `D21_bicycle_end_of_trip_facilities.docx` and `T06_sustainability_working_group.txt`. A test reads the transcript.

## Citations that now point into history

Kept files still cite removed paths, mostly as the evidence for a value or a decision. They are left as written, because they are the record of where a number came from, and each one resolves at `ee5ba12`. The list below is every kept file that names a removed path, from a search of the working tree on 2026-11-30:

- **Code comments:** `backend/apps/core/constants.py`, `backend/apps/core/tests/test_constants.py`, `backend/apps/ai/attempt_log.py`, `backend/apps/retrieval/tests/test_pipeline.py` and `backend/tests/load/nfr08_query_p90.js`.
- **Documents:** `backend/README.md` (the alpha's database build), `backend/tests/load/README.md`, `backend/M6-BUILD-PROMPT.md`, `backend/docs/ai-provider.md`, `backend/docs/stage-5-clause-audit.md`, `backend/docs/decisions.md`, `backend/docs/alpha-deployment.md` and `backend/docs/measurement-runbook.md`.
- **Corpus inputs, in their own notes:** in `backend/corpus/objective-02/`, `README.txt`, `dev-set.json`, `dev-set-v2.json` and `dev-threads.json`; in `backend/corpus/objective-06/`, `queries.json`, `screening-pool.json` and `screening-pool-2.json`.
- **Scripts, in their usage text:** `classification_dev_sweep.py`, `exclusion_dev_check.py`, `grouping_dev_sweep.py`, `ingest_objective02.py`, `objective04_run.py`, `objective05_verify.py`, `objective06_verify.py` and `seed_objective06_queries.py`, all in `backend/scripts/`. These name a `runs/<date>` folder as where a run writes its output. The two verify scripts also read a record that an earlier step of the same run wrote there (`--classify-record`, `--seed`). None reads a removed file.

One test builds a path inside a removed folder without naming it in text: `backend/apps/ai/tests/test_measurement_scripts.py` joins `corpus`, `objective-02`, `runs` and a folder it never creates, to check that a snapshot is refused there. It needs nothing that was removed.

**Two passages need a removed file to be followed, not only to be checked.** Both describe building a database through the scripts that the capstone kept beside one run's output, in `backend/corpus/objective-02/runs/2026-11-13-alpha-anthropic/`:

- `backend/docs/alpha-deployment.md`, "Building the database (once)": that folder's `README.md` and its `run_ingestion_with_accounts.py`.
- `backend/docs/measurement-runbook.md`, "A database for another provider (D-131)", step 3: "that folder's two scripts", and its README for the order.

Anyone following either passage has to recover that folder from `ee5ba12` first, and the first caution above applies to what comes back.

The `runs/` folders are not ignored. The measurement scripts still take a `runs/<date>` folder as their output, and a new run would create one.

## The root `.gitignore`

Changed in the same ticket, because the platform brought binary documents into a repository that had blocked them outright:

- `*.pdf`, `*.doc` and `*.docx` stay blocked everywhere, and `*.xlsx` and `*.xls` are added (Benjamin's ruling), so that a real resume, cover letter or tracker cannot be committed by accident.
- The platform's synthetic fixtures and corpus inputs are allowed by extension (`.pdf`, `.docx`, `.xlsx`), in five folders only and not in folders under them: `backend/apps/ingestion/tests/fixtures/`, `backend/corpus/objective-02/documents/`, `backend/corpus/objective-02/invalid/`, `backend/corpus/objective-05/dev-documents/` and `backend/corpus/demo/`. `.doc` and `.xls` stay blocked there too.
- Database dumps and backups are ignored: `*.sql`, `*.sql.gz`, `*.dump`, `*.pgdump`, `*.backup`, `*.bak`, `backups/`, `dumps/`.
- `backend/.gitignore` is unchanged. A platform test asserts its literal `outbox/` line.

Checked on 2026-11-30: `git ls-files -ci --exclude-standard` prints nothing, so no tracked file is ignored, and `git check-ignore` probes show one allowed and one blocked path of each kind behaving as described.
