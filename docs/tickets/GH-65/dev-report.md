## Task T1

- Step 1: sync with `origin/main` (merge commit `0c899ff`, `Plan-Step: 1`). Not a fast-forward, because the branch already held the spec and plan commit. There were no conflicts, and `git merge-base --is-ancestor origin/main HEAD` exits 0.
- Step 2: scaffold the release tooling and wire pytest and ruff (`65b3403`, `Plan-Step: 2`). `uv run pytest release -q` passes, the release tests are collected by the default run, and ruff is clean.
- Step 3: `BumpLevel` and `ReleaseVersion`, with tests (`6f0f969`, `Plan-Step: 3`). `uv run pytest release -q` gives 25 passed.

Deviations from the plan: none. `ruff format` is not used in this repo (the existing `test_one_class_per_file.py` it was copied from fails it too), so the new files keep the copied style and are checked by `ruff check` only. The empty-string case is also covered in the `ReleaseVersion` tests.

## Task T2

- Step 4: `PullRequest` and its bump level rule, with tests (`d1d9e83`, `Plan-Step: 4`). Labels win (highest of the release labels), then the title prefix. `LABELS` is annotated `ClassVar` because ruff RUF012 flags a mutable class attribute otherwise.
- Step 5: `PluginChanges`, with tests (`55725e3`, `Plan-Step: 5`).
- Step 6: `Manifests` and the `ManifestCopy` test helper, with tests (`706e533`, `Plan-Step: 6`). `uv run pytest release -q` gives 75 passed and `uv run ruff check .` is clean. No `version` value in the real manifests changed.

Deviations from the plan: none. Small choices: `Manifests.plugins()` lists only directories with a `plugin.json`, while `problems()` also reports a `plugins/<dir>` without one; `apply()` writes only files whose version actually changes and raises `ReleaseError` for a plugin without a catalog entry.

## Task T3

- Step 7: `ReleasePlan` (versions, metadata, commit message, tags, `as_json`), with tests (`e21a2c3`, `Plan-Step: 7`).
- Step 8: `GitRunner`, `MergedCommit`, `LastRelease`, `MainHistory` and the `ReleaseRepo` test helper, with tests (`751577d`, `Plan-Step: 8`).
- Step 9: `GitHubPulls` and the `FakeGh` test helper, with tests (`28f4bdb`, `Plan-Step: 9`). `uv run pytest release -q` gives 105 passed and `uv run ruff check .` is clean.

Deviations from the plan:
- The module of `GitHubPulls` is `release/marketplace_release/git_hub_pulls.py`, not `github_pulls.py`: `test_one_class_per_file.py` requires the module name to follow the class name (`GitHubPulls` -> `git_hub_pulls`). Import it as `marketplace_release.git_hub_pulls`. The test file keeps the name `test_github_pulls.py`.
- `GitRunner` takes an optional second argument `env` (an overlay on the process environment) so tests can run git with an isolated config; `GitRunner(cwd)` works as planned. `run()` also takes an optional `stdin=` (for `git commit -F -` in step 12) and returns stdout unstripped. `ReleaseRepo.runner()` returns a `GitRunner` with the isolated env, and `ReleaseRepo.env` holds the overlay for subprocesses.
- `ReleaseRepo` has two extra helpers, `set_version(plugin, version, subject)` and `set_description(plugin, text, subject)`, and `clone(path)` returns a `ReleaseRepo` on the clone.
- `FakeGh` answers per sha with `pulls(sha, entries)`, `raw(...)` and `fail(sha)`; a sha without an answer gets `[]`. `calls()` gives the recorded argv lists.

## Task T4

- Step 10: `ReleasePlanner` and the `FakePulls` test helper, with tests (`dfceb6a`, `Plan-Step: 10`).
- Step 11: `VersionGuard`, with tests (`b552cee`, `Plan-Step: 11`). `uv run pytest release -q` gives 127 passed and `uv run ruff check .` is clean.

Deviations from the plan: none. Small choices: `VersionGuard.ADVICE` holds the fixed message text; a plugin directory without a `plugin.json` at the merge-base counts as new and is not compared; a catalog that cannot be read at the merge-base is not compared either (nothing to compare with).

## Task T5

- Step 12: `ReleaseRun` (fetch, checkout, hard reset, plan, bump, manifest check, checks, commit, tags, atomic push, retry) and the `RacingReleaseRun` test helper, with tests (`d10c6d3`, `Plan-Step: 12`). The tests cover the exact message and tag on the remote, nothing to release, a failing check, manifest problems after the bump, checks that see the new versions, two consecutive releases, one release after two merges, the race (second attempt releases `alpha` and `beta` on top of the racing commit) and exhausted attempts (exit 1, no tags on the remote).
- Step 13: `ReleaseCli` and the entry `release/release.py`, with tests (`3dcf422`, `Plan-Step: 13`). `pyproject.toml` gets the `UP031`/`UP036` per-file ignore for `release/release.py`, because ruff flags the version check. `uv run pytest release -q` gives 161 passed and `uv run ruff check .` is clean. `uv run python release/release.py plan` in the worktree prints an empty plan (nothing under `plugins/` changed on this branch yet) and changes no file. With Python 3.9 the entry prints the `Requires Python 3.14+` line and exits 3.

Deviations from the plan, all inside the planned files:
- Local tags from an earlier attempt are deleted **before** the fetch, not after it. Deleting them after the fetch could remove a tag of the same name that another run had already pushed, and the planner would then miss it.
- When the manifest check or a `--check` command fails, the bumped manifests are restored with `git checkout HEAD -- <paths>`, so the working tree stays clean. There is still no commit and the exit is 1.
- Without `--push`, `ReleaseRun` refuses to run (raises `ReleaseError`) when the manifests have uncommitted changes, because it would otherwise plan from and commit those changes.
- Retries cover rejected pushes only. A failing fetch, a `gh api` error or a failing check ends the run with exit 1 (the CLI prints `release: ...`), as step 9 specifies.
- `out` defaults to `None` (meaning `sys.stdout` at call time) instead of `sys.stdout` bound at definition time, so captured output works in tests. `attempts < 1` raises `ReleaseError`.
- `push(tags)` takes the tag list and raises `ReleaseError` when the push is rejected. `RacingReleaseRun(racer, racer_pulls, *args, races=1, **kwargs)` merges a `feat:` change under `plugins/beta/` in a clone and pushes it before each of its first `races` pushes, registering the racing PR in the `FakePulls`.
- The CLI finds the repo root with `git rev-parse --show-toplevel`, so it also works from a subdirectory. Outside a repository it exits 1 with `release: ...`. `ReleaseCli(argv, cwd, out=None, err=None)` takes optional streams.
- The CLI tests put the `FakeGh` stub first on `PATH`, because the entry script calls `gh` by name, and they set `GIT_CEILING_DIRECTORIES`. No test reaches GitHub.

## Task T6

- Step 14: `.github/workflows/release.yml` (push to `main` and `workflow_dispatch`, `contents: write`, `concurrency` without cancelling, skip of `chore(release):` heads, `GITHUB_TOKEN` as `GH_TOKEN`, the CLI `run --push --attempts 3` with the `jq` and manifest-agreement checks), the `version-guard` job in `.github/workflows/test.yml` (expressions only through `env:`), and `release/tests/test_workflows.py` (`1e2939a`, `Plan-Step: 14`). `uv run pytest release -q` gives 174 passed and `uv run ruff check .` is clean. Both workflow files parse as YAML (checked with Ruby; `actionlint` is not installed).

Deviations from the plan: none. Note: the release workflow's second check runs `release/tests/test_manifests_agree.py`, which step 15 (task T7) creates; until then that check would fail, so the PR is not mergeable before T7 lands. No `version` value changed.
