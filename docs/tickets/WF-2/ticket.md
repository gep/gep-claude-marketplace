---
parent: WF-0
status: todo
base: WF-1/project-guidance-layer-for-the-stage-age
---

# Committed run record (`run.json`) per ticket

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/36 (overview: issue #34)

Stacked on WF-1/project-guidance-layer-for-the-stage-age (WF-1, PR #42)

Decisions D1-D4 of #34 are answered by the developer (they override "Decisions taken as defaults" in #34; no stage should stop to ask about them):
- D1: the designer produces UI/UX concepts only; architecture stays with the planner.
- D2: retrospective changes are applied automatically: `retro.autoApply` defaults to true (a project can set it to false to get a PR instead).
- D3: CLAUDE.md corrections are delivered as a PR (`claudeMd.delivery` default "pr"; "merge" stays opt-in).
- D4: not answered; build the default (local due check when /ticket or /ticket-flow starts; cloud schedule and CI cron documented as options).

_Migrated from `docs/tickets/WF-2/ticket.md`._

Parent: [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34) · rank: 2 · blocked by: [WF-1](https://github.com/gep/gep-claude-marketplace/issues/35)

Foundation B of [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34).

## Why

`state.json` is never committed and disappears with the worktree after the
merge. With it go the facts a retrospective needs most: which mode ran and
whether it was raised, dev tier promotions, review rounds, verification
failures, PR feedback rounds, skipped checks. `spec.md`, `plan.md`,
`dev-report.md` and `review.md` reach the base branch, but they do not say
how the run went. This ticket writes a small committed summary next to them.

## What to build

1. **`startedAt`.** Kickoff (SKILL.md section 3, step 6) writes `startedAt`
   into `state.json`. A state without it (a run started before this ticket)
   is handled everywhere as "unknown".
2. **`<ticketsDir>/<KEY>/run.json`**, written by the orchestrator from
   `state.json` and the ticket files. No subagent. Suggested shape:

   ```json
   {
     "version": 1,
     "ticket": "PROJ-1",
     "title": "Export reports as CSV",
     "baseBranch": "main",
     "startedAt": "ISO-8601 or null",
     "completedAt": "ISO-8601",
     "mode": "medium",
     "modeHistory": [{ "from": "light", "to": "medium", "by": "riskPaths", "reason": "..." }],
     "planAutoApproved": false,
     "delivery": "pr | merge",
     "devTier": "workhorse",
     "tasks": [{ "task": "T1", "tier": "pawn" }],
     "devTierHistory": [{ "from": "pawn", "to": "workhorse", "stage": "dev", "task": "T1", "reason": "..." }],
     "reviewRounds": 2,
     "findings": [{ "round": 1, "critical": 0, "important": 2, "minor": 3, "verdict": "CHANGES_REQUIRED" }],
     "decisions": { "count": 3, "byStage": { "spec": 1, "plan": 1, "dev": 1 } },
     "warnings": [{ "stage": "dev", "command": "...", "reason": "..." }],
     "prFeedbackRounds": 0,
     "guidance": { "commit": "sha or null", "files": ["plan.md", "dev.md"] },
     "pluginVersion": "1.2.0"
   }
   ```

   - `findings` counts come from the headings of each committed `review.md`
     round (read with `git log` / `git show` on the ticket branch, since the
     file is overwritten per round).
   - `guidance.commit` is the last commit that touched
     `<workflowDir>/guidance/` as seen from the worktree at kickoff, `null`
     when there is none; `files` are the guidance files that were passed to
     an agent in this run.
   - Decision texts are not copied (they are in `decisions.md`); only counts.
   - No absolute paths, no user names, no host names: the file is committed.
3. **When it is written.**
   - In section 9a, after verification passes (step 1) and before the clean
     tree check (step 2): write, format, commit alone with an explicit
     pathspec as `docs(<KEY>): add run record` plus the trailer. Both the PR
     path and the auto-merge path (9e) therefore carry it.
   - In section 9b, when a PR feedback round closes: update
     `prFeedbackRounds`, `findings` (when a review ran in the round),
     `warnings` and `completedAt`, commit as `docs(<KEY>): update run record`
     and push with the round's other commits.
   - On `--resume` in stage `complete`, writing it again is safe (same
     content, no empty commit).
4. **Reader class.** One class (suggested `RunRecord` in
   `scripts/gated_dev/run_record.py`) that parses and validates a `run.json`
   text and exposes its fields; [WF-3](https://github.com/gep/gep-claude-marketplace/issues/37) and [WF-5](https://github.com/gep/gep-claude-marketplace/issues/39) read records only through it.
   An unknown `version` or invalid JSON is reported, never guessed.
5. **Deterministic writer (preferred).** A script entry (suggested
   `scripts/run_record.py write --state <path>`) that builds the file from
   `state.json` and the branch's `review.md` history, so the numbers do not
   depend on the orchestrator's arithmetic. The orchestrator only runs it and
   commits the result.
6. **Scope check and reviewer.** `run.json` is an orchestrator file like
   `decisions.md`: stage agents do not write it, and the scope check allows
   the orchestrator's commit.
7. **Docs.** "Files per ticket" in `references/config.md` and the README,
   `references/pipeline-spec.md` (stage table, state section), the PR body's
   `## Spec & plan` links include `run.json`.

## Out of scope

- A record for aborted runs on the base branch (their branch is not merged).
  An aborted run keeps its `state.json` in its worktree; [WF-5](https://github.com/gep/gep-claude-marketplace/issues/39) may read that
  when it is still there.
- Any dashboard or report over the records.

## Acceptance criteria

- A run that ends in a PR has `run.json` committed on the ticket branch before
  the push, in its own commit, and the PR body links it.
- An auto-merge run has it in the merged history too.
- A feedback round (`--address-review`) updates the file and pushes it.
- The writer produces the expected file for fixture states: light mode
  without review (`reviewRounds: 0`, `findings: []`), a raised mode, a tier
  promotion, two review rounds, skipped checks, a state without `startedAt`.
- The file contains no absolute path and nothing from `state.worktree`,
  `state.host` or `state.watch`.
- `RunRecord` rejects invalid JSON and an unknown version with a clear
  message.
- A resumed run in stage `complete` does not create a second commit when
  nothing changed.

## Files likely touched

`skills/ticket/SKILL.md` (sections 3, 9a, 9b),
`skills/ticket/references/{pipeline-spec.md, config.md}`,
`scripts/run_record.py` and `scripts/gated_dev/run_record*.py` (new, one class
per file), `README.md`, `tests/` (new `test_run_record.py`, fixtures),
`.claude-plugin/plugin.json`, the catalog.

## Notes

- Mode suggestion: medium.
- Keep the record small. Anything a later reader can get from git or from the
  other ticket files should not be duplicated here.


