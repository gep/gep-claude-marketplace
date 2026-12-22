## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposal_key.py:26 — the hidden-character categories let some invisible characters pass (variation selectors U+FE00-U+FE0F and U+E0100-U+E01EF, U+034F, U+3164), which can carry text the developer does not see into a command or a `modeRules` sentence, while `references/config.md` and the retrospective agent say no string has an invisible character — reject these code points too (with unit test rows), or narrow the wording to the categories that are checked.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposals_check.py:58 — when the base file holds two list entries that add the same entries (possible after a hand-resolved merge of two retrospectives), keeping both fails as "replaced by a later proposal" and removing either fails as "earlier proposal removed or changed", so no run can deliver a proposal until the file is fixed by hand — count an earlier list entry as kept when a remaining entry has the same `id`.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:98 — "print the command's blocks unchanged" does not ask for a code block, so Markdown rendering can swallow the `**` of a glob or hide HTML-like text in a shell command before the developer accepts it (same in plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:43) — require one fenced code block in both places.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:98 — for a list key the option shows the "proposed value", which includes entries of the retrospective clone that accepting does not write, and for a single proposal (**Accept** · **Decline**) nothing says the question text carries the key, value, evidence and reason — show the `adds:` entries for list keys and state what the single question contains, in both skills.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/launch_cli.py:232 — adds a new `@staticmethod` for a one-line helper, while CLAUDE.md asks for as few as possible — inline it at its one call site.

## Guidance applied

None

VERDICT: PASS
