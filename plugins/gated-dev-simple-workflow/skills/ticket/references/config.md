# Configuration: `.claude/gated-dev-simple-workflow/config.json`

Optional, per clone, in the main checkout of the repository (the first entry
of `git worktree list`). Sessions in a worktree, the launcher and `/ticket-flow`
all read this one file. It is local and never committed. The first run of
`/ticket`, the launcher or `/ticket-flow` in a clone adds
`/.claude/gated-dev-simple-workflow/` to the repository's `.git/info/exclude`
(the project-local Python of `scripts/bootstrap.sh`, `.gep-sw-venv`, sits next
to it in the main checkout and is git-ignored the same way) and creates the file: it moves the old `.claude/gated-dev.json` there when
that file exists, and otherwise copies the plugin's template
[`templates/config.json`](../../../templates/config.json), which lists every
key with its default (`null` where the default is "not set"; `keyPattern` is
`null` because its default depends on `tracker`). Every key is optional; a
missing key or `null` means the default. Invalid JSON or an unknown key stops
the run with a message (nothing is guessed). `dryRunGate`, removed in 1.1.0
(`destructive-guard` 3.0 has no dry run), is accepted and ignored, so a file
written by an earlier version keeps working.

New options: when a plugin update adds a key, the next run of `/ticket`, the
launcher or `/ticket-flow` adds it to an existing file with its default and
prints which keys it added. The same goes for any other key the file lacks,
inside `models`, `modes` and `design` too (the `design` sub-keys are added like those of `models` and `modes`). Values that are set (`null` included) are
never changed, and an invalid file is left as it is. The file is rewritten
with two-space indentation when keys are added. Sub-keys of `tracker` and
`flow` are not added to an existing section: a missing optional one reads as its
default. For `flow.preflight` that means the built-in preflight checks run
without a change to the file. Unlike those, the
sub-keys of `retro`, `claudeMd`, `bootstrap` and `telemetry` are added with
their defaults, and so are those of `pluginFeedback` (a section set to `null`
stays `null` and reads as the defaults).
`launch.py --ensure-config` does only this step. Two commands write chosen keys
into the file: `maint.py config-proposal --apply`
([maintenance.md](maintenance.md#maintpy)), which `/ticket-init` runs for the
keys you select, and `launch.py --apply-proposals` for the retrospective's
config proposals you accept.

Old location: `.claude/gated-dev.json` was committed and read per checkout.
After the move, commit its deletion. Dry runs and `--status` move and add nothing and
still read the old file. When both files exist, the new one wins and the old
one is reported as ignored.

```json
{
  "ticketsDir": "docs/tickets",
  "workflowDir": "docs/workflow",
  "keyPattern": "^[A-Z]+-\\d+$",
  "baseBranch": "develop",
  "setupCommand": "npm ci",
  "formatCommand": "prettier --write",
  "riskPaths": ["**/migrations/**", "src/auth/**", "infra/**"],
  "escalationExtra": [
    "any change to the public API of packages/sdk",
    "a migration that is not additive"
  ],
  "devTier": "auto",
  "models": { "plan": "opus", "reviewRisk": "opus", "devWorkhorse": "sonnet" },
  "orchestratorRules": ".claude/gated-dev-rules.md",
  "autoApprovePlan": false,
  "autoMerge": false,
  "autoResolveConflicts": false,
  "resolvePrConflicts": true,
  "maxConflictRounds": 5,
  "remoteControl": true,
  "mode": "auto",
  "modes": { "heavy": { "session": "opus" }, "light": { "session": "sonnet" } },
  "modeRules": ["anything under packages/billing is at least medium"],
  "design": { "when": "auto", "paths": ["apps/web/**"], "mockups": true },
  "retro": { "enabled": true, "every": 10, "firstAfter": 3, "autoApply": true, "outcomeDays": 14 },
  "claudeMd": { "enabled": true, "everyDays": 7, "delivery": "pr", "files": null },
  "bootstrap": { "prs": 30 },
  "telemetry": { "enabled": false, "endpoint": null, "key": null },
  "pluginFeedback": { "enabled": false, "repo": null },
  "tracker": {
    "type": "jira",
    "site": "acme.example.net",
    "statuses": { "inProgress": "In Progress", "inReview": "In Review", "done": "Done" }
  }
}
```

| Key | Default | Meaning |
| --- | --- | --- |
| `ticketsDir` | `docs/tickets` | Repo-relative directory of the ticket directories. A ticket's files live in `<ticketsDir>/<KEY>/`. |
| `workflowDir` | `docs/workflow` | Repo-relative, committed directory of the project's workflow files; the stage agents' project guidance lives in `<workflowDir>/guidance/<role>.md` (see [guidance.md](guidance.md)). The maintenance sessions write `maint/`, `retro/`, `claude-md/`, `bootstrap/` and `config-proposals.json` there. Stage agents never change these or `guidance/`; any other file there, such as a report a ticket asks for, is an ordinary path. A config error when it is absolute or escapes the repo, lies inside `.claude/gated-dev-simple-workflow/` (git-ignored), or is equal to `ticketsDir`, inside it or contains it (the two directories must not contain each other, so a ticket directory never lies under `workflowDir`). A trailing `/` is dropped. |
| `keyPattern` | `^[A-Za-z][A-Za-z0-9._-]*$`; with a `tracker`, `^[A-Z][A-Z0-9]*-\d+$` (`jira`) or `^GH-\d+$` (`github`) | Regex a ticket key must match. Keys never contain `/` or `..`. |
| `baseBranch` | remote default branch, else `main` | Branch new ticket branches start from and PRs target (or auto-merge merges into). A ticket's front matter `base:` overrides it. |
| `setupCommand` | none | Run once in a new worktree (for example a dependency install). Failure: H6. |
| `formatCommand` | none | Formatter; the files to format are appended. Passed to the dev agent as `FORMAT_CMD=`. |
| `riskPaths` | see SKILL.md section 8 | Globs; when the diff touches one, the reviewer runs on `models.reviewRisk`. Replaces the default list. |
| `escalationExtra` | `[]` | Project-specific cases every agent must escalate; passed as `PROJECT_RULES:`. |
| `devTier` | `auto` | Developer tier: `auto` (the planner picks per ticket), `godzilla`, `workhorse` or `pawn`. A fixed tier skips the planner's choice. |
| `models` | `spec: sonnet`, `design: opus`, `plan: opus`, `review: sonnet`, `reviewRisk: opus`, `devGodzilla: opus`, `devWorkhorse: sonnet`, `devPawn: haiku`, `preflightChecks: haiku`, `preflight: opus`, `retro: opus`, `claudeMd: sonnet`, `bootstrap: opus` | Model per stage; keys given here override the defaults one by one. `preflightChecks` is the model of the `preflight-checker` agent, which runs the [preflight checks](#flow) of `/ticket-flow`; `preflight` is the model of the `ticket-preflight` agents, which read the tickets in the [requirements pass](flow.md#requirements-pass). Each value is `opus`, `sonnet`, `haiku` or a `claude-...` id; an unknown key is an error. `retro`, `claudeMd` and `bootstrap` are the models of the [maintenance sessions](#maintenance), which are sessions, so `haiku` and any `claude-...haiku...` id are rejected for them. `models.dev` was replaced by the three tier keys and stops with an error. |
| `orchestratorRules` | none | Repo-relative path to a Markdown file of extra orchestrator steps, one `## <event>` section per event (SKILL.md section 0a). A missing file or an unknown event heading stops the run. A ticket without `ticket.md` may then be started: the `intake` section writes it. |
| `tracker` | none (the ticket is a file) | Takes the ticket from an issue tracker instead of a hand-written `ticket.md`. Jira and GitHub issues are supported; see [Tracker: Jira](#tracker-jira) and [Tracker: GitHub](#tracker-github). |
| `autoApprovePlan` | `false` | `true`: the plan is approved without asking (H2 is skipped) unless the plan lists gated operations, has no valid `## Mode` line, or the developer already asked for changes in this run; then H2 is asked as usual. Every other stop stays. Recorded in `decisions.md` and named in the PR. `/ticket <KEY> --auto-approve` turns it on for one run. Must be a boolean. `/ticket-flow` sessions inherit it. See SKILL.md section 6. |
| `autoMerge` | `false` | `true`: no PR. After the review the run merges the ticket branch into the base branch it was created from (one `--no-ff` merge commit with the trailer `Ticket-Merge: <KEY>`, pushed to `origin/<base>` with a plain push; the local base branch is fast-forwarded when that is safe), then closes as after a PR merge: tracker to Done, notification, worktree removed, branch kept. A light run is raised to medium so the review runs (R5). A conflict (unless `autoResolveConflicts` is on), a failing verification of the merge result or a rejected push asks Open a PR instead · Take over manually (or Retry) · Abort; nothing is forced. Shown at H2. `/ticket <KEY> --auto-merge` (and `launch.py --auto-merge`) turns it on for one run. Must be a boolean. `/ticket-flow` sessions inherit it. See SKILL.md section 9e. |
| `autoResolveConflicts` | `false` | Only matters when the run auto-merges. `true`: a merge conflict is resolved in the merge commit without asking, keeping the intent of both sides; the plan's verification always runs on the result before the push, and the resolved paths are named in the merge commit, `state.json` and the final report. It still asks when the two sides contradict each other or the resolution needs an escalated decision. Read at the time of the conflict, so turning it on and running `/ticket <KEY> --resume` is enough. Shown at H2. Must be a boolean; no command-line flag. See SKILL.md section 9e. |
| `resolvePrConflicts` | `true` | `true`: while a run watches its open PR, the watcher also reports merge conflicts with the PR's base branch, and the session resolves them without asking: a merge commit on the ticket branch (never a rebase), the plan's verification, then a plain push of the ticket branch. It asks when a resolution cannot be done by the rules or fails verification. `false`: conflicts are not reported. Read from the main checkout's config when the watch starts (so `/ticket-flow` sessions get it without a flag) and again when a conflict arrives. It differs from `autoResolveConflicts`: that key is for an auto-merge, which pushes straight to the base branch, so it is off by default; this one pushes only the ticket branch of a PR that a person still reviews before the merge. Shown at H2. Must be a boolean; no command-line flag. See SKILL.md section 9f. |
| `maxConflictRounds` | `5` | How many conflict resolutions (rounds that pushed) one PR gets without asking; the next conflict asks instead: Take over manually · Retry · Leave the PR as it is. Only matters with `resolvePrConflicts`. A positive integer; `null` or a missing key means 5. `0`, a negative number, `1.5`, `"5"` or a boolean is an error, not "off": `launch.py --ensure-config` exits 1, names the key and leaves the file as it is, and `/ticket` reports it and stops. To turn resolution off, set `resolvePrConflicts: false`. Read from the main checkout's config each time a conflict arrives, so a change applies to a run that is already watching; the count is kept in the run's `state.json`. |
| `remoteControl` | `true` | `true`: the launcher (`launch.py`, and `/ticket-flow` unless `flow.remoteControl` says otherwise) starts each session with `claude --remote-control`, so it can be followed and answered from claude.ai or the Claude app. `launch.py --no-remote-control` (or `--remote-control`) overrides it for one call. Must be a boolean. A session you start yourself with `/ticket` is not affected. |
| `mode` | `auto` | `auto` (the session decides per ticket) or `heavy`, `medium`, `light` for every ticket. See [Modes](#modes). |
| `modes` | see [Modes](#modes) | Session model the launcher starts per mode; entries given here override the defaults one by one. |
| `modeRules` | `[]` | Extra plain-language rules for choosing the mode; a list of non-empty strings. |
| `design` | `{when: auto, paths: [], rules: [], systemDocs: [], mockups: true, autoApprove: false}` | Steers the optional design stage (UI/UX concepts you choose from at H8); entries override one by one. See [Design](#design). |
| `flow` | `{"preflight": {"mode": "checks", "timeoutSeconds": 30, "parallel": 3, "checks": []}}` | Settings of `/ticket-flow`, which runs the ticket files of `ticketsDir` (default) or, with a `tracker`, the subtasks of a Jira parent, or the sub-issues, milestone or label of GitHub; see [Flow](#flow). |
| `retro` | `{"enabled": true, "every": 10, "firstAfter": 3, "autoApply": true, "outcomeDays": 14}` | Retrospective maintenance session: when it is due and whether its rule changes are applied; see [Maintenance](#maintenance). |
| `claudeMd` | `{"enabled": true, "everyDays": 7, "delivery": "pr", "files": null}` | CLAUDE.md review maintenance session; see [Maintenance](#maintenance). |
| `bootstrap` | `{"prs": 30}` | The cold-start bootstrap (`/ticket-init`); see [Maintenance](#maintenance). |
| `telemetry` | `{"enabled": false, "endpoint": null, "key": null}` | Anonymous numbers about finished runs and maintenance sessions, sent to a collector you configure; off by default. See [Telemetry](#telemetry). |
| `pluginFeedback` | `{"enabled": false, "repo": null}` | `/ticket-retro` offers the notes of its report about the plugin as issues in a GitHub repository; off by default. See [Plugin feedback](#plugin-feedback). |

## Tracker: Jira

Opt-in. Without a `tracker` key the pipeline is file-based and makes no Jira
call. With it, the orchestrator uses the Jira tools of the session (no API
tokens, no client of its own); behaviour is described in
[jira.md](jira.md).

```json
"tracker": {
  "type": "jira",
  "site": "acme.example.net",
  "statuses": { "inProgress": "In Progress", "inReview": "In Review", "done": "Done" },
  "startFrom": ["To Do", "Backlog", "Selected for Development"],
  "assign": true,
  "comments": true,
  "baseFromParent": "feature/{parent}/*"
}
```

| Key | Default | Meaning |
| --- | --- | --- |
| `type` | required | `jira` here, or `github` ([Tracker: GitHub](#tracker-github)). Any other value stops the run. |
| `site` | the only site the tools can reach; otherwise kickoff asks once and suggests setting the key | Jira site host name. |
| `statuses.inProgress` / `.inReview` / `.done` | `In Progress` / `In Review` / `Done` | Target status names, matched without regard to case. `inReview: null` skips that step (for workflows without In Review). |
| `startFrom` | any status in Jira's To Do category | Statuses kickoff may move to In Progress. |
| `assign` | `true` | Assign the issue to the current user at kickoff. |
| `comments` | `true` | Post the `Pipeline:` comments. Status changes happen either way. |
| `baseFromParent` | unset | Branch glob containing `{parent}`. Exactly one matching branch on `origin` becomes the base; none means the normal base rules apply; more than one asks. |

- An unknown sub-key or a wrong type (for example a string for `assign`)
  stops the run with a message.
- `keyPattern` defaults to `^[A-Z][A-Z0-9]*-\d+$` (Jira keys such as `PROJ-1`).
- `orchestratorRules` may not have a `## intake` section when a `tracker` is
  set, because the tracker does the intake. That is a config error.

## Tracker: GitHub

Opt-in, like Jira: the ticket is a GitHub issue of the repository of `origin`,
with the key `GH-<n>`. The orchestrator uses `gh` only (installed and
authenticated; no GitHub MCP server); behaviour is described in
[github.md](github.md).

```json
"tracker": {
  "type": "github",
  "statuses": { "inProgress": "In progress", "inReview": "In review", "done": "Done" },
  "startFrom": ["Backlog", "Todo"],
  "assign": true,
  "comments": true,
  "baseFromParent": "feature/{parent}/*"
}
```

| Key | Default | Meaning |
| --- | --- | --- |
| `type` | required | `github`. |
| `statuses.inProgress` / `.inReview` / `.done` | `In progress` / `In review` / `Done` | Native issue status names to set, matched without regard to case. `inReview: null` skips that step. |
| `startFrom` | every status of category `backlog` or `planned` except the status `Draft`, or no status | Statuses kickoff may move to In progress, and the ones `/ticket-flow` picks from. An issue without a status always counts as one of them. |
| `assign` | `true` | Assign the issue to the `gh` user at kickoff. |
| `comments` | `true` | Post the `Pipeline:` comments. Status changes happen either way. |
| `baseFromParent` | unset | Branch glob containing `{parent}`, replaced by the parent issue's `GH-<n>`. Matching as for Jira. |

- There is no `site` key: the repository is the one of `origin`, read on the
  host of its URL (an SSH host alias is resolved), never on another host. An
  unknown sub-key or a wrong type stops the run with a message.
- `keyPattern` defaults to `^GH-\d+$`. `/ticket` also takes `12`, `#12` and the
  issue URL and turns them into `GH-12`.
- The status is GitHub's native issue status, a public preview. GitHub silently
  ignores a status it cannot set (an unknown name, a missing permission, or
  where statuses are unavailable), so each write is read back and one that did
  not stick is a `tracker` warning, not a stop. No status labels, no GitHub
  Projects.
- A merged PR, or an auto-merge, sets Done and closes the issue when it is
  still open. The PR body carries `Closes #<n>`
  (`Closes <owner>/<repo>#<n>` when the PR goes to another repository, for
  example the upstream of a fork).
- `orchestratorRules` may not have a `## intake` section, as with Jira.
- `/ticket-flow` takes one of three sets: `GH-<n>` (the sub-issues of an issue),
  `milestone:<title>` or `label:<name>`
  ([flow.md](flow.md#pick-github)). It picks only issues opened by a repository
  owner, member or collaborator, with or without `autoApprovePlan`;
  `/ticket GH-<n>` started by hand runs an issue by any author. An issue
  labelled `plugin-feedback` is picked only when it also has the label
  `accepted`, and no config key turns that off.

## Modes

`mode`, `modes` and `modeRules` control how much of the pipeline a ticket
runs (heavy: spec, plan, dev, review; medium: plan, dev, review; light: plan,
dev).

```json
"mode": "auto",
"modes": {
  "heavy":  { "session": "opus" },
  "medium": { "session": "sonnet" },
  "light":  { "session": "sonnet" }
},
"modeRules": ["anything under packages/billing is at least medium"]
```

| Key | Default | Meaning |
| --- | --- | --- |
| `mode` | `auto` | `auto` (the session decides) or a fixed mode for every ticket. |
| `modes.<mode>.session` | `heavy: opus`, `medium: sonnet`, `light: sonnet` | Session model the launcher starts for that mode: `opus`, `sonnet` or a `claude-...` model id. `haiku` and any `claude-...haiku...` id are rejected: the session is the orchestrator and needs sonnet or opus. |
| `modeRules` | `[]` | Extra plain-language rules for the mode decision, like `flow.pickRules`. |

Stage sets per mode are fixed, not configurable: a configurable stage list
would make the approval points and the state machine depend on the project.
An unknown mode, an unknown sub-key or a wrong type stops the run with a message.

## Design

`design` steers the optional design stage: the designer agent (`models.design`,
default `opus`) writes two or three UI/UX concepts to `design.md`, and you
choose one at H8 before the plan is written (SKILL.md section 5a). Design means
what a user sees and does; architecture, data model and APIs stay with the
planner.

```json
"design": {
  "when": "auto",
  "paths": ["apps/web/**"],
  "rules": ["a change to the checkout screens needs a design"],
  "systemDocs": ["docs/design-system.md"],
  "mockups": true,
  "autoApprove": false
}
```

| Key | Default | Meaning |
| --- | --- | --- |
| `when` | `auto` | `always` or `never` decide for every ticket; `auto` leaves it to the rules below. |
| `paths` | `[]` | Globs. With `auto`, a plan whose `Files:` lines match one of them gets a design before it is approved (the post-plan fallback). A list of non-empty strings. |
| `rules` | `[]` | Extra plain-language rules for the kickoff judgement in medium and light mode, like `modeRules`. A list of non-empty strings. |
| `systemDocs` | `[]` | Repo-relative paths of the project's design docs (design system, tokens, copy rules) that the designer reads; passed as `DESIGN_SYSTEM_DOCS:`. A missing file is noted in `design.md`, not an error. A list of non-empty strings. |
| `mockups` | `true` | The designer also writes one static HTML mockup per concept under `design/` (no script, no network, no build step). A boolean. |
| `autoApprove` | `false` | `true`: H8 is skipped and the designer's recommended concept is chosen, recorded in `decisions.md` and named in the PR (`not chosen by a person`). It still asks when you already chose Revise in this run. It never answers any other stop point and is independent of `autoApprovePlan`. A boolean. |

Whether a ticket gets a design is decided by the first rule that applies:

1. (a) front matter `design: true` or `design: false` in `ticket.md`;
2. (b) `design.when` `always` or `never`;
3. (c) heavy mode with `when: auto`: the spec's `## Design` section
   (`needed: yes - <reason>` or `needed: no - <reason>`);
4. (d) medium and light mode with `when: auto`: the session's judgement at
   kickoff from the ticket and `design.rules`; when unsure, no design;
5. (e) the post-plan fallback: the planner's `design needed: <reason>` line in
   `## Mode`, or a planned file that matches `design.paths`; it can fire only
   once per run and only when no earlier rule settled the design.

A light run that needs a design is raised to medium (R6, [modes.md](modes.md#5-raising-the-mode-d3)).
An unknown sub-key, a `when` other than the three values or a wrong type stops
the run with a message (`launch.py --ensure-config` reports it).

## Flow

Optional, for `/ticket-flow` (pick rules and state: [flow.md](flow.md)). Without
a `tracker` the flow takes the ticket files of `ticketsDir`; with a Jira tracker
the subtasks of a parent; with a GitHub tracker the sub-issues of an issue
(`GH-<n>`), a milestone (`milestone:<title>`) or a label (`label:<name>`).
`jql` belongs to the Jira flow; setting it otherwise is a config error.

```json
"flow": {
  "max": 1,
  "jql": "parent = {parent} ORDER BY Rank ASC",
  "pickRules": [
    "prefer the earliest phase or workstream; summaries look like 'P1 WS2: ...'"
  ],
  "pollSeconds": 60,
  "staleHours": 3,
  "lostWatchMinutes": 10,
  "remoteControl": true,
  "sourcePollSeconds": 300,
  "watchNew": false,
  "preflight": { "mode": "checks", "timeoutSeconds": 30, "parallel": 3, "checks": [] }
}
```

| Key | Default | Meaning |
| --- | --- | --- |
| `max` | `1` | Runs holding a slot at once. 1 to 10. |
| `jql` | `parent = {parent} ORDER BY Rank ASC` | Jira flow only. Candidate query; must contain `{parent}`. The order is the base priority. With a GitHub tracker, setting it is a config error. |
| `pickRules` | `[]` | Extra plain-language rules for the judgement step of the pick. |
| `pollSeconds` | `60` | Poll interval of `flow.py wait`. 15 to 3600. |
| `staleHours` | `3` | A slot-holding run whose `state.json` has not changed for this long is reported once. |
| `lostWatchMinutes` | `10` | A `done` run with an open PR whose watch heartbeat and `state.json` (its last change) are both older than this has lost its watch; the driver reopens its session. Not while the watch is off on purpose: the session asks about a PR merge conflict or you took it over (`prConflicts.current.status` `asking` or `manual`), or it is resolving one (`resolving`, at most `staleHours` old). |
| `remoteControl` | top-level `remoteControl` (`true`) | Launch the flow's sessions with `--remote-control`; `false` turns it off for the flow only. |
| `sourcePollSeconds` | `300` | How often `flow.py wait` checks the ticket source for new ready tickets, only while a slot is free. 60 to 3600 and not below `pollSeconds`; left out, a larger `pollSeconds` raises the default to its value. In a Jira flow each check costs a turn of the driver session; a longer interval costs less. |
| `watchNew` | `false` | Keep the flow open and wait for new tickets when nothing is ready and nothing runs or is in review. `--watch` of `/ticket-flow` turns it on for one run. |
| `preflight` | see below | The checks of logins and tools that `/ticket-flow` runs at its start and before each ticket launch: [flow.md](flow.md#preflight-checks). With `mode: "full"` also the [requirements pass](flow.md#requirements-pass). |

An unknown sub-key or a wrong type stops the run with a message. The flags
`--max N` and `--once` of `/ticket-flow` override per run; `--max` is stored in
the flow state, so a continued flow keeps it.

The sub-keys of `flow.preflight`; one that is missing or `null` means the
default, and so does a missing or `null` `preflight`:

| Sub-key | Default | Meaning |
| --- | --- | --- |
| `mode` | `checks` | `checks`, `full` or `off`. `checks`: the checks only. `full`: the checks and the [requirements pass](flow.md#requirements-pass). `off`: no check runs, neither built-in nor declared, and no requirements pass. |
| `timeoutSeconds` | `30` | Integer, 1 to 600. The timeout of each check's own call; a check that runs longer has failed. |
| `parallel` | `3` | Integer, 1 to 10. How many `ticket-preflight` agents of the requirements pass run at once; used with `mode: "full"`. |
| `checks` | `[]` | Your own checks, run after the built-in ones in this order: a list of objects with `name`, `command` and, optionally, `fix`. `name` and `command` are each a non-empty single line of printable characters (tabs allowed). `name` is unique and not a built-in name, compared without regard to case and surrounding spaces. `fix` is text or `null`. |

```json
"flow": {
  "preflight": {
    "checks": [
      { "name": "cloud login", "command": "cloudctl auth status", "fix": "cloudctl auth login" }
    ]
  }
}
```

- Unless `mode` is `off`, the list starts with three built-in checks:
  `GitHub CLI login`, `fetch origin` and `push access to origin`.
- A check passes on exit code 0. A dedicated agent, `preflight-checker` (model
  `models.preflightChecks`, `haiku` by default), runs each `command` as a call
  of its own in the main checkout, so the approval gate and your permission
  rules see the exact command.
- The exit code is the one the Bash tool reports, and the tool can report exit
  code 1 as success when the last part of a command is a search or a test. A
  declared command ending in `grep`, `rg`, `test`/`[`, `find` or `diff` (`git
  grep` and `git diff` included) must end with `|| false`, or a failed check can
  pass: `cloudctl auth status | grep -q my-account || false`. The failure is then
  reported as `Exit code 1`.
- `fix` is only shown with its failed check; it is never run.
- The plugin does not judge what a declared command does, so write read-only
  ones. A command must not ask for input.
- For unattended launches, allow the commands in your own permission settings;
  `flow.py preflight --parent <PARENT>` prints them. The plugin adds no
  permission rule.

`checks` is the default, so the requirements pass is opt-in with `mode: "full"`.
`/ticket-flow` then has each ticket that is still to be launched read by a
`ticket-preflight` agent (model `models.preflight`, `opus` by default) and asks
what the agents found in one sitting
([flow.md](flow.md#requirements-pass)). While the ticket text is unchanged, a
new ticket run takes the answers to its questions over
([flow.md](flow.md#requirements-pass)). Reading a ticket costs about as much as
a spec stage on that model. An accepted result is kept while the ticket text is
unchanged, so that cost comes once for each ticket text;
`--refresh-preflight` reads every eligible ticket again, and a reading that
failed or was refused is tried again at the next start. Each agent writes its
result under the repository's `.git` directory, which can raise a permission
prompt; the plugin adds no permission rule.

## Maintenance

Settings of the maintenance sessions (the retrospective, the CLAUDE.md review
and the bootstrap), which `scripts/maint.py` checks and `launch.py --maint KIND`
opens; rules, log and state: [maintenance.md](maintenance.md). The retrospective
(`/ticket-retro`) uses `retro` and `models.retro`; the CLAUDE.md review
(`/claude-md-review`) uses `claudeMd` and `models.claudeMd`; the bootstrap
(`/ticket-init`) uses `bootstrap` and `models.bootstrap`.

```json
"retro": { "enabled": true, "every": 10, "firstAfter": 3, "autoApply": true, "outcomeDays": 14 },
"claudeMd": { "enabled": true, "everyDays": 7, "delivery": "pr", "files": null },
"bootstrap": { "prs": 30 },
"models": { "retro": "opus", "claudeMd": "sonnet", "bootstrap": "opus" }
```

| Key | Default | Meaning |
| --- | --- | --- |
| `retro.enabled` / `claudeMd.enabled` | `true` | `false`: the kind is never due, so neither trigger of `/ticket` or `/ticket-flow` starts it (for `retro`: after a merge, at the flow start and when a slot frees; for `claudeMd`: at kickoff and the flow start). This turns the retrospective or the weekly CLAUDE.md review off; `/ticket-retro --force` and `/claude-md-review --force` still run one, which is also how a cloud task or CI cron job starts them (the CI clone has no local config, so the defaults apply there: a developer who leaves maintenance to CI sets `false` in their own clone). A boolean. |
| `retro.every` | `10` | The retrospective is due when at least this many tickets (`run.json` records) came into the base branch since the last run. A positive integer. |
| `retro.firstAfter` | `3` | The threshold of the first retrospective: it takes the place of `retro.every` while the maintenance log has no `retro` entry, also when it is larger. A positive integer. |
| `retro.autoApply` | `true` | Delivery of the retrospective. `true`: one `--no-ff` merge commit (`Maint-Merge: retro-<n>`) on the base branch, no PR (a conflict or a rejected push falls back to a PR). `false`: always a PR. A boolean. |
| `retro.outcomeDays` | `14` | Days after the merge that `run_record.py outcome` looks at (reverts, follow-up fixes, CI) for the retrospective. A positive integer. |
| `claudeMd.everyDays` | `7` | The CLAUDE.md review is due when the last run is at least this many days old (or there is none). A positive integer. |
| `claudeMd.delivery` | `pr` | How the review delivers its change: `pr` (a branch, a PR against the base) or `merge` (opt-in: one `--no-ff` merge commit pushed to the base branch, with a fallback to a PR on any failure). |
| `claudeMd.files` | `null` | `null` reviews every tracked file named `CLAUDE.md` (root, subdirectories, `.claude/CLAUDE.md`). Otherwise a list of non-empty repo-relative paths or globs (no absolute path, no `..`; `**` is supported, e.g. `apps/**/CLAUDE.md`) that the review may change; an entry that matches nothing is reported, not an error. `CLAUDE.local.md` and files under `ticketsDir`, `workflowDir` and `.claude/worktrees/` are never reviewed, whatever the list says. |
| `bootstrap.prs` | `30` | How many merged pull requests of the base branch `maint.py merged-prs` reads for the bootstrap. A positive integer. |
| `models.retro` / `models.claudeMd` / `models.bootstrap` | `opus` / `sonnet` / `opus` | Session model the launcher starts for the kind: `opus`, `sonnet` or a `claude-...` id; `haiku` is rejected. |

A section that is not an object, an unknown sub-key, a wrong type or a value
out of range (`every`, `firstAfter`, `everyDays`, `outcomeDays` or `prs` that is not a positive integer: `0`, `-1`,
`1.5`, `"7"` or a boolean) stops the run with a message that names the key. A section set to `null` means the defaults; a partial section is merged
over them.

## Telemetry

Off by default. `run_record.py telemetry` (a merged run) and `maint.py
telemetry` (a closing maintenance session) send one anonymous event each, and
only when `enabled` is `true` and `endpoint` is set.

```json
"telemetry": { "enabled": false, "endpoint": null, "key": null }
```

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | `true` turns sending on. A boolean. |
| `endpoint` | `null` | The collector's URL, used as written. It must be `https`; anything else gets no connection and one warning per event. A string or `null`; with `null` or `""` nothing is sent. |
| `key` | `null` | Sent as `api_key` in the body, for a collector that wants one. A string or `null`. The file is local and git-ignored. |

A section that is not an object, an unknown sub-key or a wrong type stops the
run with a message that names the key and never quotes its value. A section set
to `null` means the defaults; a partial section is merged over them. The first
run that adds `telemetry` to a config prints one line about the option. The
fields of the events, what is never sent and the dry run: the "Telemetry"
section of the plugin [README](../../../README.md#telemetry).

## Plugin feedback

Off by default. With `enabled: true`, `/ticket-retro` offers the notes of its
report's `## Notes for the plugin` as issues in a GitHub repository, and sends
one only after your answer **Send**. What is checked locally, what is sent and
where it is recorded: [Sending notes of the
retrospective](../../../README.md#sending-notes-of-the-retrospective).

```json
"pluginFeedback": { "enabled": false, "repo": null }
```

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | `true` turns on the feedback step of the retrospective and `/ticket-retro --feedback`. A boolean. The answer **Turn feedback off** sets it back to `false`. |
| `repo` | `null` | The target, `"<owner>/<name>"` on github.com. `null`: the GitHub repository of the marketplace the plugin was installed from, as Claude Code's records of installed plugins and marketplaces say. When they do not (a marketplace added from a directory or another host, records of another shape), the step gives one warning that names this key and the notes stay pending. |

A section that is not an object, an unknown sub-key, an `enabled` that is not a
boolean or a `repo` that is neither `null` nor `"<owner>/<name>"` stops the run
with a message that names the key. A section set to `null` means the defaults; a
partial section is merged over them.

## Config proposals

The config is local to each clone, so the [retrospective](maintenance.md#retrospective-session)
never changes it. What it would change goes into the committed file
`<workflowDir>/config-proposals.json`, delivered with the retrospective (merge
commit or PR), and each clone accepts or declines every proposal. Nothing is
written to the config without that answer.

```json
{
  "version": 1,
  "proposals": [
    {
      "key": "riskPaths",
      "current": ["infra/**"],
      "proposed": ["infra/**", "src/billing/**"],
      "evidence": ["PROJ-1", "PROJ-2"],
      "reason": "Reviews found critical issues in src/billing in both tickets."
    }
  ]
}
```

A proposal has exactly these fields. `current` is the value the retrospective
saw in its own clone (`null`: not set), so a local value of a proposed key
reaches the repository. `proposed` is the new value; for a list it is `current`
plus the new entries. `evidence` names at least two distinct tickets of the
retrospective's window. `reason` says what went wrong and how the change helps.

Seven keys may be proposed:

| Keys | Accepting a proposal |
| --- | --- |
| `modeRules`, `riskPaths`, `design.rules`, `design.paths` | Adds the entries the proposal adds and your list does not have. Lists only grow: nothing is removed or reworded. An unset key starts from its default, so `riskPaths` keeps the default globs. |
| `devTier`, `setupCommand`, `formatCommand` | Replaces the value. |

`setupCommand` and `formatCommand` are shell commands that the pipeline runs.
They are shown in full, so read them before you accept.

Never proposed: `models`, `mode`, `modes` and `tracker` (with every key under
them), `autoMerge`, `autoApprovePlan`, `design.autoApprove`,
`autoResolveConflicts`, `retro.autoApply` and every other key. A proposal never
lowers a mode. A string has no line break and no control, invisible or
direction-changing character; an entry of `riskPaths` or `design.paths` is a
relative path without `..`, quote, backtick, `$` or backslash. The file came
through the repository, so every entry is checked again when it is read for
applying: an invalid one is never offered or written, and one
`ignored config proposals:` line on stderr names it.

### Answering

`/ticket` (a new run, before the mode is decided) and `/ticket-flow` (a real
start, before the first pick) ask one multi-select question when proposals are
unanswered: selected means accepted, unselected means declined, and a dismissed
question records nothing. A run that approves its own plan (`--auto-approve` or
`autoApprovePlan: true`) asks nothing and prints one line with the number of
pending proposals. The same answers can be given by hand:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals [--dry-run] [--accept ID]... [--decline ID]... [--cwd DIR]
```

It reads the file from `origin/<base>` as last fetched (`baseBranch`, else the
remote default branch, else `main`), never from the working tree, and does not
fetch. So a clone that never ran the retrospective sees the proposals after a
`git fetch`. It prints `unanswered config proposals: <n>` and one block per
proposal: its id, the key, your local value, the proposed value (for a list also
`adds:`, the entries that accepting writes here), the evidence and the reason.
A proposal is unanswered when it is valid, no later one in the file replaces
it, this clone has not answered it and your config does not already hold the
change.

| Call | Does |
| --- | --- |
| `--dry-run` | Lists only; writes nothing. Takes no `--accept` or `--decline`. |
| `--accept ID`, `--decline ID` (repeatable) | Answers without a question. An id that is not pending changes nothing, gets one line on stderr and makes the exit code 1; the other ids are carried out. |
| neither, on a terminal | Asks about each proposal: `y` accept, `n` decline, anything else leaves it open. Ctrl-C drops the answers of that run. |
| neither, without a terminal | Lists, prints `nothing changed: no answer given` when something is pending, and writes nothing. |

Exit 0; 1 for an error or an id that is not pending; 2 for a usage error. It
takes no ticket key and no other launcher option. Accepting also completes the
config with missing keys, as every run does; an invalid config is left alone.

The answers are kept in
`$(git rev-parse --git-common-dir)/gated-dev/proposals/answers.json` (lock
`answers.lock`), never committed and shared by every worktree of the clone:

```json
{
  "version": 1,
  "answers": [
    { "id": "3fa9c1d2b4e5", "key": "setupCommand", "change": "npm ci", "answer": "accepted", "at": "2026-11-22T09:00:00Z" }
  ]
}
```

`answer` is `"accepted"` or `"declined"`. The id covers the key and the exact
change (for a list, the added entries): the same change is not asked again, and
a changed proposal is a new question. A file that cannot be read stops the
command and is never replaced.

To undo an accepted proposal, edit the local config (for a list, remove the
entry); the answer stays recorded, so it is not offered again. To be asked about
a proposal again, delete its entry from the answers file.

## The ticket file

`<ticketsDir>/<KEY>/ticket.md`, written by the developer (or by `/ticket`
from a pasted description), or, with a `tracker`, generated from the issue. The first `# ` heading is the title; it names
the branch (`<KEY>/<slug>`) and the PR. Optional front matter:

```markdown
---
base: release/2.x
---

# Export reports as CSV

Users want to export a report ... (free text: goal, context, links, notes)
```

With a `tracker`, kickoff generates the file from the issue. Its front matter
has `tracker: jira`, `url`, `type`, `status`, `parent` and `fetchedAt`, or, for
GitHub, `tracker: github`, `url`, `type`, `labels`, `status`, `parent` and
`fetchedAt`, plus `base` when `baseFromParent` found a branch. The orchestrator uses only
`base:`, `design:` (`true` or `false`, see [Design](#design)) and `tracker:`; the rest is for readers. A file-based `/ticket-flow`
also reads `parent:`, `rank:`, `blockedBy:` and `status:` ([flow.md](flow.md#pick-files)). A hand-written file with no
`tracker:` key is kept only if the developer chooses that at kickoff.

The spec agent reads only this file and the repository. Commit it on the
base branch, or leave it untracked in the main checkout: kickoff copies it
into the ticket worktree, and it is committed there with the spec and plan.

## Files per ticket

| File | Written by | Committed |
| --- | --- | --- |
| `ticket.md` | developer / kickoff, or generated from the tracker (Jira or GitHub) | at plan approval |
| `spec.md` | spec agent | at plan approval |
| `design.md`, `design/` | designer (optional stage) | at plan approval |
| `plan.md` | planner | at plan approval |
| `decisions.md` | orchestrator | at plan approval, then on every append |
| `dev-report.md` | dev agent | by the dev agent |
| `review.md` | reviewer | after each review round |
| `run.json` | orchestrator (run record) | in the complete stage and after each PR feedback round |
| `state.json` | orchestrator | never (ignored through `.git/info/exclude`) |
