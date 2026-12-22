## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:112 — `record` is skipped whenever `maint/log.json` differs, and the check lets the log be modified, so an agent write to the log leaves the run unrecorded and commits that write — skip only when the log holds a `bootstrap` entry with `baseCommit` equal to `BASE_COMMIT`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/config_proposal.py:67 — list values are only checked for being non-empty: a proposed `modeRules` entry can lower medium to light (`references/modes.md` section 4) although the agent contract says rules only raise, and line breaks or bidi characters are accepted; the developer's selection is the only guard — require `isprintable` for list entries and accept a `modeRules` entry only when it sets a floor ("at least medium" or "at least heavy").
- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:123 — when `gh` cannot create the PR the only options are Retry and Abort, so a PR opened by hand is never remembered with `maint.py pr`, the config question is never asked and the run ends `failed` — add an "Opened by hand" option that takes the URL and goes on with sections 8 and 9.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/merged_prs.py:92 — when only the inline comments fail, `available` stays true and the document does not say they are missing, so the report cannot say so (spec scope 3) — add a flag such as `inlineComplete: false` and have the agent name it under `## Sources`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/merged_prs.py:45 — `gh pr list` picks by creation date, so these are not strictly the last N merged PRs (recorded in the dev report and the README) — ask for more than `limit`, sort by `mergedAt` and cut to `limit`.
- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:37 — the refusal for an open bootstrap PR prints only the reason, which does not say which PR or run it is — also print `state.prUrl` from `maint.py status`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/bootstrap_check.py:20 — the docstring says four guidance role files, there are five (same in `retro_check.py:20`) — say five.

## Guidance applied

None

VERDICT: PASS
