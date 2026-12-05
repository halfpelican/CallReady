# C-17: CallReady's wording on the server: the no-answer message and the password-reset email

Date: 2026-12-02
Decided by: Benjamin
Status: Settled
Affects: CR-08, S7-1e; `backend/apps/core/constants.py` (`NO_ANSWER_MESSAGE`, its comment and the comment above `PROVENANCE_REMOVED_MESSAGE`), `backend/apps/accounts/password_reset.py` (`PLATFORM_NAME` and its comment), `backend/apps/api/tests/test_ask.py`, `backend/apps/api/tests/test_fr02_password_reset.py`, `backend/docs/api-contract.md`; comments and docstrings only in `backend/apps/api/serializers.py`, `backend/apps/retrieval/partial_matches.py` and `backend/apps/api/tests/test_provenance_removed_turn.py`; the front end's copy of the sentence, `TEXT.noAnswerFallback` in `backend/frontend/src/constants.js`, with one added assertion in `backend/frontend/tests/callreadyWording.test.jsx` and comments only in `backend/frontend/src/components/Answer.jsx`, `backend/frontend/src/pages/Ask.jsx`, `backend/frontend/src/utils/turns.js`, `backend/frontend/src/constants.js` and `backend/frontend/tests/askReopened.test.jsx`, all changed in Gemini's worktree and committed with this ticket; `.agents/rules/callready-wording.md`, one line; D-27, its wording only

## Decision

On 2 December 2026 Benjamin approved new words for two strings the server shows users, which still carried the capstone's (ticket S7-1e, CR-08).

1. **The no-answer message.** `NO_ANSWER_MESSAGE` is now exactly:

   > This question cannot be answered from the available documents, calls and interviews.

   Until now it was "This question cannot be answered from the available knowledge base." (D-27).

2. **The password-reset email names CallReady.** `PLATFORM_NAME` is `"CallReady"`, so the subject is "Reset your CallReady password" and the body's first line is "Someone asked to reset the password of your CallReady account." The rest of the email is unchanged. The constant's comment says the email uses the web app's page title, and that title has been CallReady since S7-1a (`backend/frontend/index.html`).

## Why these words

- **The Ask page is a shared page, so the sentence describes the material and does not say whose it is.** It has no "your". `.agents/rules/hiring-panel-boundary.md`, constraint 2: shared pages describe the material, not who owns it, because a hiring-panel reader may see them one day (P-14). C-15 keeps that door open.
- **"Documents, calls and interviews" are the nouns S7-1a put in the navigation** and the page headings ("Documents", "Calls and interviews"), so the message names the material as the rest of the web app does. "Knowledge base" was the capstone's word and is not in CallReady's navigation.
- **The sentence keeps what D-27 asked of it.** It says plainly that the question cannot be answered from the available material. It offers no speculative answer, and it gives no hint that permission scoping or withheld material exists (FR-11, invariant 1). Both no-answer paths still return it, byte for byte, so it cannot tell them apart (the API contract's rule for the two paths, which follows from invariant 1).
- **The email may say "your CallReady account".** It goes only to the account's own stored address, so it is not a shared page.

## What it supersedes, and what it does not

- **D-27's wording only.** D-27 in `backend/docs/decisions.md` set the words "This question cannot be answered from the available knowledge base." This note replaces them, and nothing else in D-27, which also forbids any hint that permission scoping exists. Three rules about the message stand, each from its own source: it is fixed text defined once in `backend/apps/core/constants.py` (D-27; `backend/CLAUDE.md` section 5); it is returned identically on both no-answer paths (the API contract, from invariant 1); and the front end restates it only as a copy that `backend/frontend/tests/ask.test.jsx` holds equal to the server's (a check `backend/frontend/src/constants.js` attributes to D-61's gap 13).
- **`backend/docs/decisions.md` is left alone.** No CallReady ticket has written into it. Its only commits since the import are the import itself (S1-6) and the merge of the platform's own later work (S1-11), and it holds no C- reference. So there is no practice of a dated pointer on an inherited D- entry to follow, and D-27 reads as it did. This note is the record of the change.
- **Not a measured value.** `backend/CLAUDE.md` section 5's dated note (C-16) bars changing any value measured on the capstone corpus until it can be re-derived. `NO_ANSWER_MESSAGE` is in that table as "fixed text, defined once": it was chosen by decision (D-27), not tuned on any corpus or development set, so the note does not apply. The table does not quote the sentence and is unchanged.
- **Generation is unchanged.** Neither the sentence nor the constant appears anywhere in `backend/apps/ai/`, so no prompt carries it and the change cannot alter what the model is asked.

## Stored turns

No table stores the sentence. A conversation turn is a `QueryLog` row. Its `answer_text` is NULL on both no-answer paths (`answer_text_for` in `backend/apps/retrieval/query_log.py`), and `ConversationTurnSerializer.get_message` in `backend/apps/api/serializers.py` produces the message when the turn is read, from `answered` and the constant. A thread reopened after this change therefore shows the new sentence on its earlier no-answer turns, with no data migration. No code compares stored text with the constant.

## The front end's copy

`TEXT.noAnswerFallback` in `backend/frontend/src/constants.js` restates the sentence, for a reply or a turn that arrives without a `message`. `backend/frontend/tests/ask.test.jsx` holds it equal to the server's, which `backend/frontend/tests/fakeApi.js` reads out of `apps/core/constants.py` with a small parser (`serverText`). The parser reads a one-line `NAME = "literal"` assignment, or adjacent literals in parentheses, so the constant stays a plain one-line assignment. Gemini changes the copy in its own worktree and the orchestrator commits both in one commit, so the two suites never see the copies disagree on `main`.

## Tests

- `backend/apps/api/tests/test_ask.py::test_the_no_answer_message_is_the_contracts_words`, added, from both roles: the not-answered reply's `message` is the new sentence exactly, and `NO_ANSWER_MESSAGE` equals it. Before it, no server test held the sentence's words: every test compared with the constant, so a rewording passed them all. Those tests are unchanged.
- `backend/apps/api/tests/test_fr02_password_reset.py::test_the_answers_and_the_email_are_the_contracts_words`, from both roles: its `CONTRACT_SUBJECT` and `CONTRACT_EMAIL_TEXT` now hold "CallReady", so it pins the subject and the whole body exactly.
- `backend/frontend/tests/ask.test.jsx`, unchanged: it holds `TEXT.noAnswerFallback` equal to the server's sentence, read live from `apps/core/constants.py`, so it fails whenever the two copies differ.
- `backend/frontend/tests/callreadyWording.test.jsx`, one assertion added to the Ask page's no-answer test: with a no-answer reply carrying the server's sentence on screen, the page nowhere says "knowledge base".

## Gemini's rule

`.agents/rules/callready-wording.md` told the front-end builder that the no-answer message keeps its text. That line now says the session and lockout messages and anything a server test compares against keep their text, and that the no-answer message was reworded by Benjamin in S7-1e and is not to be changed again (amended on Benjamin's word, 2 December 2026).

## Comments corrected

Comments and docstrings on both sides said, in the present tense, what the no-answer message says, in its old words. C-16's rule is that a present-tense statement stays true, so each now restates the new sentence. Only the words that restated the sentence changed, with the lines around them re-wrapped on the server.

On the server:

- `backend/apps/core/constants.py`: the comment above `PROVENANCE_REMOVED_MESSAGE`, which quoted the old sentence's ending and, further down, paraphrased it.
- `backend/apps/api/serializers.py`: `ConversationTurnSerializer`'s docstring ("What state 3 renders") and the comment in `get_message`.
- `backend/apps/retrieval/partial_matches.py`: the module docstring's description of the message beside which no passage text is shown.
- `backend/apps/api/tests/test_provenance_removed_turn.py`: the module docstring, and the docstring of `test_a_turn_whose_cited_chunks_were_deleted_says_so_instead_of_no_answer` (about line 203), which still says the message is what the turn said before Stage 4 item 1c.

In the front end, by Gemini, with Benjamin's permission to edit comment blocks that cite D- numbers:

- `backend/frontend/src/components/Answer.jsx`: the component's docstring, on why the provenance-removed state is not given the no-answer copy.
- `backend/frontend/src/constants.js`: the comment above `TEXT.provenanceRemovedTitle`.
- `backend/frontend/src/pages/Ask.jsx`: a comment block near the top of the page, which quoted the copy.
- `backend/frontend/src/utils/turns.js`: the module docstring.
- `backend/frontend/tests/askReopened.test.jsx`: one comment in the provenance-removed test.

## Left as written

Apart from the tests that assert its absence (`backend/frontend/tests/callreadyWording.test.jsx`), this ticket's line in `docs/BACKLOG.md` and this note, "knowledge base" is still in the repository in these places:

- **Quotations of the proposal,** which keep its words: `backend/apps/retrieval/partial_matches.py`'s module docstring (FR-12's Front-End clause, about line 5); `backend/apps/retrieval/ranking.py`'s module docstring (section 7.10, about line 19); `backend/docs/api-contract.md` (FR-12, about lines 638 to 639); and in the front end `backend/frontend/src/constants.js` (FR-12, the comment above `TEXT.noAnswerTitle`) and the header of `backend/frontend/tests/partialMatches.test.jsx`.
- **The phrase used for the material in general, in the front end:** `backend/frontend/src/constants.js` (two comments on empty states), `backend/frontend/src/pages/KnowledgeMap.jsx` and `backend/frontend/tests/knowledgeMap.test.jsx`.
- **The inherited record,** `backend/docs/decisions.md`: D-27's heading and text, which give the old sentence as it was decided then, and D-33 (about line 1230), which uses the phrase for the material in general ("two copies of one file exist in the knowledge base").
- **The phrase used for the material in general, not as the message's words:** `backend/apps/retrieval/pipeline.py` (about line 83, "a legitimate question in a knowledge base"); `backend/apps/core/constants.py` (about line 640, "nothing about the knowledge base has stopped being able to answer it", in the comment corrected above); `backend/apps/api/tests/test_source_rows_fail_closed.py` (about line 818); and `backend/apps/ai/tests/test_classification_prompt.py` (about line 462) and `backend/apps/ai/tests/test_prompting.py` (about line 196), which name the vocabulary a worked example must avoid.
- **A loose description of what a wrong no-answer would tell the reader:** `backend/apps/retrieval/tests/test_ranking.py::test_the_single_best_passage_is_sent_even_when_it_alone_exceeds_the_budget` (about line 533), "the interface would say the knowledge base has nothing on the subject". It describes the material in general and does not restate the sentence.
- **The Employee role's description,** "Can view and search the knowledge base", seeded by `backend/apps/accounts/migrations/0002_seed_roles.py`. `GET /api/roles` returns it to any signed-in user, and the web app does not show it. The migration is applied and is never edited; changing the stored text would need a new data migration, which this ticket does not make.
  [5 December 2026: C-18's `applications 0004` renamed the role "Applicant" and replaced this description with "Can keep applications and add, search and ask about documents and calls" wherever it was unedited; see `2026-12-05-C-18-employee-becomes-applicant.md`. Nothing else in this note moves.]
