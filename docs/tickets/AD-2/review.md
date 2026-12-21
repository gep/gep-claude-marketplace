# Review: AD-2

Scope read: `git diff origin/main...HEAD` (18 files: `docs/workflow/dogfood-1.md` and paths under `docs/tickets/AD-2/`), `plan.md`, `dev-report.md` (with the round 1 fixes), `decisions.md`, `evidence.md`, the notes and the seven drafts. This is round 2: it checks the round 1 findings against the new commits (`8c04456`, `50d9fb5`).

Checked against `origin/main` (fetched): AC1 holds (`run.json` added for AD-3, AD-7, GH-65, none for AD-2); AC2 holds (`docs/workflow/retro/retro-1.md` present); AC3 holds (`maint/log.json` has exactly one `retro` entry, `n: 1`, `baseCommit` `6e223ba`, tickets AD-7 and AD-3). AC4: `dogfood-1.md` has the 7 sections in the planned order, and line 9 is exactly `Does the retrospective produce rules a developer would have written by hand? Yes.` with the G-plan-1 example for and against and the 2-ticket limit stated. AC5: `## Defects` has no `draft:` cell left; its rows name #70 to #76, and `gh issue view` shows all seven issues open with titles that match the seven drafts in order (01 = #70 to 07 = #76). AC6: both CLAUDE.md runs (PR #60 and the dry run) are covered. AC7: the branch changes no plugin file, no `plugin.json` or `marketplace.json`, no version and no `run.json`; the hygiene grep finds no machine path, foreign key, cloud id or MCP name in the report, evidence, notes or drafts (the only hits are the quoted grep pattern in `plan.md` and `dev-report.md`). `guidance.py check` exited 0 per the dev report; the plugin suite ran green (1967 passed) with the G-plan-1 form of the command. No test was changed, weakened or skipped, since no code changed.

## Critical

- docs/workflow/dogfood-1.md:1 — ACCEPTED by the developer (`DECISIONS`, report path, and `decisions.md` H5): the file is a changed path under `WORKFLOW_DIR=docs/workflow`, and the reviewer rule makes every such path critical — no fix wanted; the report stays at the path the ticket names. Defect #4 of the report (issue #73) records the friction, and failure 4 of the report now says the finding was raised and accepted.

## Important

None

## Minor

- docs/tickets/AD-2/dev-report.md:38 — `## Guidance applied` says `None` while the plan lists G-plan-1 and the dev ran the pytest command in its form; the round 1 note explains that the rule acted through the plan, which is a fair reading — nothing to do, or add `G-plan-1` there if the retrospective should count the observation.
- docs/workflow/dogfood-1.md:13 — the "Yes" rests on one rule from a 2-ticket window; the report says so plainly — re-judge after a retrospective with at least 5 tickets (`## Proposals` 1).

## Guidance applied

None

VERDICT: PASS
