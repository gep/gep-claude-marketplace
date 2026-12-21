# Dev report: AD-2

## Task T1

### Steps done

- Step 1: check the loop ran and collect the evidence, commit `8d40941` (`docs(AD-2): collect the evidence of the loop run`). Wrote `docs/tickets/AD-2/evidence.md` (7 sections) and committed it together with `docs/tickets/AD-2/notes/`, unchanged.

### Checks

- `grep -c '^## ' docs/tickets/AD-2/evidence.md` prints `7`.
- The `## Run records` table has 3 rows, none of them AD-2 (AD-3, AD-7, GH-65).
- `## Due check after retro-1` says AC3 holds (`since` equals the retro entry's `baseCommit`; `tickets: 1`, GH-65 only).
- `grep -nE '/(Users|home)/[A-Za-z0-9_]' docs/tickets/AD-2/evidence.md` prints nothing.

### Deviations from the plan

- `origin/main` moved from `d10ddcb` to `343943d` (release commit `chore(release): gated-dev-simple-workflow v1.10.0`) after the plan was written. It adds no `run.json`, log entry or guidance file, so every precondition of Step 1.3 still held. `evidence.md` `## Base` names `343943d`.
- Step 1 names the diff `git diff 6e223ba 8c64402 -- docs/workflow/guidance/`; the rule text was taken from the retro commit `d7727e4` (`git show d7727e4 -- docs/workflow/guidance/`), which is the same change. `8c64402` is the merge of PR #68.
- The retro and CLAUDE.md launch times come from `maint.py status` (`launchedAt`, `finishedAt`); they are recorded in `evidence.md` and are not in the developer's notes.

## Guidance applied

None
