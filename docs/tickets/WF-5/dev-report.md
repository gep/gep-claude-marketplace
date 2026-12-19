## Task T1

- Step 1, parse the rules of a guidance file: b8e575b. `GuidanceRule` and `GuidanceFile.rules()`; `_structure` and `rules()` share one walk (`_walk`). `problems()` output unchanged (`test_guidance.py` green). A duplicate id keeps only its first rule in `rules()`.
- Step 2, forbidden-phrase list: d1c22c7. `ForbiddenPhrases(text).cases()`; the plan's `(use|run (in)?) light mode` pattern was written as `(use|run( in)?) light mode` so it can match.
- Checks: `test_guidance_rules.py`, `test_guidance.py`, `test_one_class_per_file.py`, `test_forbidden_phrases.py`, `test_no_named_mcp.py` pass; `ruff check` clean.
- Deviations from the plan: none beyond the pattern fix above.

## Task T2

- Step 3, the retro comparison: 780afb2. `RetroCheck(top, workflow_dir, base_ref, corpus_keys, report, run).problems()` in `scripts/gated_dev/guidance/retro_check.py`; test helper `tests/gd_testkit/retro_repo.py` (`RetroRepo`); 39 tests in `tests/test_retro_check.py`.
- Step 4, `guidance.py check --retro`: 96085af. `--retro`, `--corpus FILE`, `--report PATH` in `GuidanceCli`; retro problems follow the format problems; all problems are computed before anything is printed, so an error (missing base branch, bad corpus) prints only the error outcome. 29 tests in `tests/test_guidance_retro_cli.py`; `tests/test_guidance.py` unchanged and green.
- Checks: `test_retro_check.py`; `-k "guidance or retro"` (251 passed); `-k maint` (238 passed); `test_one_class_per_file.py`, `test_no_named_mcp.py`; `ruff check .` clean.
- Deviations from the plan (choices left open):
  - `RetroRepo` puts the retrospective in a linked worktree on `maint/retro-<n>` created from `origin/main` (as `launch.py --maint` does) instead of switching the main checkout; the moved-base test then commits on `main` in the main checkout.
  - The run number `n` and the `--report` format check live in `RetroCheck` (its constructor raises `LaunchError`, exposed as `number`); the CLI turns it into exit 2 `{"outcome": "error"}`.
  - Reasons: `rule origin must be (retro-<n>: KEY, KEY): <id>`; a deleted report or log is `changed outside the allowed paths: <path> (deleted)`. For a rule whose merge-base version is `(manual)`, only `manual rule changed` is reported (no origin, evidence or phrase problems on top). Evidence and corpus-key checks apply only to rules with a `retro-<m>` origin; a rule with another origin gets the origin problem alone.
  - Only guidance files that differ from the merge base are rule-compared (an unchanged file cannot have new rules).

## Task T3

- Step 5, `maint.py due --fetch`: 04762c3. `MaintCli` gets a boolean option (`BOOLEAN_OPTIONS`, `--fetch`), allowed only for `due`; with it, `git fetch origin <base>` runs before the log is read. A failed fetch prints one `warning: git fetch origin <base> failed (<message>); using the local copy of origin/<base>` line on stderr (the message collapsed to one line) and the check goes on. Nine tests in `tests/test_maint_cli.py` (a tenth ticket pushed from a second clone, no-fetch leaves the ref alone, failing fetch, `--fetch` on the other five commands is a usage error).
- Checks: `-k maint` (246 passed); `ruff check .` clean.
- Deviations from the plan: none.
