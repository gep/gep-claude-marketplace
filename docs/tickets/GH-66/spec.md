# GH-66: CLAUDE.md never exceeds 200 lines

## Goal

No `CLAUDE.md` that the workflow commits, pushes or merges has more than 200 lines (`len(text.splitlines())`). No ticket, plan, PR feedback, review finding, retrospective, CLAUDE.md review, flag or developer instruction inside a run changes this. The limit is a class constant, not a setting.

## Context

- A `CLAUDE.md` is loaded into every session, and several parts of the workflow can add to it. Today the only guard is per review growth: `ClaudeMdCheck` (`plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/claude_md_check.py`, `BUDGET = 40`, problem `over-budget`). Nothing limits the total length.
- `maint.py check-claude-md` is in `scripts/gated_dev/maint/maint_cli.py`. Review targets are resolved by `claude_md_targets.py` and can be replaced by the `claudeMd.files` setting. Protected text (keep markers, `(binding)` sections) is handled by `protected_text.py`.
- `skills/claude-md-review/SKILL.md` section 7 runs the check, gives the steward one `FEEDBACK:` pass, then delivers report only after restoring the targets, and requires the check to say `ok` after the restore.
- `skills/ticket/SKILL.md` pushes or merges in sections 9a (step 3), 9b (step 8) and 9e (step 5); 9e can also create a merge result that differs from the branch.
- The root `CLAUDE.md` of this repository has 96 lines. CI is `.github/workflows/test.yml`.
- Source: `TICKET_DIR/ticket.md` (GitHub issue 66).

## In scope

1. A shared limit class (one class per file, for example `ClaudeMdLimit` in `scripts/gated_dev/maint/claude_md_limit.py`) that lists every `CLAUDE.md` over 200 lines in a working tree or in a commit.
2. `maint.py check-claude-md`: a new problem `over-limit` with detail `<n> lines, limit 200`, independent of `--budget`.
3. A new subcommand `maint.py check-claude-md-limit [--ref REF]` for the ticket pipeline and CI-like use.
4. CLAUDE.md review (`agents/claude-md-steward.md`, `skills/claude-md-review/SKILL.md`): the limit is binding; an over-limit target is trimmed before anything is added; the report-only fallback still completes when protected text makes trimming impossible.
5. Ticket pipeline (`skills/ticket/SKILL.md`): the limit check before every push and before the auto-merge commit is pushed, including `--address-review` rounds, with a dev fix round and a stop when it cannot be fixed.
6. Agent instructions: `ticket-reviewer` reports an over-limit `CLAUDE.md` as a blocking (`## Critical`) finding; `ticket-planner` and the three `ticket-dev-*` agents state the rule; `ticket-retrospective` states in its notes section that the review applies notes only within the limit, and still never edits `CLAUDE.md`.
7. This repository: a `(binding)` section with the rule in the root `CLAUDE.md`, and a CI step that fails on an over-limit `CLAUDE.md`.
8. Docs: plugin `README.md`, `references/maintenance.md` (problem kind, subcommand, report-only behaviour), `references/pipeline-spec.md`.
9. Tests, and version bumps as the root `CLAUDE.md` requires (plugin `version` and description in `plugin.json` and the catalog entry, `metadata.version` in `marketplace.json`).

## Out of scope

- Limits on any other file; the guidance files keep their 80-line / 6000-character limit.
- A character or token limit.
- Changes to the `--budget` per-review growth limit.
- Any config key, CLI flag or environment variable for the limit.
- Rewriting history to remove an over-limit intermediate commit.
- A deterministic check for overflow moved into an `@import`ed file or another doc (this is an instruction to the agents).
- Merges a person makes outside the workflow (for example merging a PR on the hosting site).
- Changes to `destructive-guard`.

## Acceptance criteria

All commands run from the repository root. Tests live in `plugins/gated-dev-simple-workflow/tests/` and pass with `uv run pytest plugins/gated-dev-simple-workflow`; `uv run ruff check .` is clean.

Limit class

- AC1. A `CLAUDE.md` of 200 lines is not listed; one of 201 lines is listed with its repo-relative path and line count. This holds at the root, in a subdirectory and at `.claude/CLAUDE.md`, in working-tree mode and in commit mode. `CLAUDE.local.md` and other file names are never listed.
- AC2. The result does not depend on `claudeMd.files`, `claudeMd.enabled` or any other setting.
- AC3. A test asserts that the limit constant is 200 and that `templates/config.json` has no key for it.

`check-claude-md`

- AC4. A target with 201 lines whose growth is within `--budget` gives `outcome: rejected`, exit 1, and a problem `{file, reason: "over-limit", detail: "201 lines, limit 200"}`; 200 lines give no such problem. A larger `--budget` does not remove it.
- AC5. A target with 230 lines at `BASE_COMMIT` that is left unchanged or grows is rejected with `over-limit`; trimmed to 200 or fewer it passes. `over-budget` behaves as before.

New subcommand

- AC6. `maint.py check-claude-md-limit` exits 0 when every `CLAUDE.md` of the working tree is within the limit, and exit 1 with one line per over-limit file otherwise. With `--ref REF` it checks that commit instead of the working tree.
- AC7. A usage error exits 2, an unresolvable `--ref` or git failure exits 1; the command writes nothing. `--budget` and other inapplicable options are usage errors.

CLAUDE.md review

- AC8. `agents/claude-md-steward.md` says: never end above 200; a target over 200 at `BASE_COMMIT` is first condensed to 200 or fewer (non-protected text only, evidence: the limit) before anything is added; no overflow goes into another always-loaded file; what does not fit goes under `## Proposed, not applied` or into a linked doc that the steward proposes. A test asserts this text.
- AC9. When protected text alone keeps a target over 200, the review ends in a report-only delivery (not a failure), no target is changed, and the report names the file and says the developer has to resolve it by hand. The skill text defines how the check after the restore accepts the remaining `over-limit` problems of unchanged targets, and only those. A test covers it.

Ticket pipeline

- AC10. `skills/ticket/SKILL.md` runs the limit check before every `git push` of the ticket branch (9a, 9b, and any path that falls back from 9e to a PR) and, in 9e, on the merge result before its push, so that a base change or a conflict resolution cannot push an over-limit file. This holds with and without `--auto-approve` / `--auto-merge` and in every mode, including `light`. A test asserts the text.
- AC11. Over the limit, the skill spawns the dev agent for a fix round (`fix-review`, or `fix-pr` in 9b), re-runs verification and the check, and if it still fails stops with a message naming each file and its line count, asks the developer, and offers no option that pushes or merges it. A non-zero exit of the check for any reason blocks the push.
- AC12. The reviewer instructions list any `CLAUDE.md` over 200 lines as a `## Critical` finding; the planner and all three dev agent files state the limit and the rule against moving overflow into another always-loaded file. The retrospective agent states that the review applies its notes only within the limit. Tests assert these texts.

This repository and docs

- AC13. The root `CLAUDE.md` has a heading containing `(binding)` whose section states the rule, and the file stays at most 200 lines.
- AC14. `.github/workflows/test.yml` has a step, on `push` and `pull_request`, that fails when any tracked `CLAUDE.md` is over 200 lines.
- AC15. README, `references/maintenance.md` and `references/pipeline-spec.md` describe the limit, the `over-limit` problem, the subcommand with its exit codes and the check before push or merge.
- AC16. `plugin.json` and the catalog entry carry the same new version and description and `metadata.version` is bumped (`claude plugin validate .` passes), following the version rule in the root `CLAUDE.md` at the time of implementation (issue 65).

## Assumptions

- "Every commit" is enforced at the tip of what is pushed or merged: the dev instructions require each commit to respect the limit, but an earlier over-limit commit that a later one fixes does not block, since history is never rewritten.
- The pipeline check covers every `CLAUDE.md` of the branch, not only those the ticket changed. A file that was already over the limit on the base branch is therefore trimmed in the fix round, or the run stops.
- The limit covers every tracked file named `CLAUDE.md` (plus untracked, non-ignored ones in working-tree mode), including ones under `ticketsDir` or `workflowDir` and ones `claudeMd.files` leaves out, so that no setting narrows it. `over-limit` in `check-claude-md` is reported for targets named `CLAUDE.md`; other files listed in `claudeMd.files` are not limited.
- A `CLAUDE.md` that is a symlink to a file in the repository is measured by the content it points to.
- Maintenance deliveries that do not edit a `CLAUDE.md` (a report-only CLAUDE.md review, a retrospective) are not blocked by a file already over the limit on the base branch.
- The pipeline gets one limit fix round per push or merge attempt, separate from the review round count.
- Protected text binds the fix rounds too: an agent never edits a keep block or `(binding)` section to get under the limit.

## Design

needed: no - the change is backend checks and agent instructions, and the ticket settles the messages and behaviour.

## Open questions

None

## Guidance applied

None
