## Task T1

- Step 1: protected text and report parser (`ProtectedText`, `ClaudeMdReport`, tests in `test_claude_md_units.py`): 10cdb43
- Step 2: target resolver (`BaseBranch.files`, `ClaudeMdTargets`, tests in `test_claude_md_targets.py`): 3a67e1d

Checks: `uv run pytest test_claude_md_units.py test_one_class_per_file.py` (42 passed) and `test_claude_md_targets.py test_maint_corpus.py` (40 passed); `uv run ruff check plugins/gated-dev-simple-workflow` passes.

Deviations from the plan: none in approach. Small local choices: `ProtectedText` also requires a block that ran to the end of the file to still end the edited text, and a binding block to still be followed by a heading of the same or a higher level (or the end), so text appended to the end of a protected section is a violation; a keep block nested in a binding section is found at or after the start of the binding match, not its end.

## Task T2

- Step 3: the deterministic check (`ClaudeMdCheck` in `scripts/gated_dev/maint/claude_md_check.py`, tests in `test_claude_md_check.py`): 2187dc7
- Step 4: `maint.py check-claude-md` and `record --report-only` (`MaintCli`, tests in `test_maint_cli.py` and `test_maint_launch.py`): 40c3e5f

Checks: `uv run pytest test_claude_md_check.py` (25 passed); `uv run pytest test_maint_cli.py test_maint_launch.py` (105 passed); `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py --help` lists `check-claude-md` and `--report-only`; `uv run ruff check .` passes; `test_one_class_per_file.py` passes. Whole plugin suite (`env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 1275 passed, 16 failed, all 16 in `test_flow_wait.py` (known issue #41 in a linked worktree; the fresh-clone check of the plan's Verification is left to the final task).

Deviations from the plan: none in approach. Local choices:

- Git calls of the check add `-z` (NUL-separated paths, so names with quotes or newlines parse), `--` after the base commit and `--no-optional-locks` (so `git diff` does not refresh the index: the check writes nothing).
- Both texts of a target are read with newline translation (`git show` through the text-mode runner, the working-tree file through `read_text`), so a CRLF file is compared consistently; a change of line endings alone is not seen as a protected-text change.
- `prBody` is set whenever the report has every section, even when other problems reject the change; a missing report lists every section under `missingSections`.
- `check-claude-md` calls `origin/<base>`'s head first so a missing remote branch gives the existing `git fetch` message; a HEAD without a common commit with the base is a `MaintError` asking for `--base-commit`. It returns before `MaintState` is built, so no state directory is touched.
- `--report-only` is a value-less flag in a new `BOOLEAN_OPTIONS` table; `ENTRY_FLAGS` limits it to the `claudeMd` log key (so `record --kind retro --report-only` is "does not apply"), and with it `--changed` is a usage error and no longer required.
