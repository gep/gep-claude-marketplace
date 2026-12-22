# Decisions

## 2026-12-21T21:18:51Z (plan)

- Question: plan approval
- Answer: auto-approved (config)

## 2026-12-21T22:14:45Z (complete)

- Question: branch conflicts with origin/main (issue 65) in marketplace.json and plugin.json: how to handle it before the PR?
- Answer: merge origin/main into the ticket branch; keep main's versions and this branch's descriptions; verify again, then open the PR

## 2026-12-22T10:13:59Z (addressing_review)

- Question: PR #78 comment "I don't need all those complex changes. Only pipeline and retrospective agent should be affected": how far to cut it back?
- Answer: Rule plus line count: keep only a short rule in /ticket and its stage agents, a plain shell line count before each push or merge (over 200: shorten, else stop and ask), and the line in the retrospective agent. Remove the Python class, both maint.py changes, the CLAUDE.md review changes, the CI step, the root CLAUDE.md rule and most docs and tests. This replaces the parts of spec.md and plan.md that ask for them.

## 2026-12-22T10:48:52Z (addressing_review)

- Question: PR #78 conflicts with main again (#79 to #81) in marketplace.json, plugin.json and agents/ticket-reviewer.md: merge main again?
- Answer: Merge main again: keep main's versions and reviewer bullets, add this branch's descriptions and CLAUDE.md bullet; the same for further conflicts of this kind on this PR without asking

## 2026-12-22T12:53:46Z (addressing_review)

- Question: Where should the 200-line rule and check live, now that the dev agents and section 8a of /ticket should not carry them?
- Answer: Retrospective agent only: remove everything except the line in ticket-retrospective.md; nothing then enforces the limit
