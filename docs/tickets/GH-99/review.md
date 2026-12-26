## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:175 — the `reason` of a preflight warning is the command's message, and a failed lookup names absolute paths (a result file in the git common dir, the config file, the Jira source file); section 9a step 4 (line 371) copies every such entry verbatim into the PR body under `## Skipped checks` — say in step 4 that `reason` names repo-relative paths only, or leave the `preflight` stage out of that list (a preflight warning is no skipped check).
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:211 — the JSON-string rule covers seeded entries, `reopens` values and `PREFLIGHT_OPEN` entries, but not the later decision whose `question` repeats one of those agent-written, possibly multi-line texts (`preflight reopened:`, `preflight question <id>:`) in `DECISIONS` and `decisions.md` — extend the rule to the `question` of those two kinds of entry and keep it on one line in `decisions.md`.
- plugins/gated-dev-simple-workflow/agents/ticket-spec.md:20 — the bullet shared by the seven stage agents says `provisional: true` means the answer was given while a dependency was not done; it is also true when the reading itself was marked provisional (the README and flow.md say both) — add the second cause in all seven files.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/requirements/requirements_pass.py:342 — `_is_waiting` takes blockers from the listing, which holds none for a GitHub ticket that is not eligible, so a `flow.py answer` for such a ticket stores `provisional: false` although a declared blocker is open (noted in the dev report; the sitting itself asks eligible tickets only) — list the blockers for this case too, or leave it as a documented limit.

## Guidance applied

None

VERDICT: PASS
