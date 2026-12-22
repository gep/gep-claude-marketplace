## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/origin_repo.py:25 — the host of `origin` is dropped and `gh api repos/<owner>/<repo>` defaults to github.com (`gh api --help`, `--hostname`), so with a GitHub Enterprise origin (and a github.com login as well) or a non-GitHub origin, the flow, the intake and the writes of github.md use the same-named repository on github.com if one exists; its authors pass the trust check and `Pipeline:` comments are posted there. This also contradicts the spec assumption that the repository is the one `gh` resolves for `origin` — return the host too and pass `--hostname` for an Enterprise host (in `GithubIssues` and in the commands of github.md), or stop when the host is neither github.com, an SSH alias of it nor `GH_HOST`; add tests.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py:50 — `candidates` prints the `title` of issues by untrusted authors (and of other repositories) into the driver session, which has shell access and may quote it into a notification line; issue-template labels let any author's issue enter a `label:` set, and the trusted-author rule is meant to keep that text away from the agents — set `title` to null for an entry whose author is not trusted or whose repository is not `origin` (`key`, `url`, `author` and `reason` still identify it) and test it.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:342 — in a fork with an `upstream` remote, `gh pr create` without `--repo` can open the PR upstream, where `Closes #<n>` names the upstream issue of that number — write `Closes <repo>#<n>` (`state.tracker.repo`) when the PR's repository differs from it (also github.md section 5).
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:35 — a GitHub flow runs `candidates` (and stops on an error or an empty set) before the mode flags of step 4, so `--status`, `--skip` and `--retry` need GitHub to be reachable and the set to be non-empty, although the `flow.py` commands behind them do not — skip the `candidates` check for these three flags.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
