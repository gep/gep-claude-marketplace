# Plan: GH-63, GitHub issues as a ticket source

`GD` stands for `plugins/gated-dev-simple-workflow`. All commands run from the worktree root (`<WORKTREE>`).

Approach in short:

- `/ticket` side: a reference `references/github.md` with the **same section numbers** as `jira.md`, so `SKILL.md` says "the tracker reference §N" and stays one text for both trackers. The orchestrator calls `gh api`; there is no new script.
- `/ticket-flow` side: the set, its order, the hard filter and the trusted-author rule are code in `scripts/gated_dev/flow/`, tested with a fake `gh`.
- Flow sets are named by `PARENT`: `GH-<n>` (sub-issues of an issue), `milestone:<title>`, `label:<name>`.
- The repository is always the one of `origin` (`<owner>/<repo>` from `git remote get-url origin`), never the `{owner}/{repo}` placeholders of `gh`, which can resolve to an `upstream` remote.

Facts checked read-only on 2026-12-22 with `gh` 2.17.0:

- `gh api <list> --paginate` prints one JSON array per page, concatenated (`[...][...]`); newer versions may merge them. The parser must accept both.
- List, sub-issue and single-issue payloads carry `number, title, state, status {id, name, category} | null, html_url, repository_url, user.login, author_association, assignees[].login, labels[].name, issue_dependencies_summary {blocked_by, total_blocked_by, ...}`. A pull request in an issue list has a non-null `pull_request`.
- `issues/<n>/parent` answers HTTP 404 `No parent issue found` when there is none.
- The `--jq` filter for trusted comments in Step 6 works as written.

## Mode

keep

## Steps

### Step 1: Tracker config with a type `github`

Test first: `GD/tests/test_tracker_config.py` (through `TicketProject(...).read_config()`, writing the config file under `tmp_path`, as `project()` in `tests/test_launch_units.py` does), plus one contract test in `GD/tests/test_launch_cli.py`.

Move the tracker validation out of `ticket_project.py` into a class of its own, like `DesignConfig`:

- New `scripts/gated_dev/launch/tracker_config.py`, class `TrackerConfig(raw, file)` with `checked() -> dict | None`. Class attributes hold what differs per type:
  - `KEYS`: jira `type, site, statuses, startFrom, assign, comments, baseFromParent`; github the same without `site`.
  - `STATUSES`: jira `In Progress / In Review / Done`; github `In progress / In review / Done`.
  - `KEY_PATTERNS`: jira `^[A-Z][A-Z0-9]*-\d+$`; github `^GH-\d+$`.
  - `LABELS`: `{"jira": "Jira", "github": "GitHub"}`.
- Check `type` before the sub-keys, because the allowed keys depend on it. The non-object, missing-type and unknown-type errors stay; the last becomes `tracker.type "x" is not supported (use jira or github)`. All other messages and the normalised Jira dict stay exactly as they are (`site: None` included). The GitHub dict has no `site` key. `inReview: null` is allowed for both types.
- `ticket_project.py`: remove `TRACKER_KEY_PATTERN`, `TRACKER_KEYS`, `TRACKER_TYPES`, `DEFAULT_STATUSES`, `_SITE` and `_read_tracker`; call `TrackerConfig(raw.get("tracker"), file).checked()` and take the default pattern from `KEY_PATTERNS[tracker["type"]]`.
- `_read_flow`: a non-null `jql` with a GitHub tracker raises `flow.jql needs a jira tracker (with github the flow takes GH-<n>, milestone:<title> or label:<name>)`. The existing message without a tracker stays.

Tests: defaults and overrides for github; default `keyPattern` accepts `GH-12` and rejects `12x`, `PROJ-1`, `GH-` (`TicketProject.check_key`); an explicit `keyPattern` wins; errors naming the config file and the key for unknown sub-key, unknown status key, `site`, wrong types and an unknown type; `flow.jql` with github; `launch.py --ensure-config` exits 0 with `{"tracker": {"type": "github"}}` and 1 with `site` added. Do not edit the existing Jira tests.

Files: `GD/scripts/gated_dev/launch/tracker_config.py`, `GD/scripts/gated_dev/launch/ticket_project.py`, `GD/tests/test_tracker_config.py`, `GD/tests/test_launch_cli.py`

Check: `uv run pytest GD/tests/test_tracker_config.py GD/tests/test_launch_units.py GD/tests/test_launch_cli.py GD/tests/test_one_class_per_file.py` and `uv run ruff check .`

### Step 2: Launcher messages name the right tracker

Test first, in `GD/tests/test_launch_cli.py` next to the Jira tracker tests: `launch.py --dry-run GH-12` with a GitHub tracker and no `ticket.md` exits 0, starts with `GH-12: main-checkout`, has a note naming GitHub, and neither stdout nor stderr contains `Jira`; the same key without `--dry-run` opens a tab with the fake host (follow the existing non-dry-run tests) and prints no `Jira`; `PROJ-1` is refused with the pattern `^GH-\d+$`.

- `ticket_launcher.py`: the note becomes `no ticket.md yet; the session fetches it from <label>`, with `TrackerConfig.LABELS`.
- `launch_cli.py` `USAGE`: `KEY...` reads "(..., or an issue key when "tracker" is configured: a Jira key, or GH-<n> for GitHub)".

Files: `GD/scripts/gated_dev/launch/ticket_launcher.py`, `GD/scripts/gated_dev/launch/launch_cli.py`, `GD/tests/test_launch_cli.py`

Check: `uv run pytest GD/tests/test_launch_cli.py GD/tests/test_launch_units.py`

### Step 3: Name of a GitHub flow, its state file, and the repository of `origin`

Test first: `GD/tests/test_github_flow_set.py`.

- `scripts/gated_dev/flow/github_flow_set.py`, class `GithubFlowSet(text)`:
  - `kind` is `parent`, `milestone` or `label`; `value` is the issue number (int) or the trimmed title/name; `name` is the flow's name; `file_stem` is safe as a file name.
  - `GH-<n>`: `name` and `file_stem` are `GH-<n>`. The prefixes `milestone:` and `label:` are matched without regard to case; `name` is `<kind>:<value in lower case>`, because GitHub matches both without regard to case and `label:Bug` and `label:bug` must share one state. Their `file_stem` is `<kind>-<slug, at most 40 characters>-<first 8 hex digits of sha256(name)>`, with the slug made of `[a-z0-9-]` only.
  - Anything else (`all`, `12`, an empty value, a control character, a label with a comma) raises `LaunchError` naming the three forms.
- `flow_state.py`: `FlowState(..., file_stem: str | None = None)`; `path` and `lock_path` use `file_stem or parent`. The `parent` inside the file stays the flow's name. Without the argument nothing changes.
- `scripts/gated_dev/origin_repo.py`, class `OriginRepo(root, run)` with `slug() -> str`: `owner/repo` from `git -C <root> remote get-url origin` (the last two path segments, without `.git`; `git@host:o/r.git`, `ssh://`, `https://`, host aliases). No origin or no match: `LaunchError`.

Tests: the three forms, case folding, two labels that slug the same get different stems, a label with `/`, spaces and `..` stays inside the flow directory, invalid forms, a `FlowState` round trip with a stem, the URL forms of `OriginRepo`.

Files: `GD/scripts/gated_dev/flow/github_flow_set.py`, `GD/scripts/gated_dev/flow/flow_state.py`, `GD/scripts/gated_dev/origin_repo.py`, `GD/tests/test_github_flow_set.py`

Check: `uv run pytest GD/tests/test_github_flow_set.py GD/tests/test_flow_units.py GD/tests/test_one_class_per_file.py`

### Step 4: `GithubIssues` and `GithubCandidates`

Test first: the helper `GD/tests/gd_testkit/github_flow_repo.py` (class `GithubFlowRepo`) and `GD/tests/test_github_flow.py`. The helper follows `Repo` in `tests/test_flow_files.py` (fake git with worktrees and branches, plus `remote get-url origin`) and adds a fake `gh` that maps an endpoint to a list of pages, prints them as concatenated arrays (or merged, by a switch), records every call and fails an unknown endpoint with `RuntimeError`.

`scripts/gated_dev/flow/github_issues.py`, class `GithubIssues(repo, *, run, cwd)`, where `run` is the CLI's `gh_run(cmd, args, cwd=...)`. GET requests only: it never passes `-X`, `-f`, `-F` or `--input`.

- `issue(number)`: `repos/<repo>/issues/<n>`; a pull request raises `FlowError`.
- `members(flow_set)`: parent: `issues/<n>/sub_issues` in the order GitHub returns. Milestone: find the number in `milestones?state=all` by title without regard to case (none or several matches: `FlowError`), then `issues?milestone=<number>&state=all`. Label: find the exact name in `labels` without regard to case (none: `FlowError`), then `issues?labels=<url-encoded name>&state=all`. Milestone and label lists drop pull requests and sort by issue number.
- `blockers(number)`: `issues/<n>/dependencies/blocked_by`.
- `login()`: `gh api user`, asked at most once and only when needed.
- Every list uses `per_page=100` and `--paginate`; pages are parsed with repeated `json.JSONDecoder().raw_decode`. `RuntimeError` from `gh` and bad JSON become `FlowError`.
- `TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}` and `trusted(issue) -> bool`; a missing association is not trusted.

`scripts/gated_dev/flow/github_candidates.py`, class `GithubCandidates(project, issues)`, method `list(*, flow_set, config, state) -> list[dict]`. Each entry: `key` (`GH-<n>`), `number`, `title`, `url`, `author`, `association`, `state`, `status` (name or null), `labels`, `assignees`, `blockedBy` (open blockers; null when not checked), `ready`, `reason`. The first reason that applies wins:

| Check | `reason` |
| --- | --- |
| belongs to another repository (`repository_url`); its key is `<owner>/<repo>#<n>` | `in another repository (<owner>/<repo>)` |
| in the flow state | `in the flow (<status>)` |
| issue closed | `closed` |
| author not trusted | `opened by <login> (<association>), who is not an owner, member or collaborator; start it by hand with /ticket GH-<n>` |
| `project.find_run` finds a run; several runs (`LaunchError`) | `has a run this flow did not launch`; the error text |
| `project.ticket_branches` finds a branch | `has the branch <b> from an earlier run (delete the branch to make it pickable)` |
| status outside `startFrom` | `status: <name>` |
| has assignees and the current user is not one of them | `assigned to <logins>` |
| an open native blocker | `blocked by <key> (<status name, or open>)` |

- Status rule: a null status always passes. With `tracker.startFrom`, the name must be in it, without regard to case. Without it, the category must be `backlog` or `planned` and the name not `Draft`.
- Blocker rule: a closed blocker is done; a blocker of this repository that the flow state has as `merged` is done; any other open blocker, also one in another repository, blocks. Ask for blockers only when every earlier check passed, and skip the request when `issue_dependencies_summary.total_blocked_by` is `0`.

Tests: one per table row; order of each set; two pages in both output forms; pull requests left out; `CONTRIBUTOR`, `NONE` and a missing association are not ready even with `autoApprovePlan: true`; null status; `Draft`; custom `startFrom`; a merged blocker still open on GitHub; an unknown milestone and label; every recorded `gh` call is a GET.

Files: `GD/scripts/gated_dev/flow/github_issues.py`, `GD/scripts/gated_dev/flow/github_candidates.py`, `GD/tests/gd_testkit/github_flow_repo.py`, `GD/tests/test_github_flow.py`

Check: `uv run pytest GD/tests/test_github_flow.py GD/tests/test_one_class_per_file.py` and `uv run ruff check .`

### Step 5: Wire the GitHub flow into `flow.py`

Test first, in `GD/tests/test_github_flow.py`, through `FlowCli.main`.

- `execute`: with a GitHub tracker, build `GithubFlowSet(opts["parent"])`; for kind `parent` also run `check_key`. Pass its `name` and `file_stem` to `FlowState`. File and Jira flows keep the current path.
- `candidates` with a GitHub tracker prints `{"command": "candidates", "parent": <name>, "repo": "<owner>/<repo>", "source": {"kind", "name", "url"}, "tickets": [...], "ready": [...]}`. For kind `parent`, `source.name` and `source.url` are the title and URL of the parent issue; otherwise the canonical milestone title or label name, and its URL or null. It writes no state. With a Jira tracker it still refuses, naming `flow.jql`.
- `launch` with a GitHub tracker reads the issue of `KEY` first (also with `--dry-run`) and refuses a pull request or an untrusted author with the reason of Step 4. This makes "the flow never picks such an issue" hold in code, not only in the driver's instructions.
- `_open_session` gets `parent=<GH-n>` only for kind `parent`, otherwise `None`; the launcher then leaves a configured `baseFromParent` to the session.
- Update `USAGE`, the module docstring and the docstrings of `flow_state.py` and `flow/__init__.py` that say "one Jira parent".

Tests: `candidates` for each set; `launch`, `skip`, `retry` and `status` on `label:good first issue` use one state file and accept another case of the name; `launch` of an untrusted issue exits 1, opens nothing and records nothing; `all` with a GitHub tracker exits 1 naming the three forms; a `gh` failure exits 1 with `outcome: error`. Existing file and Jira flow tests stay unedited.

Files: `GD/scripts/gated_dev/flow/flow_cli.py`, `GD/scripts/gated_dev/flow/flow_state.py`, `GD/scripts/gated_dev/flow/__init__.py`, `GD/tests/test_github_flow.py`

Check: `uv run pytest GD/tests/test_github_flow.py GD/tests/test_flow_files.py GD/tests/test_flow_units.py GD/tests/test_flow_wait.py GD/tests/test_flow_skill.py` and `uv run ruff check .`

### Step 6: Reference `github.md`

Test first: `GD/tests/test_github_reference.py`, which reads each section by its number and checks the points below.

Write `GD/skills/ticket/references/github.md` with the eight section numbers of `jira.md`. `<repo>` is `state.tracker.repo`, `<n>` the number in `GH-<n>`.

1. **Tools.** Only `gh`, no GitHub MCP server. Before anything is created: `gh auth status`, then `gh api repos/<repo> --jq .full_name`. A failure stops kickoff with one fixed message that names `gh`, the login and the config key. Statuses are a GitHub public preview.
2. **Repository and key.** `<repo>` is `owner/repo` from `git remote get-url origin`, with the reason not to use `{owner}/{repo}`. `12`, `#12`, `GH-12` and `https://<host>/<owner>/<repo>/issues/12` (a trailing `#...` or `?...` dropped) all become `GH-12`, leading zeros dropped. A URL of another repository stops the run.
3. **Intake.**
   - Issue: `gh api repos/<repo>/issues/<n>`. Not found, unreadable, or a non-null `pull_request` stops kickoff and nothing is created.
   - Parent: `issues/<n>/parent` (HTTP 404 means none). Blockers: `issues/<n>/dependencies/blocked_by`. Relations come only from these; task lists and body text are not parsed.
   - Comments, filtered inside the command so that other text never reaches the session:

     ```bash
     gh api "repos/<repo>/issues/<n>/comments?per_page=100" --paginate --jq '.[] | select(.author_association as $a | ["OWNER","MEMBER","COLLABORATOR"] | index($a)) | select(.user.type != "Bot") | select(.body | startswith("Pipeline:") | not) | {author: .user.login, at: .created_at, body}'
     ```

     Keep the last 5.
   - Generated `ticket.md`: front matter `tracker: github`, `url`, `type` (when set), `labels` (when any), `status` (the name; `open` or `closed` without a native status), `parent` (`GH-<n>`), `base`, `fetchedAt`; `# <title>`; the body; `## Parent`, `## Linked issues` (`is blocked by GH-2: <title> (<status>)`), `## Recent comments`. Leave out empty parts.
   - Rewrite, keep-the-file, pasted-text, `--resume` and `baseFromParent` rules as in `jira.md` §3, with "Use GitHub (recommended)" and `{parent}` as `GH-<n>`.
   - No author check here: `/ticket GH-<n>` started by hand runs an issue by any author; only `/ticket-flow` checks the author.
4. **Status lifecycle.** The table of `jira.md` §4, forward only. Default `startFrom`: category `backlog` or `planned` except the status `Draft`, or no status. Names match without regard to case.
   - Assign (when `assign`): login from `gh api user --jq .login`, then `gh api -X POST repos/<repo>/issues/<n>/assignees --input <file>` with `{"assignees": ["<login>"]}`. The JSON file avoids the `assignees[]=` field syntax, which older `gh` versions may not turn into an array.
   - Set a status: `gh api -X PATCH repos/<repo>/issues/<n> -f status="<name>"`, then read the issue again and compare `status.name`. When it did not stick (GitHub silently ignores an unknown name, a missing permission or an unavailable feature), add a `tracker` warning (`status <X> did not stick (now <Y>)`) and go on. Never add a status label, never use GitHub Projects.
   - `merged`: read the issue; set `done` unless it is already; read again; if it is still `open`, close it with `gh api -X PATCH repos/<repo>/issues/<n> -f state=closed -f state_reason=completed`. `Closes #<n>` closes the issue only when the PR targets the default branch, and an auto-merge has no PR, so this step is needed.
   - Abort, restart, feedback rounds and resume change nothing.
5. **Comments.** Format, events and `comments: false` as in `jira.md` §5. Write the body to a file in the scratchpad and post it with `gh api -X POST repos/<repo>/issues/<n>/comments -F body=@<file>`. The issue may be public: only repo-relative paths, never an absolute path, host name or worktree path. `merged` is skipped when a trusted author's `Pipeline: PR merged` (or `Pipeline: merged into <baseBranch>`) comment exists. No remote link.
   - **PR body** (`pr-body`): the line `Closes #<n>` and the issue link.
6. **Failures.** As `jira.md` §6: warnings with stage `tracker`, comments queued in `state.tracker.pending`, a failed status write tried again at the next event that sets a status.
7. **State.** `type: "github"`, `repo`, `url`, `status`, `statusAt`, `pending`.
8. **Authorisation.** `/ticket GH-<n>` authorises exactly: the reads, the assignment, the three status changes, the `Pipeline:` comments, and closing the issue after the merge. Never: creating issues, editing title, body, labels or milestone, other statuses, reopening, deleting. `/ticket-flow` authorises reads and launching only; it writes nothing to GitHub.

Files: `GD/skills/ticket/references/github.md`, `GD/tests/test_github_reference.py`

Check: `uv run pytest GD/tests/test_github_reference.py GD/tests/test_no_named_mcp.py`

### Step 7: `/ticket` skill uses the tracker reference of the configured type

Test first: `GD/tests/test_github_skill.py`. It checks the points below, that `SKILL.md` still names `references/jira.md`, and that no file in `GD/agents/` matches `gh (api|issue|pr)`, `github.md` or `tracker: github`.

Edit `GD/skills/ticket/SKILL.md` only where it names Jira:

- Frontmatter description and intro: "a Jira or GitHub issue when the project configures a tracker".
- Rule "Tracker steps": define **the tracker reference** once: `references/jira.md` for `tracker.type` `jira`, `references/github.md` for `github`, with the same section numbers. Replace the other `references/jira.md` §N mentions (sections 3, 4, 9, 9a, 9d) with it.
- §0 step 2: default `keyPattern` per type. §0 step 4: check the tools (§1) and the site or repository (§2) of the tracker reference.
- §1 step 1: with a GitHub tracker, first turn `<n>`, `#<n>` or the issue URL into `GH-<n>` (`references/github.md` §2), then check `keyPattern`.
- §3 step 1: "stops kickoff with the tracker's error". Step 6: the `tracker` state has `site` (Jira) or `repo` (GitHub). Step 9: "to In Progress", without "To Do".
- §9a step 4: `## Spec & plan` takes the issue link from **Tracker `pr-body`**, and with a GitHub tracker the PR body contains the line `Closes #<n>`.
- §9d step 2: for GitHub, `merged` also closes the issue when the merge did not; "so a lagging tracker must not keep a worktree".

Jira behaviour must read the same as before.

Files: `GD/skills/ticket/SKILL.md`, `GD/tests/test_github_skill.py`

Check: `uv run pytest GD/tests/test_github_skill.py GD/tests/test_design_skill.py GD/tests/test_run_record_skill.py GD/tests/test_retro_triggers.py GD/tests/test_no_named_mcp.py`

### Step 8: `/ticket-flow` and `/launch` skills, `flow.md`

Test first: extend `GD/tests/test_github_skill.py`.

- `skills/ticket-flow/SKILL.md`:
  - Third source, **GitHub (`tracker.type` `github`)**: `PARENT` is `GH-<n>` (also `<n>`, `#<n>` or the issue URL), `milestone:<title>` or `label:<name>`. With one of the two prefixes the value runs up to the first `--` option and may contain spaces. Without a `PARENT`, ask for one and stop.
  - Always pass the value as one single-quoted shell argument (`--parent 'label:good first issue'`), with a `'` inside it escaped as `'\''`.
  - Start: `candidates` is the check of `gh`, the repository and the set; on an error show the message and stop. Print `source.kind` and `source.name`.
  - Pick: `flow.py candidates` for file and GitHub flows. Read the body of each ready issue in order with `gh api repos/<repo>/issues/<n> --jq .body`, `<repo>` from the output; do not read comments. Issues that are not ready are listed with their reason, untrusted authors included, and never launched, with or without `autoApprovePlan`.
  - Authorisation: with a GitHub tracker the driver only reads; it writes nothing to GitHub. Update the lines that say "file flow only" and "Jira flow" where they now cover GitHub, the stop points and the description.
- `references/flow.md`: a section "Pick: GitHub" (sets, order, the reason table of Step 4, `launch` refusing an untrusted author, then steps 3 to 6 of "Pick"); the intro; the state file name for milestone and label flows.
- `skills/launch/SKILL.md`: with a GitHub tracker, `GH-<n>` keys can be launched without a `ticket.md`; `--all` still lists only ticket files.

Files: `GD/skills/ticket-flow/SKILL.md`, `GD/skills/ticket/references/flow.md`, `GD/skills/launch/SKILL.md`, `GD/tests/test_github_skill.py`

Check: `uv run pytest GD/tests/test_github_skill.py GD/tests/test_flow_skill.py GD/tests/test_retro_triggers.py GD/tests/test_claude_md_review_skill.py GD/tests/test_first_use_python.py`

### Step 9: References `config.md`, `pipeline-spec.md`, `modes.md`

Test first: `GD/tests/test_github_docs.py`. Add `"GH"` to the allowed key prefixes in `GD/tests/test_retro_docs.py::test_docs_use_neutral_ticket_keys`; it reads `config.md` and the README and would reject `GH-12`.

- `config.md`: a section `## Tracker: GitHub` after the Jira one, with an example, the key table (defaults, `startFrom` default, no `site`), the native statuses (public preview, silently ignored where unavailable, read back, a warning when they do not stick) and the `gh` requirement. Update the `keyPattern`, `tracker` and `flow` rows, the `type` row of the Jira table, the `## Flow` intro and `jql` row (Jira only; an error with github), "The ticket file" and the `ticket.md` row of "Files per ticket". Name the three flow sets and the trusted-author rule.
- `pipeline-spec.md`: the tracker row of §2, the §3 authorisation paragraph (GitHub also closes the issue after the merge), the intro of the §5 tracker table ("details in `jira.md` or `github.md`"), a GitHub variant of the `tracker` state, and §8 ("Trackers other than Jira and GitHub"; the line about picking from a tracker is obsolete, remove it).
- `modes.md`: link `github.md` next to `jira.md`.

Files: `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/pipeline-spec.md`, `GD/skills/ticket/references/modes.md`, `GD/tests/test_github_docs.py`, `GD/tests/test_retro_docs.py`

Check: `uv run pytest GD/tests/test_github_docs.py GD/tests/test_retro_docs.py GD/tests/test_design_docs.py GD/tests/test_maint_config.py`

### Step 10: README, descriptions and `CLAUDE.md`

Test first: extend `GD/tests/test_github_docs.py` (README names the config, the keys, the public preview, the three sets and the trusted-author rule; both manifests name GitHub issues and agree).

- `GD/README.md`: a section `## GitHub issues` after `## Jira` (config, what lands on the issue, statuses in public preview and silently ignored where unavailable, `Closes #<n>`, trusted comments, a hand-started `/ticket` runs any author's issue). In "Running a whole parent", a **GitHub flow** part with the three commands and the trusted-author rule. (Unverified: GitHub may report an organisation member with private membership as `CONTRIBUTOR` or `NONE`. Mention it only if the GitHub documentation confirms it.) Update the intro, the `/ticket-flow` row, the launcher table, "With a Jira tracker" and the "Files by default" bullet. Under "Design decisions and history" add `### GitHub tracker (December 2026)` (no version number) with the five recorded decisions, why the set and the author rule are code, and that the live run is a manual acceptance step.
- `GD/.claude-plugin/plugin.json` and the catalog entry in `.claude-plugin/marketplace.json`: the same new description (ticket files, Jira or GitHub issues; the flow sets), keyword `github` in `plugin.json`. **Do not touch any version.**
- Root `README.md` and `CLAUDE.md`: the lines that name Jira as the only tracker. Leave the `(binding)` sections of `CLAUDE.md` alone.

Files: `GD/README.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `README.md`, `CLAUDE.md`, `GD/tests/test_github_docs.py`

Check: `uv run pytest GD/tests/test_github_docs.py GD/tests/test_retro_docs.py GD/tests/test_design_docs.py`, `claude plugin validate .`, and `git diff origin/main -- '*.json' | grep '"version"'` prints nothing

## Tasks

### Task T1: Config and launcher

Steps: 1, 2

Read first: `GD/scripts/gated_dev/launch/design_config.py` (the pattern to follow), `GD/tests/test_launch_units.py` lines 386 to 460 and 600 to 610, `GD/tests/gd_testkit/launch_project.py`

Provides:
- `gated_dev.launch.tracker_config.TrackerConfig(raw, file).checked()`, and `TrackerConfig.KEY_PATTERNS`, `TrackerConfig.LABELS` keyed by type.
- `config["tracker"]` for GitHub: `{type: "github", statuses: {inProgress, inReview, done}, startFrom: list | None, assign: bool, comments: bool, baseFromParent: str | None}`; defaults `In progress`, `In review`, `Done`.
- Default key pattern `^GH-\d+$`; `flow.jql` with github is a config error.

Tier: workhorse - 2 specified steps; a move of validation code that existing Jira tests pin

### Task T2: GitHub flow in `flow.py`

Steps: 3, 4, 5

Read first: `GD/scripts/gated_dev/flow/file_candidates.py`, `GD/scripts/gated_dev/launch/ticket_project.py` (`check_key`, `ticket_branches`, `find_run`, `base_from_parent`), `GD/scripts/gated_dev/watch/pr_client.py` (`default_run`), `GD/scripts/gated_dev/process_runner.py`, `GD/tests/test_flow_files.py`, `GD/tests/gd_testkit/flow_cli_runner.py`

Provides:
- `PARENT` forms `GH-<n>`, `milestone:<title>`, `label:<name>`; the flow's name has the value in lower case.
- `flow.py candidates --parent P` with a GitHub tracker: `{command, parent, repo, source: {kind, name, url}, tickets: [{key, number, title, url, author, association, state, status, labels, assignees, blockedBy, ready, reason}], ready: [key]}`; the reasons are those of the table in Step 4.
- `flow.py launch` refuses an issue by an untrusted author and a pull request (exit 1).
- State file `<git common dir>/gated-dev/flow/<GH-n | milestone-slug-hash | label-slug-hash>.json`.

Tier: godzilla - 3 steps across a CLI, state and a new client; it enforces the trusted-author decision, where a mistake lets outside text reach the agents

### Task T3: `github.md` and the `/ticket` skill

Steps: 6, 7

Read first: `GD/skills/ticket/references/jira.md`, `GD/tests/test_design_skill.py` (style of skill text tests)

Provides:
- `GD/skills/ticket/references/github.md` with sections 1 to 8 numbered like `jira.md` (§2 repository and key, §3 intake, §4 status, §5 comments and PR body, §8 authorisation).
- `GD/tests/test_github_skill.py`, which T4 extends.
- The term "the tracker reference" in `SKILL.md`.

Tier: workhorse - 2 steps with the content and commands given; the pattern exists in `jira.md`

### Task T4: Flow and launch skills

Steps: 8

Read first: `GD/skills/ticket/references/github.md` §2 and §8, `GD/tests/test_flow_skill.py` (it parses every `flow.py` call in both documents)

Provides: the section "Pick: GitHub" in `GD/skills/ticket/references/flow.md`

Tier: workhorse - 1 text step over 3 files, against the contracts of T2

### Task T5: References, README and descriptions

Steps: 9, 10

Read first: `GD/skills/ticket/references/github.md`, `GD/skills/ticket/references/flow.md`, `GD/tests/test_design_docs.py`

Provides: None

Tier: workhorse - 2 documentation steps over many files, with tests that pin wording and manifests

## Gated operations

None. No step writes to GitHub, pushes, or touches a remote system. All tests use a fake `gh`. A dev agent must not try the new write commands on a real issue.

## Verification

```bash
cd <WORKTREE> && env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow
cd <WORKTREE> && env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest
cd <WORKTREE> && uv run ruff check .
cd <WORKTREE> && jq . .claude-plugin/marketplace.json
cd <WORKTREE> && claude plugin validate .
```

Baseline before the change (2026-12-22): the plugin suite passes, 2000 tests in 5 min 45 s. Run the pytest commands in the background or with a 10-minute timeout.

Manual acceptance after the merge, not part of this run: one `/ticket GH-<n>` and one `/ticket-flow label:<name> --dry-run` in a sandbox repository.

## Risks

- **Outside text reaches the agents (security).** Anyone can open or comment on a public issue. Steps 4 and 5 check the author association in code, in `candidates` and again in `launch`, and a missing association counts as untrusted. Step 6 filters comments inside the `gh` command. By decision, a hand-started `/ticket GH-<n>` still takes any author's title and body.
- **A label or milestone name in a shell command or file name (risk).** Step 3 hashes the file name, Step 4 URL-encodes the query, Step 8 requires single quotes.
- **The native status is a public preview.** A null or renamed status never blocks a run: each write is read back and a miss is a warning. Where statuses are unavailable, a run collects up to three such warnings.
- **Jira behaviour changes by accident.** Steps 1 and 7 move or reword shared text. The existing Jira and file-flow tests stay unedited and must pass; only the key allowlist of `test_retro_docs.py` changes.
- **Skill steps run by the orchestrator cannot be tested end to end.** Text tests pin the commands and rules of `github.md`; the live run is a manual step.
- **Large labels.** Closed issues are listed too, and each otherwise ready issue may need one more request. The dependency summary skips most of them.
- **Files outside the spec's list.** `CLAUDE.md`, the root `README.md` and the two manifests also say "Jira only"; Step 10 updates that wording and no version.

## Dev tier

godzilla - 10 steps in 5 tasks; most are fully specified, but T2 enforces the trusted-author decision across a CLI, its state and a new `gh` client, and the plan covers about 30 files in code, skills and docs

## Guidance applied

- G-plan-1
