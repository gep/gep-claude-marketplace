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

## Task T4

- Step 6, the retrospective agent: a204059. `agents/ticket-retrospective.md` (`model: opus` = `MaintKinds.MODEL_DEFAULTS["retro"]`, `effort: high`, `disallowedTools: NotebookEdit`) with the prompt contract of the plan, working rules, the gate-prompt section of the stage agents verbatim, escalation, final line (`stage: retro`) and the report contract with the seven headings. 26 tests in `tests/test_retro_agent.py`; `tests/test_agent_guidance.py::test_agent_files_are_the_guidance_agents` now expects the six guidance agents plus `ticket-retrospective`. The six existing agent files are untouched.
- Step 7, the `/ticket-retro` skill: 7ffeec0. `skills/ticket-retro/SKILL.md`, sections 0 to 10 as planned (rules, arguments, status, where it runs, dry run, session input with resume, agent and check, record and commit, deliver 8a/8b, close, abort). 25 tests in `tests/test_retro_skill.py`. Its module-level `DOCS` list and `invocations(script)` are the reusable span check for step 8: every full command (`maint.py" ...`, `guidance.py" ...`, `launch.py" --maint ...`) in the listed files is parsed with `MaintCli.parse_args`, `GuidanceCli.parse_args` and `LaunchCli.parse_args`, placeholders replaced by sample values.
- Checks: step 6 (`test_retro_agent.py`, `test_agent_guidance.py`, `test_no_named_mcp.py`, `test_run_sh.py`) and step 7 (`test_retro_skill.py`, `test_no_named_mcp.py`, `test_run_sh.py`, `claude plugin validate .`) pass; `ruff check .` clean. A mutation check (an extra `--fetch` on `corpus`, a fetch span in the dry run) made the skill tests fail as intended.
- Deviations from the plan (choices left open):
  - The span check parses only full commands, written with the closing quote of the script path (`maint.py" ...`); a bare name in prose (`guidance.py check --retro`) is not a command. The dry-run test checks the code spans of section 4: the prose there says in words that nothing is launched, fetched, recorded, committed or pushed.
  - The agent's escalation list is adapted to the retrospective (no data model, dependency or acceptance-criteria items, which do not apply); the gate-prompt section is copied verbatim and tested equal to the reviewer's.
  - `## Effect of earlier rules`: a `retro-<m>` rule with no effect after two windows is removed (and listed under `## Changes`); a `(manual)` rule is only named. The delivery commit is the proposal and can be reverted.
  - Dry run: `D` is a fresh `mktemp -d "<scratchpad>/retro-dry-run.XXXXXX"` directory instead of a fixed `retro-dry-run`, so a second dry run never sees the files of the first.
  - Resume: `BASE_COMMIT` falls back to `HEAD^` when HEAD is already the retro commit, so the corpus window is the same on a resumed run.
  - The merge commit's last `-m` paragraph holds both trailer lines (`Maint-Merge: retro-<n>` and the attribution), so git reads both as trailers; the plan listed them as separate `-m` paragraphs.
  - After **Deliver the report only** the commit gets the paragraph `Guidance changes not delivered: guidance.py check --retro failed twice.`; the guidance changes stay uncommitted and the worktree is kept.
- Plugin suite (`env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow --deselect .../test_flow_wait.py`): 1302 passed. Warning: `tests/test_flow_wait.py` run on its own in this linked worktree: 16 failed, 45 passed, the known issue #41 (fixed on `main` by PR #43, not on this base); the file is untouched by this task and is left for the final verification.

## Task T5

- Step 8, triggers in `/ticket` and `/ticket-flow`: 6fa40f2. `skills/ticket/SKILL.md` section 9d: new step 4 "Retrospective trigger" after the notification, the worktree removal is now step 5 (the "(step 4)" references and the `merged` event row of the Event table updated). `skills/ticket-flow/SKILL.md`: new step 6 in section 1 (the old steps 6 and 7 are now 7 and 8; the references in `--dry-run` and in the `slot-free` bullet follow) and a call of that step in the `slot-free` bullet when a listed ticket has the status `merged`. 14 tests in `tests/test_retro_triggers.py`; `tests/test_retro_skill.py` now parses the commands of both skills too (`DOCS`; the span helper labels a command by its skill directory name, not the file name, because every skill file is `SKILL.md`).
- Checks: `-k "retro or flow_skill or run_record_skill or agent_guidance or one_class or no_named or run_sh"` (284 passed); `ruff check .` clean; `claude plugin validate .` passes.
- Deviations from the plan (choices left open):
  - The flow trigger text is written once, in section 1 step 6; the `slot-free` bullet points to it instead of repeating the commands.
  - With `--dry-run` the flow runs only the `due` command (still with `--fetch`, which only updates the remote-tracking ref) and prints what would launch.
  - A gate prompt on a trigger call is answered by the developer as always; only a denied call (never retried or worked around) becomes the warning line.
