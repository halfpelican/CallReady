# Proposed small edits: `.agents/rules/` and one backlog line

Five sentences that would be wrong once Gemini holds the orchestrator's seat. Each gives the text as it stands and the text proposed. Nothing here has been applied.

---

## 1. `.agents/rules/frontend-testing.md`, the baseline line

**Now:**

> - Baseline before your work: **1265 tests passing in 67 files**. The count goes up as you add tests. If it goes down, explain exactly which tests went and why.

**Proposed:**

> - Baseline at commit `9aaa1ff` (7 December 2026): **1410 tests passing in 72 files**. The count goes up as you add tests. If it goes down, explain exactly which tests went and why.

Basis: 1410 in 72 files was measured at `4e3f851`, and no file under `backend/frontend/` changed between that commit and `9aaa1ff`.

## 2. `.agents/rules/frontend-testing.md`, the last paragraph

**Now:**

> The server suite (`pytest`) also reads some front-end files. You do not run it. List every file you changed so the Claude Code side can run it before the commit.

**Proposed:**

> The server suite (`pytest`) also reads some front-end files. The front-end builder does not run it. List every file you changed so the orchestrator can run it before the commit.

## 3. `.agents/rules/frontend-conventions.md`, the last sentence of the paragraph on server-owned values

**Now:**

> You do not edit that test; the Claude Code side does.

**Proposed:**

> The front-end builder does not edit that test; `test-engineer` does.

## 4. `.agents/rules/applications-api.md`, the paragraph on the snapshot section

**Now:**

> The contract's snapshot section and the C-14 and C-15 notes belong to tickets S2-3, S2-3b and S2-3c, which are committed and merged into your branch. Do not start slice S7-1d before Benjamin says so. Then read the section and the notes fresh.

**Proposed:**

> The contract's snapshot section and the C-14 and C-15 notes belong to tickets S2-3, S2-3b and S2-3c, which are committed on `main`. Slice S7-1d, which uses them, is committed too. Read the section and the notes fresh before changing anything that calls those routes.

## 5. `docs/BACKLOG.md`, the end of the S7-1g line

**Now:**

> Front-end tests. Built by Gemini, after S3-3 and before S3-4c

**Proposed:**

> Front-end tests. Built by `react-frontend`, after S3-3 and before S3-4c
