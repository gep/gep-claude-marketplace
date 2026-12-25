# Plan: PF-1 Preflight checks for /ticket-flow

Paths are relative to the repo root; `GD` = `plugins/gated-dev-simple-workflow`.

Shape of the solution: a config class checks `flow.preflight`; a new command `flow.py preflight` prints the list of checks, and with `--result` records what the driver saw. The CLI never runs a check. `skills/ticket-flow/SKILL.md` tells the driver to run each command in its own Bash call, to record, and to stop on a failure.

## Mode

keep

## Steps

### Step 1: Config `flow.preflight`

Tests first, in `GD/tests/test_launch_units.py`:

- `FLOW_DEFAULTS` of the test gets `"preflight": {"mode": "checks", "timeoutSeconds": 30, "checks": []}`.
- `test_read_config_flow_defaults_and_overrides`: a config without `flow`, and one with `"flow": null`, now read as `FLOW_DEFAULTS` (today: `None`; with the new template entry this is the only way a template config and an empty config read the same). The override case gets a full `preflight` with one check that has a `fix`. Add: `preflight: null`, and each sub-key `null`, read as the default; a check without `fix` reads with `"fix": None`.
- `test_config_template_lists_every_key_with_the_defaults`: add `assert template["flow"] == {"preflight": PreflightConfig.DEFAULTS}`.
- `test_ensure_config_fills_missing_keys_without_changing_set_values_or_meaning` stays as it is and must pass: a file with `"flow": {"max": 2}` keeps exactly that. Add a case that `"flow": null` stays `null`, and one that a file without `flow` gets the template's value.
- `test_read_config_flow_invalid`: add the rejected inputs below; every message names the key.

Rejected inputs (each one a test case):

| Input under `flow.preflight` | Key in the message |
| --- | --- |
| `"checks"` (a string), `[]` | `flow.preflight` |
| `{"nope": 1}` | `nope` |
| `mode`: `"on"`, `"Full"`, `true` | `flow.preflight.mode` |
| `timeoutSeconds`: `0`, `601`, `30.5`, `true`, `"30"` | `flow.preflight.timeoutSeconds` |
| `checks`: `{}`, `["cloudctl auth status"]` | `flow.preflight.checks` |
| a check with an unknown key (`{"name": "a", "command": "b", "run": "c"}`) | `run` |
| a check without `name`, without `command`, with either `""`, `"  "` or `5` | `.name` / `.command` |
| `command`: `"a\nb"`, `"a\r\nb"`, `"a\n"`, `"a\u2028b"`, `"a\u200bb"` (zero-width space) | `.command` |
| `name`: `"a\nb"`, `"fetch origin"`, `"Fetch Origin "`, `"fetch\u200b origin"`, two checks `"cloud"` and `"Cloud "` | `.name` |
| `fix`: `5`, `["x"]` | `.fix` |

Implementation:

- New `GD/scripts/gated_dev/launch/preflight_config.py`, class `PreflightConfig(raw, file)` with `checked()`, in the manner of `pr_conflict_config.py`. Class attributes: `DEFAULTS`, `MODES = ("off", "checks", "full")`, `BUILT_IN = ("GitHub CLI login", "fetch origin", "push access to origin")`. `checked()` returns fresh objects (never the class-level list).
- "Single line": a non-blank string whose characters are all printable (`str.isprintable()`, a tab allowed). This rejects every line separator and also control and zero-width characters. Uniqueness and the built-in comparison ignore case and surrounding spaces.
- What the check does not read, and what then happens: the content of `command` is not parsed, so it may be anything the developer writes; it goes to the Bash tool unchanged, where the gate and the permission rules see it. The content of `fix` is not read either (only its type); it is shown and never run, so a multi-line `fix` is allowed.
- `ticket_project.py`: `preflight` in `FLOW_KEYS`; `_read_flow` treats `raw is None` as `{}`, returns a `dict` always, and sets `flow["preflight"] = PreflightConfig(raw.get("preflight"), file).checked()`. Update its docstring.
- `_add_missing_keys`: leave the template's `flow` out when the file already has the key `flow` (any value), so an existing `flow` is not rewritten; a one-line comment says a missing sub-key reads as its default.
- `GD/templates/config.json`: `"flow": { "preflight": { "mode": "checks", "timeoutSeconds": 30, "checks": [] } }`.

Files: `GD/scripts/gated_dev/launch/preflight_config.py`, `GD/scripts/gated_dev/launch/ticket_project.py`, `GD/templates/config.json`, `GD/tests/test_launch_units.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_maint_config.py plugins/gated-dev-simple-workflow/tests/test_tracker_config.py plugins/gated-dev-simple-workflow/tests/test_config_proposal.py plugins/gated-dev-simple-workflow/tests/test_proposals_apply.py plugins/gated-dev-simple-workflow/tests/test_proposals_cli.py plugins/gated-dev-simple-workflow/tests/test_telemetry_config.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes (these are the tests that read the template or a filled config).

### Step 2: Flow state `preflight.checks`

Tests first, in `GD/tests/test_flow_units.py`:

- extend `test_round_trip` with recorded checks;
- a file without `preflight` loads with an empty list (extend `test_a_state_file_without_the_new_fields_loads`);
- an invalid value raises `FlowError`: `[]`, `null`, `{"checks": {}}`, `{"checks": ["x"]}`;
- a second recording replaces the first one.

Implementation in `flow_state.py` (version stays 1):

- attribute `preflight: list[dict]`, empty by default; in the file `"preflight": {"checks": [...]}`; `load` and `to_dict` handle it; class docstring updated.
- `record_preflight(results: Sequence[tuple[str, int | None]]) -> None` replaces the list with `{"name", "ok", "exitCode", "at"}` per result. `ok` is `exit code == 0`; `None` (timed out or denied) is `ok: false`. Nothing else is stored.

Files: `GD/scripts/gated_dev/flow/flow_state.py`, `GD/tests/test_flow_units.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_units.py` passes.

### Step 3: `flow.py preflight` and the results in `status`

Tests first, in a new `GD/tests/test_flow_preflight.py` (with `FileFlowRepo`; its origin is `git@example.com:acme/web.git`, base `main`):

- With `{}`, `{"flow": null}` and `{"flow": {"max": 2}}` the list is exactly the three built-in checks with the commands below; declared checks follow in config order with their `fix`. With `baseBranch` set, the fetch names it.
- `mode: "off"` gives an empty list and does not read `origin`; `mode: "full"` gives the same checks as `checks`.
- Listing creates no flow state file. For an `origin` that names no repository (`FileFlowRepo(..., origin=False)`) the command exits 1 with an `error` line that names `flow.preflight.mode`; with `mode: "off"` it exits 0.
- Recording: `0`, a non-zero code, `timeout` and `denied` give the stored entries and the `failed` list with the reasons `exit code <n>`, `timed out after <timeoutSeconds>s` (use a non-default timeout) and `denied`. The state file holds only the four keys for each check. It also creates the state file of a flow that has none.
- Refused with exit 1 and nothing written: a missing check, an unknown name, a name given twice, an outcome that is not one of the four forms (`256 a`, `-1 a`, `ok a`, `timeout` without a name, a non-ASCII digit).
- `status` carries `"preflight": {"checks": [...]}` after a recording and `{"checks": []}` without one. `launch`, `skip`, `pass` and `retry` keep the stored results.
- Nothing is executed (acceptance criterion 6): a real repository (`GitRepo.init_repo`, then `git remote add origin git@github.com:acme/web.git`), `ProcessRunner.default_run`, a declared `command` and a `fix` that each `touch` a marker file in `tmp_path`; after listing, recording a failure and `status` neither marker exists. Also assert with `FileFlowRepo.calls` that listing made no `fetch`.
- In `GD/tests/test_flow_wait.py`, add to the usage-error cases: `preflight` with a ticket key, `preflight --max 2`, `status --result x`.

New `GD/scripts/gated_dev/flow/preflight_checks.py`, class `PreflightChecks(project, config)`; `list()` returns the entries `{"name", "command", "fix"}`:

| Name | Command | `fix` |
| --- | --- | --- |
| `GitHub CLI login` | `gh auth status --hostname <host>` | `gh auth login --hostname <host>` |
| `fetch origin` | `GIT_TERMINAL_PROMPT=0 git fetch origin <base>` | none |
| `push access to origin` | `gh api --hostname <host> repos/<owner>/<repo> --jq 'if .permissions.push then "push access" else error("no push access") end'` | none |

- `<host>` and `<owner>/<repo>` come from `OriginRepo` (its pattern allows only `[A-Za-z0-9._-]`), `<base>` from `project.resolve_base(ticket={}, config=config)` (always a safe ref), so no value needs shell quoting.
- `.permissions.push` is true exactly for write, maintain and admin. I ran the query with `gh` 2.17: exit 0 on a repository with push access, exit 1 with `error: no push access` on one without. So every check passes on exit code 0, with nothing for the driver to interpret.
- When `OriginRepo` raises, raise `FlowError` with its message plus `; the built-in preflight checks need it ("flow": {"preflight": {"mode": "off"}} turns them off)`.

New `GD/scripts/gated_dev/flow/preflight_results.py`, class `PreflightResults(checks, raw, timeout_seconds)`: parses each `--result` value `<outcome> <name>`, where `<outcome>` is an exit code (ASCII digits, 0 to 255), `timeout` or `denied` and `<name>` is everything after the first space. The names must be exactly those of the list, each once; otherwise `FlowError` ending in `list the checks again`. It gives the pairs for `record_preflight` in list order, and `failed`: `{"name", "command", "fix", "reason"}`.

`flow_cli.py`: `preflight` in `COMMANDS`; `--result` in `VALUE_OPTIONS` (repeatable like `--candidate`); `ALLOWED["preflight"] = {"parent", "results", "cwd"}`; module docstring and `USAGE`. `parse_args` does not check the format of a result (that is the job of `PreflightResults`, exit 1). Output lines:

- without `--result`: `{"command": "preflight", "parent", "mode", "timeoutSeconds", "checks": [{"name", "command", "fix"}]}`; writes no flow state.
- with `--result`: records inside `state.transaction()`, then `{"command": "preflight", "parent", "ok", "checks": [<stored entries>], "failed": [...]}`; exit 0 also when a check failed.

`GD/tests/test_flow_skill.py::test_the_docs_name_flow_commands` and `::test_the_skill_documents_every_command` compare `COMMANDS` with the docs, so they fail until step 4. Say so in the commit message body.

Files: `GD/scripts/gated_dev/flow/preflight_checks.py`, `GD/scripts/gated_dev/flow/preflight_results.py`, `GD/scripts/gated_dev/flow/flow_cli.py`, `GD/tests/test_flow_preflight.py`, `GD/tests/test_flow_wait.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_preflight.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_flow_files.py plugins/gated-dev-simple-workflow/tests/test_github_flow.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes.

### Step 4: The driver skill

Tests first, in a new `GD/tests/test_preflight_skill.py`, one test for each point below (acceptance criteria 5 to 9). Read the paragraphs with a small local `_section` / `_step` function, as `test_ticket_init_triggers.py` does.

Changes in `GD/skills/ticket-flow/SKILL.md`. Keep all section and step numbers: other tests and the text refer to them.

1. **New `## 7. Preflight checks`** at the end, the one place that defines a pass:
   - List: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" preflight --parent 'PARENT'`. An empty `checks` (`mode: "off"`): no pass, nothing recorded. An `error` line: show the message, launch nothing and end the flow's session as for `Stop the flow` (in an unattended flow with the notification).
   - Run every check in list order, also after a failure, each as its own Bash call: `cd <root> && <command>`, the command verbatim, the call's `timeout` set to `timeoutSeconds` × 1000 ms. Never put a check in a script, a wrapper or one shell string with another check. A command that the tool moves to the background at the timeout counts as timed out; stop that background task.
   - Exit code 0 passes. A denied call is failed as `denied`, never rephrased, and run again only on **Check again**.
   - Record: the same command with one `--result '<outcome> <name>'` per check (`<outcome>`: the exit code, `timeout` or `denied`; single-quoted, see "Quoting"). Print `Preflight: <n> checks passed` or go on to the stop with `failed` of the output line.
   - The stop: one `AskUserQuestion` for all failed checks, each with name, command, the last 10 lines of its output (or `timed out after <n>s`, or `denied`) and `fix`. Options in this order: **Check again (recommended)** · **Launch anyway** · **Stop the flow**. `autoApprovePlan` does not answer it. A dismissed question counts as `Stop the flow`.
   - `Check again`: the whole list again, recorded again; a remaining failure asks again, a clean pass goes on (before a launch: launches).
   - `Launch anyway`: goes on; the `--reason` of that launch ends with `; launched with failed checks: <names>`. Picked at the start, it also covers the first launch after it when that pass fails no other check; the reason then names the checks that failed in that pass (nothing is added when all passed). Later launches ask again.
   - `Stop the flow`: launches nothing more (no maintenance session either), starts no wait, leaves running sessions alone, prints the report and that `/ticket-flow PARENT` continues.
   - `fix` is text for the developer: shown, never run. The driver never logs in and never asks for, reads or stores a credential.
   - With `--dry-run`: one pass at the start, reported; no question, no notification, no `--result` call.
2. **Rules.** Authorisation: add running the preflight checks (the commands `flow.py preflight` lists, as listed; section 7). Commands line: add `preflight`. "Quoting": add the check names.
3. **Section 1.** Step 5, right after the paragraph of the status call and before "CLAUDE.md review check": a paragraph `**Preflight pass (start).**` that runs section 7, not with `--status`, `--skip` or `--retry` (they ended in step 4). The `--dry-run` paragraph: the one pass at the start is reported only, and the pick shows its launch plan without another pass.
4. **Section 2 step 4.** After the mode decision and immediately before the launch command: run section 7 before every launch, so once for each slot filled, launches after a wake-up included. A pass that does not end in "go on" launches nothing.
5. **Section 4.** New stop point: a failed preflight check (sections 1, 2 and 7).
6. **Section 5.** After the table: the stored results of `preflight.checks` (name, ok or failed, exit code or `-`, time), or `Preflight: no result yet`. `--status` runs no check.
7. **Section 6.** Notify also on a failed check before a launch in a flow that was waiting unattended (the pass follows a wake-up of section 3), before the question is asked; line `preflight failed before <KEY>: <names>`. Not for the pass at the start.

Watch out: `test_the_skill_passes_the_mode_on_launch` requires `--mode` on every line of the skill that contains `flow.py launch` or `flow.py" launch`. In the new text say "the launch" instead of naming the command.

Files: `GD/skills/ticket-flow/SKILL.md`, `GD/tests/test_preflight_skill.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_preflight_skill.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py plugins/gated-dev-simple-workflow/tests/test_flow_watch_docs.py plugins/gated-dev-simple-workflow/tests/test_github_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_triggers.py plugins/gated-dev-simple-workflow/tests/test_retro_skill.py plugins/gated-dev-simple-workflow/tests/test_proposals_skill.py plugins/gated-dev-simple-workflow/tests/test_ticket_init_triggers.py plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py plugins/gated-dev-simple-workflow/tests/test_first_use_python.py` passes (all tests that read this skill).

### Step 5: References, README, history, CLAUDE.md

Tests first, in a new `GD/tests/test_preflight_docs.py`: `config.md` section "Flow" has a row for `preflight` and describes its three sub-keys, defaults and limits; `flow.md` has a section "Preflight checks" with the three built-in names and `flow.py preflight`, and `preflight` in the state example; the README names `flow.preflight`, the three built-in checks, `--status` and that `fix` is never run; `history.md` has the new entry.

- `GD/skills/ticket/references/config.md`: `preflight` in the example and the table of "Flow"; below it a table of `mode`, `timeoutSeconds`, `checks` (`full` behaves as `checks` for now), an example with `cloudctl auth status`, and the notes: `fix` is only shown; the plugin does not judge a declared command, so write read-only ones; a command must not ask for input; for unattended launches allow the commands in your own permission settings. Correct the paragraph "New options": sub-keys of `flow` are still not added to an existing `flow`, but a missing one reads as its default, so the built-in checks run without a change to the file.
- `GD/skills/ticket/references/flow.md`: section `## Preflight checks` between "Slots" and "Flow state" (list, when they run, what is recorded, the stop in short, pointing to the skill's section 7); `preflight` in the state JSON and as a bullet (`exitCode` is `null` for a timeout or a denied call; no output is stored); "A file of an older version" also names it; the notification paragraph; under "Known limits": push access is the GitHub permission of the `gh` account and does not prove that the git credential or a branch rule allows the push.
- `GD/README.md`: a paragraph `**Preflight checks.**` in "Running a whole parent"; a node for the checks before `launch.py` in the `/ticket-flow` diagram; one short paragraph in "Configuration" with a link to `config.md#flow`.
- `GD/docs/history.md`: `### Preflight checks (December 2026)` with the decisions: the session runs the commands so that the gate and the permission rules see them; push access is read from GitHub instead of `git push --dry-run`; the CLI stores no output; no login by the plugin.
- `CLAUDE.md`: extend the `skills/ticket-flow/SKILL.md` bullet by one sentence on `flow.preflight` and `flow.py preflight`.

Do not touch any version or the plugin description.

Files: `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/flow.md`, `GD/README.md`, `GD/docs/history.md`, `CLAUDE.md`, `GD/tests/test_preflight_docs.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_preflight_docs.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py plugins/gated-dev-simple-workflow/tests/test_flow_watch_docs.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py plugins/gated-dev-simple-workflow/tests/test_github_docs.py` passes.

## Tasks

### Task T1: Config `flow.preflight`

Steps: 1
Read first: `GD/scripts/gated_dev/launch/pr_conflict_config.py` (pattern), `GD/scripts/gated_dev/launch/config_fill.py`
Provides: `gated_dev.launch.preflight_config.PreflightConfig` with `DEFAULTS`, `MODES`, `BUILT_IN` and `checked() -> dict`; `TicketProject.read_config()["flow"]` is always a dict, and its `["preflight"]` is `{"mode": str, "timeoutSeconds": int, "checks": [{"name": str, "command": str, "fix": str | None}]}`.
Tier: workhorse - one step, spelled out, but it changes what every reader of `flow` gets.

### Task T2: Flow state and `flow.py preflight`

Steps: 2, 3
Read first: `GD/scripts/gated_dev/origin_repo.py`, `GD/tests/gd_testkit/file_flow_repo.py`, `GD/tests/gd_testkit/git_repo.py`
Provides: `flow.py preflight --parent P` prints `{"command", "parent", "mode", "timeoutSeconds", "checks": [{"name", "command", "fix"}]}`; `flow.py preflight --parent P --result '<exit code|timeout|denied> <name>'...` (all checks, each once) prints `{"command", "parent", "ok", "checks": [{"name", "ok", "exitCode", "at"}], "failed": [{"name", "command", "fix", "reason"}]}` and stores `preflight.checks`; the `status` line has `"preflight": {"checks": [...]}`; errors are `{"outcome": "error", "message"}` with exit 1.
Tier: workhorse - two steps with fixed contracts and existing patterns; no concurrency beyond the lock already used.

### Task T3: Driver skill and documentation

Steps: 4, 5
Read first: `GD/tests/test_ticket_init_triggers.py` (pattern for skill text tests), `docs/tickets/PF-1/spec.md`
Provides: None
Tier: workhorse - long prose with exact behaviour, pinned by many text tests.

## Gated operations

None

## Verification

```bash
env -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
claude plugin validate .
jq . .claude-plugin/marketplace.json
git diff origin/main -- plugins/*/.claude-plugin/plugin.json .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'
```

- On the unchanged branch the tests of this plugin alone took 13 minutes (3823 passed), longer than a foreground call may run: start `pytest` in the background and wait for it.
- The last command must print nothing (checked on the unchanged branch: it prints nothing, exit 1).

## Risks

- **`config["flow"]` is no longer `None`.** All readers (`flow_cli.py` only) use `or {}` or a type check, and the defaults are the same values as `FlowCli.DEFAULTS`. The tests of step 1 and `test_flow_wait.py` cover it.
- **Existing configs.** With an object under `flow` in the template, `ConfigFill` would add `flow.preflight` to files that have a `flow` object. Step 1 prevents that, as the spec asks; an existing test pins it.
- **Stricter than the spec's wording.** Control and zero-width characters in `name` and `command` are rejected as well, and names are compared without regard to case. A developer could otherwise not see what is run, or could hide a built-in name. It affects no normal command.
- **More questions for unattended flows.** The new commands may raise a permission or gate prompt at each launch. `config.md` says how to allow them; `mode: "off"` turns the checks off. The `GIT_TERMINAL_PROMPT=0` prefix may need its own permission rule.
- **A repository whose `origin` names no `<owner>/<repo>`** now gets an error at the flow start instead of a pick. Such a flow could not open a PR anyway; the message names `mode: "off"`.
- **The first recording creates the flow state** before anything is launched, so `flow.max` is stored then instead of at the first launch, and `--status` no longer says "never started". `--max` still changes it.
- **The timeout and the stop are instructions to the session, not code.** Tests check the recording and that the skill states the rules.
- **Skill text is pinned by about ten test files.** Section and step numbers stay, and step 4 lists all of these tests.

## Dev tier

workhorse - 5 steps in 3 tasks, contracts and texts laid down here, no migration or security change; about 17 files, most of them tests and docs.

## Guidance applied

- G-plan-2
- G-plan-3
- G-plan-4
