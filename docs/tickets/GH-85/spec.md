## Goal

While a ticket's PR is open, the watcher also detects merge conflicts with the PR's base branch. The session then wakes, resolves them with a merge commit on the ticket branch, verifies, pushes with a plain push and goes back to watching. This is on by default.

## Context

- `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/pr_watcher.py`: `PrWatcher.watch` ends with `feedback`, `merged`, `closed` or `error`. It runs only `gh` and writes only the `watch` field of `state.json`.
- `watch/pr_client.py`: `PrClient.fetch_pr` reads `state,mergedAt,createdAt,reviews,comments`; mergeability is not read.
- `watch/watch_pr_cli.py`: `WatchPrCli.EXIT` maps each outcome to an exit code. Outcomes other than `error` and `usage` exit 0.
- `skills/ticket/SKILL.md`: 9c handles the watcher outcomes; 9b addresses feedback; 9e step 3 has the conflict resolution rules, used only with auto-merge and `autoResolveConflicts` (default `false`); section 9 step 2 is the working tree check on resume.
- `skills/ticket/references/config.md`, `references/pipeline-spec.md` (3, 5, 5a, 7), `templates/config.json`, `README.md` of the plugin and `CLAUDE.md` describe the behaviour. `scripts/gated_dev/launch/config_fill.py` adds keys an existing config lacks from the template.

## In scope

Watcher:

- New outcome `conflict` (exit code 0) when the open PR's mergeability is `CONFLICTING`. `UNKNOWN`, `MERGEABLE` or a missing value is not a conflict; polling continues.
- Order in one poll: `merged`, `closed`, `conflict`, `feedback`.
- A conflict is reported once per base head (the commit at the tip of the PR's base branch). The record survives a restart of the watcher. A base head already handled does not stop `feedback`, `merged` or `closed` from being reported.

Session (a new step of section 9c, or a section 9f):

- The orchestrator resolves the conflict itself, by the rules of 9e step 3. This becomes the second exception to "never writes product code", and the SKILL.md rules that name the one exception are updated.
- Steps: check the working tree, fetch, bring the ticket branch up to date with its remote by fast-forward only (as 9b step 4), merge `origin/<baseBranch>` into the ticket branch in the worktree with a merge commit, resolve, run the `## Verification` commands of `plan.md` (minus checks skipped under H6), push the ticket branch with a plain push, return to 9c.
- The merge commit has a `Resolved conflicts:` paragraph (one line per path, how it was resolved) and the commit trailer. `state.json` and the report printed after the resolution record the paths.
- After a successful push, one PR comment starting with `<!-- gated-dev -->` names the base branch and the resolved paths.
- It asks instead when the two sides contradict each other, the resolution needs a decision on the escalation list (`pipeline-spec.md` 4 plus `escalationExtra`), or verification fails on the merged result. The merge is aborted or the unpushed merge commit dropped, a notification is sent with `hooks/notify.py`, and the question is **Take over manually** / **Retry** / **Leave the PR as it is**. `--auto-approve` does not answer it. **Leave the PR as it is** resumes the watch.
- At most `maxConflictRounds` (default 5) resolved rounds (resolution pushed) on one PR. The count survives a restart of the watcher and `--resume`. On the next conflict the session does not resolve: it notifies and asks with the same three options.
- Light mode resolves without asking, like the other modes: verification only, no review stage and no extra question.
- Resume: an interrupted resolution of the session's own (stage `done`) is aborted and started again without a question. A merge the developer has in progress, for example after **Take over manually**, is never aborted without asking.

Config and docs:

- New boolean key `resolvePrConflicts`, default `true`, in `templates/config.json`, SKILL.md section 0 and `references/config.md`. A non-boolean value is a config error. With `false` the watcher does not report conflicts and behaves as today.
- New key `maxConflictRounds`, default `5`, in `templates/config.json`, SKILL.md section 0 and `references/config.md`. Valid values: a positive integer; `null` or a missing key means 5. Anything else (`0`, a negative number, `1.5`, `"5"`, a boolean) is a config error: `launch.py --ensure-config` exits 1 with a message naming the key and leaves the file as it is, and `/ticket` reports it and stops. `0` does not turn resolution off; `resolvePrConflicts: false` does.
- H2 delivery line: for PR delivery with the key `true`, it says that PR merge conflicts are resolved without asking, up to the configured number of rounds.
- `references/config.md` explains how `resolvePrConflicts` differs from `autoResolveConflicts`, which stays unchanged.
- Updates to SKILL.md (sections 0, rules, 4 H2 line in section 6, 9, 9c), `references/config.md`, `references/pipeline-spec.md`, `templates/config.json`, the plugin README and `CLAUDE.md`.
- Tests with every behaviour change.

## Out of scope

- Updating a branch that is only behind its base with no conflict.
- Any change to `autoResolveConflicts` or to the auto-merge path (9e).
- A review stage run over a conflict resolution.
- Tracker status changes or tracker comments for a resolution.
- A new dev agent mode (`MODE=fix-conflict`).
- Changes to the `run.json` shape.
- Version changes in `plugin.json` or the catalog. The ticket asks for a bump, but `CLAUDE.md` "Versions (binding)" forbids it; the release workflow sets versions.
- Rebase, force push, resolving review threads, re-requesting review.

## Acceptance criteria

1. With a fake `gh` reporting an `OPEN`, `CONFLICTING` PR, `watch_pr.py` prints one JSON line with `"outcome": "conflict"` and exits 0.
2. With `UNKNOWN` or `MERGEABLE` mergeability the watcher does not report `conflict` and keeps polling; `UNKNOWN` followed by `CONFLICTING` reports `conflict` on the later poll.
3. With the same base head already handled, a restarted watcher does not report `conflict` again and still reports `feedback`, `merged` and `closed`; after the base head changes it reports `conflict` again.
4. A `MERGED` or `CLOSED` PR is reported as such even if marked `CONFLICTING`; a `CONFLICTING` PR with new feedback reports `conflict` first.
5. With `resolvePrConflicts: false` and a `CONFLICTING` PR, the watcher reports only `feedback`, `merged`, `closed` or `error`.
6. `templates/config.json` has `"resolvePrConflicts": true`; `launch.py --ensure-config` on a config without the key adds it with `true` and keeps an existing `false`; the config template test passes.
7. SKILL.md describes the `conflict` outcome and its steps: merge commit (never rebase), no `-X ours`/`theirs` and no `checkout --ours`/`--theirs`, no conflict marker before staging, the `Resolved conflicts:` paragraph, verification before the push, plain push, return to 9c. A text test checks this.
8. SKILL.md says that a resolution that cannot be done by the rules, or that fails verification, pushes nothing, notifies and asks with the three options, and that the same base head does not wake the session again. A text test checks this.
9. SKILL.md states that after `maxConflictRounds` resolved rounds (default 5) on one PR the next conflict is not resolved without asking (notification and the three options), that the count is kept in `state.json`, and that light mode resolves without asking like the other modes. A text test checks this.
10. SKILL.md states the resume rule, including that a developer's own merge in progress is not aborted without asking; it also states the H2 delivery line and the `<!-- gated-dev -->` PR comment. A text test checks this.
11. `references/config.md`, `references/pipeline-spec.md`, the plugin README and `CLAUDE.md` mention the `conflict` outcome or the `resolvePrConflicts` key where they describe the watch or the config; `references/config.md` also gives `maxConflictRounds` with its default and valid values.
12. `uv run pytest plugins/gated-dev-simple-workflow`, `uv run ruff check .` and `claude plugin validate .` pass, and no version value differs from `origin/main`.
13. Default: `templates/config.json` has `"maxConflictRounds": 5`; `launch.py --ensure-config` on a config without the key adds `5`; SKILL.md section 0 lists the default `5`, and a missing or `null` value means 5. Tests check the template, the added key and the text.
14. Custom value: `launch.py --ensure-config` on a config with `"maxConflictRounds": 2` exits 0 and keeps `2`; SKILL.md says the limit is the configured value, so with `2` the third conflict asks. Tests check both.
15. Invalid value: for each of `0`, `-1`, `1.5`, `"5"` and `true`, `launch.py --ensure-config` exits 1, its message names `maxConflictRounds`, and the file is unchanged. A test checks this.

## Assumptions

- The orchestrator resolves, not a dev agent. The ticket leaves this to the spec: the session already holds the plan and spec, the 9e rules are written for the orchestrator, and no new agent mode or spawn is needed.
- The ticket-branch push and the marked PR comment are covered by plan approval; approval gates still apply to every call.
- The session reads `maxConflictRounds` from the main checkout's config each time a conflict arrives, so a change applies to a run already watching.
- At the limit, **Retry** resolves that one conflict; the count is not reset, so each later conflict asks again.
- "Once per base head" includes a resolution that ended in a question, whatever the answer. **Retry** acts at once and does not rely on the watcher.
- An interrupted resolution (session closed before it ended) does not count as handled.
- How the watcher learns the config value, how the base head is read through `gh`, and the `state.json` field names are for the plan. `state.json` stays uncommitted, and the watcher still writes only the data it owns.
- The key is read from the main checkout's config when the watch starts, so `/ticket-flow` sessions get it without any flag.
- The notification command is shown by `hooks/notify.py` only as far as that script already supports it.

## Design

needed: no - a pipeline behaviour change; the outcome, question options and config key are already set by the ticket.

## Open questions

- [non-blocking] Keep `autoResolveConflicts` and `resolvePrConflicts` as two keys? Assumed yes, as the ticket proposes: a PR is still reviewed by a person before the merge, auto-merge pushes straight to the base branch.
- [non-blocking] Also update a branch that is only behind the base? Assumed no, as the ticket proposes.

## Guidance applied

None
