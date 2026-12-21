## Task T1

### Steps done

- Step 1, `ClaudeMdLimit` class: `7610a0c`
- Step 2, `over-limit` problem in `check-claude-md`: `99e8770`
- Step 3, `maint.py check-claude-md-limit [--ref REF] [--cwd DIR]`: `992ee89`

### Checks

- Step 1: `test_claude_md_limit.py` and `test_one_class_per_file.py`: 47 passed.
- Step 2: `test_claude_md_check.py` and `test_claude_md_units.py`: 74 passed.
- Step 3: `test_maint_cli.py`: 110 passed; `check-claude-md-limit --ref HEAD` printed the `ok` line and exited 0.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2043 passed.

### Deviations from the plan

- Step 3 also changes one line of `plugins/gated-dev-simple-workflow/tests/test_retro_skill.py` (not listed in the plan): `test_the_skill_uses_every_command_it_needs` compares the retrospective skill's commands with every `MaintCli.COMMANDS`, so the new command is left out there next to `check-claude-md`. No assertion about an existing command changed.

## Guidance applied

None
