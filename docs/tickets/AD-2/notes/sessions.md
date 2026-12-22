# Session notes

Kept by the orchestrator for the dogfood report. Only observed facts; unknown values say so.

## AD-3

started: 2026-12-21T13:10:10Z
ended: 2026-12-21T14:47:57Z (run.json completedAt)
stops: run.json records 1 decision; gate and permission prompts not observed
plugin version: 1.7.0
produced: PR #61, merged
failures: not observed
confusing: not observed
issues: none filed

## AD-7

started: 2026-12-21T13:09:56Z
ended: 2026-12-21T15:04:49Z (run.json completedAt)
stops: run.json records 1 decision; gate and permission prompts not observed
plugin version: 1.7.0
produced: PR #62, merged; 2 review rounds
failures: not observed
confusing: not observed
issues: none filed

## CLAUDE.md review

started: unknown
ended: log entry 2026-12-21T13:11:40Z
stops: not observed
plugin version: 1.7.0 (installed in its worktree)
produced: PR #60, merged; docs/workflow/claude-md/2026-12-21.md
failures: not observed
confusing: not observed
issues: none filed

## guidance.py init

started: 2026-12-21
ended: 2026-12-21
stops: 0
plugin version: 1.7.0
produced: PR #64 (five guidance files)
failures: none
confusing: the documented flow has no step that brings the output to the base branch; a branch and PR were made by hand

## Other notes

- AD-2: the planner's question on how to split a run-and-report ticket was not understood by the developer on first asking and had to be restated in plain words.
- AD-2: the retrospective is not due at 2 completed tickets (retro.every 10), so the run needs --force.

## retro dry run

started: 2026-12-21 (exact time not observed)
ended: 2026-12-21 (the screen shows 2m 28s)
stops: none seen on screen
plugin version: main checkout install 1.9.0
produced: notes/retro-dry-run.md and .diff; one proposed planner rule (G-plan-1); nothing delivered
failures: none
confusing: the retrospective agent ran in the background although the skill asks for the foreground (the planner of AD-2 did the same)
issues: none filed yet

## Defect candidates (not filed yet)

- test_notify.py::test_silent_without_ticket_flow_key fails when TICKET_FLOW_KEY is set, as in every launcher-started session: IsolatedEnv.clean does not drop it. Reproduced on the AD-2 branch: 1 failed, 15 passed.
- docs/tickets/AD-3/plan.md on main holds machine-local absolute paths (4 matching lines); the repo is public.

## retro 1 (real run)

started: unknown (not opened by the orchestrator)
ended: PR #68 created 2026-12-21T15:51:56Z, merged the same day
stops: not observed
plugin version: not observed
produced: PR #68: guidance/plan.md (G-plan-1), maint/log.json, retro/retro-1.md
failures: none observed
confusing: ran with 2 finished tickets, before the third ticket the AD-2 ticket asks for
issues: none filed

## CLAUDE.md dry run

started: 2026-12-21 (exact time not observed)
ended: 2026-12-21 (the screen shows 1m 54s)
stops: none seen on screen
plugin version: main checkout install 1.9.0
produced: notes/claude-md-dry-run.md; three proposed additions, nothing changed
failures: none
confusing: the session said it could not tell whether the command was typed or sent by a script; the main checkout was 46 commits behind origin/main; the steward agent ran in the background
issues: none filed

## GH-65

started: 2026-12-21T15:22:55Z
ended: 2026-12-21T21:06:18Z (run.json completedAt)
stops: run.json records 2 decisions; gate and permission prompts not observed
plugin version: 1.7.0
produced: PR #69, merged; heavy mode, 1 review round
failures: not observed
confusing: not observed
issues: none filed
