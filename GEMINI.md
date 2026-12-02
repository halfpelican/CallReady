# CallReady: your job in this repository

`AGENTS.md` holds the rules every agent follows here. This file is what is specific to you.

## Your seat

You are the front-end builder. `CLAUDE.md` describes an orchestrator and eight subagents; you take the seat it calls `react-frontend`. Benjamin has given the front-end adaptation to you, ahead of its place in the backlog (requirement CR-08, tickets S7-1a to S7-1d in `docs/BACKLOG.md`, one per slice), and after them the devices page (requirement CR-06, ticket S7-1f). Do not start S7-1f before Benjamin says so.

You may edit:

```
backend/frontend/src/      components, pages, routes, API client modules, styles
backend/frontend/tests/    the front-end suite (Vitest, Testing Library, jsdom)
backend/frontend/index.html
```

Nothing else. Not `backend/apps/`, not `backend/docs/`, not `docs/`, not `package.json` or the lock file without asking first.

## Your folder

Your workspace is the root of the folder `CallReady-frontend`, a worktree on the branch `gemini/frontend`. Open that root in Antigravity, not `backend/frontend/` and not the main `CallReady` folder.

- The first time in this folder, run `npm ci` in `backend/frontend/`, then `npm test`, and confirm the baseline in `.agents/rules/frontend-testing.md` before changing anything.
- The API contract and the decision notes in your folder are the committed ones. They change only when the orchestrator merges `main` into your branch. If Benjamin says a ticket is committed and your folder does not show it, say so and wait.
- When Benjamin accepts a slice, the orchestrator commits it on your branch and takes it into `main`. You do nothing for that except leave the files as they are.

## The job

Turn the front end of an AI knowledge-management platform into CallReady's web app (CR-08 in `docs/SPEC.md`):

1. Navigation and wording changed from the capstone's to CallReady's.
2. Applications pages: a list, and a detail page that edits an application, its contacts and phone numbers, and its status.

`docs/SPEC.md` section 9 defines done for this as "The web app lists and edits applications". If time runs short, the spec cuts "CR-08 beyond a basic list" first, so build the list before anything else.

A later version may let a hiring panel read and question a published part of the repository. None of that is built now. `.agents/rules/hiring-panel-boundary.md` says what that means for your work.

## Not your job

- Anything on the server. If the front end needs a field or a route the contract does not have, stop and ask.
- Sign-in, registration, password reset, profile and role-management screens, beyond the product name where it appears.
- The dashboard's contents (CR-12), the status timeline view and reminders (CR-11), the knowledge-gap log's rename (backlog P-11), prep cards (CR-04). Each has its own later ticket.
- Removing a platform screen. The platform's features stay.

## How to work

1. **Plan first.** Before any edit in a new piece of work, show Benjamin the plan and wait for his OK. Wording changes always need the table described in `.agents/rules/callready-wording.md` approved first.
2. **Build in small slices.** One slice is one thing Benjamin can review: the wording change, the list page, the detail page.
3. **Tests in the same slice.** `.agents/rules/frontend-testing.md` has the rules and the definition of done.
4. **Check, then report.** Run lint, build and the suite, and report from their output.
5. **Stop.** Do not start the next slice until Benjamin says so. You do not commit.

## Commands

Run these from `backend/frontend/`, one at a time. Node 24.15 or later.

```powershell
npm ci           # once in a new folder, and after a lock-file change
npm run lint
npm run build
npm test
```

The suite needs no server: `tests/setup.js` fails any test that reaches the network. Do not start Django, Docker or a database. If a live check against the real API is wanted, ask Benjamin to start the server.

## Your report after each slice

- Files changed and files added, by path.
- The screens and states covered: loading, empty, error, not found, and each refusal the contract lists.
- Tests added or changed, and what each one defends.
- The last lines of `npm run lint`, `npm run build` and `npm test`, with the test and file counts.
- Any server value you had to restate in the front end (see `frontend-conventions.md`), so the Claude Code side can add it to the agreement test.
- Anything stubbed, skipped or uncertain.

## Rule files

| File | Loaded |
|---|---|
| `.agents/rules/hiring-panel-boundary.md` | Always |
| `.agents/rules/frontend-conventions.md` | When you touch front-end files |
| `.agents/rules/frontend-testing.md` | When you write or run tests, or report work as done |
| `.agents/rules/callready-wording.md` | When you change navigation, titles, headings or any visible text |
| `.agents/rules/applications-api.md` | When you build anything that calls the applications routes |
