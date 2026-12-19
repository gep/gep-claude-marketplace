## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:146-148 (section 5) — the first bullet (rule c: `state.design` absent, no front matter key, `design.when` `auto`) also matches the spec re-run after an R1 raise to heavy, while the third bullet says a "re-run of the spec after a raise to heavy" goes straight to `plan`; the two readings differ when a medium or light kickoff decided "no" and wrote no `state.design` — say explicitly which one wins (reading `## Design` of the new spec looks intended, since the fallback guard stays open for that case)
- plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md:121-123 — the `dev` and `review` rows of the stage table list their inputs without `design.md`, although both agents now read it when present — add `design.md` (when it exists) to those two input cells
- plugins/gated-dev-simple-workflow/scripts/gated_dev/run_record/run_record.py:37 — `VERSION` stays 1 while `design` is a new key, so a WF-2 reader (strict unknown-key check) rejects records written by this version; the spec records this as a chosen assumption and the README states it — acceptable, but keep it in mind for the retrospective reader (a later WF ticket) and mention it in the PR body
- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/design_config.py:13 — `DEFAULTS` is a mutable `ClassVar[dict]` with list values (copied by `_defaults()`, so it is safe) — optional: no change needed, only keep every caller on `_defaults()`

Checked and found sound: all 19 acceptance criteria map to changes in the diff (config validation and template, run record `design` field and `by: design`, `FlowObserver.SLOT_STAGES` / `WAITING_STAGES` and the waiter, guidance role `design`, designer agent contract and scope, SKILL.md stage table, kickoff, section 5a with H8, auto-choice, Revise, R6, post-plan fallback guard, resume and status, scope check, plan-approval commit and PR body, `design-done` event, Jira comment, docs and README, versions 1.3.0 to 1.4.0 and marketplace 1.4.0 to 1.5.0 with matching descriptions); no test was weakened (the two changed existing tests, `test_guidance.py` file name and unknown-agent case, follow from `design` becoming a valid role); no schema, auth, secrets or dependency changes; public-repo hygiene holds (no source project names or named MCP servers, `uv run pytest` of the plugin without `test_flow_wait.py`: 984 passed, `uv run ruff check .` passed, `jq` valid); the dev report records the known issue #41 (`test_flow_wait.py` passes in a fresh clone), which must appear under the PR's Skipped checks.

VERDICT: PASS
