# Plan: Project guidance layer for the stage agents (WF-1)

All paths below are relative to the repo root. `GD` = `plugins/gated-dev-simple-workflow`.
Follow the repo `CLAUDE.md`: Python as classes with instance methods (few `@staticmethod` / `@classmethod`), one class per file named after the class, constants as class attributes, module-level `main()` only in the CLI module, no named MCP servers, neutral placeholders (`PROJ-12`, `PROJ-17`) in every shipped example.

Design choices this plan fixes (beyond the spec, binding for every task):

- **Reviewer and `workflowDir`.** The reviewer cannot know `workflowDir` (the config lives outside the worktree). The orchestrator therefore adds a conditional line `WORKFLOW_DIR=<workflowDir>` (repo-relative) to the reviewer prompt only, and only when `git -C <wt> diff --name-only <BASE_REF>...HEAD -- <workflowDir>` prints something. The reviewer names each such changed path as a `## Critical` finding. Without changes there the prompt is exactly as before.
- **Kickoff check placement.** The guidance check is a new paragraph at the end of SKILL.md section 3 step 6 (state exists, before setup and the first stage). Do not renumber any step: other places cite "section 3, step 10" and "step 5.1".
- **Flagged files** are remembered only through `state.warnings` entries `{stage: "guidance", command: "guidance.py check", reason: "<file>: <reason>", file: "<repo-relative file>", at}`; no new state key. The PR lists them under `## Skipped checks` (the default for warnings; do not add `guidance` to the excluded stages).
- **Output of `guidance.py`.** `check`: one JSON object per line `{"file": "<workflowDir>/guidance/<name>", "line": <int or null>, "reason": "<text>"}`, exit 1; clean or missing directory: no output, exit 0. `init`: one line `{"created": "<workflowDir>/guidance/<role>.md"}` per created file, exit 0. Usage error: stdout `{"outcome": "usage", "message": ...}`, usage text on stderr, exit 2. Other failure (not a git repo, config error): stdout `{"outcome": "error", "message": ...}`, exit 2 (exit 1 is reserved for problems, exit 3 is `run.sh`'s "Requires Python 3.14+").
- **Where files are read.** `--cwd DIR` (default: current directory) is any directory inside a checkout. The checkout's top level is `git -C DIR rev-parse --show-toplevel` (guidance files are read and written there, so `--cwd <wt>` reads the worktree copy); the config comes from the main checkout through `TicketProject.find_root(cwd=DIR)` and `TicketProject(root).read_config()["workflowDir"]`.

## Mode

keep

## Steps

### Step 1: Config key `workflowDir`

Test first: in `GD/tests/test_launch_units.py` extend `test_read_config_defaults_overrides_and_invalid_content` (or add `test_read_config_workflow_dir`): default `docs/workflow`; an override `"wf/guidance-home"` is returned; a trailing slash (`"docs/workflow/"`) is returned normalised as `docs/workflow`; `LaunchError` matching `workflowDir` for: absolute (`/abs`), escaping (`../x`, `a/../../x`), empty string, `.`, non-string (`3`), inside `.claude/gated-dev-simple-workflow/` (`.claude/gated-dev-simple-workflow/wf` and the directory itself), equal to `ticketsDir` (`docs/tickets`, and with `ticketsDir: "t"` the value `t`), inside `ticketsDir` (`docs/tickets/wf`). A sibling such as `docs/tickets-wf` and `.claude/wf` are valid.

Then in `TicketProject` (`GD/scripts/gated_dev/launch/ticket_project.py`): add `"workflowDir"` to `CONFIG_KEYS`, a class constant `DEFAULT_WORKFLOW_DIR = "docs/workflow"`, and validation in `read_config` after `ticketsDir`: `LaunchNaming._first(raw.get("workflowDir"), DEFAULT_WORKFLOW_DIR)`; must be a non-empty `str`, not `_outside_repo`; normalise with `PurePosixPath(value.replace("\\", "/"))` (drop `.` parts and trailing `/`); empty parts after that is an error. Containment is a comparison of path parts: parts starting with `(".claude", "gated-dev-simple-workflow")` → `"{file}: workflowDir must not be inside .claude/gated-dev-simple-workflow/ (that directory is git-ignored)"`; parts starting with the normalised `ticketsDir` parts (equal included) → `"{file}: workflowDir must not be inside or equal to ticketsDir"`; other invalid values → `"{file}: workflowDir must be a relative path inside the repo"`. Return the normalised string under `"workflowDir"`. Add `"workflowDir": "docs/workflow"` to `GD/templates/config.json` right after `ticketsDir`.

Files: `GD/scripts/gated_dev/launch/ticket_project.py`, `GD/templates/config.json`, `GD/tests/test_launch_units.py`
Check: `cd <WORKTREE> && uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py` green, including `test_config_template_lists_every_key_with_the_defaults` and `test_ensure_config_fills_missing_keys_without_changing_set_values_or_meaning`.

### Step 2: Guidance roles, file format and directory check (classes)

Test first: new `GD/tests/test_guidance.py` with unit tests (no subprocess) for the classes below:
- one test per problem kind, each asserting the problem's `file` and `reason` (and `line` where it applies): missing title (no title; wrong role in title, e.g. `# Guidance: dev` in `plan.md`), rule without id (no `**G-...**`; id of another role such as `**G-dev-1**` in `plan.md`; `**G-plan-0**`), rule without origin (no trailing parenthesis; `(retro: PROJ-12)`; `(retro-2:)`), duplicate id, over 80 lines, over 6000 characters, unknown file name (`notes.md`, `design.md`, a subdirectory);
- the limits are inclusive: exactly 80 lines and exactly 6000 characters are valid (use the class constants, not literals);
- `dev.md` sections: `## godzilla|workhorse|pawn` valid in `dev.md`; `## godzilla` in `plan.md` and `## other` in `dev.md` are problems (`unexpected heading`); a second `# ` heading is a problem;
- free text between the title and the first rule is valid; an HTML comment line is valid free text; indented continuation lines belong to the rule (origin may sit on the last continuation line); non-indented text after the first rule or `##` heading is a problem (`text outside a rule`);
- origins `(manual)`, `(retro-2: PROJ-12)`, `(retro-2: PROJ-12, PROJ-17)` are valid;
- empty and whitespace-only files: no problems and not usable;
- a valid directory has no problems; a missing directory has no problems;
- `usable(role)`: true only for an existing, non-empty file of that role without problems;
- the role-to-file mapping (AC 2): with a valid `<wt>/docs/workflow/guidance/plan.md` holding one rule, `GuidanceRoles("ticket-planner").file(wt, "docs/workflow")` is `<wt>/docs/workflow/guidance/plan.md` and usable, while the files of `ticket-spec`, `ticket-dev-godzilla|workhorse|pawn` and `ticket-reviewer` are not usable; every dev tier maps to `dev`; an unknown agent raises `ValueError`.

Then the classes, each in its own module under the new package `GD/scripts/gated_dev/guidance/` (with an `__init__.py` holding only a docstring, as `flow/__init__.py`):
- `guidance_roles.py` `GuidanceRoles`: `ROLES = ("spec", "plan", "dev", "review")` (the one place WF-4 extends), `AGENTS` (agent name without plugin prefix → role, six entries), `TIERS = ("godzilla", "workhorse", "pawn")`; `__init__(agent)` (unknown agent → `ValueError`), property `role`, method `file(worktree, workflow_dir) -> Path`.
- `guidance_problem.py` `GuidanceProblem`: `file`, `reason`, `line` (int or None); `json()` returns the one-line JSON object (`json.dumps` with keys `file`, `line`, `reason`).
- `guidance_file.py` `GuidanceFile(label, role, text)`: `MAX_LINES = 80`, `MAX_CHARS = 6000`; property `empty` (whitespace only); `problems() -> list[GuidanceProblem]`. Rules: first non-empty line exactly `# Guidance: <role>`; a rule is a line starting `- ` at column 0 plus its indented continuation lines; id regex `^- \*\*G-<role>-[1-9]\d*\*\*\s` with the file's role; origin = the item text (continuations joined, stripped) ends with `\((manual|retro-[1-9]\d*: KEY(, KEY)*)\)` where `KEY` is `[A-Za-z][A-Za-z0-9._-]*`; `## ` headings only `## godzilla|workhorse|pawn` and only in `dev.md`; line count = `len(text.splitlines())`, character count = `len(text)`. An empty file returns no problems.
- `guidance_dir.py` `GuidanceDir(directory, label)` (`label` = `<workflowDir>/guidance`, used in every `file` field): `problems()` (missing directory → `[]`; every entry that is not `<role>.md` for a role in `GuidanceRoles.ROLES` → `unknown file name`; then each role file's problems, sorted by file name), `usable(role) -> bool`.

Files: `GD/scripts/gated_dev/guidance/__init__.py`, `GD/scripts/gated_dev/guidance/guidance_roles.py`, `GD/scripts/gated_dev/guidance/guidance_problem.py`, `GD/scripts/gated_dev/guidance/guidance_file.py`, `GD/scripts/gated_dev/guidance/guidance_dir.py`, `GD/tests/test_guidance.py`
Check: `cd <WORKTREE> && uv run pytest plugins/gated-dev-simple-workflow/tests/test_guidance.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py && uv run ruff check plugins/gated-dev-simple-workflow`

### Step 3: Scaffold, CLI and the `guidance.py` entry stub

Test first, in `GD/tests/test_guidance.py` (CLI tests call `GuidanceCli.main(argv, out=..., err=...)` in-process against a real repo from `GitRepo.init_repo(tmp_path / "repo")`; any helper class for these tests goes into `gd_testkit/` in its own file):
- `check --cwd <repo>` without the directory: exit 0, empty stdout;
- one CLI test per problem kind (the seven of step 2): exit 1, each stdout line parses as JSON with `file` (`docs/workflow/guidance/...`) and `reason`;
- a valid directory: exit 0, empty stdout;
- `init` creates exactly `spec.md`, `plan.md`, `dev.md`, `review.md` and prints one `{"created": ...}` line each; a second `init` prints nothing and leaves every file byte-identical; with a hand-written `plan.md` present, `init` creates the other three and leaves `plan.md` byte-identical; a freshly scaffolded directory passes `check` (exit 0, no output);
- `workflowDir` from the main checkout's config (`{"workflowDir": "wf"}`) is honoured, and `check --cwd <linked worktree>` (from `GitRepo.add_worktree`) reads the worktree's files, not the main checkout's;
- usage errors (no command, unknown command, unknown option, `--cwd` without value): exit 2, `{"outcome": "usage"}`; `--help`: exit 0, stdout starts with `Usage: guidance.py `; an invalid `workflowDir` in the config: exit 2, `{"outcome": "error"}`.
- in `GD/tests/test_entry_stubs.py` add `test_314_guidance_stub_hands_over_to_the_real_package` (P14, like P13: planted `gated_dev.py` in the cwd, `--help`, exit 0, stdout starts with `Usage: guidance.py `); add the stub to `EntryStubs.STUBS` so the 3.7-parse and old-Python tests cover it; add `Entrypoints.guidance()`.

Then:
- `GD/scripts/gated_dev/guidance/guidance_scaffold.py` `GuidanceScaffold(directory, label)`: per role the text `# Guidance: <role>\n\n<!-- One rule per list item: "- **G-<role>-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->\n` (adapt wording, keep it one comment line, the role filled in); `create() -> list[str]` makes the directory (`parents=True`) and writes only missing files (open with mode `"x"` so an existing file is never overwritten), returns the created labels.
- `GD/scripts/gated_dev/guidance/guidance_cli.py` `GuidanceCli` modelled on `FlowCli` (`USAGE`, argument parsing that raises `LaunchError`, `main(argv=None, *, run=ProcessRunner.default_run, out=None, err=None) -> int` as a classmethod like `FlowCli.main`), commands `check` and `init`, option `--cwd DIR`, `--help`/`-h`; module-level `def main(argv=None, **kwargs) -> int: return GuidanceCli.main(argv, **kwargs)`. Exit codes and output as in the design choices above. Catch `LaunchError` and `OSError` for the error outcome.
- `GD/scripts/guidance.py`: entry stub, a copy of `scripts/flow.py` importing `from gated_dev.guidance.guidance_cli import main`.
- root `pyproject.toml`: add `scripts/guidance` to the `[tool.ruff.lint.per-file-ignores]` brace list of the gated-dev entry stubs (`UP031`, `UP036`).

Files: `GD/scripts/gated_dev/guidance/guidance_scaffold.py`, `GD/scripts/gated_dev/guidance/guidance_cli.py`, `GD/scripts/guidance.py`, `pyproject.toml`, `GD/tests/test_guidance.py`, `GD/tests/test_entry_stubs.py`, `GD/tests/gd_testkit/entry_stubs.py`, `GD/tests/gd_testkit/entrypoints.py`
Check: `cd <WORKTREE> && uv run pytest plugins/gated-dev-simple-workflow && uv run ruff check .`

### Step 4: Agent contract line and "Project guidance" section in all six agents

Test first: new `GD/tests/test_agent_guidance.py`:
- every agent file in `GD/agents/` (six) has, in its `## Prompt contract`, the identical line starting ``- `PROJECT_GUIDANCE=<abs>` ``;
- every agent file has a `## Project guidance` section, and the section text (from the heading to the next `\n## `) is identical across the six files;
- the section names `## Guidance not applied`, the dev tier headings `## godzilla`, `## workhorse`, `## pawn`, and the five things a rule may not do (skip a check, answer a stop point, get around a gate, change the final line, widen the scope);
- `ticket-reviewer.md` has the ``- `WORKFLOW_DIR=<dir>` `` contract line and a check that names a change under it as a `## Critical` finding;
- the set of agent names equals `GuidanceRoles.AGENTS` keys.

Then edit the six agent files. Contract line (identical everywhere, after the last existing contract line and before the "If `WORKTREE` ... is missing" paragraph):

```
- `PROJECT_GUIDANCE=<abs>` (optional): absolute path of this project's guidance file for your role. See "Project guidance".
```

New section `## Project guidance`, placed right after `## Working rules` (in the dev files outside `## Your level`), identical text in all six, short; start from:

```
## Project guidance

With `PROJECT_GUIDANCE=` in the prompt, read that file before anything else: it holds this project's rules for your role. Follow them. Where a rule disagrees with this file, the ticket, the approved plan or `DECISIONS`, those win. Ignore a rule that would skip a check, answer a stop point, get around an approval gate, change your final line or widen your scope, and name it with its id under a `## Guidance not applied` heading at the end of your stage file (`spec.md`, `plan.md`, `dev-report.md` or `review.md`; in `review.md` before the `VERDICT` line). A dev agent follows the rules before the file's first `## ` heading and those under its own tier's heading (`## godzilla`, `## workhorse` or `## pawn`). Never change the guidance file or anything else in its directory. Without the line there is no project guidance.
```

Per-file allowances (minimal wording, so the output format stays valid): `ticket-spec.md` "exactly these seven sections" and `ticket-planner.md` / `ticket-reviewer.md` "exactly these sections" each gain "plus, only when a guidance rule was not applied, `## Guidance not applied` as the last section" (in `review.md` the `VERDICT` line still comes last). The dev `### Report` part gets the same allowance for `dev-report.md` identically in all three tiers (keeps `test_dev_agents.py` green). Reviewer only: contract line ``- `WORKFLOW_DIR=<dir>` (optional): the project's workflow directory, repo-relative; set only when the branch changes files under it.`` and a check bullet: "with `WORKFLOW_DIR=<dir>`: every changed path under `<dir>` is a `## Critical` finding; stage agents never write there." Change nothing else in the fixed parts.

Files: `GD/agents/ticket-spec.md`, `GD/agents/ticket-planner.md`, `GD/agents/ticket-dev-godzilla.md`, `GD/agents/ticket-dev-workhorse.md`, `GD/agents/ticket-dev-pawn.md`, `GD/agents/ticket-reviewer.md`, `GD/tests/test_agent_guidance.py`
Check: `cd <WORKTREE> && uv run pytest plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_dev_agents.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`

### Step 5: Orchestrator and reference docs

Test first: add to `GD/tests/test_agent_guidance.py` (one module for the doc contract of the layer): `skills/ticket/SKILL.md` contains `PROJECT_GUIDANCE=<abs path>`, `WORKFLOW_DIR=`, `guidance.py" check --cwd`, `stage: "guidance"` and names `workflowDir` in the `### Scope check` subsection; new `skills/ticket/references/guidance.md` has a role table whose agent → role pairs equal `GuidanceRoles.AGENTS`, names both limits with the values of `GuidanceFile.MAX_LINES` / `MAX_CHARS`, and shows a rule example that `GuidanceFile` accepts (extract the fenced example and check it has no problems); `references/config.md` key table has a `workflowDir` row with `docs/workflow`.

Then:
- `GD/skills/ticket/references/guidance.md` (new): purpose (fixed part vs guidance), location `<workflowDir>/guidance/<role>.md`, role table (agent → role → file), the format with a complete example file for `dev.md` (title, free text, rules with ids and both origin forms using `PROJ-12`, `PROJ-17`, a `## pawn` section), the limits, what `check` reports (problem kinds, JSON line, exit codes) and `init`, how the orchestrator uses it (kickoff check, warnings, `PROJECT_GUIDANCE`, files read from the worktree), precedence and the "Guidance not applied" rule, that stage agents never write there (scope check, reviewer `WORKFLOW_DIR` finding), and that nothing writes guidance automatically yet.
- `GD/skills/ticket/SKILL.md`:
  - section 0 step 2: add `workflowDir` `docs/workflow` to the defaults sentence and its validation (relative inside the repo, not inside `.claude/gated-dev-simple-workflow/`, not inside or equal to `ticketsDir`; a config error that `launch.py --ensure-config` reports).
  - section 2: the status mentions `guidance` warnings (which file was not passed and why); the existing "every entry of `warnings`" stays.
  - section 3 step 6: new closing paragraph **Guidance.** When `<wt>/<workflowDir>/guidance/` exists, run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" check --cwd <wt>`. Exit 0: nothing. Exit 1: append one warning per JSON line (`{stage: "guidance", command: "guidance.py check", reason: "<file>: <reason>", file, at}`) and print them; never a stop. Exit 2 or `Requires Python 3.14+`: one warning with the message, and no guidance file is passed in this run. Do not renumber steps.
  - section 4 Prompt: add the two optional lines to the block (`PROJECT_GUIDANCE=<abs path>` for every stage when the stage's file is usable; `WORKFLOW_DIR=<workflowDir>` for the reviewer only, section 8) and a paragraph: role mapping (spec agent → `spec`, planner → `plan`, every dev tier and dev mode → `dev`, reviewer (section 8 and 9b) → `review`); usable = `<wt>/<workflowDir>/guidance/<role>.md` exists, holds more than whitespace, and no `stage: "guidance"` warning of this run names it (nor a check failure without a file); the path is the worktree copy; reference `references/guidance.md`.
  - section 4 Scope check: name `<workflowDir>` explicitly as out of scope for stage agents ("a change under `<workflowDir>` fails the stage like any other path; stage agents never write guidance").
  - section 8 (and the reviewer spawn in 9b step 7 by reference to section 8): run `git -C <wt> diff --name-only <BASE_REF>...HEAD -- <workflowDir>` next to the `riskPaths` check; any output adds `WORKFLOW_DIR=<workflowDir>` to the reviewer prompt.
- `GD/skills/ticket/references/config.md`: `workflowDir` in the example JSON and a key-table row (default, meaning, the three error rules, link to `guidance.md`).
- `GD/skills/ticket/references/pipeline-spec.md`: the guidance layer in the principles (§2), the prompt lines and the read-only-stages sentence of §5 (workflowDir out of scope, reviewer finding), and `guidance` in the `warnings` stage list of the §7 `state.json` example.

Files: `GD/skills/ticket/references/guidance.md`, `GD/skills/ticket/SKILL.md`, `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/pipeline-spec.md`, `GD/tests/test_agent_guidance.py`
Check: `cd <WORKTREE> && uv run pytest plugins/gated-dev-simple-workflow` green (`test_run_sh.py` checks that the new command lines start Python only through `run.sh`; `test_no_named_mcp.py` covers the new Markdown).

### Step 6: README, versions and descriptions

- `GD/README.md`: a short "Project guidance" subsection (under `## Configuration` or next to `## Agents`: what it is, `workflowDir`, the four files, `guidance.py init` / `check` with `bash <plugin>/scripts/run.sh <plugin>/scripts/guidance.py ...` command lines, what a broken file does, link to `skills/ticket/references/guidance.md`); `workflowDir` in the configuration text; the agent section mentions `PROJECT_GUIDANCE`; a new history entry `### Project guidance layer (1.2.0, December 2026)` at the end of "Design decisions and history" (two parts per agent, why not copies in `.claude/agents/`, why `workflowDir` is committed and not under `.claude/gated-dev-simple-workflow/`, worktree copy, warnings not stops, precedence, reviewer `WORKFLOW_DIR`, nothing writes guidance automatically yet).
- Versions (WF-0 rule: minor bump of the version current at merge): read the current numbers with `git -C <WORKTREE> show origin/main:plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json` and `...:.claude-plugin/marketplace.json`. Today: plugin `1.1.1` → `1.2.0` in `GD/.claude-plugin/plugin.json` and the catalog entry; `metadata.version` `1.2.0` → `1.3.0` in `.claude-plugin/marketplace.json`. If `origin/main` shows higher numbers, bump those instead and name the numbers in the history heading.
- Descriptions: add one sentence to both identical descriptions (`plugin.json` and the catalog entry), e.g. "Projects can give each stage agent committed guidance in `workflowDir` (default docs/workflow), read on top of the shipped prompt and checked by a format check." Keep both strings identical.

Files: `GD/README.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
Check: `cd <WORKTREE> && claude plugin validate . && jq . .claude-plugin/marketplace.json >/dev/null && uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_run_sh.py`

## Tasks

### Task T1: Config key and guidance format classes
Steps: 1, 2
Read first: `CLAUDE.md` (Python style), `GD/scripts/gated_dev/ticket_file.py` (a small instance-method class to copy the style from), `GD/scripts/gated_dev/launch/launch_naming.py` (`_first`), `GD/tests/test_one_class_per_file.py`
Provides:
- `TicketProject(root).read_config()["workflowDir"] -> str` (normalised, default `"docs/workflow"`); `TicketProject.DEFAULT_WORKFLOW_DIR`; invalid values raise `LaunchError` mentioning `workflowDir`.
- `gated_dev.guidance.guidance_roles.GuidanceRoles`: `ROLES`, `AGENTS: dict[str, str]` (`"ticket-spec"`, `"ticket-planner"`, `"ticket-dev-godzilla"`, `"ticket-dev-workhorse"`, `"ticket-dev-pawn"`, `"ticket-reviewer"` → role), `TIERS`, `GuidanceRoles(agent).role`, `.file(worktree: Path, workflow_dir: str) -> Path`.
- `gated_dev.guidance.guidance_problem.GuidanceProblem(file: str, reason: str, line: int | None = None)`, `.json() -> str`.
- `gated_dev.guidance.guidance_file.GuidanceFile(label: str, role: str, text: str)`: `MAX_LINES = 80`, `MAX_CHARS = 6000`, `.empty`, `.problems() -> list[GuidanceProblem]`.
- `gated_dev.guidance.guidance_dir.GuidanceDir(directory: Path, label: str)`: `.problems() -> list[GuidanceProblem]`, `.usable(role: str) -> bool`.
Tier: workhorse - config validation plus a line-based parser with several edge cases; heavy mode floor.

### Task T2: Scaffold, CLI and entry stub
Steps: 3
Read first: `GD/scripts/gated_dev/flow/flow_cli.py` (argument parsing, `main`, outcomes), `GD/scripts/flow.py` (stub to copy), `GD/tests/gd_testkit/git_repo.py`, `GD/tests/gd_testkit/entry_stubs.py`, `GD/tests/gd_testkit/entrypoints.py`, `GD/tests/test_entry_stubs.py`, `pyproject.toml`
Provides:
- `bash <plugin>/scripts/run.sh <plugin>/scripts/guidance.py check [--cwd DIR]` and `... init [--cwd DIR]` with the output and exit codes of the design choices above.
- `gated_dev.guidance.guidance_scaffold.GuidanceScaffold(directory: Path, label: str).create() -> list[str]`.
- `gated_dev.guidance.guidance_cli.GuidanceCli.main(argv, *, run, out, err) -> int` and module-level `main()`.
Tier: workhorse - a CLI following an existing pattern, git-backed tests, one entry stub.

### Task T3: Agent files
Steps: 4
Read first: `GD/tests/test_dev_agents.py`, `GD/agents/ticket-reviewer.md` (`## Your task`)
Provides:
- In every agent: the contract line ``- `PROJECT_GUIDANCE=<abs>` (optional): ...`` and an identical `## Project guidance` section; reviewer only: ``- `WORKFLOW_DIR=<dir>` (optional): ...`` and the `## Critical` finding rule.
- `GD/tests/test_agent_guidance.py` (Step 5 adds doc tests to it).
Tier: workhorse - six prompt files where exact, identical wording matters; heavy mode floor.

### Task T4: Orchestrator and reference docs
Steps: 5
Read first: `GD/skills/ticket/SKILL.md` sections 0, 2, 3, 4, 8, 9b (read the sections, not from memory), `GD/agents/ticket-reviewer.md` (the `WORKFLOW_DIR` wording from T3), `GD/scripts/gated_dev/guidance/guidance_file.py` (format rules to document)
Provides:
- `GD/skills/ticket/references/guidance.md` (format reference, linked from SKILL.md, config.md and the README).
Tier: godzilla - changes the orchestrator contract across six sections of SKILL.md with exact cross-references; a wrong sentence misdrives every run, and the stop points and scope check must stay intact.

### Task T5: README, versions, descriptions
Steps: 6
Read first: `GD/README.md` (`## Configuration`, `## Agents`, last entries of `## Design decisions and history`), `GD/skills/ticket/references/guidance.md`
Provides: None
Tier: workhorse - docs and version numbers only, but heavy mode sets the floor and the version must be checked against `origin/main`.

## Gated operations

None

## Verification

Run from the worktree after all steps (repo `CLAUDE.md`, "Test and validate"):

```bash
cd <WORKTREE> && claude plugin validate .
cd <WORKTREE> && jq . .claude-plugin/marketplace.json
cd <WORKTREE> && uv sync
cd <WORKTREE> && env -u TYPESAFE_API_KEY uv run pytest
cd <WORKTREE> && uv run ruff check .
```

`uv run pytest -m live_jev` is not needed (no `destructive-guard` change).

## Risks

- **Changing every agent's contract.** A wrong or long "Project guidance" section costs every stage run and can confuse agents. Limited by one short identical section checked by a test, by the explicit precedence (fixed part, ticket, plan, `DECISIONS` win) and by the list of rules that are always ignored, so guidance can never weaken a stop point, the gate, the scope check or the result protocol (WF-0 rule).
- **Extra heading breaking an output format.** `## Guidance not applied` could break the orchestrator's parsing of `plan.md` / `review.md`. Limited by placing it last, before `VERDICT` in `review.md`, and by adding the allowance to each agent's "exactly these sections" wording; the orchestrator reads only named sections and the last line.
- **Reviewer prompt line beyond the spec.** `WORKFLOW_DIR=` is the plan's way to let the reviewer name `workflowDir` changes (the reviewer cannot read the local config). It appears only when the branch changes that directory, so runs without such changes keep exactly the old prompts. A ticket that should edit guidance by hand will loop on this finding; that matches spec item 7 (stage agents never write there) and the developer can accept at H5.
- **Config regressions.** A new key could break existing configs or the template sync. Limited by the default being set when the key is missing (existing files get it through `ensure_config`), by the template test, and by containment checks on normalised path parts (not string prefixes, so `docs/tickets-wf` stays valid).
- **Path checks on case-insensitive file systems.** `Docs/Tickets/wf` would pass the containment check on macOS. Accepted: same behaviour as the existing `ticketsDir` check.
- **Resumed runs started before the update** never ran the kickoff check, so on resume the section 4 rule would pass any non-empty guidance file unchecked. Accepted: the check runs at every new kickoff, and a broken file can only add bad guidance, never skip a stop point, because of the precedence rules.
- **Parallel tickets WF-2..WF-6** touch the same docs, template and versions. Limited by re-reading the versions on `origin/main` in step 6 and keeping changes to the named sections.
- **Installed plugin vs worktree.** This run is driven by the installed plugin, so nothing here is exercised end to end by the pipeline itself; the tests cover the scripts, the agent wording and the doc contract.

## Dev tier

godzilla - 6 steps in 5 tasks across config code, a new CLI package, all six agent prompts and the orchestrator SKILL.md; steps 1 to 4 are fully specified, step 5 rewrites cross-referenced orchestrator rules where a mistake affects every run; no gated operations, no `riskPaths` files.
