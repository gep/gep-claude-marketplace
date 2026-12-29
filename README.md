# Gep Claude Code Marketplace

A Claude Code plugin marketplace for sharing plugins and skills maintained by
Gep.

```text
/plugin marketplace add gep/gep-claude-marketplace
/plugin install <plugin-name>@gep-claude-marketplace
```

## Plugins

| Plugin | What it does |
| --- | --- |
| [`destructive-guard`](plugins/destructive-guard/README.md) | PreToolUse approval gate: asks before destructive commands and MCP calls (local or cloud), blocks `.env` reads. Zero config; tuned with env variables. |
| [`gated-dev-simple-workflow`](plugins/gated-dev-simple-workflow/README.md) | `/ticket`: file-based ticket → spec → plan → dev → review → PR pipeline in a worktree per ticket. Works with or without the gate. |

The two plugins are independent: install either one alone. Together, the
gate protects every session and the workflow treats each gate prompt as a
checkpoint, never as something to work around.

### Destructive Guard: ask before risky commands

Plugin `destructive-guard`. A safety net for every Claude Code session,
whether a person or an agent is driving. Before a Bash command or an MCP tool
call runs, a `PreToolUse` hook sends the call (with secrets redacted) and the
configured classifier prompt to a risk classifier: **Clef** (typically served
locally) and/or **Jev** (hosted). When the classifier judges the call risky, Claude Code
**asks you first**.

- Off by default: with no classifier enabled, Claude Code behaves as without
  the plugin. Enable one with `GATE_CLEF_ENABLED=1` or `GATE_JEV_ENABLED=1`.
- Never allows a call by itself, so your own permission rules still apply.
- If no enabled classifier can answer, it denies the call, stops Claude and
  shows the error, instead of guessing.
- Optional `.env` file guard (`GATE_ENV_GUARD=1`). Configured only through env
  variables; includes a Lean 4 model that proves the gate's guarantees.
- Needs Python >= 3.14 (standard library only).

```text
/plugin install destructive-guard@gep-claude-marketplace
```

Full description, diagrams and configuration:
[plugins/destructive-guard/README.md](plugins/destructive-guard/README.md).

### Gated Dev Workflow: from ticket to pull request

Plugin `gated-dev-simple-workflow`. A ticket-to-PR pipeline. `/ticket <KEY>`
takes one ticket (a Markdown file, or a Jira or GitHub issue) and drives it through **spec → plan → dev → review → PR**,
with one subagent per stage, in a git worktree of its own (plain git, Orca or
iTerm2).

- Stops for you at fixed points; **plan approval is always one**.
- After approval it commits, pushes and opens a PR with `gh`, then keeps
  watching the PR: new review feedback starts a follow-up round, merge
  conflicts with the base branch are resolved (on by default), and a merge
  removes the worktree and notifies you.
- `/ticket-flow` works through the ticket files (ordered and linked by
  front matter), launching the next ready one as slots free.
- `/ticket-init` adapts it to a project at once: guidance for the stage agents
  and config values proposed from the repository and its merged pull requests,
  delivered as a PR.
- Optional Jira tracker: fetches the issue and moves it To Do → In Progress
  → In Review → Done; `/ticket-flow <PARENT>` then works through the
  subtasks of a Jira parent.
- Optional GitHub tracker: fetches the issue with `gh`, sets its status and
  closes it after the merge; `/ticket-flow` then works through the sub-issues
  of an issue, a milestone or a label.
- A launcher opens one session per ticket, with desktop notifications when a
  session needs you. Projects can add their own steps at fixed events.
- Needs `git`, `gh` and Python >= 3.14.

```text
/plugin install gated-dev-simple-workflow@gep-claude-marketplace
```

Full description, diagrams and configuration:
[plugins/gated-dev-simple-workflow/README.md](plugins/gated-dev-simple-workflow/README.md).

## Repository layout

```text
.claude-plugin/
  marketplace.json       # Marketplace catalog
plugins/<name>/          # One directory per plugin
release/                 # Release tooling and its tests (not a plugin)
.github/workflows/       # test.yml (tests, version guard), release.yml
```

On a pull request, `test.yml` runs only the tests of the plugin the change
touches: its `changes` job maps `plugins/<name>/` to that plugin and `docs/` to
`gated-dev-simple-workflow`. Any other file (root config, `uv.lock`,
`.github/`, `release/`) runs everything. The `release/` tests always run, and
`lean` and `jev-live` run only when `destructive-guard` is touched. A push to
`main`, a manual run and the nightly run test everything.

## Add a plugin

In Claude Code, add this repository as a marketplace:

```text
/plugin marketplace add gep/gep-claude-marketplace
```

1. Create a directory for the plugin.
2. Add a `.claude-plugin/plugin.json` manifest with a unique plugin name,
   description, and the plugin's first version (the only version you set by
   hand).
3. Add the plugin to `.claude-plugin/marketplace.json`, using a relative
   `source` path to its directory.
4. Put skills in `skills/<skill-name>/SKILL.md` within the plugin. Each
   `SKILL.md` needs YAML frontmatter with a `name` and `description`.
5. Keep the descriptions in `plugin.json` and the catalog entry equal, never
   change a version afterwards (see [Releases](#releases)), then validate the
   JSON manifests before submitting.

After a plugin has been added to the catalog, install it with
`/plugin install <plugin-name>@gep-claude-marketplace`. Plugins can also
provide other Claude Code extensions, such as commands, agents, hooks, and MCP
server configuration.

## Releases

Versions are set by CI after a merge, never in a pull request. The `release`
workflow (`.github/workflows/release.yml`) runs on every push to `main`, one run
at a time (a later push waits, nothing is cancelled). It reads the first-parent
history of `main`, finds the pull request of each commit, and for every plugin
with changes since its last release it raises `version` in `plugin.json` and in
the catalog entry. It commits `chore(release): <plugin> vX.Y.Z` and pushes the
commit together with one tag `<plugin>/vX.Y.Z` per released plugin
(`git push --atomic`).

**Bump level.** Set by a label on the pull request:

| Label | Effect |
| --- | --- |
| `release:major` | `X+1.0.0` |
| `release:minor` | `X.Y+1.0` |
| `release:patch` | `X.Y.Z+1` |
| `release:none` | no release for that pull request |

With several labels the highest wins. Without a label the title decides: a
conventional prefix with `!` (`feat!:`, `fix(scope)!:`) is major, `feat` is
minor, anything else (including a title without a prefix) is patch. A plugin
takes the highest level among its merged pull requests since the last release.

**What releases a plugin.** Only changes under `plugins/<name>/`. Changes to the
repo README, `CLAUDE.md`, CI, `docs/tickets/` or `release/` release nothing.
`metadata.version` of the catalog moves once per release run, at the highest
level among the plugins released in that run, and not at all when nothing is
released.

**Last release.** The highest tag `<plugin>/vX.Y.Z` merged into `main`. Before
the first tag exists, it is the newest commit on `main` that changed the
plugin's `version`.

**Moved `main`.** If `main` moves while a release runs, the push is rejected and
the run starts again from the new head (up to three attempts). Nothing is
pushed partly: commit and tags go together. To re-run a failed release, start
the `release` workflow by hand (`workflow_dispatch`).

**Pull request guard.** The `version-guard` job of `test.yml` fails a pull
request that changes a `version` (in a `plugin.json`, a catalog entry or
`metadata.version`) relative to the point where it branched off `main`. A new
plugin may bring its first version.

**Labels.** The four labels must exist in the GitHub repository once; a
maintainer creates them, for example `gh label create release:minor`. Without
labels the title prefix still decides.

**Token.** The workflow pushes with the built-in `GITHUB_TOKEN`
(`permissions: contents: write`), which works while `main` has no branch
protection or rulesets. If protection is added later, create a GitHub App that
may bypass it, mint its token in the job with `actions/create-github-app-token`
and pass it to `actions/checkout` (`token:`). An app token does start workflows,
so the `chore(release):` skip in `release.yml` then prevents a loop.

**Publishing a copy.** A marketplace that wants one repository per plugin gets a
copy of the newest release, run by hand after the release:

```bash
uv run python release/release.py publish --plugin destructive-guard \
  --to https://git.example.com/tools/destructive-guard.git \
  --marketplace-url https://git.example.com/tools/market.git \
  --marketplace-name market
```

It fetches `main` and the tags, replaces the whole content of the target
repository with `plugins/<name>/` at the release tag (without `tests/`, with the
`LICENSE` and the target marketplace's install commands in the README) and shows
the commit; `--push` pushes it, never by force. It refuses a target that holds
something else or a newer version. Edits made in the copy are overwritten: change
the plugin here. Leave credentials to git's credential helper, not the URL.
