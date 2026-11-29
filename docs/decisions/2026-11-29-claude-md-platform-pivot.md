# The CLAUDE.md files and the agents after the platform pivot (S1-7)

Date: 2026-11-29
Decided by: Benjamin
Applied by: the orchestrator, from `docs/CLAUDE-CHANGES.md`
Affects: the root `CLAUDE.md`, `backend/CLAUDE.md`, `.claude/agents/`

## What was applied

1. **Root `CLAUDE.md`.** Rewritten as `docs/CLAUDE-CHANGES.md` section 1 sets out: the opening paragraph, the layout, the pointer to the platform's commands, the rule to read `backend/CLAUDE.md` first, the eight-agent table, the review step, the parallel-work rule, the hard rules, and the backend and Android conventions.
2. **`backend/CLAUDE.md`.** One banner under the title. Nothing else in the file changed: every invariant, tuned constant, migration rule and provider rule is as it was.
3. **Agents.** The six platform agents moved from `backend/.claude/agents/` to the root `.claude/agents/`. Each now has `model: claude-opus-5-5` and `effort: xhigh`, reads `backend/CLAUDE.md` and the root `CLAUDE.md`, gives its paths from the repository root, and says that new work is scoped by the `CR-nn` requirements. Every existing rule and FR reference was kept. `backend-builder` and `reviewer` were deleted.
4. **Decision notes** C-01 to C-09, one file each in this folder.

## Three things beyond `docs/CLAUDE-CHANGES.md`, each decided by Benjamin on 2026-11-29

1. **The orchestrator may commit.** The platform agents' definitions of done said "committed with the FR ID", which conflicted with the rule that subagents do not run git commands that change state. The agent files now say the orchestrator commits, and the root `CLAUDE.md` says the same. Benjamin pushes. Recorded in C-09.
2. **`rag-pipeline` names the right default provider.** Its file said FastFlowLM was the default. It now says `anthropic` is the default since D-122 and FLM is the offline alternative, which is what `backend/CLAUDE.md` section 4 says.
3. **"Things to verify" names the current providers.** The root file said Gemini model names and quotas. It now says Anthropic and Voyage, and hosting options and prices.

## Left as it is

- `backend/CLAUDE.md` section 9 still says six subagents live in `.claude/agents/`. The banner above it says they live at the root. The section was not edited because the instruction was to change nothing but the banner.
- `backend/README.md` is unchanged. S1-9 removes its one pointer to a document that ticket removes.
