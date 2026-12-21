# Review: AD-2

Scope read: `git diff origin/main...HEAD` (17 files: `docs/workflow/dogfood-1.md` and paths under `docs/tickets/AD-2/`), `plan.md`, `dev-report.md`, `decisions.md`, `evidence.md`, the notes and the drafts. Checked against `origin/main`: three `run.json` files added (AD-3, AD-7, GH-65), `docs/workflow/retro/retro-1.md` present, `maint/log.json` with exactly one `retro` entry (`n: 1`, `baseCommit` `6e223ba`). The branch changes no plugin file, no version and no `run.json`. `guidance.py check` exits 0. The hygiene grep finds no machine path, foreign key, cloud id or MCP name in the report, evidence, notes or drafts (the only hit outside `plan.md` is the git-ignored, uncommitted `state.json`). Durations, the G-plan-1 text, the 4 absolute-path lines in AD-3's `plan.md` (213 to 216), the "four guidance files" wording (`guidance.md:208`, `retro_check.py:19` against five `GuidanceRoles.ROLES`) and the missing `TICKET_FLOW_KEY` in `IsolatedEnv.clean` all match the evidence.

## Critical

- docs/workflow/dogfood-1.md:1 — the file is a changed path under `WORKFLOW_DIR=docs/workflow`, and stage agents never write there (reviewer rule, `agents/ticket-reviewer.md`) — this is the finding the plan (`## Risks`) and `decisions.md` expect and the developer accepts at H5: accept it there and keep the path as the ticket names it; otherwise move the report outside `docs/workflow/`. Defect #4 of the report is observed now, so its "expected from the documents; not yet seen in a review" wording can be updated in the `fix-pr` round that fills in the issue numbers.

## Important

- docs/workflow/dogfood-1.md:95 — AC5 is not met yet: all 7 rows of `## Defects` still say `draft: docs/tickets/AD-2/issues/<nn>-<slug>.md` instead of `#N` — file the 7 drafts (`gh issue create --title "<first line without '# '>" --body-file <file>`, done by the orchestrator or the developer, not by a stage agent) and replace each `draft:` cell with the issue number before the merge, as the plan's `fix-pr` round provides. This is the planned gap, not a dev error; the dev report records it.

## Minor

- docs/tickets/AD-2/dev-report.md:38 — `## Guidance applied` says `None`, although the plan lists G-plan-1 and the dev ran the pytest command the way it prescribes (the verification section says so) — list `G-plan-1` or say that it acted through the plan and not through the dev's own reading.
- docs/workflow/dogfood-1.md:13 — the verdict "Yes" rests on a single rule from a 2-ticket window; the report states this plainly, so no change is needed. Re-run the question after the next retrospective with at least 5 tickets (as `## Proposals` 1 says).

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
