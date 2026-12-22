---
parent: AD-0
rank: 1
blockedBy: []
status: todo
---

# CLAUDE.md never exceeds 200 lines (unbreakable rule)

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/66 (not part of the AD set; run in the AD-0 flow)

## Why

A CLAUDE.md is loaded into every session. Each part of the workflow can add to it: the weekly CLAUDE.md review (`claude-md-steward`), a dev stage following a plan, a `fix-pr` round answering PR feedback, a retrospective note that the review later turns into a line, or a developer asking for "one more rule". The current guard is relative only: `check-claude-md` limits how much a target may *grow per review* (`--budget`, 40 lines net), so over a few months a file can still reach any length, and nothing outside the review checks size at all.

We want one absolute rule that nothing can override: **a CLAUDE.md never exceeds 200 lines.**

## The rule

- Every file named `CLAUDE.md` in the repository (any depth, the same set the review resolves as targets, `.claude/CLAUDE.md` included) has **at most 200 lines** (`len(text.splitlines())`) in every commit the workflow makes, pushes or merges.
- It holds no matter what asks for the change: a ticket, its plan, PR feedback, a review finding, a retrospective, the CLAUDE.md review, the `--force`/`--auto-approve`/`--auto-merge` flags, or a developer's instruction inside a run.
- It is **not configurable**: a class constant (200), no config key, no CLI flag, no environment variable. The `--budget` per-review growth limit stays as it is, on top of it.
- To make room the agent condenses or removes existing (non-protected) text; it never moves the overflow into another always-loaded file to dodge the cap (a second CLAUDE.md, an `@import`ed file). Content that does not fit goes into a normal doc the CLAUDE.md links to, or is listed as "proposed, not applied".

## What to build

1. **Deterministic check.** A shared class (one class per file, e.g. `ClaudeMdLimit` in `scripts/gated_dev/maint/claude_md_limit.py`) that, given a tree or a commit, lists every `CLAUDE.md` over 200 lines.
   - `maint.py check-claude-md` adds a problem `over-limit` (`<n> lines, limit 200`) for any target above 200 after the edit, independent of `--budget`. The steward's `FEEDBACK:` loop fixes it like any other problem.
   - A new subcommand (e.g. `maint.py check-claude-md-limit [--ref REF]`) for the ticket pipeline: exit 0 when all are within the limit, exit 1 with one line per file otherwise.
2. **CLAUDE.md review.** `claude-md-steward` treats the limit as binding: never ends above 200; if a target is already above 200 at `BASE_COMMIT`, this review trims it to 200 or below (condensing or removing non-protected text, evidence: the limit) before adding anything. If protected text (keep markers, `(binding)` sections) alone makes that impossible, the check rejects, the review delivers the report only and the report says so for the developer to resolve by hand.
3. **Ticket pipeline (`/ticket`).** The orchestrator runs the limit check on the branch before every push and before the auto-merge commit (§9e), also in `--address-review` rounds. Over the limit → the dev agent gets a fix round (`fix-review`/`fix-pr`) to bring it back; if that still fails, stop and ask the developer; never push, never merge. The reviewer lists any CLAUDE.md over 200 lines as a blocking finding. Dev agents (godzilla, workhorse, pawn) and the planner get the rule in their instructions.
4. **Retrospective.** `ticket-retrospective` still never edits CLAUDE.md; its `## Notes for the CLAUDE.md review` say that the review only applies them within the limit.
5. **This repo.** Add the rule as a `(binding)` section in the root `CLAUDE.md` (it is ~95 lines now) and a CI step that fails when any `CLAUDE.md` in this repo exceeds 200 lines.
6. **Docs.** README (behaviour of the review and the pipeline), `references/maintenance.md` (new problem kind, new subcommand), `references/pipeline-spec.md` and `skills/ticket/SKILL.md` (the check before push/merge).

## Out of scope

- Limits on other files (guidance files keep their own 80-line / 6000-character limit, unchanged).
- A character or token limit; lines only.

## Acceptance criteria

- `check-claude-md` rejects a target with 201 lines even when its growth is within `--budget`; 200 lines pass.
- A target already at 230 lines at `BASE_COMMIT` that the steward leaves at 230 (or grows) is rejected; trimmed to ≤200, it passes.
- `/ticket` never pushes or merges a branch with a `CLAUDE.md` over 200 lines, with or without `--auto-approve` / `--auto-merge`; the run stops with a clear message when a fix round cannot bring it back.
- No config key, flag or env var changes the 200; a test asserts the constant and that `templates/config.json` has no such key.
- The root `CLAUDE.md` of this repo carries the rule in a `(binding)` section, and CI fails on a `CLAUDE.md` over 200 lines.
- Tests for every new behaviour (`ClaudeMdLimit`, the new problem kind, the new subcommand, its exit codes).

## Rules

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders). Every behaviour change comes with tests. Versions follow whatever rule CLAUDE.md holds when this lands (see #65).
