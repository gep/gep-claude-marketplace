## Task T1

- Step 1: protected text and report parser (`ProtectedText`, `ClaudeMdReport`, tests in `test_claude_md_units.py`): 10cdb43
- Step 2: target resolver (`BaseBranch.files`, `ClaudeMdTargets`, tests in `test_claude_md_targets.py`): 3a67e1d

Checks: `uv run pytest test_claude_md_units.py test_one_class_per_file.py` (42 passed) and `test_claude_md_targets.py test_maint_corpus.py` (40 passed); `uv run ruff check plugins/gated-dev-simple-workflow` passes.

Deviations from the plan: none in approach. Small local choices: `ProtectedText` also requires a block that ran to the end of the file to still end the edited text, and a binding block to still be followed by a heading of the same or a higher level (or the end), so text appended to the end of a protected section is a violation; a keep block nested in a binding section is found at or after the start of the binding match, not its end.
