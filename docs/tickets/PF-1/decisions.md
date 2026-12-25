# Decisions

## 2026-12-25T16:20:59Z (plan)

- Question: plan approval
- Answer: auto-approved (config)

## 2026-12-25T17:39:09Z (addressing_review)

- Question: who runs the preflight checks (PR comment 8072022606)
- Answer: a separate dedicated subagent, as the developer asked in the PR comment; this replaces "the driver runs each command" in spec.md and plan.md. The agent name preflight-checker, the key models.preflightChecks and its default haiku were chosen by the orchestrator (pr-feedback-1.md)
