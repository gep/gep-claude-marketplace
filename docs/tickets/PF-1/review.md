# Review: PF-1 Preflight checks for /ticket-flow (PR feedback round 1)

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/agents/preflight-checker.md:25 — "`0` when the call succeeded" passes a failed declared check that ends in `grep`, `test` and the like, because the Bash tool reports their exit code 1 as success (seen in this review: `echo logged-out | grep -q logged-in` and `test -f /nonexistent` succeeded, `false` gave `Exit code 1`), so a login check such as `<tool> whoami | grep -q <account>` never stops the flow; the driver-run version had the same gap and the first review missed it — without changing how the agent calls a command, say in `skills/ticket/references/config.md` ("Flow") and the README that a declared command ending in `grep`, `test`/`[`, `find` or `diff` must end with `|| false` (seen to report `Exit code 1`), with a text test.

## Minor

- plugins/gated-dev-simple-workflow/agents/preflight-checker.md:27 — in an interactive session Claude Code can move a background subagent's command to the background after 180 s, before its timeout, and the rule covers only a move "at the timeout", so with `timeoutSeconds` above 180 the outcome is undefined or a false `timeout` — say what the agent does on an early move (it is not a timeout; wait for the command's completion notification), or document the 180 s limit for `flow.preflight.timeoutSeconds` in config.md.
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:129 — when the agent gives no result at all (stopped by the developer, or ended by a gate halt), it is started once more with every check, so a call denied in the first run is made again although line 130 allows that only on **Check again** — run the agent again only for a result that arrived but does not fit, and treat a stopped or failed agent as an error of the pass.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
