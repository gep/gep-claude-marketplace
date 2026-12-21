# Retrospective 1

## Window

- Tickets, in corpus order: AD-7, AD-3.
- Base commits: `from` none (first retrospective; `maint/log.json` holds no `retro` entry), `to` `6e223ba54be6446c3adb26006002be9483d4039c` on `origin/main`.
- Per ticket:

| Ticket | Commit read | Run record `version` | `guidance.commit` | `guidance.files` | Plugin |
| --- | --- | --- | --- | --- | --- |
| AD-7 | `2748a6b` (2026-12-21T15:04:49Z) | 1 | `null` | `[]` | 1.7.0 |
| AD-3 | `25b52c9` (2026-12-21T14:48:01Z) | 1 | `null` | `[]` | 1.7.0 |

Both tickets ran without project guidance; the guidance files were added after them (scaffold, PR #64).

## Numbers

From `run.json` (both version 1):

| | AD-7 | AD-3 | Total |
| --- | --- | --- | --- |
| Mode | heavy | heavy | 2 heavy |
| Mode raises (`modeHistory`) | 0 | 0 | 0 |
| Dev tier / tasks | godzilla; T1 godzilla, T2-T4 workhorse | godzilla; T2 godzilla, T1, T3-T5 workhorse | 9 tasks (2 godzilla, 7 workhorse) |
| Tier promotions (`devTierHistory`) | 0 | 0 | 0 |
| Review rounds | 2 | 1 | 3 |
| Findings critical / important / minor | r1: 0 / 1 / 3 (CHANGES_REQUIRED); r2: 0 / 0 / 3 (PASS) | r1: 0 / 0 / 3 (PASS) | 0 / 1 / 9 |
| Verification failures (`verification failed:` promotions, warnings) | 0 (`warnings: []`) | 0 (`warnings: []`) | 0 |
| PR feedback rounds | 0 | 0 | 0 |
| Stops for the developer (`decisions.count`) | 1 (plan approval, auto-approved by config) | 1 (plan approval, auto-approved by config) | 2 |
| Time per stage | not recorded (version 1) | not recorded (version 1) | not recorded |
| Tokens | not recorded (version 1) | not recorded (version 1) | not recorded |
| Outcome: reverted / followUpFixes / ciFailedAfterMerge | false / 0 / false | false / 0 / false | 0 reverted, 0 follow-up fixes, 0 CI failures |

The AD-7 round 2 minor findings are the round 1 ones carried over, not new ones; the window has 6 distinct minor findings. Only wall time from `startedAt` to `completedAt` is available: AD-7 1 h 55 min, AD-3 1 h 38 min.

Previous window: none. This is the first window, so there is nothing to compare with.

## Patterns

### Plan verification commands fail in launcher-started sessions (role: plan)

Evidence:

- AD-7 `plan.md` `## Verification`: `env -u TYPESAFE_API_KEY uv run pytest`. AD-7 `dev-report.md` T1: "1699 passed and 1 failed. The failure is `test_notify.py::test_silent_without_ticket_flow_key`, which comes from the environment ... this session was started by the launcher, so `TICKET_FLOW_KEY=AD-7` is set, and `IsolatedEnv.clean` does not drop it." Its final verification again shows "1763 passed, 1 failed", and every later run used `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY`. The reviewer of AD-7 used the same workaround.
- AD-3 `plan.md` `## Verification`: `... && env -u TYPESAFE_API_KEY uv run pytest`. AD-3 `dev-report.md`: "The full plugin suite (run with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset)" and "`env -u TYPESAFE_API_KEY -u TICKET_FLOW_KEY uv run pytest`: 2530 passed".

In both tickets the planned verification command did not run cleanly as written, and the dev stage had to depart from the plan for a reason unrelated to the change. The cause is in the test helper (`plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py` drops `GATE_*`, `TYPESAFE_*` and `CLAUDE_PROJECT_DIR`, but not `TICKET_FLOW_KEY`), and it is still there at `to`.

Change: new rule G-plan-1 in `plan.md`: whole-plugin or whole-repo pytest commands in the plan unset both `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY`. Fixing the test helper would be the real cure. That needs a ticket (see `## Not changed`). Once the fix lands, G-plan-1 can be removed.

## Effect of earlier rules

No earlier rules exist. At `to`, the guidance files (`spec.md`, `design.md`, `plan.md`, `dev.md`, `review.md`) hold only the title and a format comment, and both tickets ran with `guidance.files: []`. Both run records are version 1, so `guidance.applied` is unknown for them, not "not applied". There is no earlier report, so there is no removal candidate.

## Changes

- `plan.md`: added **G-plan-1** (whole-plugin or whole-repo pytest commands are written as `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest ...`). Origin `(retro-1: AD-7, AD-3)`.
- `spec.md`, `design.md`, `dev.md`, `review.md`: no change.
- `(manual)` rules: none exist, so there are no proposals.

## Notes for the CLAUDE.md review

- `## Test and validate` and the `destructive-guard` live-test bullet say to run the normal suite with `env -u TYPESAFE_API_KEY`. In a session the launcher started (`TICKET_FLOW_KEY` set, which covers every `/ticket` session it opens), the `gated-dev-simple-workflow` suite also needs `env -u TICKET_FLOW_KEY`. Otherwise `tests/test_notify.py::test_silent_without_ticket_flow_key` fails (AD-7 and AD-3 `dev-report.md`, AD-7 `review.md`). The command that ran clean in both tickets was `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`.

## Not changed

- **Test helper fix (code, both tickets).** `IsolatedEnv.clean` in `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py` does not drop `TICKET_FLOW_KEY`. That is a code change for a ticket, outside this stage. G-plan-1 stands in for it until then.
- **Documented config example that was not valid on its platform (plan/review, AD-7 only).** Step 7 of the plan put `PLUGIN: ${{ runner.temp }}/...` into the workflow-level `env:` of the CI example. Review round 1 found that the `runner` context is not available there and that "the test only compares strings, so it cannot catch this". That cost one review round. Seen in one ticket only, so it waits for the next window.
- **Minor findings that ask for a sentence in the docs (review, both tickets).** Five of the six distinct minor findings propose to document a known limitation: AD-7 asks to pin the plugin clone, to say that the trigger blocks on a plain host, and to explain the submodule fallback; AD-3 asks to describe the v1 upgrade on re-run and the `gh run list --limit 200` limit. None was fixed (they are optional). Since they are optional and cost no round, no rule; check whether they come back as PR feedback or follow-up fixes.
- **Intermediate full-suite failure caused by task order (plan, AD-3 only).** A test pinning the `pipeline-spec.md` shape block failed after T1-T3 until the document changed in T4. One ticket.
- **Reading the outcome numbers.** The AD-3 review notes that `followUpFixes` also counts a later docs commit under `<ticketsDir>/<KEY>/` and that `gh run list --limit 200` can miss runs. In later windows, a non-zero `followUpFixes` needs a look at the commits before it counts as a problem.
- **Run record version.** AD-3 introduced run record version 2, but both records of this window are version 1 (plugin 1.7.0). Time per stage, tokens and `guidance.applied` are available from the next window on.
- **Stops for the developer.** Both stops were the plan approval, auto-approved by config. No developer decision was needed in this window.
- Aborted runs: none were passed to this retrospective.
