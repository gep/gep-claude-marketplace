# Review AD-6

Checked: `origin/main...HEAD` (merge base `424742d`). `uv run pytest plugins/gated-dev-simple-workflow release`: 3030 passed. `uv run ruff check .`: passed. `maint.py audit` on this repository prints the table and exits 0, and the tree stays clean. The history moved out of the README is word for word apart from the changed links and the new last section.

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/docs/history.md:167 — "Known limits and open questions are in [Running a whole parent](../README.md#running-a-whole-parent)" is now false: step 6 moved them to flow.md and the README section no longer holds them; the anchor resolves, so `test_doc_links.py` does not see it — link to `../skills/ticket/references/flow.md#known-limits`.
- plugins/gated-dev-simple-workflow/README.md:687 — the new audit paragraph and code block split the Retrospective text, so "`/ticket` and `/ticket-flow` start it when it is due" and the following "What it may change: ..." now read as being about `maint.py audit`, which the paragraph above calls read-only — move the audit paragraph and block below the delivery paragraphs, or write "start the retrospective".

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/audit/audit_ticket.py:30 — with a non-empty but partial `stages` (a run begun before stage runs were recorded, or a dropped entry), a ticket with review findings but no `review` entry, or spec decisions but no `spec` entry, is left out of that step, so its findings never count and older quiet tickets can make the step `no-effect` — add such a step from the record's `reviewRounds`, `decisions.byStage.spec` and `design.ran` with `complete=False`, with a test.
- plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md:203 — the one-tier-up run of fix-review round 2+ (SKILL.md section 8) is not written to `devTierHistory`, so a tier can read `no-effect` although fix rounds went to a higher tier — say in the audit section that only recorded promotions count.
- plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md:287 — the cut README text gave the evidence bar "at least two tickets" for the CLAUDE.md review; the reference does not say it (only `agents/claude-md-steward.md` does), against the rule of plan step 6 — add it here.
- docs/tickets/AD-6/dev-report.md:130 — `origin/main` has moved (the `/ticket-init` bootstrap) and a trial merge conflicts in 7 files; its new history entry and `test_ticket_init_docs.py` still expect the history in the README — when merging, put the entry at the end of `docs/history.md` and point that test at `HISTORY`.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
