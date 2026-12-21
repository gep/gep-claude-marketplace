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

## Task T2

### Steps done

- Step 4, CLAUDE.md review (steward agent and `/claude-md-review` skill): `fbfa189`

### Checks

- Step 4: `test_claude_md_review_skill.py`: 53 passed (7 of the new tests failed before the edits).
- With `test_run_sh.py`, `test_no_named_mcp.py`, `test_agent_guidance.py` and `test_retro_skill.py`: 177 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.

### Deviations from the plan

- None in approach or files. One addition in section 7 step 4 of the skill: the `git restore` of the changed targets is skipped when `changedTargets` is empty (a review whose only problem is an untouched over-limit target; git rejects a restore without paths).

## Guidance applied

None

## Task T3

### Steps done

- Step 5, the limit in the agent instructions (three dev tiers, planner, reviewer, retrospective): `8ae2bc1`
- Step 6, limit check in `/ticket` (section `## 8a. CLAUDE.md limit check` and its call sites): `d82c953`

### Checks

- Step 5: `test_claude_md_limit_text.py`, `test_dev_agents.py`, `test_agent_guidance.py`, `test_design_agent.py` and `test_retro_agent.py`: 134 passed (the 12 new tests failed before the edits).
- Step 6: the files of the step's `Check:` plus `test_retro_skill.py`, `test_agent_guidance.py`, `test_no_named_mcp.py`, `test_flow_skill.py` and `test_one_class_per_file.py`: 236 passed (the 10 new tests failed before the edit).
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2073 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.

### Deviations from the plan

- None in approach or files. Small wording choices the plan left open: section 8a says that the review detour of an auto-merge run belongs to the same push or merge attempt (so it gets no second fix round), and section 9e step 5 says that a **Retry** there also goes through steps 2 to 4 again.

## Guidance applied

None
