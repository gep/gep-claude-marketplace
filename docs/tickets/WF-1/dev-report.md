# Dev report: WF-1

## Task T1

- Step 1: config key `workflowDir` - 2b3c60d (`TicketProject.read_config`, `templates/config.json`, `test_read_config_workflow_dir`)
- Step 2: guidance roles, file format and directory check - 3cfe64f (`gated_dev.guidance.GuidanceRoles`, `GuidanceProblem`, `GuidanceFile`, `GuidanceDir`, `tests/test_guidance.py`)

Checks: `test_launch_units.py` green (364 passed); `test_guidance.py` and `test_one_class_per_file.py` green (37 passed); `ruff check plugins/gated-dev-simple-workflow` clean. The full plugin suite shows 16 failures, all in `tests/test_flow_wait.py`; the same 16 fail on the base commit `fe2d27f` without these changes.

Deviations from the plan: none. Problem reasons carry a detail after a colon (for example `unexpected heading: ## other`), the reason prefix is the one named in the plan. `GuidanceRoles(agent)` also accepts a `plugin:` prefix on the agent name.

## Task T2

- Step 3: scaffold, CLI and entry stub - 2a7dec5 (`GuidanceScaffold`, `GuidanceCli`, `scripts/guidance.py`, ruff stub ignore in `pyproject.toml`, `GuidanceCliRunner` testkit helper, `Entrypoints.guidance()`, stub added to `EntryStubs.STUBS`, CLI and scaffold tests in `tests/test_guidance.py`, `test_314_guidance_stub_hands_over_to_the_real_package`)

Checks: `test_guidance.py`, `test_entry_stubs.py` and `test_one_class_per_file.py` green (85 passed); the full plugin suite shows 688 passed and the same 16 `tests/test_flow_wait.py` failures as on the base commit (the fake `git` there returns a relative `.git`, which breaks inside a linked worktree); `ruff check .` clean. A smoke run of `bash scripts/run.sh scripts/guidance.py check --cwd .` in the worktree exits 0 with no output.

Deviations from the plan: none. `GuidanceScaffold` has an instance method `text(role)` for the file text; `GuidanceCli` prints the config notice (legacy config location) to stderr.

## Task T3

- Step 4: agent contract line and "Project guidance" section in all six agents - 000ce58 (`PROJECT_GUIDANCE=` contract line and identical `## Project guidance` section in the six `agents/*.md`, `## Guidance not applied` allowance in each stage-file format, reviewer `WORKFLOW_DIR=` line and `## Critical` check, `tests/test_agent_guidance.py`)

Checks: `test_agent_guidance.py`, `test_dev_agents.py` and `test_no_named_mcp.py` green (44 passed); `ruff check .` clean.

Deviations from the plan: none. In the reviewer file the `WORKFLOW_DIR=` line follows the `PROJECT_GUIDANCE=` line; the `## Guidance not applied` allowance in `review.md` is placed after the three sections and before the `VERDICT` line.

## Task T4

- Step 5: orchestrator and reference docs - 6d7827a (new `skills/ticket/references/guidance.md`; `SKILL.md` sections 0 (default and validation of `workflowDir`), 2 (`guidance` warnings in the status), 3 step 6 (closing **Guidance** paragraph with the kickoff check, steps not renumbered), 4 (`PROJECT_GUIDANCE=` and `WORKFLOW_DIR=` prompt lines, **Project guidance** paragraph with the role mapping and the usable rule, `<workflowDir>` in the scope check), 8 (`WORKFLOW_DIR` diff check next to `riskPaths`) and 9b step 7 (by reference to section 8); `references/config.md` example and key row; `references/pipeline-spec.md` principle row, §5 paragraph and read-only sentence, `guidance` in the §7 `warnings` example; doc-contract tests in `tests/test_agent_guidance.py`)

Checks: `test_agent_guidance.py` green (37 passed); the plugin suite with `tests/test_flow_wait.py` deselected green (680 passed, as decided); `tests/test_flow_wait.py` on its own in a fresh clone of the ticket branch in the scratchpad green (61 passed); `ruff check .` clean.

Deviations from the plan: none. Choices within the step: the intro of `SKILL.md` also points to `references/guidance.md`; the kickoff paragraph says that `Requires Python 3.14+` from `guidance.py` is not a stop there (the general rule says stop); the `pipeline-spec.md` §7 `warnings` example shows the `file` field (guidance only); `guidance.md` advises changing guidance by hand on the base branch, outside a ticket run, instead of saying such a ticket ends at H5 (a critical finding goes to a fix round first).

## Task T5

- Step 6: README, versions, descriptions - d8e0d00 (`README.md`: "Project guidance" subsection, `workflowDir` in the configuration example and text, `PROJECT_GUIDANCE` in the agents section, history entry "Project guidance layer (1.2.0, December 2026)"; plugin `1.1.1` to `1.2.0` in `plugin.json` and the catalog entry, `metadata.version` `1.2.0` to `1.3.0`; one sentence added to both identical descriptions)

`origin/main` still has plugin 1.1.1 and metadata 1.2.0, so the planned numbers apply.

## Steps done

- Step 1: config key `workflowDir` - 2b3c60d
- Step 2: guidance roles, file format and directory check - 3cfe64f
- Step 3: scaffold, CLI and entry stub - 2a7dec5
- Step 4: agent contract line and "Project guidance" section - 000ce58
- Step 5: orchestrator and reference docs - 6d7827a
- Step 6: README, versions, descriptions - d8e0d00

## Verification

- `claude plugin validate .` - passed
- `jq . .claude-plugin/marketplace.json` - ok
- `uv sync` - ok
- `env -u TYPESAFE_API_KEY uv run pytest` with `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` deselected (as decided) - 1347 passed, 1 skipped
- `tests/test_flow_wait.py` on its own in a fresh clone of the ticket branch (HEAD d8e0d00) in the scratchpad - 61 passed
- `uv run ruff check .` - all checks passed

Warning (skipped check): in the ticket worktree `tests/test_flow_wait.py` was not run; its `FlowWaitRepo` fake git returns a relative `.git`, which breaks in a linked worktree (16 failures, also on the base commit `fe2d27f`). It passes in a clone. List it under "Skipped checks" in the PR. The helper is not fixed in this PR.

## Deviations from the plan

None. The `test_flow_wait.py` handling follows the recorded decision.

## Review fixes round 1

Fixed (only `## Important`; `## Critical` was empty, the three minor findings are left alone):

- `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/ticket_project.py:238` (`workflowDir` that contains `ticketsDir` was accepted) - f2c45a0. `_read_workflow_dir` now also rejects `ticketsDir` inside `workflowDir` (`tickets[: len(parts)] == parts`); the error reads `workflowDir and ticketsDir must not contain each other (or be equal)`. `test_read_config_workflow_dir` covers `docs` (default `ticketsDir`), `./wf/` with `ticketsDir` `wf/x/tickets`, the equal and inside cases and a valid sibling `docs/wf`. The rule is worded as "the two directories must not contain each other" in `config.md`, `guidance.md`, SKILL.md section 0 and the README (configuration and design decisions).

Verification:

- `claude plugin validate .` - passed
- `jq . .claude-plugin/marketplace.json` - ok
- `uv sync` - ok
- `env -u TYPESAFE_API_KEY uv run pytest` with `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` deselected (as decided) - 1347 passed, 1 skipped
- `tests/test_flow_wait.py` on its own in a fresh clone of the ticket branch (HEAD f2c45a0) in the scratchpad - 61 passed
- `uv run ruff check .` - all checks passed

The skipped-check warning of the first verification still applies (`test_flow_wait.py` not run in the worktree, issue #41).
