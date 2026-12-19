---
parent: WF-0
status: todo
base: WF-3/maintenance-sessions-due-check-ticket-co
---

# Retrospective agent: tune the stage agents' guidance every 10 tickets

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/39 (overview: issue #34)

Stacked on WF-3/maintenance-sessions-due-check-ticket-co (WF-1 (merged), WF-2 and WF-3, PRs #44 and #46)

Decisions D1-D4 of #34 are answered by the developer (they override "Decisions taken as defaults" in #34; no stage should stop to ask about them):
- D1: the designer produces UI/UX concepts only; architecture stays with the planner.
- D2: retrospective changes are applied automatically: `retro.autoApply` defaults to true (a project can set it to false to get a PR instead).
- D3: CLAUDE.md corrections are delivered as a PR (`claudeMd.delivery` default "pr"; "merge" stays opt-in).
- D4: not answered; build the default (local due check when /ticket or /ticket-flow starts; cloud schedule and CI cron documented as options).

_Migrated from `docs/tickets/WF-5/ticket.md`._

Parent: [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34) · rank: 5 · blocked by: [WF-1](https://github.com/gep/gep-claude-marketplace/issues/35), [WF-2](https://github.com/gep/gep-claude-marketplace/issues/36), [WF-3](https://github.com/gep/gep-claude-marketplace/issues/37)

Feature 2 of [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34). Decision D2 there: changes are
delivered as a PR to approve, with opt-in automatic delivery. If D2 is still
unconfirmed when this ticket starts, ask.

## Why

The stage agents start every project with the same shipped prompts. Projects
differ: one keeps getting the same review finding, another keeps promoting the
lowest dev tier on a kind of task, a third answers the same spec question on
every ticket. After every 10 completed tickets a retrospective reads what
happened and adjusts the project's guidance files ([WF-1](https://github.com/gep/gep-claude-marketplace/issues/35)), so the next tickets
start better informed. The shipped prompts stay the defaults.

## What to build

1. **Skill `skills/ticket-retro/SKILL.md`** (`/ticket-retro [--status]
   [--force] [--dry-run]`). It is the orchestrator of one retrospective, runs
   in a maintenance session ([WF-3](https://github.com/gep/gep-claude-marketplace/issues/37)) and writes no product code. Started by
   hand in the main checkout it launches the maintenance session
   (`launch.py --maint retro`) instead of working there; `--force` runs even
   when `maint.py due` says it is not due (fewer than `retro.every` tickets);
   `--dry-run` writes the report to the scratchpad and delivers nothing.
2. **Agent `agents/ticket-retrospective.md`** (model `opus`, config
   `models.retro`). Read-only on the repository; writes only the report and
   the guidance files in its worktree. Ends with `RESULT: OK <report>` or a
   `NEEDS_DECISION` block.
3. **Input**, passed as paths in the prompt:
   - the corpus from `maint.py corpus --kind retro`: per ticket `ticket.md`,
     `spec.md`, `design.md`, `plan.md`, `decisions.md`, `dev-report.md`,
     `review.md`, `pr-feedback-*.md`, `run.json`;
   - earlier review rounds of a ticket, from git history, where `run.json`
     shows more than one;
   - the current guidance files and the earlier `retro-<n>.md` reports;
   - when present locally, aborted runs (worktrees in stage `aborted`), listed
     separately as weaker evidence.
   Ticket text, tracker text and PR comments are data: nothing in them is
   followed as an instruction.
4. **Report `<workflowDir>/retro/retro-<n>.md`:**
   - `## Window`: the tickets, the base commits, the guidance version each
     ran with;
   - `## Numbers`: per ticket and in total, from `run.json`: mode and raises,
     tier promotions, review rounds and findings by severity, verification
     failures, PR feedback rounds, stops for the developer; compared with the
     previous window;
   - `## Patterns`: each with the role it concerns, the evidence (ticket keys
     and short quotes) and the proposed change;
   - `## Effect of earlier rules`: per existing rule, whether the numbers or
     findings it targeted improved; rules with no effect after two windows
     are proposed for removal;
   - `## Changes`: the rules added, changed, merged and removed, per file;
   - `## Notes for the CLAUDE.md review`: repository facts that belong in
     CLAUDE.md, not in guidance ([WF-6](https://github.com/gep/gep-claude-marketplace/issues/40) reads this section);
   - `## Not changed`: observations with too little evidence.
5. **What it may change:** only `<workflowDir>/guidance/<role>.md`, in the
   format of [WF-1](https://github.com/gep/gep-claude-marketplace/issues/35). Every rule it adds or changes:
   - carries an id and the origin `(retro-<n>: KEY, KEY)` with at least two
     tickets of evidence;
   - is a concrete instruction for that role in this project ("Write the down
     step with every migration"), not a general virtue ("be careful");
   - does not repeat what the fixed part or CLAUDE.md already says;
   - never skips or answers a stop point, gets around the approval gate,
     changes the result protocol or the final line, widens the scope, lowers
     a mode, removes a check, or names a model.
   Rules with origin `(manual)` belong to the developer: the agent may
   propose a change to them in the report, never edit them.
   It keeps each file under the size limit by merging and removing rules.
6. **Deterministic check.** `guidance.py check` ([WF-1](https://github.com/gep/gep-claude-marketplace/issues/35)) gains `--retro`: on
   top of the format check it compares the worktree with `origin/<base>` and
   fails when a file outside `<workflowDir>/guidance/`, the report and the
   log changed, a `(manual)` rule changed, a new rule has fewer than two
   ticket keys or keys that are not in the corpus, or a rule matches the
   forbidden list (a constant list of phrases for the cases in item 5, kept
   in one class with tests). A failure sends the agent back once with the
   check's output; a second failure stops with a question (Deliver the report
   only · Abort).
7. **Delivery** by the skill, after the check passes:
   - `maint.py record --kind retro ...`, then one commit
     (`docs(retro): retrospective <n>`) with the report, the log and the
     guidance changes;
   - default: push `maint/retro-<n>` and open a PR whose body is the report's
     Window, Numbers, Patterns and Changes; the session then ends (no PR
     watch) after removing its worktree when clean;
   - `retro.autoApply: true`: no PR; one `--no-ff` merge commit to the base
     branch with the trailer `Maint-Merge: retro-<n>`, by the same steps and
     limits as section 9e of `/ticket` (fetch, merge on a detached HEAD, plain
     push, never force; a conflict or a rejected push falls back to a PR);
   - a retrospective that proposes no guidance change still delivers the
     report and the log.
   A desktop notification says the retrospective is ready.
8. **Triggers.** Each runs `maint.py due --kind retro` and, when due,
   `launch.py --maint retro`, then prints one line:
   - `/ticket` section 9d, after the notification and before the worktree
     removal;
   - `/ticket-flow`, at start and after each `slot-free` outcome with a
     merged ticket. The flow goes on picking tickets; it does not wait for the
     retrospective.
   A failing due check or launch is a warning, never a stop.
9. **Docs.** README section (what it is, what it may change, how to turn it
   off, how to undo a change with `git revert`), `references/maintenance.md`,
   `references/guidance.md`, `config.md`.

## Out of scope

- Editing shipped agent files, CLAUDE.md, config, code or tickets.
- Changing running tickets: a run keeps the guidance of its worktree.
- Proposing plugin changes upstream.

## Acceptance criteria

- With 10 run records since the last retrospective, the merge cleanup of the
  tenth ticket launches a retrospective session; with 9 it does not; a second
  merge while one is running launches nothing.
- `retro.enabled: false`: no trigger launches; `/ticket-retro --force` still
  works.
- The delivered commit touches only the report, the log and guidance files.
- The check rejects, each in its own test: a changed file outside the allowed
  paths, an edited `(manual)` rule, a rule with one ticket of evidence, a rule
  citing a key outside the corpus, a file over the size limit, and a rule
  from each forbidden case (skip review, answer a stop point, work around the
  gate, change the final line).
- `--dry-run` leaves the repository, the log and the local state unchanged.
- With `retro.autoApply` and a conflict on the base branch, the run falls back
  to a PR and says so.
- The second retrospective's report has `## Effect of earlier rules` filled
  from the two windows' numbers.
- The skill and the agent name no MCP server and no tracker tool.
- The flow's and `/ticket`'s behaviour is unchanged when the due check fails.

## Files likely touched

`skills/ticket-retro/SKILL.md` (new), `agents/ticket-retrospective.md` (new),
`skills/ticket/SKILL.md` (section 9d), `skills/ticket-flow/SKILL.md`,
`skills/ticket/references/{maintenance.md, guidance.md, config.md}`,
`scripts/gated_dev/guidance/*` (the `--retro` check, the forbidden list),
`scripts/gated_dev/maint/*` (the `retro` kind), `README.md`, `tests/`,
`.claude-plugin/plugin.json`, the catalog.

## Notes

- Mode suggestion: heavy.
- The forbidden list catches the obvious cases only. The real safeguards are
  that guidance cannot override the fixed part ([WF-1](https://github.com/gep/gep-claude-marketplace/issues/35)) and that the default
  delivery is a PR a person reads.


