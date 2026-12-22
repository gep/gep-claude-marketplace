# GH-63: GitHub issues as a ticket source

## Goal

With `"tracker": {"type": "github"}`, a GitHub issue is a ticket source on the same level as ticket files and Jira: `/ticket` fetches it, the run is reflected on the issue, and `/ticket-flow` picks the next ready issue of a set.

## Context

All paths are under `plugins/gated-dev-simple-workflow/`.

- Jira is the only tracker today: `skills/ticket/references/jira.md` (tools, intake, forward-only statuses, `Pipeline:` comments, failures, state, authorisation), called by `skills/ticket/SKILL.md` at fixed events ("Tracker `<event>`").
- `scripts/gated_dev/launch/ticket_project.py` validates `tracker` (`TRACKER_TYPES` is `jira` only) and gives tracker projects the key pattern `^[A-Z][A-Z0-9]*-\d+$`. `ticket_launcher.py` and `launch_cli.py` messages name Jira.
- `/ticket-flow` has two sources (`skills/ticket-flow/SKILL.md`, `references/flow.md`): ticket files (`flow.py candidates`, `file_candidates.py`) and Jira subtasks (queried by the driver with `flow.jql`). `flow_cli.py` refuses `candidates` when a tracker is set.
- `references/pipeline-spec.md` section 8 lists "Trackers other than Jira" as not in this version.
- `gh` is already used for PRs, the PR watcher and the flow. The local `gh` (2.17.0) has no sub-issue or dependency commands; `gh api` returns `issues/<n>/sub_issues`, `issues/<n>/parent` and `issues/<n>/dependencies/blocked_by`.
- GitHub issues have a native status (public preview). The REST issue payload has `status: {id, name, category}`; names seen: Draft, Backlog, Todo, In progress, In review, Done, Not planned, Duplicate; categories: `backlog`, `planned`, `started`, `completed`, `not_planned`, `duplicate`. It is set with `PATCH repos/{owner}/{repo}/issues/{n}` body `status=<name>`, which GitHub silently ignores without permission or where statuses are unavailable. The issue list returns `status` per issue but cannot filter by it. In this repository open issues are mostly `Backlog`.
- A `Closes #<n>` line in a PR body closes the issue only when the PR targets the default branch.

## In scope

- Config: `tracker.type: "github"`, validated by `TicketProject.read_config`, with the sub-keys `statuses` (`inProgress`, `inReview`, `done`; defaults `In progress`, `In review`, `Done`), `startFrom`, `assign`, `comments` and `baseFromParent`.
- A reference file `skills/ticket/references/github.md`, parallel to `jira.md`: capabilities, intake, status lifecycle, comments, failures, state, authorisation.
- Key format `GH-<n>`: ticket directory `<ticketsDir>/GH-<n>/`, branch `GH-<n>/<slug>`. `/ticket` also accepts `<n>`, `#<n>` and the issue URL of this repository and turns them into `GH-<n>`.
- Intake of the issue (title, body, status, labels, parent, blockers, recent trusted comments) into a generated `ticket.md` with `tracker: github`, with the same rewrite and `--resume` rules as Jira.
- Status on the issue: GitHub's native issue status (read back after each write), assignee at kickoff, `Pipeline:` comments, close on merge (PR merge and auto-merge), `Closes #<n>` in the PR body.
- `/ticket-flow` over GitHub issues: the sub-issues of a parent issue, a milestone or a label. The set is listed, ordered and hard-filtered by `flow.py`, so the rules are testable with a fake `gh`.
- Trusted authors: `/ticket-flow` never picks an issue whose author is not a repository owner, member or collaborator, with or without `autoApprovePlan`; `/ticket GH-<n>` started by hand runs it.
- Launcher (`launch.py`, `launch` skill) handles `GH-<n>` keys with no `ticket.md` under a GitHub tracker.
- Updates to `references/config.md`, `flow.md`, `pipeline-spec.md`, `modes.md` where they name Jira only, the skills, `README.md` (usage and a "Design decisions and history" entry) and tests.

## Out of scope

- Status labels and GitHub Projects (boards, Status fields, iterations).
- Parsing task lists or "blocked by" text in issue bodies as relations.
- Issues of a repository other than the one of `origin` as tickets; GitHub Enterprise hosts beyond what `gh` already resolves.
- Creating issues, editing issue titles, bodies or labels, deleting anything on GitHub.
- The undocumented `planning-statuses` endpoint.
- A GitHub MCP server or connector as the access path; only `gh`.
- Any change to the stage agents' tracker-free contract.
- Watching the source for new ready tickets (issue #67).
- Mixing ticket files and GitHub issues in one configured project.
- Any change to `destructive-guard` or to Jira behaviour.
- Version numbers.

## Acceptance criteria

1. `uv run pytest plugins/gated-dev-simple-workflow` and `uv run ruff check .` pass, and `claude plugin validate .` succeeds.
2. `launch.py --ensure-config` and `read_config` accept `{"tracker": {"type": "github"}}`; an unknown sub-key or status key, a wrong type, the Jira-only key `site` or an unknown `type` stops with a message naming the file and key (tests).
3. With a GitHub tracker the default `keyPattern` accepts `GH-12` and rejects `12x`, `PROJ-1` and `GH-` (tests).
4. `github.md` states that `/ticket 12`, `/ticket #12`, `/ticket GH-12` and the issue URL all resolve to key `GH-12`; a missing or unreadable issue, a pull request number, or `gh` missing or not authenticated stops kickoff before anything is created (tests of the skill and reference text).
5. `github.md` defines the generated `ticket.md` (front matter `tracker: github`, `url`, `status`, `parent`, `base`, `fetchedAt`; title as `# ` heading; body; parent, blockers, recent comments). Comments are copied only when the author association is `OWNER`, `MEMBER` or `COLLABORATOR`, and `Pipeline:` comments are left out (reference text tests).
6. `github.md` defines forward-only status changes: kickoff sets `inProgress` only from a `startFrom` status (default: category `backlog` or `planned` except the status `Draft`, or no status) and assigns when `assign` is true; PR opened or reused sets `inReview` only from `inProgress` or a `startFrom` status (`inReview: null` skips it); merge or auto-merge sets `done` and closes the issue with `gh` if the merge did not. Abort, restart, feedback rounds and resume change nothing. A second run of the merge step posts no second comment (tests).
7. `github.md` requires reading the issue after every status write; when the value did not stick (ignored, unavailable or unknown name) the run records a `tracker` warning and continues. No status label is ever added (reference text tests).
8. The PR body of a GitHub ticket contains `Closes #<n>` (skill text test).
9. After kickoff a failed `gh` write is a `tracker` warning and does not stop the run; failed comments queue in `state.tracker.pending` (skill and reference text tests).
10. Comments posted on the issue contain only repo-relative paths (reference text test).
11. `flow.py candidates` with a GitHub tracker and a fake `gh` lists the issues of each of the three sets (parent's sub-issues, milestone, label) in a defined order, each with `ready` and a `reason`. An issue is not ready when it is closed, its status is outside `startFrom`, it is assigned to someone else, it has an open native blocker (a blocker this flow saw merged counts as done), it is in the flow state, it has a foreign run or branch, or its author association is not `OWNER`, `MEMBER` or `COLLABORATOR` (the reason names the untrusted author). Pagination is followed and pull requests are not listed (tests).
12. `/ticket-flow` with a GitHub tracker writes nothing to GitHub itself (skill text test); the launched session does.
13. `launch.py GH-12` with a GitHub tracker and no `ticket.md` opens a session, and no message says "Jira" (test).
14. Existing Jira and file-flow tests pass unchanged in behaviour.
15. No file under `agents/` calls GitHub, and shipped files name no MCP server or tool (`tests/test_no_named_mcp.py` and an agent text test).
16. README and `config.md` document the GitHub tracker, its keys, the native statuses (public preview, silently ignored where unavailable), the three flow sets and the trusted-author rule of the flow.
17. `github.md` and the `ticket` skill apply no author check to a ticket started by hand: `/ticket GH-<n>` runs an issue by any author (reference text test).

## Assumptions

- Keys are `GH-<n>`, as this repository already does by hand; the pattern is `^GH-\d+$` unless `keyPattern` is set.
- Status names are matched without regard to case.
- The repository is the one `gh` resolves for `origin`; no `repo` or `site` key.
- Sub-issues and issue dependencies are read with `gh api`, so no newer `gh` is required.
- Order: sub-issue order under a parent; otherwise issue number ascending. `GH-<n>` in `/ticket-flow` names a parent; a milestone or label set uses an explicit form chosen at planning. `flow.jql` with a GitHub tracker is a config error.
- Where statuses are unavailable, readiness rests on the other conditions (assignee, blockers, flow state, branches).
- `baseFromParent` works as for Jira, with `{parent}` replaced by `GH-<n>`.
- Comments on an issue of an untrusted author are filtered as on any other issue; a hand-started `/ticket` still takes that issue's title and body.
- The live run against real GitHub issues is a manual acceptance step; automated tests use a fake `gh`.

## Design

needed: no - the plugin has no user interface; commands, config and issue signals are settled by this spec.

## Open questions

- [non-blocking] Is an issue in status `Draft` ready? Recommended and assumed above: no, `Draft` is excluded from the default `startFrom`.

## Guidance applied

None
