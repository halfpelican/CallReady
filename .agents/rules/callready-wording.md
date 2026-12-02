---
trigger: model_decision
description: "Apply when changing navigation, page titles, headings, labels or any user-visible text in the front end, or when renaming the product from the Organisational Knowledge Platform to CallReady."
---

# Changing the wording to CallReady's

CR-08 says the navigation and wording change from the capstone's to CallReady's. The spec does not list the new words, so they are Benjamin's to approve.

## Get the table approved before any edit

Show Benjamin one table and wait for his OK:

| Where | Now | Proposed | File and line | Tests that assert it |
|---|---|---|---|---|

Cover the product name, every navigation label, every page title and main heading, and the home page's text. List the tests that will need their expected text updated. Change nothing until he approves the table, and then change only what is in it.

## Starting point: what each platform feature is for in CallReady

From `docs/SPEC.md` section 2. Use it to propose words; it is not the approved table.

| Platform feature | What CallReady uses it for |
|---|---|
| Documents | Job ads, resume versions and cover letters, saved at the moment of applying |
| Meetings | Calls and interviews: notes, who called, summary, next steps |
| Ask | Answers and interview preparation grounded in the user's own ads, resume and call notes |
| Search | Finding anything across applications |
| Tags | Employer, role type, document kind |
| Dashboard | Pipeline analytics |
| Knowledge-gap log | Questions the material could not answer, that is, what to prepare |

The product name is **CallReady**. Applications get their own navigation entry.

## Limits

- **Labels only.** Do not rename routes, URL paths, files, components, API fields or code identifiers. If you think a path should change, put it in the table as a question.
- **Do not rename the knowledge-gap log.** That is backlog item P-11. You may propose it in the table, marked P-11, and leave it unless Benjamin approves it.
- **Knowledge map, role management, tags and the component sheet:** propose, do not assume. The spec gives the knowledge map no CallReady use; ask what to do with it rather than hiding it.
- **Fixed messages stay.** The session and lockout messages and anything a server test compares against keep their text. The no-answer message was reworded by Benjamin in S7-1e (C-17); do not change it again.
- **No panel wording.** Follow `.agents/rules/hiring-panel-boundary.md`: shared pages describe the material, not who owns it.

## Voice

- Australian English: organise, summarise, licence (noun).
- Plain and short. Sentence case for headings and buttons. No exclamation marks and no marketing copy.
- Say what a thing is, the same way everywhere: one word per concept, held in `TEXT` in `src/constants.js`.
- The status names are fixed by the server and are shown exactly: Draft, Applied, Contacted, Interview, Offer, Rejected, Withdrawn, Closed.
