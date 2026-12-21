# Spec GH-65: bump versions in CI after merge, never in PRs

## Goal

Make plugin and marketplace versions a release fact set once by a workflow on `main` after a merge, so open PRs never carry or conflict on `version` fields.

## Context

- CLAUDE.md ("Adding or changing a plugin", line ~91) tells contributors to bump `version` in `plugin.json`, the catalog entry and `metadata.version`. Parallel PRs (stacked, `/ticket-flow`) collide on those lines.
- Current versions: `destructive-guard` 3.1.0, `gated-dev-simple-workflow` 1.9.0, `metadata.version` 1.10.0 (`.claude-plugin/marketplace.json`, `plugins/*/.claude-plugin/plugin.json`).
- Tests pin exact versions: `plugins/gated-dev-simple-workflow/tests/test_retro_docs.py` (lines ~93 and ~96 assert `1.9.0` and `1.10.0`; README headings `(1.7.0, ...)`, `(1.8.0, ...)`); `test_first_use_python.py` (heading `(1.9.0, ...)`); `test_design_docs.py`, `test_claude_md_review_skill.py` and `test_run_record_skill.py` also mention versions and need checking.
- Existing CI: `.github/workflows/test.yml` (manifest `jq` check, pytest matrix, lean). No git tags exist yet; history uses merge commits ("Merge pull request #N"), so the PR title is not in the commit subject and must come from the GitHub API.
- Python style (CLAUDE.md): classes, one class per file, few classmethods, tests for each behaviour; no Python outside `plugins/` exists today (pytest `testpaths = ["plugins"]`, `pythonpath` lists plugin dirs).

## In scope

1. Release workflow `.github/workflows/release.yml`: on `push` to `main`, `concurrency` group without cancel, loop prevention for the bot's own commit, retry on a rejected push (re-run the computation on the new head).
2. Deterministic release logic as a Python script plus classes (one class per file) with tests: changed plugins since the last release, bump level per plugin from the merged PR(s) (`release:major|minor|patch|release:none` label, else title prefix: `feat` minor, `fix`/`docs`/`chore`/other patch, `!` major), new versions, edits to `plugin.json`, the catalog entry and a single `metadata.version` bump, commit message `chore(release): <plugin> vX.Y.Z, ...`, per-plugin tag `<plugin>/vX.Y.Z`. The workflow only calls the script.
3. Pre-commit checks in the workflow: `jq` on manifests, the version-agreement tests, `claude plugin validate .` if available.
4. PR guard: a CI check failing any PR (not the release bot) whose diff changes a `version` field in a `plugin.json` or in `marketplace.json` (entry or `metadata`), message pointing to the `release:*` labels. Deterministic check in the same Python tooling, with tests.
5. CLAUDE.md: replace the "bump its `version`" paragraph with the binding rule (never change semver versions in code, manifests, tests or PRs; only the release workflow sets them after merge; choose the level with a `release:*` label; descriptions still change in the PR, `plugin.json` and catalog together). Same wording in any other repo doc that tells a contributor to bump (READMEs, templates in the repo; none found by grep besides CLAUDE.md, re-check at dev time).
6. Tests no longer assert an exact plugin or catalog version: they check that `plugin.json` and the catalog agree and match `X.Y.Z`. README headings that name a version keep the check "a version the plugin has reached" (version of the heading `<=` current plugin version).
7. README section on the release flow: labels, the `GITHUB_TOKEN` push and the app-token fallback if `main` becomes protected. Labels `release:major|minor|patch|none` documented (creating the labels in GitHub is a manual or orchestrator step, not a repo file).

## Out of scope

- Changelog generation, GitHub Releases.
- Version handling in user projects run by `gated-dev-simple-workflow`.
- Changing any version number in this ticket's PR (the first automated release does it).
- Editing the "Rules" footer of ticket issues on GitHub (outside the repo; orchestrator or developer does it, noted in the PR).

## Acceptance criteria

1. Script unit tests cover: changed-plugin detection from a file list (a change under `plugins/destructive-guard/` touches only it; docs/CI-only changes touch none); level from label and from title prefix (`feat`, `fix`, `docs`, `chore`, `feat!`, unknown prefix); label wins over title; `release:none` yields no bump; `release:major` on `3.1.0` yields `4.0.0`; several PRs in one push take the highest level per plugin.
2. Applying a result changes only the `version` fields of the touched plugins' `plugin.json` and catalog entries plus `metadata.version` once; with nothing to bump no file changes and no commit is made. Checked by tests on a temp copy of the manifests.
3. A touched-only-`destructive-guard` fixture bumps `destructive-guard` and `metadata.version` only.
4. Guard tests: a diff changing a `version` in a plugin manifest or catalog fails with the label hint; a diff changing only `description` passes; a diff by the release bot passes.
5. `.github/workflows/release.yml` exists, triggers on `push` to `main`, has a non-cancelling `concurrency`, skips the bot's release commit, retries a rejected push, tags `<plugin>/vX.Y.Z`; a test (or `actionlint`-style YAML parse) checks these properties.
6. A guard workflow/job runs on `pull_request`.
7. `grep -rnE '"?(1\.(7|8|9|10)\.0|3\.1\.0)' plugins/*/tests` finds no exact plugin or catalog version assertion; `uv run pytest` and `uv run ruff check .` pass; `jq . .claude-plugin/marketplace.json` passes.
8. CLAUDE.md contains the binding "never modify versions" rule and no sentence telling anyone to bump versions; `grep -rniE 'bump' CLAUDE.md README.md plugins/*/README.md plugins/*/skills plugins/*/agents` shows no instruction to bump by hand (the release workflow's own docs excepted).
9. `git diff origin/main -- .claude-plugin plugins/*/.claude-plugin | grep -E '^[+-].*"version"'` is empty (no version changed in this PR).

## Assumptions

- Python lives in the repo as a new tooling package; recommended location `plugins/`-independent is awkward because pytest only collects `plugins/`. Working assumption: a top-level `release/` package (classes, one per file) with its tests in `release/tests/`, added to `pytest` `testpaths`/`pythonpath` and ruff `src`, plus its own `conftest.py`. The planner may pick another location if it keeps `uv run pytest` and ruff covering it.
- The release job uses Python 3.14 via `setup-python`/`uv`, standard library only, and the `gh` CLI/REST API from `GITHUB_TOKEN` to find the PR(s) of a push (commits -> associated PRs, labels, title).
- Last release reference is the per-plugin tag `<plugin>/vX.Y.Z`; with no tag yet (today) the script falls back to the commit that last changed that plugin's version field, so the first run after merge can derive a base. The first release after this PR needs no special handling beyond that fallback.
- `metadata.version` bumps at the highest level among the plugins released in the run (patch minimum).
- Decided (DECISIONS): the workflow pushes with the built-in `GITHUB_TOKEN` and `permissions: contents: write` (`main` has no branch protection or rulesets today). The README documents swapping in a GitHub App or deploy token if protection is added later; no new secret is created in this ticket.
- The bot identity is `github-actions[bot]`; the guard detects it by actor, and the release commit also carries `[skip ci]` or the workflow filters on author to avoid self-trigger.
- Version-field detection in the guard reads the base and head JSON, not the diff text, so reformatting does not trigger it.

## Design

needed: no - CI, tooling and docs only, no user-facing screens.

## Open questions

1. [non-blocking] Where `metadata.version` bumps when only `release:none` PRs merge: assumed no change.
2. [non-blocking] Whether a docs-only PR should patch-bump the plugin it touches (ticket says `docs` -> patch, so yes when files under `plugins/<name>/` changed; repo-root docs/CI changes bump nothing).
