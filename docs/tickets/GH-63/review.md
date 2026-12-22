## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:45 — section 0 step 4 runs the tracker checks for every mode, so with a GitHub tracker the read-only `/ticket GH-<n> --status` stops when `gh` cannot reach GitHub, while `/ticket-flow --status` no longer needs it — skip the check for `--status` with a GitHub tracker and show the last known status from `state.tracker`.
- plugins/gated-dev-simple-workflow/skills/ticket/references/github.md:67 — the intake read of the blockers has no `--paginate`, so blockers beyond GitHub's first page of 30 are missing from `ticket.md` (the flow reads all pages) — read `dependencies/blocked_by?per_page=100` with `--paginate`, keeping the same `--jq` filter.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py:59 — `title` is withheld for an issue of another repository, but its label names, text set in that repository, are still printed into the driver session — print `labels` as `[]` when `is_own` is false.

## Guidance applied

None

VERDICT: PASS
