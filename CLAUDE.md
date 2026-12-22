# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A **public** Claude Code plugin marketplace (`gep-claude-marketplace`): a catalog (`.claude-plugin/marketplace.json`) plus plugin directories under `plugins/`. Users consume it with:

```text
/plugin marketplace add gep/gep-claude-marketplace
/plugin install <plugin-name>@gep-claude-marketplace
```

## The concept: gates and workflow are separate

The two plugins are independent and installable on their own:

| Plugin | What it is | Ships |
| --- | --- | --- |
| `destructive-guard` | `PreToolUse` approval gate decided by two classifiers, Clef (Jev-compatible, typically local) first and Jev as fallback, both off by default. Installed once, globally. Configured **only through env variables**: with a classifier enabled every Bash/MCP call is checked (risky → ask, no answer → halt that call); with none enabled Claude Code behaves as without the plugin. | hooks, Clef/Jev client and prompts, Lean model |
| `gated-dev-simple-workflow` | Ticket (file or Jira issue) → spec → design (optional) → plan → dev → review → PR pipeline (`/ticket`), and a set of tickets run in turn (`/ticket-flow`: the ticket files by default, or the subtasks of a Jira parent). Knows nothing about gate internals; works with or without the gate and treats any gate prompt or denial as a checkpoint, never something to work around. | `ticket`, `ticket-flow`, `ticket-retro` and `ticket-init` skills, the `claude-md-review` skill, stage agents (spec, designer, planner, three dev tiers, reviewer), the retrospective agent, the bootstrap agent, the `claude-md-steward` agent, launcher, flow CLI, maintenance CLI, PR watcher, `Notification` hook |

### `destructive-guard` (`plugins/destructive-guard/`)

- `hooks/hooks.json`: `Bash|mcp__.*` → `hooks/gate.sh` (exits silently without Python when `GATE_CLEF_ENABLED` and `GATE_JEV_ENABLED` are both off; else finds Python via `GATE_INFRA_PYTHON`, `python3.14`, `python3`, runs `lib/gate_main.py` with `-I`; halts when it finds no Python or the engine fails); `Read|Edit|Write` → `hooks/env-guard.sh` (opt-in with `GATE_ENV_GUARD=1`: blocks `.env*` files except `.env.example`); `SessionStart` → `hooks/session-start.sh` → `lib/settings_main.py` (`SettingsDefaults`: adds every missing variable that has a default, the prompt texts included, to the env block of the install scope's settings file, whether or not a classifier is enabled; never touches a set value; `GATE_WRITE_DEFAULTS=0` turns it off; outside the Lean model, decides nothing). No other hooks.
- Clef + Jev, no rules and no shell parser. Both off (default) → no output. Otherwise the redacted call (every call, `.env` mentions included) goes to the enabled backends in order, Clef then Jev; the first answer decides: risky (`risk > GATE_JEV_ESCALATE_THRESHOLD`) → `ask`, otherwise no decision, so Claude Code's own permissions apply. An enabled backend without an answer (misconfigured — not contacted —, timeout, HTTP, network, malformed) falls through to the next. No answer from any enabled backend, or a **plugin fault** (bad input, no Python, internal error) → **halt**: `deny` + `continue: false` + the error as `systemMessage`, for that call only (`clef-unavailable: …; jev-unavailable: …` / `plugin-fault: …`). The hook never prints `allow` (`hook_out.HookOut` cannot represent it; `deny` only for the halt).
- `lib/destructive_guard/gate_config.py` reads the gate's flags, `classifier/settings/backends.py` (with `backend_spec.py`, `backend_state.py`, `shared_settings.py`, `backend_config.py`) and `classifier/settings/jev_config.py` the backend settings. Main vars: `DESTRUCTIVE_GATE_ENABLED` (master switch, default on; `0` makes every hook exit in bash before Python, so Claude Code behaves as without the plugin; unreadable → every enabled backend misconfigured; read in `Backends.read` and the three hook scripts), `GATE_CLEF_ENABLED`, `GATE_JEV_ENABLED` (both default off; both off leaves every call alone), `GATE_ENV_GUARD` (default off), `GATE_WRITE_DEFAULTS` (default on), `GATE_LOG`, `GATE_INFRA_PYTHON`, `GATE_CLEF_*` (URL, MODEL, TIMEOUT_MS, API_KEY), `TYPESAFE_API_KEY`, `GATE_JEV_*` (URL, MODEL, TIMEOUT_MS; ESCALATE_THRESHOLD, PROMPT, INSTRUCTIONS, ENVIRONMENT, CONTEXT, POLICY, INPUTS are shared by both backends). `GATE_ENABLED` (replaced by `DESTRUCTIVE_GATE_ENABLED`) and the 0.8 variables are removed (ignored). An unreadable flag makes that backend misconfigured.
- `formal/SimpleGate.lean` is the spec (theses S1–S10, S10 the master switch, Claude Code assumptions A1–A7 and A10 with the checked version). Where code and model disagree, fix the model first. `gate_hook.py`, `hook_out.py`, `down.py` and `classifier/settings/backends.py` carry model→code tables; `tests/test_lean_conformance.py` runs the real hook against the model through `formal/oracle.json`, which `lake exe oracle` (`formal/Oracle.lean`) generates from the proved examples and a grid of model outputs; the tests never read Lean source. After a model change regenerate it (`lake exe oracle > oracle.json`) and commit it; CI fails when it is stale.
- Optional prompts in `prompts/*.json` (`destructive` default, `cloud-change`); a test enforces generic MCP names there.
- Live tests: `tests/live/` talks to the real Jev (marker `live_jev`, off by default, needs `TYPESAFE_API_KEY`; the CI `jev-live` job runs them, never for fork PRs) and to a local Clef (marker `live_clef`, off by default, needs a reachable `GATE_CLEF_URL`; CI never runs it). Run the normal suite with `env -u TYPESAFE_API_KEY` so nothing reaches the real service.
- The README is the user-facing reference for behaviour, warnings and configuration; keep it in sync (`tests/test_readme.py` checks variables and prompts).
- `formal/` is dev-only: ships as source but users never build it, and the plugin runs without Lean. Build with `elan` (`~/.elan`, toolchain pinned in `lean-toolchain`): `cd plugins/destructive-guard/formal && PATH="$HOME/.elan/bin:$PATH" lake build --wfail`; keep it free of errors and `sorry`. `.lake/` is gitignored.

### `gated-dev-simple-workflow` (`plugins/gated-dev-simple-workflow/`)

- `skills/ticket/SKILL.md` is the orchestrator: it runs in the main session, never writes product code, and drives one subagent per stage in a worktree per ticket (`git worktree`, Orca or iTerm2).
- `skills/ticket-flow/SKILL.md` (`/ticket-flow [PARENT]`) is the driver for a set of tickets: without `tracker` the ticket files of `ticketsDir` (all, or those with front matter `parent: PARENT`; `flow.py candidates` applies `rank`, `blockedBy`, `status`), with one the subtasks of a Jira parent. It picks the next ready ticket, launches its `/ticket` session, waits and repeats. The deterministic part is `scripts/flow.py` + `scripts/gated_dev/flow/`; flow state lives in the git common dir; settings in the `flow` config key; the pick rules are in `skills/ticket/references/flow.md`. Jira writes stay in `/ticket`.
- Maintenance base (`scripts/maint.py` + `scripts/gated_dev/maint/`, `launch.py --maint KIND` for the kinds `retro`, `claude-md` and `bootstrap`, reference `skills/ticket/references/maintenance.md`): deterministic due check, ticket corpus read from `origin/<base>`, committed log `<workflowDir>/maint/log.json` plus local state in the git common dir, the launch of a maintenance session in its own worktree, and `check-claude-md` (the deterministic check of a CLAUDE.md review: targets, keep markers and `(binding)` sections, line budget, report sections); `due --fetch` fetches the base first; the `audit` command (`maint.py audit [--window N]`, package `scripts/gated_dev/audit/`, read-only) prints what each stage, mode and tier changed lately, switches nothing off, and removing a stage, tier or mode needs numbers (`docs/scaffolding-review.md`); config keys `retro`, `claudeMd`, `bootstrap`, `models.retro`, `models.claudeMd`, `models.bootstrap`; the first retrospective is due after `retro.firstAfter` (3) tickets, later ones after `retro.every` (10). The CLAUDE.md review (`/claude-md-review`, started by the due check at the start of `/ticket` and `/ticket-flow`, delivered as a PR or an opt-in merge commit) and the retrospective (below) both ship.
- Bootstrap (`skills/ticket-init/SKILL.md`, `/ticket-init [--dry-run] [--force]`, agent `ticket-bootstrap`): once per project (kind `bootstrap`, due while the committed log has no entry), it seeds guidance rules `(bootstrap: <path or #PR>, ...)` and writes `<workflowDir>/bootstrap/report.md` from the repository and the merged PRs (`maint.py merged-prs`), checked by `guidance.py check --bootstrap`, delivered as a PR only (never a merge); afterwards one multi-select question applies the chosen config keys (`maint.py config-proposal --apply`). `/ticket` (new run, section 3b) and `/ticket-flow` (start) print `No project guidance yet: run /ticket-init` without guidance and without a log entry, never as a stop. The retrospective may change or remove `bootstrap` rules.
- Run record: `scripts/run_record.py write` (package `scripts/gated_dev/run_record/`), run only by the orchestrator (stage `complete` and after each PR feedback round), writes the committed `<ticketsDir>/<KEY>/run.json`; the maintenance ticket corpus counts a ticket as completed once that file reaches the base branch. Shape: `skills/ticket/references/pipeline-spec.md`.
- Telemetry (`scripts/gated_dev/telemetry/`, config key `telemetry`): off by default, no default collector. `run_record.py telemetry` (run by the orchestrator when a run is `merged`; `--dry-run` prints the body) and `maint.py telemetry` (run by both maintenance skills at their close) send one anonymous event each, at most once, over HTTPS. Only the allow-list classes `RunEvent` and `MaintEvent` decide what leaves the machine (`FIELDS` and restricted values, never a filtered copy of `run.json`); the README's Telemetry tables are kept equal to `FIELDS` by `tests/test_telemetry_docs.py`.
- Agents in `agents/`: `ticket-spec` → `spec.md`, `ticket-designer` → `design.md` (+ `design/` mockups; optional design stage between spec and plan, UI/UX only, the developer picks a concept at H8; config `design`, `models.design`), `ticket-planner` → `plan.md`, `ticket-dev-godzilla|workhorse|pawn` → commits + `dev-report.md`, `ticket-reviewer` → `review.md`, `ticket-retrospective` (only for `/ticket-retro`) → `<workflowDir>/retro/retro-<n>.md` and guidance changes, `ticket-bootstrap` (only for `/ticket-init`) → guidance rules, `<workflowDir>/bootstrap/report.md` and a config proposal, `claude-md-steward` (the CLAUDE.md review, not a ticket stage) → report + CLAUDE.md edits. Each ends with `RESULT: OK <file>` or a `NEEDS_DECISION` block; each stage agent ends its stage file with `## Guidance applied` (the ids of the guidance rules that changed what it did, or `None`).
- Retrospective (`skills/ticket-retro/SKILL.md`, `/ticket-retro [--status] [--force] [--dry-run]`): started by hand it runs the due check and opens `launch.py --maint retro` (on a plain host, with `--force`, it creates its worktree itself and runs headless, as do the retro triggers there); in its worktree it spawns `ticket-retrospective`, runs `guidance.py check --retro --corpus FILE --report PATH` (changes only the report, the log, `<workflowDir>/guidance` and `<workflowDir>/config-proposals.json`; `(manual)` rules untouched; new or changed rules `(retro-<n>: KEY, KEY)` with two corpus keys and no forbidden wording; `ForbiddenPhrases` catches obvious wording only), records, commits `docs(retro): retrospective <n>` and delivers one `--no-ff` merge commit (`Maint-Merge: retro-<n>`) or, with `retro.autoApply: false` or as a fallback, a PR. `/ticket` (9d, step 4) and `/ticket-flow` (start, `slot-free`) trigger it with `maint.py due --kind retro --fetch`; a failure is one warning, never a stop. The session runs `run_record.py outcome --key KEY` per ticket of the window (reverted, follow-up fixes, CI after the merge, for `retro.outcomeDays` days, default 14; a failure is one warning and `null`) and passes the lines as `OUTCOMES`. It also passes the table of `maint.py audit` as `AUDIT`; the report's `## Scaffolding` section lists its `no-effect` rows with a suggestion each. The run record (`run.json`) is version 2: stage runs (`stages`, from `state.stageRuns`), tokens when known and `guidance.applied`; the reader accepts 1 and 2. Reference: `references/maintenance.md`, `references/guidance.md`.
- Config proposals (package `scripts/gated_dev/proposals/`): the retrospective may propose changes to seven config keys (lists `modeRules`, `riskPaths`, `design.rules`, `design.paths`, which only grow; `devTier`, `setupCommand`, `formatCommand`) in the committed `<workflowDir>/config-proposals.json`, checked by `guidance.py check --retro` and again when read for applying. `launch.py --apply-proposals [--dry-run] [--accept ID]... [--decline ID]... [--cwd DIR]` reads it from `origin/<base>` as last fetched and writes only accepted ones to the local config; answers per clone in `<git common dir>/gated-dev/proposals/answers.json`. `/ticket` (section 2a, new runs) and `/ticket-flow` (real start) ask; an auto-approving run skips with one line; nothing is applied without an answer. Reference: `references/config.md`.
- Modes `heavy`/`medium`/`light` (decided at kickoff, raised never lowered; `--mode`; config `mode`, `modes`, `modeRules`; haiku not allowed as a session model): rules in `skills/ticket/references/modes.md`; light skips spec and review, plan approval stays a stop.
- File-based: the ticket is `docs/tickets/<KEY>/ticket.md` by default, and stages read/write files next to it. Optional Jira tracker (`tracker` in `.claude/gated-dev-simple-workflow/config.json`, behaviour in `skills/ticket/references/jira.md`): the orchestrator fetches the issue into `ticket.md` and moves it To Do → In Progress → In Review → Done using the session's own Jira tools. The stage agents stay tracker-free. Never name an MCP server or its tools in shipped files (`tests/test_no_named_mcp.py`).
- Plan approval is always a stop point; after it the run commits, pushes and opens a PR with `gh`, then watches the PR (`scripts/watch_pr.py`, background): new feedback → follow-up round (`--address-review`, dev `MODE=fix-pr`, replies marked `<!-- gated-dev -->`), merge → notification and worktree removal (branch kept). Opt-in auto-merge (`autoMerge`, `--auto-merge`; SKILL.md §9e) opens no PR: after the review (a light run is raised to medium, R5) it pushes one `--no-ff` merge commit (`Ticket-Merge: <KEY>`) to the base branch and closes the same way; conflicts (unless `autoResolveConflicts` lets the orchestrator resolve them) or a rejected push fall back to a PR on request, nothing is forced.
- Skills and the README start every script with `bash scripts/run.sh <script>` (order `GATE_INFRA_PYTHON` (sole candidate when set), `<main checkout>/.gep-sw-venv/bin/python`, `python3.14`, `python3`; each probed with `-I -B`, one older than 3.14 is skipped; without 3.14+ one line `Requires Python 3.14+, ... Fix: ...` naming `scripts/bootstrap.sh`, exit 3; `scripts/bootstrap.sh [--cwd DIR] [--force]` creates the git-ignored `.gep-sw-venv` with `uv`, and `/ticket`, `/ticket-flow` and `/launch` offer it on first use), never `python3` directly (`tests/test_run_sh.py`).
- `hooks/notify.py` via `hooks/run-python.sh` (`Notification` hook; Python >= 3.14, silent without it): desktop notification for launcher-started sessions (`TICKET_FLOW_KEY`); macOS `osascript`, Linux `notify-send`, silent elsewhere; `GATED_DEV_NOTIFY=0` disables. Tests in `tests/test_notify.py`, `tests/test_run_python.py`.
- Per-clone settings: `.claude/gated-dev-simple-workflow/config.json` in the main checkout, local and git-ignored (`TicketProject.ensure_config` and `/ticket` section 0 create it on first use, adding it to `.git/info/exclude` and moving an old `.claude/gated-dev.json` there or copying `templates/config.json`, every key with its default; keys an existing file lacks are added with their defaults on the next run, `launch.py --ensure-config` does only that; kept in sync by `test_config_template_lists_every_key_with_the_defaults`; see `skills/ticket/references/config.md`); pipeline contract in `skills/ticket/references/pipeline-spec.md`.

## Work in progress

Both plugins run on Python; the repo contains no JavaScript. Design decisions and history of each plugin (origin, binding decisions, Python port, class refactor): those of `gated-dev-simple-workflow` are in `plugins/gated-dev-simple-workflow/docs/history.md`, those of `destructive-guard` in the "Design decisions and history" section of its README; read them before changing a plugin.
## Public repo hygiene (binding)

- Never write the source project's app name, ticket keys, cloud/database project ids or branch names here. Use neutral placeholders (`my-app-dev`, `apps/web`, `PROJ-1`).
- No provider-specific packs, rules, prompt text or tests for Supabase or GCP/gcloud. Tests use fictional tools (`cloudctl`, `blobctl`, `dwh`, `dbhost`, `acmecloud`).
- Keep MCP generic: no named MCP servers in prompts, packs or tests (the workflow's Jira support included); use made-up tool names (`mcp__tracker__editIssue`, `mcp__db__execute_sql`). A test enforces this for `prompts/*.json`.

## Python style (binding)

- Write Python as classes. No modules of loose helper functions: stateless helpers go into a class (shared, in its own module, reused by every caller) as instance methods on an object built from the data they work on (for example `TicketFile(text).title`, `TicketKey(key).sort_key()`).
- Use as few `@classmethod` and `@staticmethod` as possible; prefer instance methods. Constants are class attributes.
- One class per file, everywhere (shipped code, test helpers, exceptions): the module is named after its class (`TicketFile` in `ticket_file.py`, `LaunchError` in `launch_error.py`, test helpers in the plugin's testkit such as `gd_testkit/flow_clock.py`). No nested classes; a test file holds at most one helper class. `tests/test_one_class_per_file.py` in each plugin enforces this.
- Existing module-level `main()` entry points of the scripts stay as they are.

## Test and validate

There is no build step. Before committing:

```bash
claude plugin validate .                                    # marketplace + plugin manifests
jq . .claude-plugin/marketplace.json

uv sync                                                     # once: dev tools (pytest, ruff); needs uv and Python 3.14
uv run pytest                                               # Python tests
uv run ruff check .
uv run pytest -m live_jev                                  # optional: tests against the real Jev; needs TYPESAFE_API_KEY (skips without it)
```

`destructive-guard` needs Python >= 3.14 (standard library only; tests: `uv run pytest plugins/destructive-guard`). Keep existing tests green and add tests with every behaviour change. `gated-dev-simple-workflow` needs Python >= 3.14 too (launcher, PR watcher, notification hook; tests: `uv run pytest plugins/gated-dev-simple-workflow`); tests also cover the text of its skills and agents (Markdown), for example `tests/test_retro_skill.py`.

All tests live in the plugin they test (`plugins/<name>/tests/`), each with its own `conftest.py` and helper package (`dg_testkit`, `gd_testkit`); the repo root has no other tests. The two helper packages are copies where they overlap (`isolated_env`, `fake_bin`, `pythons`, `entry_stubs`), so each plugin's tests run on their own.

The release tooling (`release/`, not a plugin and not in the catalog) keeps its tests in `release/tests/` with the helper package `rl_testkit`; `uv run pytest release` runs them.

## Adding or changing a plugin

Every plugin lives in two places that must stay in sync:

1. **Plugin directory** `plugins/<name>/` with `.claude-plugin/plugin.json` (unique `name`, `version`, `description`, `author`, `license` Apache-2.0, `keywords`).
   - Skills: `skills/<skill-name>/SKILL.md` with YAML frontmatter `name` and `description`.
   - Agents in `agents/`, hooks in `hooks/hooks.json` (reference files via `${CLAUDE_PLUGIN_ROOT}`); commands and MCP config are also allowed.
2. **Catalog entry** in `.claude-plugin/marketplace.json` under `plugins`, with `source: "./plugins/<name>"` and the same `version` and `description`.

## Versions (binding)

- Never change a semver version by hand: not in `plugin.json`, a catalog entry or `metadata.version` of `marketplace.json`, and not in code, tests, docs or PRs. The release workflow (`.github/workflows/release.yml`, `release/release.py`) sets them on `main` after each merge, with per-plugin tags `<plugin>/vX.Y.Z`. The `version-guard` CI job fails a PR that changes one.
- The level comes from the merged PR: a label `release:major`, `release:minor`, `release:patch` or `release:none` when the default is wrong; otherwise the title prefix (`feat` minor, `type!:` major, anything else patch). Only changes under `plugins/<name>/` release that plugin; `metadata.version` moves once per release.
- A new plugin brings its first version in `plugin.json` and the catalog entry; after that only the workflow changes it.
- Descriptions still change in the PR, in `plugin.json` and the catalog entry together.
- Tests compare versions with each other and check the `X.Y.Z` format, never an exact number. A new "Design decisions and history" heading names the month, not a version; existing headings keep theirs.

## Git

One commit per work package; push only when the user asks.

Never put a Claude Code session link (`https://claude.ai/code/session_...`) or the line "Generated with Claude Code" into a commit message or a PR description.
