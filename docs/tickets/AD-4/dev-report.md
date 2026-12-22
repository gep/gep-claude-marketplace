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
