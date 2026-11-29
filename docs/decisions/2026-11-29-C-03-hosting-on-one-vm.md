# C-03: v0.1 is hosted on one small cloud VM with Docker Compose

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: Proposed. Benjamin confirms it, since it sets the monthly cost
Affects: CR-07, Stage 3

## Decision

v0.1 runs on one small cloud VM with Docker Compose: Django, PostgreSQL 16 + pgvector and an HTTPS reverse proxy. It is the nearest step from the platform's existing alpha runbook (`backend/docs/alpha-deployment.md`).

## Alternative considered

Cloud Run + Cloud SQL + object storage. Kept as a later upgrade (P-12).

## What settles it

S3-1: `docs-researcher` prices this choice against the managed alternative from current official pricing, and the outcome is recorded here or in a follow-up note. Nothing is deployed and no cloud resource is created before that.

## Constraints on the build

- The alpha ran on loopback only. An internet-facing deployment is new exposure, so `security-reviewer` signs off before real data is loaded (S3-5).
- Registration is closed (C-06), HTTPS only, secrets outside the repository, and the database and uploaded files are backed up (CR-07).
- The hosted database is an `anthropic` database and stays one (C-07, D-131).
