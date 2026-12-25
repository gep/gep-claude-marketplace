# Dev report: PF-1

## Task T1

### Steps

- Step 1 (config `flow.preflight`): `4cb3e41`. Check of the step: 926 tests passed, `uv run ruff check .` clean. After that run one docstring was reworded; `test_launch_units.py` and `test_one_class_per_file.py` passed again (509).

The plan's `## Verification` was not run: it follows the last task.

### Deviations from the plan

None.

### Notes for later tasks

- "Single line" is implemented as the plan defines it (`str.isprintable()`, a tab allowed). That rejects line separators, control characters and format characters such as U+200B, but not every invisible character (U+034F and U+3164 count as printable). Docs should not say that every zero-width character is rejected.
- Sentences that step 1 made untrue or imprecise:
  - `skills/ticket/references/config.md`, "New options": "Sub-keys of `tracker` and `flow` are not added: both are off or unset by default" (step 5 corrects it); the "Keys" table gives `none` as the default of `flow`.
  - `skills/ticket-flow/SKILL.md` section 1 step 1 ("adds keys an existing file lacks with their defaults"), `skills/ticket-init/SKILL.md` ("adds the keys it lacks with their defaults") and `CLAUDE.md` ("keys an existing file lacks are added with their defaults") do not hold for sub-keys of an existing `flow`. The same was already so for sub-keys of `tracker`. `skills/ticket-init/SKILL.md` is in no step's file list.

## Guidance applied

- G-dev-1

## Task T2

### Steps

- Step 2 (flow state `preflight.checks`): `c6e6fcd`. Check of the step: `test_flow_units.py`, 69 tests passed.
- Step 3 (`flow.py preflight`, results in `status`): `3d97366`. Check of the step, run together with `test_flow_units.py`: 301 tests passed, `uv run ruff check .` clean. `test_flow_skill.py::test_the_docs_name_flow_commands` and `::test_the_skill_documents_every_command` fail until step 4, as the plan expects.

The plan's `## Verification` was not run: it follows the last task.

### Deviations from the plan

None. One reading of step 3: the error for an `origin` that names no repository has the plan's literal wording, which names the key as `"flow": {"preflight": {"mode": "off"}}` and not as `flow.preflight.mode`; the test asserts that wording.

### Notes for later tasks

- With `mode: "off"` the listing is empty and a `--result` call is refused. Results recorded before the mode was set to `off` stay in the flow state, so `status` still shows them.
- `mode: "off"` turns off the declared checks too, not only the built-in ones; the error text above says "them" after naming the built-in checks.
- A `--result` value is `<outcome> <name>` with exactly one space after the outcome; the name is the listed one, character for character (it may hold spaces, tabs or a single quote, so the skill's quoting rule applies).
- A refused `--result` call exits 1 with `{"outcome": "error", "message"}` and stores nothing; a mismatch of the names ends in `list the checks again`.
- Like `status`, the listing call runs `ensure_config`, so it can create or fill the config file.

## Guidance applied

None

## Steps done

- Step 1 (config `flow.preflight`): `4cb3e41`
- Step 2 (flow state `preflight.checks`): `c6e6fcd`
- Step 3 (`flow.py preflight`, results in `status`): `3d97366`
- Step 4 (driver skill): `9331f19`. Check of the step: 295 passed, `uv run ruff check .` clean.
- Step 5 (references, README, history, CLAUDE.md): `5a30bca`. Check of the step: 121 passed, `uv run ruff check .` clean.

## Verification

- `env -u TYPESAFE_API_KEY uv run pytest`: 4780 passed, 1 skipped, 64 deselected (17 min 30 s). Two sentences (`config.md`, plugin README) were narrowed and the step 5 commit amended while this run was going; the documentation tests were run again afterwards: 490 passed.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main -- plugins/*/.claude-plugin/plugin.json .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'`: prints nothing.

The skill is instructions to a session: its tests check the text. No live `/ticket-flow` run was made.

## Deviations from the plan

None in approach or files. Choices made where the plan was silent or two of its rules met:

- "A denied call is run again only on Check again" and "run every check before every launch": the skill says a later pass of the same session counts a denied check as `denied` without running it.
- A record call refused with `list the checks again` starts the pass again once; any other `error` line ends as Stop the flow.
- Sentences added in planned files beyond the plan's list: the authorisation rule says a declared check runs as written and is not judged; `/ticket-flow` section 1 step 1, the config bullet of `CLAUDE.md` and the README's "Configuration" say that sub-keys of an existing `flow` or `tracker` are not added; the README also names the notification.

Sentences kept that are not fully true:

- `skills/ticket-init/SKILL.md` ("adds the keys it lacks with their defaults") does not hold for sub-keys of an existing `flow` or `tracker`. The file is in no step's list.

## Guidance applied

- G-dev-1

## PR feedback round 1

### Items

- 8072022606 (run the preflight checks in a dedicated subagent): `50ddf60`.
  - New agent `agents/preflight-checker.md` (tools `Bash`, `TaskStop`). It gets the main checkout, the timeout and the checks (name and command, no `fix`), runs each command as its own Bash call and returns one `CHECK <outcome> <name>` line per check, with the last output lines of a failed one, then `RESULT: OK <count>`.
  - `skills/ticket-flow/SKILL.md` section 7: the driver starts one agent per pass, runs no check itself, checks the result, starts the agent once more on an unusable one, then ends the pass as an error. A denied Agent call is not made again. Listing, recording, the question, the notification and the memory of denied checks stay with the driver.
  - New config key `models.preflightChecks` (default `haiku`) in the model defaults, the template and `config.md`.
  - `flow.md`, `config.md`, the README (diagram and agent table), `docs/history.md`, `CLAUDE.md` and one docstring updated; no version change; the CLI behaves as before.

This changes the approach of the approved plan and the spec ("the driver runs each command as its own Bash call"), at the request of the PR comment. No entry in `decisions.md` records that change. The comment asks for a separate dedicated subagent; the agent's name and tools, the new config key and its `haiku` default come from the item's `Plan`.

### Verification

- `env -u TYPESAFE_API_KEY uv run pytest`: 4794 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main -- plugins/*/.claude-plugin/plugin.json .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'`: prints nothing.

The agent and the skill are instructions to a session: their tests check the text. No live `/ticket-flow` run was made, so the agent has not been exercised.

Sentences kept that are no longer true: `spec.md`, `plan.md` and the task sections above still say that the driver session runs the commands; they are the record of the earlier stages.

## Guidance applied

- G-dev-1

## Review fixes round 1

### Findings

- Important, `review.md` line 9 (`agents/preflight-checker.md:25`: a failed check ending in `grep`, `test` and the like passes): `101daaf`. `references/config.md` ("Flow") and the plugin README now say that such a declared command must end with `|| false`, with a text test in `tests/test_preflight_docs.py`. The agent file and the way it calls a command are unchanged, as the finding asked.

Probed in this run with the Bash tool: a miss of `grep -q`, `rg -q` and `git grep -q`, a false `test` and `[`, a `find` on a missing path, a differing `diff` and `git diff --no-index --exit-code` were all reported as success; with `|| false` appended, `grep`, `test`, `find` and `diff` were reported as `Exit code 1`. The text names `rg`, `git grep` and `git diff` beside the commands the finding lists.

The two minor findings are left alone.

### Verification

- `env -u TYPESAFE_API_KEY uv run pytest`: 4795 passed, 1 skipped, 64 deselected (17 min 51 s).
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main -- plugins/*/.claude-plugin/plugin.json .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'`: prints nothing.

Sentences kept that are not fully true: the agent file's "`0` when the call succeeded" and the "A check passes on exit code 0" of `config.md` mean the exit code as the Bash tool reports it, which the new `config.md` bullet now says.

## Guidance applied

- G-dev-1
