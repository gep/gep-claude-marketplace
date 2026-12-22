# Plan: AD-5 Opt-in anonymous telemetry across installs

All paths are relative to the repository root. `GD` = `plugins/gated-dev-simple-workflow`, `PKG` = `GD/scripts/gated_dev`.

Rules for every step (CLAUDE.md): Python as classes, one class per file (module named after the class; test helpers in `GD/tests/gd_testkit/`), instance methods preferred, constants as class attributes, standard library only, neutral placeholders (`PROJ-1`, `my-app`, `example.com`), no named MCP server, no version number changed, tests first. No test may reach a real collector or write to the real home directory: every test that can send passes its own `env` and `sink`.

Design choices (all inside the spec; later tasks rely on them):

- New package `PKG/telemetry/`. Both CLIs use it: `run_record.py telemetry` for a run, `maint.py telemetry` for a maintenance session.
- **At most one attempt.** Before building or sending, the command claims a marker in `<git common dir>/gated-dev/telemetry/sent.json` (locked, atomic). A second close is `skipped`, also after a failed or interrupted attempt. Markers: run `"<branch> <startedAt>"`, maintenance `"<branch> <base commit>"`. The markers stay local and are never sent. They are not in `state.json`, which the orchestrator rewrites.
- **Off means off.** With telemetry not enabled, the commands stop after reading the config: no marker, no install id, no sink object.
- **The run command writes its own warning.** On a failed send, `run_record.py telemetry` appends the one `telemetry` entry to `state.warnings` atomically (as `watch_pr.py` writes `watch`), so "exactly one" is tested in code. The orchestrator adds an entry only when the command itself could not run.
- **The install id is sent only as the top-level `distinct_id`**, not repeated in `properties`.
- **The 2 s limit is total.** The request runs in a daemon thread joined for 2 s, because the `urllib` timeout applies per socket operation and does not cover DNS.
- Failure reasons are fixed categories (`HTTP 500`, `redirect (HTTP 302) not followed`, `timed out after 2 s`, `network error (<exception class>)`, `the endpoint is not an https URL`); they never hold the endpoint, the key or the payload.
- Property names are camelCase, like `run.json`.

## Mode

keep

## Steps

### Step 1: Config key `telemetry` and its one-time notice

Tests first, in a new `GD/tests/test_telemetry_config.py`:
- defaults for a missing key, a missing file and `null`; a partial section is merged over the defaults;
- errors that name the key: section not an object, unknown sub-key, `enabled` not a boolean, `endpoint` or `key` neither string nor null;
- `ensure_config` adds `telemetry` to an existing config, keeps set values (`{"telemetry": {"enabled": true}}` gets only `endpoint` and `key`), and leaves `null` as it is;
- the notice line appears exactly once when the whole `telemetry` key is new (created from the template, legacy file moved, key added to an existing file), and not when only sub-keys are added or on the next run.

Then implement:
- `PKG/launch/telemetry_config.py`: `TelemetryConfig(raw, file)` with `DEFAULTS = {"enabled": False, "endpoint": None, "key": None}` and `checked() -> dict`, modelled on `DesignConfig`.
- `PKG/launch/ticket_project.py`: `"telemetry"` in `CONFIG_KEYS`; `read_config()` returns `"telemetry"`; `TELEMETRY_NOTICE`, one line: `telemetry is off: anonymous numbers about finished runs can be sent to a collector you configure (config key "telemetry"; see "Telemetry" in the plugin README)`. `ensure_config` appends it on a new line to its notice when the file is created from the template, or when `"telemetry"` itself is in `fill.added`.
- `GD/templates/config.json`: `"telemetry": { "enabled": false, "endpoint": null, "key": null }` after `claudeMd`.

Files: `PKG/launch/telemetry_config.py`, `PKG/launch/ticket_project.py`, `GD/templates/config.json`, `GD/tests/test_telemetry_config.py`, `GD/tests/test_launch_units.py` (add `template["telemetry"] == TelemetryConfig.DEFAULTS` to the template test).
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_config.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_maint_config.py` passes.

### Step 2: `TelemetrySink`, the HTTPS transport

Tests first, `GD/tests/test_telemetry_sink.py`, against a local server on `127.0.0.1`:
- 200: one POST at exactly the configured path and query, body byte for byte, `Content-Type: application/json`, `User-Agent: gated-dev-simple-workflow`;
- 500: one request only, `TelemetryError("HTTP 500")`; 302 and 307 pointing at a second path: that path is never requested;
- a refused connection: `network error (...)`;
- a plain TCP listener that accepts and never answers, and a server that sends one header byte every 0.5 s: both raise `timed out after 2 s` in under 3 s;
- `http://`, `file://`, an empty host, an unparsable URL: the constructor raises and nothing connects;
- no error text contains the endpoint, a token in its query, or the body.

Implement:
- `PKG/telemetry/__init__.py`, `PKG/telemetry/telemetry_error.py` (`TelemetryError(Exception)`).
- `PKG/telemetry/no_redirect.py`: `NoRedirect(urllib.request.HTTPRedirectHandler)` whose `redirect_request` returns `None`, so every 3xx becomes an `HTTPError`.
- `PKG/telemetry/telemetry_sink.py`: `TelemetrySink(endpoint, handlers=())`, `TIMEOUT = 2.0`. The constructor accepts only an `https` URL with a host. `post(body: bytes) -> None` builds `build_opener(NoRedirect(), *handlers)` and opens the request with `timeout=TIMEOUT` in a daemon thread joined for `TIMEOUT`; still alive means timed out. No retry. For a `URLError` the category names the class of its `reason`.
- Test helpers: `gd_testkit/plain_https.py` (`PlainHttps(HTTPSHandler)`, whose `https_open` uses a plain `http.client.HTTPConnection`, so real `urllib` behaviour is tested without a certificate) and `gd_testkit/capture_server.py` (`CaptureServer`, records requests, configurable status, `Location` and delay). Pass `ProxyHandler({})` in the tests so a developer's proxy settings do not interfere.

Files: the four `PKG/telemetry/` files above, `GD/tests/gd_testkit/plain_https.py`, `GD/tests/gd_testkit/capture_server.py`, `GD/tests/test_telemetry_sink.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_sink.py` passes; run it three times to rule out timing flakes.

### Step 3: Install id and sent markers

Tests first, `GD/tests/test_telemetry_store.py`:
- `InstallId.read()` is `None` without a file and creates nothing; `create()` writes a version 4 UUID with mode `0600` and later calls return the same one; two projects with the same `env` share it; two creations with different homes differ;
- `XDG_STATE_HOME` is used when absolute, ignored when relative; content that is not a version 4 UUID reads as `None` and is replaced by `create()`;
- a file that appears between the read and the creation wins (no second id);
- `SentEvents.claim(marker)` is true once and false afterwards, also from a new object; other markers are independent; a corrupt file or a lock held by a live pid raises `TelemetryError`.

Implement:
- `PKG/telemetry/install_id.py`: `InstallId(env)`; `path` is `<XDG_STATE_HOME, else HOME/.local/state>/gated-dev-simple-workflow/install-id` (a state directory, so it does not end up in a dotfiles repository); `read() -> str | None`; `create() -> str`, which writes a temp file and publishes it with `os.link` (exclusive), then reads back; an invalid file is replaced with `os.replace`. `uuid.uuid4()` only.
- `PKG/telemetry/sent_events.py`: `SentEvents(directory, now, is_alive)`, file `sent.json` (`{"version": 1, "sent": {"<marker>": "<ISO time>"}}`), lock `sent.lock`, on `LockedStateFile` with `error=TelemetryError`.

Files: `PKG/telemetry/install_id.py`, `PKG/telemetry/sent_events.py`, `GD/tests/test_telemetry_store.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_store.py` passes.

### Step 4: Guidance rule counts at a commit

Tests first, `GD/tests/test_guidance_snapshot.py` (on `RetroRepo`): counts for all five roles, `0` for a missing or empty file; `changes_since` counts an added, a changed (text or origin) and a removed rule by id, across roles, and ignores a rule that only moved or was re-wrapped.

Implement `PKG/guidance/guidance_snapshot.py`: `GuidanceSnapshot(run, top, workflow_dir, commit)`, which reads `<commit>:<workflow_dir>/guidance/<role>.md` with `git show` (missing file: no rules) and parses it with `GuidanceFile.rules()`; `counts() -> dict[str, int]` over `GuidanceRoles.ROLES`; `changes_since(base: GuidanceSnapshot) -> dict[str, int]` with the keys `added`, `changed`, `removed`, comparing `rule.normalised` by `rule.id`.

Files: `PKG/guidance/guidance_snapshot.py`, `GD/tests/test_guidance_snapshot.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_guidance_snapshot.py` passes.

### Step 5: The allow-list event and the finished-run event

Tests first, `GD/tests/test_telemetry_events.py`:
- the exact properties for a full version 2 record; a version 1 record raises `TelemetryError`;
- the body has exactly `api_key` (may be null), `event`, `distinct_id` (may be null), `properties`, with `$process_person_profile` `false`;
- value rules of criterion 4: unknown enum values become `null`, an unknown stop stage and the writer's `unknown` are summed into `other`, a non-count becomes `null`; models `opus`, `sonnet`, `haiku`, `claude-opus-4-5`, `claude-fable-5-20260101` pass, while `claude-opus-acme`, `gpt`, `Opus`, `claude-opus-4-5\n` and `claude-opus-4-5[1m]` give `other`, and null stays null;
- a subclass that adds a property outside `FIELDS`, at top level or nested, makes `body()` raise;
- **leak test**: a valid `RunRecord` with secret-like text in every free string (`ticket`, `title`, `baseBranch`, `reason`, `task`, `warnings`, `guidance.files` and `commit`, `pluginVersion`) and in the unrestricted enum, model and stage fields (`modeHistory[].from/to/by/stage`, `devTier`, `tasks[].tier`, `devTierHistory[]`, `decisions.byStage` keys, `stages[].model`): repository name and URL, POSIX and Windows paths, ticket key, title, rule text, rule ids, finding and commit texts, user and host names. None of them, in any case, is in `json.dumps(body)`.

Implement:
- `PKG/telemetry/telemetry_values.py`: `TelemetryValues` with `choice(value, allowed)`, `count(value)`, `model(value)`, `version(value)` (`X.Y.Z` or null), `seconds(start, end)` (whole seconds, null when negative). Use `fullmatch` and `[0-9]`.
- `PKG/telemetry/telemetry_event.py`: base `TelemetryEvent` with `NAME`, `FIELDS` (every allowed path, dotted, e.g. `raises.from`, `guidanceRules.spec`; lists add no segment), `properties() -> dict` and `body(api_key, install_id) -> dict`. `body` walks the properties and raises `TelemetryError` for a path not in `FIELDS`; an empty list or object has no path.
- `PKG/telemetry/run_event.py`: `RunEvent(record: RunRecord, rules: Mapping[str, int])`, `NAME = "gated_dev_run_finished"`. Properties: `pluginVersion` (of the record), `mode`, `raises[{from, to, by, stage}]`, `devTier`, `taskTiers{godzilla, workhorse, pawn}`, `promotions[{from, to, stage}]`, `stages[{stage, round, seconds, model, tier, tokens{input, output} | null}]`, `reviewRounds`, `findings[{round, critical, important, minor, verdict}]`, `stops{<stage>: n}`, `prFeedbackRounds`, `delivery`, `guidanceRules{<role>: n}`, `appliedRules{<role>: n}`. Constants: `RAISED_BY = ("planner", "design", "developer", "riskPaths", "autoMerge")`; `RUN_STAGES`, the `stage` values of `state.json` (`references/pipeline-spec.md` section 7); `STOP_STAGES` = `RUN_STAGES`, `RunRecord.STAGES` and `mode` without duplicates, plus `other`. A task whose tier is unknown is not counted.

Files: `PKG/telemetry/telemetry_values.py`, `PKG/telemetry/telemetry_event.py`, `PKG/telemetry/run_event.py`, `GD/tests/test_telemetry_events.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_events.py` passes.

### Step 6: The maintenance event

Tests first, `GD/tests/test_telemetry_maint_event.py`: for both kinds and each outcome (`delivered` with `pr` and with `merge`, `no-change`, `failed`) the property set is exactly the literal set below; restricted values as in step 5; the leak test with secret-like text in every argument.

Implement `PKG/telemetry/maint_event.py`: `MaintEvent(*, plugin_version, kind, outcome, delivery, window_tickets, seconds, rules, changed_files, rule_changes, model)`, `NAME = "gated_dev_maintenance_finished"`. Properties: `pluginVersion`, `kind`, `outcome`, `delivery` (null unless delivered), `windowTickets`, `seconds` (or null), `guidanceRules{<role>: n}`, `changedFiles`, `rulesAdded`, `rulesChanged`, `rulesRemoved`, `model`.

Files: `PKG/telemetry/maint_event.py`, `GD/tests/test_telemetry_maint_event.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_maint_event.py` passes.

### Step 7: Sending once, and `run_record.py telemetry`

Tests first, `GD/tests/test_telemetry_run_cli.py`, in process with a temporary repository (on `RunRecordRepo` plus a config file and a committed `run.json`), a temporary `env` and an injected sink:
- the four "off" configs of criterion 1 with `FailingSink` (raises when constructed): `{"outcome": "skipped", "reason": "disabled"}`, exit 0, no install id, no `sent.json`;
- enabled and stage `merged`: one post whose bytes equal the later `--dry-run` line; a second run is `skipped` (`already-sent`) and posts nothing;
- a stage other than `merged`: `skipped` (`not-merged`), no marker;
- a failing sink, an `http://` endpoint, and a missing, invalid or version 1 `run.json`: exit 0, `failed`, one `warning:` line on stderr, exactly one new `telemetry` entry in `state.warnings`, `stage` and every other key of `state.json` unchanged; running again adds nothing; the entry contains neither key nor payload; the `http://` case creates no install id;
- `--dry-run` with telemetry off and on: exactly one JSON line, `distinct_id` null without an id and the id with one, nothing written (compare a listing of the repository, the git dir and the home before and after), `FailingSink` never touched; it also works when the run's worktree is gone and `run.json` is on `origin/<base>`;
- usage errors: no `--key`, `--days`, `--state`, and `--dry-run` with another command.

Implement:
- `PKG/telemetry/telemetry.py`: `Telemetry(settings, *, directory, env, now, is_alive, sink=TelemetrySink)`; `enabled` (`enabled` true and a non-empty endpoint); `send(marker, build) -> {"outcome": "sent" | "skipped" | "failed", "reason": str | None}` in this order: enabled, claim, `sink(endpoint)`, `build()`, `install_id.create()`, `post`. It catches `TelemetryError`, `RunRecordError`, `MaintError`, `LaunchError` and `OSError`, makes the reason one line and replaces a configured key in it with `<key>`. `preview(event) -> str` is the JSON text with `install_id.read()`; `send` posts the UTF-8 bytes of the same serialisation.
- `PKG/telemetry/run_telemetry.py`: `RunTelemetry(project, config, key, telemetry, run, now)` with `send()` and `preview()`. It finds the run with `TicketProject.find_run`, reads `run.json` from its worktree and the rules with `GuidanceSnapshot` at the worktree's `HEAD`; only `preview()` falls back to `BaseBranch.show` and the head of `origin/<base>` when there is no run. `send()` appends `{stage: "telemetry", command: "run_record.py telemetry", reason, at}` to `state.warnings` on `failed` (re-read, temp file, `os.replace`). No run for the key is an error.
- `PKG/run_record/run_record_cli.py`: command `telemetry --key KEY [--dry-run] [--cwd DIR]`, the boolean option, usage text and module docstring; `main` gains `env`, `now`, `is_alive` and `sink` keywords with real defaults. When telemetry is off, `send` returns before looking for the run. Exit 0 for `sent`, `skipped` and `failed`; exit 2 for usage and other errors.

Files: `PKG/telemetry/telemetry.py`, `PKG/telemetry/run_telemetry.py`, `PKG/run_record/run_record_cli.py`, `GD/tests/gd_testkit/failing_sink.py`, `GD/tests/gd_testkit/recording_sink.py`, `GD/tests/gd_testkit/telemetry_project.py`, `GD/tests/test_telemetry_run_cli.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_run_cli.py plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_outcome.py` passes.

### Step 8: `maint.py telemetry` and its calls in both maintenance skills

One commit, because `test_retro_skill.py` and `test_claude_md_review_skill.py` require the skills to use the `maint.py` commands.

Tests first, `GD/tests/test_telemetry_maint_cli.py` (real worktrees through `MaintRepo` / `RetroRepo`, injected sink):
- off: `skipped`, nothing written, `FailingSink` untouched;
- retro delivered as merge (the branch already merged into `origin/main`) and as PR: `windowTickets` from the run's log entry, `changedFiles` of its commit, rule changes against the base commit;
- retro with an empty window (`no-change`, 0 tickets) and aborted with uncommitted guidance edits (`failed`: 0 changed files, 0 rule changes, rule counts of the base commit);
- claude-md delivered (`changedFiles` = entries of `changed`), report only (0), no change, failed;
- `seconds` from a launch recorded for this branch, null without one or for another branch; `model` from the config;
- a second close is `skipped`; a failed send gives exit 0, one `warning:` line on stderr and unchanged maintenance state and log;
- usage errors: missing `--kind`, `--outcome`, `--corpus` or `--base-commit`; `delivered` without `--delivery`; `--delivery` with another outcome; bad values; `--corpus` or `--delivery` with another command.

Implement:
- `PKG/telemetry/maint_telemetry.py`: `MaintTelemetry`, which builds the event and sends it. The marker is `"<branch> <base commit>"`; a branch other than `maint/<kind>-*` is an error, as in `record`. For `delivered`, this run's log entry is the newest entry of `<workflowDir>/maint/log.json` at `HEAD` that the base commit's log lacks; `windowTickets` is the length of its `tickets` when it has them, else the number of `tickets` in the corpus file (after a resume the recomputed corpus can be empty, so the entry wins); `changedFiles` is the length of its `changed` when it has it, else the count of `git diff --name-only <base commit> HEAD`; rule counts and changes come from `GuidanceSnapshot` at `HEAD` against the base commit. For the other outcomes the changes are 0 and the counts are those of the base commit.
- `PKG/maint/maint_cli.py`: `telemetry --kind K --outcome delivered|no-change|failed [--delivery pr|merge] --corpus FILE --base-commit SHA [--cwd DIR]`. Prints `{"command": "telemetry", "kind", "outcome": "sent" | "skipped" | "failed", "reason"}`. It runs right after the config is read, before the base branch is resolved, and never calls `ensure_config`. `main` gains a `sink` keyword.
- `GD/skills/ticket-retro/SKILL.md`: section 9 gets a new step 2 **Telemetry** between the notification and the worktree removal (which becomes step 3), with one literal command each for merged (8a), PR (8b) and no tickets; section 10 runs the command with `--outcome failed` after `finish`.
- `GD/skills/claude-md-review/SKILL.md`: the same as a new step 2 of section 10, before "After a failure, stop here", for `PR`, `merged`, `report only` (delivered, by its delivery), `no change` and `failed`.
- Both skills say: the command does nothing while telemetry is off; it runs once per close, never in a dry run or with `--status`; any failure (non-zero exit, `Requires Python 3.14+`, a denied call) is one printed warning, never a retry, a stop or a question, and never changes the outcome.
- Skill tests: `--corpus` and `--delivery` in `VALUES` and `telemetry` in the command set of `test_claude_md_review_skill.py`; in both skill tests, `telemetry` is absent from the dry-run and status sections and stands before the worktree removal.

Files: `PKG/telemetry/maint_telemetry.py`, `PKG/maint/maint_cli.py`, `GD/skills/ticket-retro/SKILL.md`, `GD/skills/claude-md-review/SKILL.md`, `GD/tests/test_telemetry_maint_cli.py`, `GD/tests/test_retro_skill.py`, `GD/tests/test_claude_md_review_skill.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_maint_cli.py plugins/gated-dev-simple-workflow/tests/test_maint_cli.py plugins/gated-dev-simple-workflow/tests/test_retro_skill.py plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py plugins/gated-dev-simple-workflow/tests/test_scheduling_example.py` passes.

### Step 9: `/ticket` sends at the merge and mentions the option

Tests first, `GD/tests/test_telemetry_skill.py`; then edit `GD/skills/ticket/SKILL.md`:
- Section 0 step 2: `telemetry` in the list of defaults, its validation rule, and one sentence: when `--ensure-config` first adds the key, its report has one line about the option; print it as it is, ask nothing, and never mention telemetry again.
- Section 9a step 4: add `telemetry` to the stages left out of `## Skipped checks`.
- Section 9d: a **Telemetry** paragraph inside step 3, after the notification, so steps 4 and 5 keep the numbers other tests and texts refer to. It runs `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/run_record.py" telemetry --key <KEY> --cwd <root>`. `sent` and `skipped`: go on, print nothing. `failed`: the command has already added the warning to `state.warnings`; print its reason and re-read `state.json` before any later write. Non-zero exit, `Requires Python 3.14+`, output that is not JSON or a denied call: append one `{stage: "telemetry", command, reason, at}` entry yourself, without key or payload. Never a stop, a question, a retry or a stage change.

The test parses the command with `RunRecordCli.parse_args` and checks its place (after stage `merged` is set and the notification, before the retrospective trigger and the removal), that it occurs only in section 9d, and the texts above.

Files: `GD/skills/ticket/SKILL.md`, `GD/tests/test_telemetry_skill.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_triggers.py plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_first_use_python.py` passes.

### Step 10: Documentation and the README / allow-list test

Tests first, `GD/tests/test_telemetry_docs.py`: the README section `### Telemetry` has one table per event; the code spans of the first column, taken literally, equal `RunEvent.FIELDS` and `MaintEvent.FIELDS` (missing and extra names both fail). The section says telemetry is off by default and that the collector sees the sender's IP address, and names both event names, `distinct_id` and the dry-run command. `config.md`, `pipeline-spec.md`, `maintenance.md` and `CLAUDE.md` name the feature.

Then write:
- `GD/README.md`: `### Telemetry` after `### Notifications`: off by default; how to turn it on (example endpoint `https://collector.example.com/i/v0/e/`); both field tables with every dotted path spelled out; what is never sent; the install id file and that deleting it gives a new id; the IP address note; one attempt, 2 s, no retry, no redirect; the dry run (it prints the configured key). Also `telemetry` under Configuration, `telemetry` in the run record and maintenance CLI rows of the parts table, and `### Telemetry (December 2026)` under "Design decisions and history" with the choices at the top of this plan.
- `GD/skills/ticket/references/config.md`: the JSON example, a table row, a `## Telemetry` section, and the sub-key remark under "New options".
- `GD/skills/ticket/references/pipeline-spec.md` section 7: the `telemetry` warning stage, the command, and that `run.json` is unchanged.
- `GD/skills/ticket/references/maintenance.md`: a command table row, and one sentence each in the close of the CLAUDE.md review and of the retrospective.
- `CLAUDE.md`: one bullet on `scripts/gated_dev/telemetry/` (off by default, allow-list classes, the README table kept in sync by a test).
- `GD/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`: the same sentence added to both descriptions: `Optional anonymous telemetry, off by default, to a collector you configure.` No version changes.

Files: `GD/README.md`, `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/pipeline-spec.md`, `GD/skills/ticket/references/maintenance.md`, `CLAUDE.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `GD/tests/test_telemetry_docs.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_telemetry_docs.py plugins/gated-dev-simple-workflow/tests/test_retro_docs.py plugins/gated-dev-simple-workflow/tests/test_design_docs.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py release/tests/test_manifests_agree.py` passes, and `git diff origin/main -- plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json .claude-plugin/marketplace.json` shows no `version` line.

## Tasks

### Task T1: Config key, transport and local stores

Steps: 1, 2, 3
Read first: `PKG/launch/design_config.py`, `PKG/launch/config_fill.py`, `PKG/locked_state_file.py`, `GD/tests/test_maint_config.py`
Provides:
- `config["telemetry"]` = `{"enabled": bool, "endpoint": str | None, "key": str | None}` from `TicketProject.read_config()`; `TicketProject.TELEMETRY_NOTICE`
- `gated_dev.telemetry.telemetry_error.TelemetryError(Exception)`
- `gated_dev.telemetry.telemetry_sink.TelemetrySink(endpoint: str, handlers: Sequence[BaseHandler] = ())`, `.post(body: bytes) -> None`; constructor and `post` raise `TelemetryError`
- `gated_dev.telemetry.install_id.InstallId(env: Mapping[str, str])`, `.path`, `.read() -> str | None`, `.create() -> str`
- `gated_dev.telemetry.sent_events.SentEvents(directory: Path, now, is_alive)`, `.claim(marker: str) -> bool`
Tier: workhorse - three self-contained classes with spelled-out behaviour; the thread-bound timeout and the exclusive file creation need care

### Task T2: Allow-list events

Steps: 4, 5, 6
Read first: `PKG/run_record/run_record.py`, `PKG/guidance/guidance_file.py`, `PKG/guidance/guidance_rule.py`, `PKG/guidance/guidance_roles.py`, `GD/tests/gd_testkit/retro_repo.py`, `GD/tests/test_run_record.py` (the `valid()` fixture)
Provides:
- `gated_dev.guidance.guidance_snapshot.GuidanceSnapshot(run, top, workflow_dir, commit)`, `.counts() -> dict[str, int]`, `.changes_since(base) -> {"added", "changed", "removed"}`
- `gated_dev.telemetry.telemetry_event.TelemetryEvent` with `NAME`, `FIELDS: tuple[str, ...]` (dotted paths), `.properties() -> dict`, `.body(api_key: str | None, install_id: str | None) -> dict`
- `gated_dev.telemetry.telemetry_values.TelemetryValues`, `.seconds(start, end) -> int | None`
- `gated_dev.telemetry.run_event.RunEvent(record: RunRecord, rules: Mapping[str, int])`
- `gated_dev.telemetry.maint_event.MaintEvent(*, plugin_version, kind, outcome, delivery, window_tickets, seconds, rules, changed_files, rule_changes, model)`
Tier: godzilla - this class decides what leaves the machine; a missed value restriction is a privacy leak

### Task T3: Send once for a finished run

Steps: 7
Read first: `PKG/launch/ticket_project.py` (`find_run`, `resolve_base`), `PKG/maint/base_branch.py`, `PKG/git_common_dir.py`, `PKG/watch/pr_watcher.py` (`_write_heartbeat`), `GD/tests/gd_testkit/run_record_repo.py`, `GD/tests/gd_testkit/maint_repo.py`
Provides:
- `gated_dev.telemetry.telemetry.Telemetry(settings, *, directory, env, now, is_alive, sink=TelemetrySink)`, `.enabled`, `.send(marker: str, build: Callable[[], TelemetryEvent]) -> {"outcome", "reason"}`, `.preview(event) -> str`
- `run_record.py telemetry --key KEY [--dry-run] [--cwd DIR]`: one JSON line; exit 0 for `sent`, `skipped`, `failed`; exit 2 for errors
- `gd_testkit.failing_sink.FailingSink`, `gd_testkit.recording_sink.RecordingSink`, `gd_testkit.telemetry_project.TelemetryProject`
Tier: workhorse - one service class and one command with the order of operations fixed by the plan

### Task T4: Maintenance sessions and the skills

Steps: 8, 9
Read first: `PKG/telemetry/telemetry.py`, `PKG/maint/maint_log.py`, `PKG/maint/maint_state.py`, `PKG/maint/maint_kinds.py`, `GD/tests/test_maint_cli.py` (the `Harness` class), `GD/tests/test_retro_triggers.py`
Provides:
- `maint.py telemetry --kind K --outcome delivered|no-change|failed [--delivery pr|merge] --corpus FILE --base-commit SHA [--cwd DIR]`; prints `{"command", "kind", "outcome", "reason"}`
- `/ticket` section 9d step 3 sends the run event; `/ticket-retro` sections 9 and 10 and `/claude-md-review` section 10 send the maintenance event
Tier: workhorse - one command on existing classes plus skill text whose placement is fixed by the plan and by tests

### Task T5: Documentation

Steps: 10
Read first: `PKG/telemetry/run_event.py`, `PKG/telemetry/maint_event.py`, `GD/tests/test_retro_docs.py`
Provides: None
Tier: workhorse - prose in seven files that must match the code, with one sync test

## Gated operations

None

The tests send only to servers they start on `127.0.0.1`. No step contacts a collector, pushes or changes a remote service.

## Verification

```bash
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
claude plugin validate .
jq . .claude-plugin/marketplace.json
```

The tests of this plugin alone took 6 minutes before the change (2000 passed): run the suite in the background or with a long timeout.

## Risks

- **Identifying text leaves the machine.** Values are restricted, not only names; `body()` refuses a path outside `FIELDS`; leak tests cover both events. Remaining: a `claude-<family>-<digits>` model id is sent as it is (criterion 4), and the collector sees the IP address (documented).
- **A run is missed or counted twice.** The marker is written before the attempt, so a crash or timeout loses an event rather than sending two. A timed-out request may still have arrived. A retrospective that was aborted (event `failed`) and later finished in the same worktree sends no second event, as criterion 10 asks.
- **The orchestrator overwrites the warning the command wrote.** `SKILL.md` already requires a re-read before every write, and section 9d repeats it.
- **The one-time mention can appear outside `/ticket`.** When the launcher, `/ticket-flow` or a maintenance command is the first to add the key, the line is printed there and `/ticket` does not repeat it. This keeps it to one mention per clone.
- **A session that ends before its close sends nothing**, for example when the corpus command itself fails. No retry or back-fill is planned (out of scope).
- **Timing tests on a slow CI machine.** The limit is 2 s and the tests allow 3 s.
- **A Python without CA certificates** fails TLS verification: one warning per event (`network error (SSLCertVerificationError)`), never an unverified connection. The README names `SSL_CERT_FILE`.
- **Skill step numbers.** The `/ticket` text goes into step 3 of section 9d so that steps 4 and 5 keep their numbers; in the maintenance skills only the last step is renumbered.

## Dev tier

godzilla - 10 steps in 5 tasks; the steps are specified in detail, but T2 decides what data leaves the machine, and the change spans config, two CLIs, three skills and the docs

## Guidance applied

- G-plan-1
