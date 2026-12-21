# Dev report: AD-2

## Task T1

- Step 1: check the loop ran and collect the evidence, commit `8d40941` (`docs(AD-2): collect the evidence of the loop run`). Wrote `docs/tickets/AD-2/evidence.md` (7 sections) and committed it together with `docs/tickets/AD-2/notes/`, unchanged.
- Checks: `grep -c '^## ' evidence.md` prints `7`; the run record table has 3 rows (AD-3, AD-7, GH-65); `## Due check after retro-1` says AC3 holds; the machine-path grep prints nothing.
- Deviations: `origin/main` moved from `d10ddcb` to `343943d` (release commit, no `run.json`, log entry or guidance file), so every precondition of Step 1.3 still held and `evidence.md` `## Base` names `343943d`. The rule text was taken from `d7727e4`, the same change as the `git diff 6e223ba 8c64402 -- docs/workflow/guidance/` of the plan. The retro and CLAUDE.md launch times come from `maint.py status`.

## Task T2

Steps 2 and 3, built from `evidence.md`, the developer's notes and the stage files of the corpus tickets on `origin/main`.

## Steps done

- Step 1: `8d40941` (task T1, above).
- Step 2: `f17d1ef` `docs(AD-2): write the dogfood report of the loop run`. Wrote `docs/workflow/dogfood-1.md` with the layout of the plan: Verdict (Yes, with two examples and the caveat that retro-1 saw 2 tickets), Sessions (8 rows), Rules proposed (12 rows), Failures and confusing steps (11 items), Evidence rule (`about right`), Proposals (6) and Defects (7 rows).
- Step 3: `203be94` `docs(AD-2): draft one issue per unfiled defect`. Wrote 7 drafts in `docs/tickets/AD-2/issues/` (`01` to `07`); every first line starts with `# [gated-dev-simple-workflow]`, and every `draft:` path in `## Defects` matches a file.

Defect candidates of the plan checked against the evidence: kept 7 (helper `TICKET_FLOW_KEY`; absolute paths in AD-3's `plan.md`, 4 lines; "four guidance files" against 5 roles; `WORKFLOW_DIR` fence; no delivery step after `guidance.py init`; agents in the background; stale checkout in the CLAUDE.md dry run). Dropped the `maint/log.json` conflict candidate: PR #60 merged at 15:31Z, before PR #68 was created at 15:51Z, so no conflict was observed. Defect #4 is expected from `agents/ticket-reviewer.md` and SKILL.md section 8; the review had not run yet, and the report says so.

## Verification

- `git diff --name-only origin/main...HEAD`: only `docs/workflow/dogfood-1.md` and paths under `docs/tickets/AD-2/` (`decisions.md`, `dev-report.md`, `evidence.md`, `issues/*`, `notes/*`, `plan.md`, `ticket.md`). No `plugin.json` or `marketplace.json`. Passed.
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/guidance.py check --cwd <WORKTREE>`: exit 0, no output. Passed.
- `grep -rniE 'mcp__[a-z]+__|supabase|gcloud|/(Users|home)/[A-Za-z0-9_]' docs/workflow/dogfood-1.md docs/tickets/AD-2/`: no hit in `dogfood-1.md`, `evidence.md`, `notes/` or `issues/`. Two hits remain that are not part of this branch's content: `docs/tickets/AD-2/state.json` (the orchestrator's own git-ignored file, not committed, holds the worktree path) and `docs/tickets/AD-2/plan.md` (the lines that quote the grep pattern itself). Neither was written by this stage.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -q`: `1967 passed in 374.10s`. This command follows G-plan-1 (the plan writes it that way). First observation of the rule in a dev run: with the command as the plan gives it, the suite ran clean in a launcher-started session, with no failure from `test_notify.py::test_silent_without_ticket_flow_key`. No plugin file changed.
- Checks of Steps 1 to 3: the 7 `##` headings of the report are in order (grep prints 7 lines); the Verdict line matches once; every rule id of `evidence.md` (`G-plan-1`) is in `## Rules proposed`; `draft:` cells 7, drafts 7.

## Deviations from the plan

- `origin/main` moved to `343943d` during the run (see task T1); no effect on the facts.
- The report has no `## Guidance applied` section, because it is a report and not a stage file; this dev report carries it.
- AC5 is not met yet: the 7 defects still have `draft:` paths. The orchestrator or the developer files them with `gh issue create --title "<first line without '# '>" --body-file <file>` and a `fix-pr` round puts the numbers in.
- AC7 note: the report sits under `docs/workflow/`, so the review will raise the `WORKFLOW_DIR` critical finding the plan accepts at H5.

## Guidance applied

None

## Review fixes round 1

- `docs/workflow/dogfood-1.md:95` (Important, AC5): the 7 `draft:` cells of `## Defects` now carry the issue numbers #70 to #76 (01=#70 to 07=#76, as in the decisions), the draft files are kept, and a line after the table says the issues are filed. Commit `8c04456`. The same commit also updates the wording of failure 4 (defect #4): the review of round 1 saw the `WORKFLOW_DIR` finding as `## Critical` and the developer accepted it at H5, so "not yet seen in a review" is gone.
- Critical finding (`docs/workflow/dogfood-1.md:1`, `WORKFLOW_DIR`): not fixed on purpose; the developer accepted it and the report stays at `docs/workflow/dogfood-1.md`.
- Minor `dev-report.md:38` (Guidance applied `None`): left as `None`. G-plan-1 is a plan-role rule (`docs/workflow/guidance/plan.md`); the dev guidance file `docs/workflow/guidance/dev.md` holds no rule. The dev ran the pytest command the way the plan wrote it, so G-plan-1 acted through the plan and not through the dev's own reading, and it changed nothing in what the dev did.
- Minor `dogfood-1.md:13` (verdict on one rule): no change needed, as the review says.

### Verification

- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/guidance.py check --cwd <WORKTREE>`: exit 0.
- `git diff --name-only origin/main...HEAD`: only `docs/workflow/dogfood-1.md` and paths under `docs/tickets/AD-2/`; no plugin file.
- Hygiene grep on `dogfood-1.md`: no hit.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -q`: `1967 passed in 341.27s`.

### Guidance applied

None
