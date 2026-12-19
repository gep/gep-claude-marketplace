## Task T1

- Step 1: `RunRecord` reader and `RunRecordError` (a7ca659). Reader tests in `plugins/gated-dev-simple-workflow/tests/test_run_record.py`; check passed (`test_run_record.py`, `test_one_class_per_file.py`, ruff).
- Step 2: `ReviewFile` counts and verdict, `PathScrubber` (370034b). Tests in `plugins/gated-dev-simple-workflow/tests/test_run_record_units.py`; check passed (units, `test_one_class_per_file.py`, ruff).

Deviations from the plan: none. Small local choices: `ReviewFile` also counts a bullet `- None` as 0; `ReviewFile.SECTIONS` is a tuple of pairs (ruff RUF012); the scrubber's POSIX pattern is the one of the plan, so a closing bracket directly after a path is absorbed into `<path>`.

## Task T2

- Step 3: `ReviewHistory`, `RunRecordWriter` and the test helper `RunRecordRepo` (b42c374). Tests in `plugins/gated-dev-simple-workflow/tests/test_run_record.py` (writer part); check passed (`test_run_record.py`, `test_run_record_units.py`, `test_one_class_per_file.py`, ruff).
- Step 4: `RunRecordCli`, the entry stub `scripts/run_record.py`, test kit entries, `test_314_run_record_stub_hands_over_to_the_real_package` and the ruff per-file-ignore (057f2ca). Check passed (`test_run_record.py`, `test_entry_stubs.py`, `test_one_class_per_file.py`, ruff).

Deviations from the plan: none. Small local choices: `RunRecordWriter.relative_file()` returns the repo-relative path of `run.json` for the CLI output (`write()` returns the absolute path as planned); when `state.worktree` differs from the git toplevel (symlinked paths) the writer first rewrites the state's worktree path to the toplevel in the record, so both become repo-relative instead of `<path>`; history entries skip fields whose value is null; an unreadable `state.json` is a `RunRecordError` (`state.json: ...`).

## Task T3

- Step 5: orchestrator and reviewer texts (d8587f3). New `plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py` (written first); `skills/ticket/SKILL.md` (state keys `startedAt`, `guidanceCommit`, `guidanceFiles`; section 4 guidance and scope check; section 9a new step 2 "Run record" with steps 3 to 6 renumbered; sections 0a, 9, 9b and 9e cross-references); `agents/ticket-reviewer.md` (one check line). Check passed (`test_run_record_skill.py`, `test_agent_guidance.py`, `test_run_sh.py`, `test_no_named_mcp.py`, `test_one_class_per_file.py`; `uv run ruff check .` clean). Cross-references checked with the plan's grep: `section 9a, step 1` stays, the `pr-body` row says step 4, section 9e says step 3, step 5 and "continue at section 9a step 2".

Deviations from the plan: none. Small local choices: the tracked-or-not decision for the commit subject uses `git ls-files --error-unmatch -- <file>`; section 9b step 5 (no `change` item) says the record is still written and committed as step 8.1 does, locally.
