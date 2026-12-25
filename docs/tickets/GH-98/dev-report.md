# GH-98 (PF-2): dev report

## Task T1

Steps:

- Step 1 (config `models.preflight`, `flow.preflight.parallel`, `CheckName`): `31cc74a`
- Step 2 (flow state `runLast`, `dependencies`, `requirements`; `DependencyGraph`): `35d5c38`
- Step 3 (candidates: `blocked`, `done`, `runLast`, `acceptedBlockers`; `RequirementsTicket`; `sources`): `655ec33`

Each step's `Check:` passed, and `uv run ruff check .` passed. The plan's `## Verification` runs after the last task.

Deviations from the plan:

- Step 3 also changes `tests/gd_testkit/github_flow_repo.py` (a `sources` helper) and `tests/test_requirements_units.py` (tests of the hash), which the step does not list.

Choices the plan left open, for the later tasks:

- `RequirementsTicket.blocked_by` holds the unfinished declared blockers only, not the accepted dependencies (those are in `FlowState.dependencies`).
- In a GitHub flow blockers are read only for an issue that passes every other check (as before). Any other issue has `blocked_by == []`, so a cycle check built from the listing does not see its native "blocked by" relations.
- A GitHub entry that does not pass every other check has `acceptedBlockers: null`, like its `blockedBy`.
- A file flow ticket that cannot be read is a `RequirementsTicket` with empty `title` and `text`, not eligible.
- The hash also ignores trailing tabs.
- `FlowState.load` also checks the entries of `requirements.tickets` and `requirements.failed` (objects; `blockedBy` a list of strings).
- The Jira text of step 4 has the same form as the GitHub one in `GithubCandidates.sources`: `# <title>\n\n<body>`.

## Guidance applied

None
