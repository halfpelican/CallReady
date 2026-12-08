---
trigger: model_decision
description: "Apply when writing, changing or running front-end tests in backend/frontend, and before reporting any front-end work as done. Holds the test rules, the baseline counts and the definition of done."
---

# Front-end tests and the definition of done

Paths are relative to `backend/frontend/`.

## The suite

- Vitest, Testing Library and jsdom. Test files are `tests/**/*.test.{js,jsx}`.
- Baseline at commit `9aaa1ff` (7 December 2026): **1410 tests passing in 72 files**. The count goes up as you add tests. If it goes down, explain exactly which tests went and why.
- Mock the server at `fetch` through `tests/fakeApi.js`. `tests/setup.js` fails any test that reaches the network; never loosen it.
- A request a page makes that nothing answers fails the test. Declare every request a page makes.

## Rules

- A clause only the interface can satisfy (what a screen shows, withholds or offers) gets a front-end test in the same slice as the screen. Hand-testing does not stand in for it.
- Test the happy path and at least one failure path for every screen.
- Query by role and accessible name, as the existing tests do, not by class name or test id.
- When a test fails because wording changed on purpose, update the expected text in that test. Never delete, skip or weaken a test to get a pass, and never change an assertion you do not understand: ask.
- Test data is synthetic and obviously fake. Use the made-up names and the phone number `0491 570 156` that the API contract's own examples use. Never a real person, employer contact or number.

## Tests that every new route or component must satisfy

Several tests walk the whole application. A new page fails them until it is added:

- `tests/routeWalk.jsx` lists a case, as each role, for every path in the route table of `src/App.jsx`, with the requests that page makes. `tests/askNavLink.test.jsx` and `tests/headerSearchField.test.jsx` run that walk.
- `tests/tabOrder.test.jsx`, `tests/focusStyles.test.jsx`, `tests/textEquivalents.test.jsx` and `tests/contrast.test.js` hold the accessibility rules.
- `tests/stylesheets.test.js` and `tests/componentSheetTokens.test.jsx` hold the styling rules.
- `tests/productionBuild.test.js` builds the app in memory.

Read the header comment of each before adding a route, a stylesheet or a shared component.

## Definition of done for a slice

All of these, not most:

1. The screen does what the plan and the API contract say, including loading, empty, error and not-found states and each refusal the contract lists.
2. It works at narrow widths and by keyboard alone.
3. Its interface clauses have tests, added in this slice.
4. `npm run lint`, `npm run build` and `npm test` all pass, run one at a time, and your report quotes their last lines.
5. No file outside `backend/frontend/` was changed.

The server suite (`pytest`) also reads some front-end files. The front-end builder does not run it. List every file you changed so the orchestrator can run it before the commit.
