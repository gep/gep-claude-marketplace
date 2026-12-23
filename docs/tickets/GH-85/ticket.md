---
parent: AD-0
rank: 9
blockedBy: []
status: todo
---

# ticket: watch the open PR for merge conflicts and resolve them (on by default)

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/85 (not part of the AD set; run in the AD-0 flow)

## Problem

After `/ticket` opens the PR, the session watches it (SKILL.md section 9c, `scripts/watch_pr.py`). The watcher ends with one of four outcomes: `feedback`, `merged`, `closed`, `error`. None of them covers a PR that can no longer be merged.

So when the base branch moves and the PR gets merge conflicts, nothing happens. The PR sits with "This branch has conflicts" until someone notices, and the session that wrote the code, and still has the plan and the spec, stays asleep. With `/ticket-flow` this is common: several tickets run side by side and each merge can put the other open PRs into conflict.

Conflicts are resolved today only on the auto-merge path (section 9e step 3, `autoResolveConflicts`, default `false`), which opens no PR at all.

## Goal

While the PR is open, the watcher also checks whether it has merge conflicts with its base branch. When it does, the session wakes, resolves them on the ticket branch and pushes, then goes back to watching. This is **on by default**.

## Scope (to be refined in the spec)

- **New watcher outcome**, for example `conflict`. `PrClient` reads the PR's mergeability with `gh` (`mergeable` / `mergeStateStatus`); `PrWatcher` reports `conflict` when the PR is `CONFLICTING`. `UNKNOWN` (GitHub still computing) is not a conflict: poll again. The outcome is reported once per base head, so a conflict the session could not resolve does not wake it in a loop.
- **Order of outcomes** in one poll: `merged` and `closed` first, then `conflict`, then `feedback` (to be confirmed in the spec; feedback rounds on a conflicted branch should start from a mergeable state).
- **Resolution in the session** (new step of section 9c, or a section 9f): fetch, merge `origin/<baseBranch>` into the ticket branch in the worktree (a merge commit, never a rebase: the rule "never force push" stays), resolve by the rules of section 9e step 3 (keep the intent of both sides, never one side wholesale, regenerate generated files and lockfiles with the project's command, no conflict markers left), run the `## Verification` commands of `plan.md` on the result, push the ticket branch, go back to 9c. The merge commit names the resolved paths (`Resolved conflicts:` paragraph), and `state.json` and the final report record them.
- **When it must ask instead:** the two sides contradict each other so that both intents cannot be kept, the resolution needs a decision on the escalation list (`references/pipeline-spec.md` §4), or verification fails on the merged result. Then: `git merge --abort` (or drop the unpushed merge), a notification, and a question (for example **Take over manually** · **Retry** · **Leave the PR as it is**). Nothing is forced.
- **Who resolves:** the orchestrator itself (as in 9e, the one exception to "never writes product code") or a dev agent in a new mode (for example `MODE=fix-conflict`). The spec decides; the dev agent keeps the orchestrator's rule intact but costs a spawn.
- **Config:** a new boolean key in `.claude/gated-dev-simple-workflow/config.json`, **default `true`**, for example `resolvePrConflicts`. `false`: the watcher does not report conflicts and the behaviour is as today. Existing config files get the key with its default on the next run (`launch.py --ensure-config`); shown at H2 in the delivery line; `/ticket-flow` sessions inherit it. Plan approval already authorises pushing the ticket branch, so this needs no new approval.
- **Tracker:** no status change (the issue stays In Review). A PR comment marked `<!-- gated-dev -->` saying that conflicts with `<baseBranch>` were resolved, with the paths, is optional (spec).
- **Resume:** `/ticket <KEY> --resume` with an interrupted resolution (a `MERGE_HEAD` on the ticket branch in stage `done`) aborts it and starts again, like the 9e case in section 9 step 2.
- Update SKILL.md (sections 0, 4 H2, 9, 9c), `references/config.md`, `references/pipeline-spec.md`, `templates/config.json`, the README and CLAUDE.md; tests for `PrClient`/`PrWatcher` (fake `gh`: `CONFLICTING`, `UNKNOWN`, `MERGEABLE`, once per base head) and the config template test; bump the plugin version in `plugin.json` and the catalog.

## Open questions

- **Relation to `autoResolveConflicts`** (auto-merge path, default `false`). Two keys with opposite defaults for the same kind of work is confusing. Options: keep both (the PR path is lower risk because a human still reviews the PR before the merge, while auto-merge pushes straight to the base branch); or one key with a scope. Proposed: keep both and explain the difference in `references/config.md`.
- Should a branch that is only **behind** the base (no conflict) also be updated, for repositories that require up-to-date branches? Proposed: no, out of scope.
- A limit on resolution rounds per PR (for example 5) before the session stops resolving and asks?
- Light mode has no review stage. Is verification alone enough there, or should a resolved conflict in a light run ask first?

## Acceptance criteria

- With the default config, a PR that becomes `CONFLICTING` wakes the session; the conflict is resolved with a merge commit on the ticket branch, verification passes, the branch is pushed with a plain push, and the watch continues.
- `UNKNOWN` mergeability never triggers a resolution.
- A conflict that cannot be resolved by the rules, or a failing verification, pushes nothing, notifies and asks; the same base head does not wake the session again.
- With the key set to `false` the watcher reports only today's four outcomes.
- An existing config file gets the new key with `true` on the next run; the config template test passes.
- No force push, no rebase, no `-X ours`/`theirs`.

## Rules

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync.
