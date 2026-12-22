## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposal_key.py:29 — the check accepts plainly worded `modeRules` sentences that lower a mode: "docs-only tickets should be light", "copy changes can be light", "docs changes may be light", "treat docs changes as light", "keep docs tickets light", "use light for docs" and "never needs more than light" all pass `ConfigProposal.problems()`, although the ticket says lowering a mode is never proposed and the check rejects it — for `modeRules`, reject any sentence that names `light` other than as `never light` / `not light` (keeping the `never|not heavy|medium` and `at most` cases), and add these sentences to `test_proposals_units.py`.

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposals_check.py:58 — when the base file holds two list entries that add the same entries (possible after a hand-resolved merge of two retrospectives), keeping both fails as "replaced by a later proposal" and removing either fails as "earlier proposal removed or changed", so no later run can deliver a proposal until the file is fixed by hand — count an earlier list entry as kept when a remaining entry has the same `id`.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:98 — "print the command's blocks unchanged" does not ask for a code block, so Markdown rendering can swallow the `**` of a glob or hide HTML-like text inside a shell command before the developer accepts it (same in skills/ticket-flow/SKILL.md:43) — require one fenced code block in both places.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:98 — for a list key the option shows the "proposed value", which includes the retrospective clone's own entries that accepting does not write; and for a single proposal (**Accept** · **Decline**) nothing says the question text carries the key, value, evidence and reason (criterion 14) — show the `adds:` entries for list keys and state what the single question contains, here and in skills/ticket-flow/SKILL.md:43.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/launch_cli.py:233 — adds a new `@staticmethod` for a one-line helper, while CLAUDE.md asks for as few as possible — inline it at its single call site (`sys.stdin.isatty() and sys.stdout.isatty()`, guarding `None`).

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
