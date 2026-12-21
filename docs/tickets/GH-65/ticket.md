---
parent: AD-0
rank: 0
blockedBy: []
status: todo
---

# Bump plugin and marketplace versions in CI after merge, never in PRs

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/65 (not part of the AD set; run in the AD-0 flow)

## Why

Each PR bumps `version` in `plugins/<name>/.claude-plugin/plugin.json`, the catalog entry and `metadata.version` in `.claude-plugin/marketplace.json`, as CLAUDE.md requires. When several PRs are open at once (stacked PRs, `/ticket-flow`, parallel `/ticket` sessions), each picks the "next" version from the same base, so every merge leaves the others with a conflict on the same lines, and the versions they pick are often wrong after the merge order changes. Some tests pin exact versions (`test_retro_docs.py::test_plugin_json_and_catalog_agree_on_the_release` asserts `1.7.0` and `1.8.0`), which conflicts again.

Versions should be a release fact, set once after merge, not something a branch carries.

## What to build

1. **Release workflow.** A GitHub Actions workflow on `push` to `main` (one run at a time, `concurrency` group, no cancel):
   - finds the plugins whose files changed since the last release (per-plugin tag such as `destructive-guard/v3.1.0`, or the last release commit);
   - picks the bump level per plugin from the merged PR: label `release:major` / `release:minor` / `release:patch` / `release:none`, otherwise from the PR title prefix (`feat` → minor, `fix`/`docs`/`chore`/... → patch, `!` → major);
   - writes the new version into `plugin.json` and the catalog entry, bumps `metadata.version` in `marketplace.json` once, runs `claude plugin validate .`-equivalent checks (`jq`, the version-agreement tests), commits `chore(release): <plugin> vX.Y.Z, ...` as a bot, tags it and pushes;
   - the release commit does not trigger itself again; a failed push (main moved) retries on the new head.
   - The deterministic part (changed plugins, level, new versions, file edits) is a Python script under the repo's tooling, classes and one class per file, with tests; the workflow only calls it.
2. **Guard on PRs.** A CI check that fails a PR (not the release bot) whose diff changes a `version` field in any `plugin.json` or `marketplace.json`, with a message pointing to the release labels.
3. **Rules for Claude.** Replace the "bump its `version`" paragraph in CLAUDE.md ("Adding or changing a plugin") with a binding rule: never change semver versions in code, manifests, tests or PRs; versions are set only by the release workflow after merge; pick the level with a `release:*` label when the default is wrong. Same wording wherever this repo's docs tell a contributor to bump (README sections, issue templates, the "Rules (as for every ticket of this set)" footer of ticket issues).
4. **Tests that pin versions.** Tests compare plugin.json and the catalog with each other and check the format (`X.Y.Z`), never an exact number. README headings that name a version (e.g. `### Design stage (1.x.y, …)`) keep the check "a version the plugin has reached", which stays true after a release.
5. **Description sync.** Descriptions still change in the PR (plugin.json and catalog together); only versions move to the pipeline.

## Out of scope

- Changelog generation and GitHub Releases (can follow later).
- Version handling in the user projects that `gated-dev-simple-workflow` runs in; this is about this marketplace repo only.

## Acceptance criteria

- Merging two PRs that both touch `gated-dev-simple-workflow` produces no conflict on versions and two consecutive release commits (or one, if merged within the same run) with correct versions.
- A PR that edits a `version` field fails the guard; the release bot's commit passes.
- A PR touching only `destructive-guard` bumps only that plugin plus `metadata.version`; a PR touching only repo docs/CI bumps nothing.
- `release:none` skips the bump; `release:major` gives `X+1.0.0`.
- No test asserts an exact plugin or catalog version.
- CLAUDE.md holds the binding "never modify versions" rule; nothing in the repo still tells anyone to bump versions by hand.

## Rules

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders). Every behaviour change comes with tests. **Do not bump any version in this ticket's PR**; the first automated release does it.
