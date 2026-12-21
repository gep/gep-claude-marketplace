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
