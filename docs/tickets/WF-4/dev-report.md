# Dev report: WF-4

## Task T1

- Step 1 (config keys `design` and `models.design`): 5589ce5
- Step 2 (run record field `design`): abec6b2

Deviations from the plan: none. `modeHistory` entries are free-form string objects in `RunRecord`, so `by: design` was already accepted; tests were added for it. In `pipeline-spec.md` the state block's `modeHistory.by` and `stage` lists also name `design`.

Verification of the task: `uv run pytest plugins/gated-dev-simple-workflow --ignore=.../test_flow_wait.py` gave 902 passed; `uv run ruff check plugins/gated-dev-simple-workflow` passed.

## Task T2

- Step 3 (flow slot and waiting stages): 5ce2a1a
- Step 4 (guidance role `design` and the designer agent): 0bade3c

Deviations from the plan: none of substance. Small extras that follow from the steps: in `test_guidance.py` the unknown-file-name case used `design.md`, which is now a valid role file, so it uses `ideas.md`; the README paragraph on project guidance and the `guidance.md` sentence on `init` now say five files/roles; the docstring of `test_agent_guidance.py` says seven agents.

Verification of the task: full suite without `test_flow_wait.py` gave 920 passed; `uv run ruff check plugins/gated-dev-simple-workflow` passed. `test_flow_wait.py` (known issue #41) passed with 62 tests in a fresh clone of the ticket branch outside the repo.

## Task T3

- Step 5 (spec, planner, dev and reviewer agents use the design): e03cc05

Deviations from the plan: none of substance. `DESIGN_CONCEPT=` sits right after `MODE_PIPELINE=` in the dev agents and the reviewer (where `MODE_PIPELINE=` comes after `DECISIONS:`) and right after it in the planner (before `DECISIONS:`); in every agent it comes before `PROJECT_GUIDANCE=`, so the existing order test holds. The dev agents and the reviewer read `design.md` in their first `## Your task` paragraph/line; the reviewer check says a departure is an `## Important` finding unless the plan or the dev report records it as a decision.

Verification of the task: full suite without `test_flow_wait.py` passed (see the commit run); `uv run ruff check plugins/gated-dev-simple-workflow` passed.

## Task T4

- Step 6 (orchestrator skill: design stage, H8, state, resume, status): 7b15cf5

Deviations from the plan (choices left open by the plan, all within `SKILL.md`):

- Kickoff step 1: a front matter `design:` value other than `true` or `false` stops kickoff with a message (nothing is created yet), instead of being silently ignored.
- Kickoff: in heavy mode with `design.when` `auto` and no front matter `design:`, kickoff prints `Design: decided after the spec (heavy mode)`; the R6 raise at kickoff is written in step 6 as its own paragraph (`modeHistory`, the `stage: "mode"` decision, `Mode: light -> medium`), and the session-model question of step 10 then asks for medium.
- Scope check: the designer fingerprint is taken right before each designer spawn (after any decision the orchestrator wrote), and the check runs after every designer run, a failed one included, so a stray write in a failed run is not hidden by the retry.
- Section 5a step 8: the auto-choice keeps the plan's skip condition "the recommendation names no concept of the file" even though step 3 already requires it; it covers a hand-edited `design.md` before a resume.
- Raising the mode: the stage list now also names `review` for R5 and the `by` list names `autoMerge` (missing before), as the plan asked.
- Section 10 lists H8 among the Abort sources.

Verification of the task: the step's Check (`test_design_skill.py`, `test_run_record_skill.py`, `test_agent_guidance.py`, `test_launch_units.py`) passed (473 passed); the full plugin suite without `test_flow_wait.py` passed (957 passed); `uv run ruff check .` passed. `ruff format` is not applied: the repo's existing test files are not ruff-formatted and no `FORMAT_CMD` is set.

## Task T5

- Step 7 (reference docs: pipeline spec, modes, config, Jira): 3cf96ed
- Step 8 (README and CLAUDE.md): 678bb55
- Step 9 (version bump: plugin 1.3.0 to 1.4.0, marketplace metadata 1.4.0 to 1.5.0): b1e0733

Deviations from the plan (small, all inside the planned files):

- `pipeline-spec.md` also gets a short paragraph in the "Read-only stages" text on the designer scope check, a `design` row in the stage-per-mode table placed right after `spec`, and the `state.design` shape in the state block plus a sentence saying when it exists; `modes.md` also says (section 1) that design is an optional stage decided per ticket and adds no mode.
- The step 9 README test checks that the README has a `### Design stage (<x.y.z>,` heading whose version is not newer than the plugin's, instead of requiring the exact current version, so the next bump does not break it. The versions themselves are checked equal between `plugin.json` and the catalog entry, with identical descriptions.
- The README flowchart (not only the state diagram) shows the designer and H8, as the "Stop points" paragraph names the design choice.

## Steps done

- Step 1: 5589ce5
- Step 2: abec6b2
- Step 3: 5ce2a1a
- Step 4: 0bade3c
- Step 5: e03cc05
- Step 6: 7b15cf5
- Step 7: 3cf96ed
- Step 8: 678bb55
- Step 9: b1e0733

## Verification

1. `uv run pytest plugins/gated-dev-simple-workflow --ignore=plugins/gated-dev-simple-workflow/tests/test_flow_wait.py`: 984 passed.
2. Known issue #41: `test_flow_wait.py` run alone in a fresh clone of the ticket branch in a temp dir outside the repo (HEAD b1e0733): 62 passed. Warning: it fails in a linked worktree because of the test helper bug (#41), so it is not part of check 1; list it under the PR's "Skipped checks" with #41.
3. `uv run ruff check .`: All checks passed.
4. `claude plugin validate .`: Validation passed.
5. `jq . .claude-plugin/marketplace.json`: valid.

## Deviations from the plan

None of substance; the per-task deviation notes above (T1 to T5) list the small choices made inside the planned files.
