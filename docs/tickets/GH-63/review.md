## Critical

None

## Important

- plugins/gated-dev-simple-workflow/skills/ticket/references/github.md:58 — the parent and blocker reads (lines 58-59) have no filter, so the whole title and body of those issues reach the orchestrator session, and the titles are written into `ticket.md` (`## Parent`, `## Linked issues`) with no author or repository check; an untrusted author can edit a title after a maintainer links the issue, and in `/ticket-flow GH-<n>` under an outsider's parent the title that `source.name` hides from the driver still lands in the ticket of every launched run — filter both reads with `--jq` as for comments (keep number, repository, state, status name and author association; keep `title` only for an `OWNER`, `MEMBER` or `COLLABORATOR` author in `<repo>`, never `body`), write `GH-7 (In progress)` without a title otherwise, and add a reference test.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:131 — the `state.tracker` field list for `state.json` names `repo` for GitHub but not `host`, which `github.md` sections 2 and 7 require and every `gh api --hostname` call uses — add `host`.
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:342 — in a fork with an `upstream` remote, `gh pr create` without `--repo` can open the PR upstream, where `Closes #<n>` names the upstream issue of that number — write `Closes <repo>#<n>` (`state.tracker.repo`) when the PR's repository differs from it (also `github.md` section 5).
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:35 — a GitHub flow runs `candidates`, and stops on an error or an empty set, before the mode flags of step 4, so `--status`, `--skip` and `--retry` need GitHub to be reachable and the set to be non-empty, although the `flow.py` commands behind them do not — skip the `candidates` check for these three flags.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
