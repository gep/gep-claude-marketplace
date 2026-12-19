## Task T1

- Step 1: `RunRecord` reader and `RunRecordError` (a7ca659). Reader tests in `plugins/gated-dev-simple-workflow/tests/test_run_record.py`; check passed (`test_run_record.py`, `test_one_class_per_file.py`, ruff).
- Step 2: `ReviewFile` counts and verdict, `PathScrubber` (370034b). Tests in `plugins/gated-dev-simple-workflow/tests/test_run_record_units.py`; check passed (units, `test_one_class_per_file.py`, ruff).

Deviations from the plan: none. Small local choices: `ReviewFile` also counts a bullet `- None` as 0; `ReviewFile.SECTIONS` is a tuple of pairs (ruff RUF012); the scrubber's POSIX pattern is the one of the plan, so a closing bracket directly after a path is absorbed into `<path>`.
