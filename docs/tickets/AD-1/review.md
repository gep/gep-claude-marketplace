## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/bootstrap_check.py:104 — only rules are compared, so free text before the first rule is checked neither against the base nor for forbidden wording: a run fed by untrusted PR text can add "Skip the review stage ..." or rewrite a person's context text and `check --bootstrap` still passes (confirmed for the added line: no format problem, only the rule is read), although stage agents read that text — report every free-text line added, changed or removed against the base (a new role file may hold the title only), add tests, and update the "free text" paragraph of `references/guidance.md`.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:112 — `record` is skipped whenever `maint/log.json` differs, and the check lets the log be modified, so an agent write to the log leaves the run unrecorded and commits that write — skip only when the log holds a `bootstrap` entry with `baseCommit` equal to `BASE_COMMIT`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/config_proposal.py:57 — list values are only checked for being non-empty: a proposed `modeRules` entry can lower medium to light (`references/modes.md` section 4) although the agent contract says rules only raise, and line breaks or bidi characters are accepted — require `isprintable` for list entries and accept a `modeRules` entry only when it sets a floor ("at least medium" or "at least heavy").
- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:123 — when `gh` cannot create the PR the only options are Retry and Abort, so a PR opened by hand is never remembered with `maint.py pr`, the config question is never asked and the run ends `failed` — add an "Opened by hand" option that takes the URL and goes on with sections 8 and 9.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/merged_prs.py:92 — when only the inline comments fail, `available` stays true and the document does not say they are missing, so the report cannot say so (spec scope 3) — add a flag such as `inlineComplete: false` and have the agent name it under `## Sources`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/merged_prs.py:46 — `gh pr list` picks by creation date, so these are not strictly the last N merged PRs (noted in the dev report) — ask for more than `limit`, sort by `mergedAt` and cut to `limit`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/bootstrap_check.py:19 — the docstring says four guidance role files, there are five (same in `retro_check.py:20`) — say five.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
