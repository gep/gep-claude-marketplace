---
parent: AD-0
rank: 12
blockedBy: []
status: todo
---

# The retrospective agent and the CLAUDE.md steward ran in the background although the skills ask for the foreground

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/75 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

`skills/ticket-retro/SKILL.md` (section 6, used by the dry run of section 4 step 7) and `skills/claude-md-review/SKILL.md` (section 7 step 2, used by the dry run of section 6 step 4) both say to spawn the agent in the foreground (the latter: "never `run_in_background`"). In AD-2 the developer observed that the retrospective agent of the dry run and the steward of the CLAUDE.md dry run ran in the background, and that the AD-2 planner did too. In the background the session's answer comes later and a `NEEDS_DECISION` block can be missed.

Source: `docs/tickets/AD-2/notes/sessions.md` (sections `retro dry run` and `CLAUDE.md dry run`, field `confusing`).

## Expected

The agents run in the foreground, as the skills say. If the harness can start them in the background anyway, the skills say what the session does then (wait for the result before it continues), or a test pins the foreground wording.

## Where

- `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`
- `plugins/gated-dev-simple-workflow/skills/claude-md-review/SKILL.md`

## Found in

`docs/workflow/dogfood-1.md` (Defects, #6), ticket AD-2, issue #55.
