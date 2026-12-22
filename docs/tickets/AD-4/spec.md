# AD-4: Config proposals from the retrospective

## Goal

Let the retrospective propose changes to the project settings that decide cost and safety, commit those proposals to the repository, and let each clone accept or decline them into its local config. Nothing is applied without the developer's answer.

## Context

All paths are under `plugins/gated-dev-simple-workflow/`.

- Only guidance prose adapts today. `skills/ticket-retro/SKILL.md` and `agents/ticket-retrospective.md` run the retrospective: it writes a report with a fixed list of sections, is checked by `guidance.py check --retro` (`scripts/gated_dev/guidance/retro_check.py`, which rejects any path outside the guidance files, the report and `maint/log.json`), retries once with `CHECK_OUTPUT`, then asks "Deliver the report only" or "Abort".
- The retrospective is delivered by a merge commit (`retro.autoApply: true`, the default, so no person reviews it) or by a PR.
- The config `.claude/gated-dev-simple-workflow/config.json` is local and git-ignored (`scripts/gated_dev/launch/ticket_project.py`, `skills/ticket/references/config.md`). Per-clone state lives in the git common dir (`scripts/gated_dev/git_common_dir.py`).
- `scripts/launch.py` (`launch_cli.py`) is non-interactive today. `/ticket` and `/ticket-flow` already run a side check at their start (the CLAUDE.md review check).
- `setupCommand` and `formatCommand` are shell commands that the pipeline runs.

## In scope

- A `## Config proposals` section in the retrospective report: per proposal `key`, `current`, `proposed`, `evidence` (ticket keys) and `reason`; "None" when there are none.
- The committed file `<workflowDir>/config-proposals.json`, written in the retrospective session, holding the same proposals.
- A deterministic check of that file as part of the retrospective check, with the same fallback as guidance problems.
- Allowed keys, exactly these seven: the lists `modeRules`, `riskPaths`, `design.rules`, `design.paths` and the scalars `devTier`, `setupCommand`, `formatCommand`. `setupCommand` and `formatCommand` are shown verbatim before they can be accepted.
- `launch.py --apply-proposals [--dry-run]`, reading the proposals from `origin/<base>`.
- A question at the start of `/ticket` and `/ticket-flow` when unanswered proposals exist.
- A per-clone record of the answers (accepted or declined).
- Tests, README, `skills/ticket/references/*.md`, the skills, the retrospective agent and CLAUDE.md kept in sync.

## Out of scope

- Applying anything without the developer's answer.
- A shared committed config.
- Proposals for `models.*`, `mode`, `modes`, `autoMerge`, `autoApprovePlan`, `design.autoApprove`, `autoResolveConflicts`, `retro.autoApply`, `tracker`, or any key not in the allowed list.
- Lowering a mode, or removing an entry of any list setting.
- Changing any semver version by hand (see Assumptions).

## Acceptance criteria

Checked by tests run with `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` unless another command is named.

Proposals and check

1. The retrospective agent's report section list contains `## Config proposals`, with the five fields and the two-ticket evidence rule; a text test asserts it.
2. A valid proposal file (allowed keys, valid values, at least two distinct keys of the corpus per proposal) passes `guidance.py check --retro` (exit 0), and `<workflowDir>/config-proposals.json` is not reported as a path outside the allowed set.
3. The check exits 1 with one JSON problem line for each of: one evidence ticket (also the same key twice); an evidence key not in the corpus; an unknown key; each forbidden key named in the ticket; an invalid value (for example a `devTier` other than `auto`, `godzilla`, `workhorse`, `pawn`, a non-string list entry, an empty command, a command with a line break or another control character); a list proposal that drops an entry of its `current`; a missing `reason`; a file that is not valid JSON.
4. When the check fails, the session behaves as for guidance problems: one agent retry with `CHECK_OUTPUT`, then "Deliver the report only" or "Abort". "Deliver the report only" leaves the proposals file out of the commit. The skill text test asserts this.
5. The proposals file is part of the retrospective commit (merge or PR) when it changed. A dry run shows the proposed change and writes nothing in the repository.
6. A later retrospective keeps earlier proposals in the file, so a clone that fetches late still sees them.

Applying

7. After an accepted answer, the local config holds the change: a list key gains the missing entries and keeps every existing one (with `riskPaths` unset, the default globs stay); a scalar key holds the proposed value; all other keys are unchanged; the file still passes `launch.py --ensure-config`.
8. A declined proposal leaves the config unchanged. Neither an accepted nor a declined proposal is offered again, from the main checkout or any worktree of the clone. A dismissed or unanswered question records nothing.
9. `launch.py --apply-proposals --dry-run` lists the unanswered proposals with key, local current value, proposed value (commands in full, unshortened), evidence and reason, and writes neither the config nor the answer record.
10. Without `--dry-run`, the command changes the config only on an explicit answer; with no answer available (no terminal, no answer arguments) it writes nothing.
11. Proposals are validated again when read for applying: a forbidden, unknown or invalid entry in the committed file is never offered or written, and is reported in one line.
12. In a second clone that never ran the retrospective, after `git fetch`, `--apply-proposals --dry-run` lists the proposals, also when its checked-out branch does not contain the file.
13. A proposal whose change the local config already holds is not asked.

Prompt

14. `/ticket` (new run) and `/ticket-flow` (real start) text: when unanswered proposals exist, a multi-select question lists each with key, proposed value (commands verbatim), evidence and reason, before the mode of any ticket is decided. Selected means accepted, unselected means declined. Text tests assert this.
15. An `--auto-approve` run asks nothing about proposals, prints one line naming the pending count and the command, and records no answer.
16. No unanswered proposals, no proposals file, or a failure of the check for proposals: the run continues with at most one line, never stops.

Repository

17. `claude plugin validate .` and `uv run ruff check .` succeed; the one-class-per-file and no-named-MCP tests pass; README and `config.md` describe the command, the file and the allowed keys.

## Assumptions

- The ticket asks to bump the plugin version by hand; CLAUDE.md "Versions (binding)" forbids it and the release workflow does it. No version is changed; the PR title uses the `feat` prefix.
- Evidence follows the guidance rule: at least two distinct keys of the retrospective's corpus.
- List proposals are additive only. This is what "never removing an entry of `riskPaths`" means, applied to `modeRules`, `design.rules` and `design.paths` too.
- A `modeRules` or `design.rules` sentence with forbidden wording (lowering a mode, skipping a stage or a stop) is rejected by the check, in the way guidance rules are.
- There is no config key for a tier sentence. A repeated tier promotion becomes a `devTier` or `modeRules` proposal; no new key is added.
- The retrospective reads the main checkout's config to fill `current`.
- A proposal is identified by its key and proposed value, so the same change proposed again is not asked again. An answer applies only to the value that was shown.
- The file holds at most one proposal per scalar key: a newer one replaces the older. Proposals for list keys accumulate.
- `launch.py --apply-proposals` asks per proposal on a terminal; the skills pass the developer's answers as command arguments after their own question; with neither it only lists.
- A run with `autoApprovePlan: true` from the config counts as an `--auto-approve` run and skips the question; the command, and `/ticket-flow` without auto-approval, still offer the proposals.
- The question tool takes at most four options per question: more than four proposals are split into further questions of up to four, and a single proposal is asked as accept or decline.
- The answer record is in the git common dir, shared by all worktrees of a clone and never committed.
- The question appears for new runs only, not for `--resume`, `--status`, `--address-review` or `--dry-run`.

## Design

needed: no - a text question whose content and form the ticket already settles.

## Open questions

None

## Guidance applied

None
