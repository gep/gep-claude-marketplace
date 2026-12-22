# AD-4: dev report

## Task T1

Proposal model and retrospective check.

- Step 1 (proposal model): d0685fa. Check: `test_proposals_units.py` and `test_one_class_per_file.py`, 160 passed; `uv run ruff check .` clean.
- Step 2 (the retrospective check covers the proposals file): 57fc331. Check: `-k "proposals or retro or guidance"`, 600 passed; `test_one_class_per_file.py` and `test_no_named_mcp.py` passed; `uv run ruff check .` clean.

The plan's `## Verification` commands were not run: T1 is not the last task.

Deviations from the plan: none in behaviour that the plan sets out. Local choices:

- `counts as light` also matches `count as light`.
- `earlier proposal removed or changed: <key>` carries no `proposal <position>` label, because the entry is no longer in the file.

Open point for the review (implemented as the plan says): two list proposals that add the same entries share an id, so the earlier one is reported as `replaced by a later proposal: remove it`. When the earlier one is already on the base branch, removing it is then reported as `earlier proposal removed or changed`; only removing the newer one passes.

## Guidance applied

None

## Task T2

Apply command.

- Step 3 (local settings, answers and pending proposals): 0229527. Check: `test_proposals_apply.py`, `test_launch_units.py` and `test_one_class_per_file.py`, 454 passed; `uv run ruff check .` clean.
- Step 4 (`launch.py --apply-proposals`): 260f343. Check: `-k "proposals or launch or one_class"`, 838 passed; `uv run ruff check .` clean. The entry script was also run through `run.sh` in a scratch repository, without a terminal and with the questions on a pseudo-terminal.

The plan's `## Verification` commands were not run: T2 is not the last task.

Deviations from the plan: none in behaviour that the plan sets out. Choices where the plan leaves it open:

- Ctrl-C at a question drops the answers given before it in that run; end of input only ends the questions and keeps them.
- On a terminal each proposal is printed right before its question, not all proposals first.
- `nothing changed: no answer given` is printed only when something is pending.
- A list without entries prints `none`. A local value that is blank or holds a line break or control character is printed as JSON, so that it stays on one line; proposed values cannot hold such characters and are always raw.
- With `--accept` or `--decline` the list is printed too, before the answers are carried out.
- A proposals file that is not UTF-8 is an error (one line, exit 1), not an `ignored` line.
- `LocalSettings.missing(proposal)` is an extra method, for the `adds:` list.

For T3: exit code 1 also means that some of the given ids were not pending while the others were carried out, so the config must be read again after an accepted answer in that case too.

## Guidance applied

None
