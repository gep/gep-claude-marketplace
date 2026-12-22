## Critical

None

## Important

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:348 — the PR is opened with `--title "<type>(<KEY>): <title>"` (the merge of section 9e, line 402, passes the same text with `-m`); with a GitHub tracker `<title>` is the issue title, outside text (any author for a hand-started `/ticket GH-<n>`), so backticks or `$(...)` in it run in the orchestrator's shell, a risk this branch names and guards against in the `/ticket-flow` skill ("Quoting") but not here — add the same rule to "Rules that hold everywhere" (a title or other ticket text enters a shell command only as one single-quoted argument, `'` written as `'\''`, or through a file), write both commands that way and pin it with a test in `tests/test_github_skill.py`.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:131 — the `state.tracker` field list for `state.json` names `repo` for GitHub but not `host`, which `github.md` sections 2 and 7 require and every `gh api --hostname` call uses — add `host`.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:348 — in a fork with an `upstream` remote, `gh pr create` without `--repo` can open the PR upstream, where `Closes #<n>` names the upstream issue of that number — write `Closes <repo>#<n>` (`state.tracker.repo`) when the PR's repository differs from it (also `github.md` section 5).
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:35 — a GitHub flow runs `candidates`, and stops on an error or an empty set, before the mode flags of step 4, so `--status`, `--skip` and `--retry` need GitHub to be reachable and the set to be non-empty, although the `flow.py` commands behind them do not — skip the `candidates` check for these three flags.
- plugins/gated-dev-simple-workflow/skills/ticket/references/github.md:156 — the status reads after kickoff (before a change, read back, `merged`) have no `--jq`, so the whole issue, body included, enters the orchestrator session each time, also a body its outside author edited after the developer read it — read with `--jq '{state, status: .status.name}'` there.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
