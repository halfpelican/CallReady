# Demo data: format and conventions chosen in S1-5

Date: 2026-11-29
Decided by: the S1-5 builder, accepted by the reviewer. Benjamin to confirm the prep-card story shape (see below).
Affects: `demo-data/`, the Android demo loader, and any later ticket that defines the prep-card response or reads the demo files

## What was chosen

1. **One source, outside the app.** The demo set lives in `demo-data/` at the repository root. The Android build copies its `.json` and `.txt` files into the app's assets for every build variant; no second copy is committed under `android/`. The README in that folder is not bundled.
2. **One index file.** `demo-data/demo-set.json` lists the applications, with contacts, phone numbers, snapshot, prep card, match score and call logs nested under each one. A demo call log or contact therefore cannot exist without an application, which matters because only Application carries `isDemo`.
3. **Relative dates.** A calendar date is `{"day": N}` and a moment is `{"day": N, "time": "HH:mm"}`, relative to the day the set is loaded. The loader resolves them against an injected clock. Every moment in the set is at least a day in the past.
4. **Prep-card story shape.** The v0.1 spec did not say what a story contains. The demo cards use `{requirement, example, star: {situation, task, action, result}}`. Whichever ticket defines the real prep-card schema must either match this shape or update the two demo cards in the same change. Under the v0.2 plan that is the prep-card operation on the provider interface.
5. **Marker values.** Demo prep cards and match scores carry `demo-handwritten` as their model or method, so they can never be mistaken for generated output. The three demo match scores are placeholders, not ground truth for any scorer evaluation.
6. **Naming rule, enforced by a test.** Every employer and organisation starts with "Example ". Every person has the surname Example, Sample, Demo, Placeholder or Mockup, or is a "... Team". The persona is "Jordan Sample".
7. **Phone numbers.** Only numbers ACMA reserves for fiction, all held in one allow-list in the Android test sources and checked against libphonenumber by the canary test. Two specific landlines were added from inside the reserved (03) 7010 and (02) 5550 blocks. No 1300 numbers.
8. **Guard test.** A test scans every file in `demo-data/`, including the README. It fails on any phone-like digit run outside the allow-list, any email not at `example.com`, any URL or bare domain other than `example.com` or `example.org`, and any non-ASCII character. Snapshot file paths stay null until the ticket that copies files into app storage.

## Still open

- ACMA list: checked. Benjamin read the ACMA page (https://www.acma.gov.au/phone-numbers-use-tv-shows-films-and-creative-works) in a browser on 2026-11-29, before the S1-5 commit, and reported "I checked the ACMA, blocks checked." Automated fetches of that page had timed out for the researcher and the reviewer, so until then the list was known only through search excerpts. The numbers the demo set uses are the mobiles 0491 570 006, 156, 157, 158 and 313 and landlines inside the (02) 5550 and (03) 7010 blocks.
- Demo resume: confirmed fictional. The S1-5 review asked Benjamin to check that the persona's resume and call notes do not echo his own history; he confirmed on 2026-11-29 that the demo resume is fictional.
- Comments in the demo loader and `demo-data/README.md` name v0.1 ticket numbers for later work (demo switch, snapshot file copy, scorer notebook). They need renumbering when the v0.2 backlog is adopted.
- The live-application count includes demo applications. The ticket that builds demo mode on the phone must decide what that means for the caller alert on real calls.
