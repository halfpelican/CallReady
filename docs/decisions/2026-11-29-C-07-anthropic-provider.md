# C-07: the AI provider is `anthropic`

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: every backend ticket that generates or embeds, Stage 3 hosting

## Decision

The provider is `anthropic`: Claude Haiku 5.5 for generation and Voyage `voyage-4` for embeddings. This is the platform's default since D-122, unchanged. The hosted database is an `anthropic` database and stays one (D-131). FLM remains available for offline development on a database of its own.

This replaces v0.1 of the spec, which named Gemini behind an `LlmProvider` interface.

## Consequences

- Job ads, resumes, cover letters and call notes are sent to Anthropic for generation and to Voyage for embedding. The README and the phone's first-run screen say so (SPEC section 8).
- Keys live in an untracked `.env` locally and in the server's environment when hosted. Never in the Android app, never in a commit.
- Changing provider means a new database, set up under the new provider and ingested again, with every tuned value re-derived (`backend/CLAUDE.md` section 4).
- Tests never call a live provider. The platform's stub and its closed-port fixture enforce that.
