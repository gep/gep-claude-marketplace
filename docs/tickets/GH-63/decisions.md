# Decisions

## 2026-12-22T13:22:34Z (spec)

- Question: Which status signals should a run write on the GitHub issue?
- Answer: Native status only: set GitHub's native issue status (In progress, In review, Done), plus assignee, `Pipeline:` comments and close on merge. Read the write back; if it did not stick, warn and continue. No status labels, no GitHub Projects. Facts checked 2026-12-22 (public preview): the REST issue payload has `status: {id, name, category}`; names seen Draft, Backlog, Todo, In progress, In review, Done, Not planned, Duplicate; categories backlog, planned, started, completed, not_planned, duplicate; set with `PATCH /repos/{owner}/{repo}/issues/{n}` body `status=<name>`, which GitHub silently ignores without permission or where statuses are unavailable; `GET /repos/{owner}/{repo}/planning-statuses` answered here but is undocumented; the REST issue list returns `status` per issue but has no status filter.

## 2026-12-22T13:22:34Z (spec)

- Question: Where are "blocked by" and parent/child relations read from?
- Answer: Native only: GitHub sub-issues and issue dependencies through `gh api`; task lists and body text are not parsed.

## 2026-12-22T13:22:34Z (spec)

- Question: Which sets does /ticket-flow support in this ticket?
- Answer: All three: sub-issues of a parent, a milestone, a label.

## 2026-12-22T13:22:34Z (spec)

- Question: Which issue comments are copied into ticket.md?
- Answer: Trusted authors only: repository owners, members and collaborators.

## 2026-12-22T13:29:36Z (spec)

- Question: May /ticket-flow pick a GitHub issue opened by someone who is not a repository owner, member or collaborator?
- Answer: Trusted authors only: the flow lists other issues as not ready with that reason; `/ticket GH-<n>` started by hand still runs them.

## 2026-12-22T13:40:30Z (plan)

- Question: plan approval
- Answer: auto-approved (config)

## 2026-12-22T15:03:22Z (dev)

- Question: origin/main gained five merged PRs that conflict with the branch in 8 files; how to handle it?
- Answer: Merge origin/main into the ticket branch now with a godzilla dev agent, keep the intent of both sides, re-run the full verification, then review the merged result. No rebase, no force push.

## 2026-12-22T16:52:25Z (review)

- Question: origin/main moved again and conflicts in 4 files before review round 3; how to handle it?
- Answer: Orchestrator, applying the developer's decision of 2026-12-22T15:03:22Z: merge origin/main into the ticket branch with a godzilla dev agent, verify, then review the merged result.

## 2026-12-22T19:36:44Z (review)

- Question: Review round 3 still asks for changes (1 important, 4 minor); how to proceed?
- Answer: One more round that fixes the important finding and all four minor findings of review.md, then review again.
