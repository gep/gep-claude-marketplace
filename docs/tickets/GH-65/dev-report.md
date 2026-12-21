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
