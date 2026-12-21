# Retrospective 1

## Window

Tickets, in corpus order (base ref `origin/main`):

| Key | Commit | Committed at | Run record version | `guidance.commit` | `guidance.files` |
| --- | --- | --- | --- | --- | --- |
| AD-7 | `2748a6b` | 2026-12-21T15:04:49Z | 1 | `null` | `[]` |
| AD-3 | `25b52c9` | 2026-12-21T14:48:01Z | 1 | `null` | `[]` |

- `from`: `null` (first retrospective, no earlier window).
- `to`: `6e223ba54be6446c3adb26006002be9483d4039c`.
- Neither ticket ran with project guidance: the guidance files were scaffolded after both runs (`2b2d353 docs(AD-2): scaffold the stage agents' guidance files`). Both ran on plugin 1.7.0.

## Numbers

| | AD-7 | AD-3 | Total |
| --- | --- | --- | --- |
| Mode (raises) | heavy (none, `modeHistory: []`) | heavy (none) | 0 raises |
| Dev tier (promotions) | godzilla; tasks T1 godzilla, T2-T4 workhorse (none, `devTierHistory: []`) | godzilla; T2 godzilla, T1/T3-T5 workhorse (none) | 0 promotions |
| Review rounds | 2 | 1 | 3 |
| Findings round 1 (critical/important/minor) | 0 / 1 / 3, CHANGES_REQUIRED | 0 / 0 / 3, PASS | 0 / 1 / 6 |
| Findings round 2 | 0 / 0 / 3, PASS | - | 0 / 0 / 3 |
| Verification failures (`verification failed:` promotions, warnings) | 0 in `run.json` (`warnings: []`); the dev report records 1 failing test in the full-suite runs, environment-caused (see Patterns) | 0 in `run.json`; the dev report records 1 expected failing doc test between T1 and T4 | 0 recorded |
| PR feedback rounds | 0 | 0 | 0 |
| Stops for the developer (`decisions.count`) | 1 (plan approval, auto-approved by config) | 1 (plan approval, auto-approved by config) | 2 |
| Time per stage | not recorded (version 1) | not recorded (version 1) | not recorded |
| Tokens | not recorded (version 1) | not recorded (version 1) | not recorded |
| Wall time `startedAt` to `completedAt` | 1 h 54 min | 1 h 38 min | 3 h 32 min |
| Outcome (`OUTCOMES`) | reverted false, followUpFixes 0, ciFailedAfterMerge false | reverted false, followUpFixes 0, ciFailedAfterMerge false | 0 reverts, 0 follow-up fixes, 0 CI failures |

Previous window: none, this is the first window.

## Patterns

### P1 (plan): the planned test command fails in a launcher-started session

Evidence:

- AD-7 `plan.md` `## Verification`: `uv run pytest plugins/gated-dev-simple-workflow` and `env -u TYPESAFE_API_KEY uv run pytest`. AD-7 `dev-report.md` T1: "1699 passed and 1 failed. The failure is `test_notify.py::test_silent_without_ticket_flow_key`, which comes from the environment ... `TICKET_FLOW_KEY=AD-7` is set, and `IsolatedEnv.clean` does not drop it." Its final `## Verification` again shows "1763 passed, 1 failed" for the planned command and has to switch to `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY`.
- AD-3 `plan.md` `## Verification`: `env -u TYPESAFE_API_KEY uv run pytest`. AD-3 `dev-report.md` runs every full suite "with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset" and its final verification is `env -u TYPESAFE_API_KEY -u TICKET_FLOW_KEY uv run pytest`, so the dev departed from the planned command in every task.
- At `to`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py` still drops only `GATE_*`, `TYPESAFE_*` and `CLAUDE_PROJECT_DIR`.

Change: new rule G-plan-1 in `plan.md` (the planner writes the full-suite command with both variables unset). The code cause belongs in a ticket (see the CLAUDE.md notes).

### P2 (plan, dev): parallel tickets of one set pick the same release number

Evidence:

- AD-3 `plan.md` `## Risks`: "other tickets of the same set may bump `1.8.0` / `1.9.0` first. If `origin/main` has moved by the time of delivery, take the next minor numbers".
- AD-7 `review.md` round 2: "versions consistent (plugin 1.8.0, catalog entry 1.8.0, `metadata.version` 1.9.0)", the same numbers as AD-3 (`dev-report.md` step 10, "release 1.8.0"). The merge commit `7195a65` on the AD-7 branch resolved conflicts in `marketplace.json`, `plugin.json`, `CLAUDE.md`, the README history and `tests/test_retro_docs.py`: "plugin 1.9.0, metadata 1.10.0 (AD-3 released 1.8.0)".

Change: none. Both plans already put the bump and the pinned test in one last step, and the collision appears only at merge time, after the stage agents finish, so a rule for a stage agent would not have prevented it. Noted for the CLAUDE.md review.

### Other observations (one ticket each, see `## Not changed`)

- AD-7: the review's only `## Important` finding was in a documented CI example that a string-only test could not catch.
- AD-3: a doc test outside the step's file list pinned the old wording, and a shape test stayed red from T1 until T4.

## Effect of earlier rules

There were no rules in this window: both tickets ran with `guidance.files: []`, and the guidance files at the start of this retrospective held no rule. Both run records are version 1, so `guidance.applied` is unknown for both tickets. Nothing to judge, and there are no removal candidates.

## Changes

- `plan.md`: added G-plan-1 (`## Verification` and full-suite `Check:` lines use `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`), origin `(retro-1: AD-7, AD-3)`.
- `spec.md`, `dev.md`, `review.md`, `design.md`: none.
- Proposals for `(manual)` rules: none (no `(manual)` rule exists).

## Notes for the CLAUDE.md review

- The test command in CLAUDE.md ("Run the normal suite with `env -u TYPESAFE_API_KEY`") is incomplete inside a launcher-started session: `TICKET_FLOW_KEY` must be unset as well, or `test_notify.py::test_silent_without_ticket_flow_key` fails (AD-7, AD-3). The lasting fix is in code: `IsolatedEnv.clean` in `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py` should also drop `TICKET_FLOW_KEY`. That needs a ticket. Once it lands, G-plan-1 can be removed.
- Tickets of one set that run in parallel all bump the same plugin and `metadata.version` numbers. The ticket merged later renumbers its release, the README history section and the pins in `tests/test_retro_docs.py` while resolving the merge (AD-3, AD-7, merge commit `7195a65`). This convention could be stated where CLAUDE.md describes version bumps.

## Not changed

- AD-7 (one ticket): the review's `## Important` finding was that `tests/test_scheduling_example.py` "only compares strings, so it cannot catch" an invalid GitHub Actions expression (`runner` context in a workflow-level `env:`). A possible future rule for review or plan is to check documented CI or config examples against the tool's real rules, not by string match. It needs a second ticket.
- AD-3 (one ticket): `tests/test_design_agent.py` pinned the old `## Guidance not applied` wording and was not in the step's file list (dev report T4). From T1 to T3 the plugin suite had one known failure (`test_pipeline_spec_shape_block_lists_exactly_the_record_keys_in_order`) because the document it checks was planned for T4. A possible plan rule is to list the doc tests that pin a changed text and to order steps so the suite stays green after each task. It needs a second ticket.
- AD-3 (one ticket): `plan.md` `## Verification` uses an absolute machine-local worktree path (`/Users/.../orca/workspaces/...`) where AD-7 used `<WORKTREE>`. This is a public repository.
- Both tickets list many "choices left open by the plan" deviations in their dev reports (AD-7 T1: 6 items; AD-3 T2: 6 items). None led to a finding, so there is no rule for now.
- No aborted runs were given for this window.
