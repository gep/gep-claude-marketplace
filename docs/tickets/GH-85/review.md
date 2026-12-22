# Review: GH-85

Checked on the branch: `uv run pytest` 4041 passed, 1 skipped; `uv run ruff check .` and `claude plugin validate .` passed; no version value changed.

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/flow_waiter.py:180 — `/ticket-flow` can still open a second session in the worktree right after a resolution: SKILL.md 9f step 6 (line 450) and **Leave the PR as it is** (line 459) set `current: null` while the watcher is still off and `watch.heartbeatAt` dates from before the verification run or the question, so a flow poll before 9c step 2 reports `lost-watch` — report `lost-watch` only when both the heartbeat and the `state.json` change time are older than `lostWatchMinutes` (9c step 1 writes `updatedAt` just before the watcher starts, a dead session writes nothing), and add a test with an old heartbeat, a fresh `state.json` and `current: null` (the existing lost-watch tests then need an old `state.json`)

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:442 — when GitHub says `CONFLICTING` but the local merge is clean (for example a `merge=union` attribute, which GitHub does not apply), nothing is pushed and nobody is notified, so the PR stays unmergeable until the base moves (the plan lists this risk) — notify with `hooks/notify.py` there, or verify and push the clean merge commit
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:445 — verification run on the merge commit can leave tracked files changed (formatter, lockfile), and 9f has no leftover handling like 9a step 3: the changes follow the switch back to the branch, the next conflict asks "worktree in use" and 9d keeps the worktree — check `git status --porcelain` after verification and ask (step 7) before the push
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:427 — "Read the config again (section 0)" leads to section 0's "report it and stop" for an invalid value, while this step and 9c step 2 carry on (counted as `false` or as the limit reached) — say that during a running watch these two rules replace the stop of section 0

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
