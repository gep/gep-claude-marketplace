# AD-5: dev report

## Task T1

### Steps done

- Step 1 (config key `telemetry` and its one-time notice): `0580f0a`
- Step 2 (`TelemetrySink`, the HTTPS transport): `6959947`
- Step 3 (install id and sent markers): `b49b047`

### Checks

- Step 1 check (`test_telemetry_config.py`, `test_launch_units.py`, `test_launch_cli.py`, `test_maint_config.py`): 539 passed.
- Step 2 check (`test_telemetry_sink.py`, with `test_one_class_per_file.py`): 27 passed, three runs in a row.
- Step 3 check (`test_telemetry_store.py`, with `test_one_class_per_file.py`): 34 passed.
- `uv run pytest plugins/gated-dev-simple-workflow` after step 3: 2078 passed.
- `uv run ruff check .`: passed.

### Deviations from the plan

- One test helper beyond the listed files, `tests/gd_testkit/capture_handler.py`: the request handler of `CaptureServer` is a class of its own (one class per file).

### Notes for later tasks

- `InstallId.read()` is `None` also without an absolute `XDG_STATE_HOME` or `HOME` (`create()` then raises). An existing file that cannot be read makes `read()` and `create()` raise `TelemetryError`.
- `InstallId` turns its `OSError`s into `TelemetryError`s that name no path. The lock of `SentEvents` can still raise a plain `OSError`.

## Guidance applied

None

## Task T2

### Steps done

- Step 4 (guidance rule counts at a commit): `1e70d2a`
- Step 5 (the allow-list event and the finished-run event): `ce648c4`
- Step 6 (the maintenance event): `5e6edc5`

### Checks

- Step 4 check (`test_guidance_snapshot.py`, with `test_one_class_per_file.py`): 10 passed.
- Step 5 check (`test_telemetry_events.py`, with `test_one_class_per_file.py`): 92 passed.
- Step 6 check (`test_telemetry_maint_event.py`, with `test_one_class_per_file.py`): 29 passed.
- `uv run pytest plugins/gated-dev-simple-workflow` after step 6: 2197 passed.
- `uv run ruff check .`: passed.

### Deviations from the plan

- `TelemetryEvent.body()` is stricter than the plan's "an empty list or object has no path": an empty list, an empty object or null passes only at a listed field or where listed fields begin (`raises`, `stages.tokens`). Otherwise the name of an extra, empty property would leave the machine. A key that is no string or holds a dot is refused too.
- `GuidanceSnapshot` lists the files with `git ls-tree` before `git show`, so an unknown commit raises `LaunchError` instead of reading as "no rules".
- `TelemetryValues` also has `counts(values, names)`, used by both events for the numbers per role.

### Notes for later tasks

- The stage of a raise or a promotion is restricted to `RunEvent.KNOWN_STAGES` (`STOP_STAGES` without `other`).
- `TelemetryValues.seconds` takes ISO texts or `datetime` objects; a time without a zone gives null.
- A role missing in `rules` is sent as null, not 0; `GuidanceSnapshot.counts()` always has all five roles.
- `FIELDS` has the leaf paths only: `stages.tokens.input` and `stages.tokens.output`, no `stages.tokens`.

## Guidance applied

None

## Task T3

### Steps done

- Step 7 (sending once, and `run_record.py telemetry`): `d4c53f8`

### Checks

- Step 7 check (`test_telemetry_run_cli.py`, `test_run_record.py`, `test_run_record_outcome.py`, with `test_one_class_per_file.py`): 305 passed.
- `uv run pytest plugins/gated-dev-simple-workflow` after step 7: 2238 passed.
- `uv run ruff check .`: passed.

### Deviations from the plan

- `Telemetry.send` also catches `UnicodeError`, beyond the exceptions the plan lists: a guidance file that is not UTF-8 then gives the one warning and exit 0 instead of a traceback after the marker was claimed.

### Notes for later tasks

- `Telemetry.skipped(reason)` returns the `skipped` result. `send` prints nothing: the CLI writes the `warning:` line on `failed`.
- The marker directory is `GitCommonDir(root, run, TelemetryError).join("gated-dev", "telemetry")`.
- `TelemetryProject.run` runs processes in the isolated git environment; `RecordingSink(failure)` is passed as an object, `FailingSink` as the class.
- A failed send has this stderr line: `warning: telemetry not sent: <reason>`.

## Guidance applied

None

## Task T4

### Steps done

- Step 8 (`maint.py telemetry` and its calls in both maintenance skills): `63426db`
- Step 9 (`/ticket` sends at the merge and mentions the option): `f48428e`

### Checks

- Step 8 check (`test_telemetry_maint_cli.py`, `test_maint_cli.py`, `test_retro_skill.py`, `test_claude_md_review_skill.py`, `test_scheduling_example.py`, with related text tests and `test_one_class_per_file.py`): 297 passed.
- Step 9 check (`test_telemetry_skill.py`, `test_retro_triggers.py`, `test_run_record_skill.py`, `test_first_use_python.py`, with related text tests): 234 passed.
- `uv run pytest plugins/gated-dev-simple-workflow` after step 9: 2304 passed.
- `uv run ruff check .`: passed.

### Deviations from the plan

- `maint.py telemetry` resolves `--base-commit` to the full hash for the sent marker, so a short and a full form of one commit count as one close. An unknown commit is an error (exit 1).
- `/ticket` section 0 says "never bring the option up again" (the plan: "never mention telemetry again"), because section 9d still prints the reason of a failed send.
- `/ticket` section 9d also prints the reason when the orchestrator adds the warning itself.

### Notes for later tasks

- `maint.py telemetry` prints `{"command": "telemetry", "kind", "outcome", "reason"}`; a failed send has the stderr line `warning: telemetry not sent: <reason>` and exit 0.
- `references/maintenance.md` does not list the `telemetry` command yet (step 10).

## Guidance applied

None

## Task T5 and the whole plan

## Steps done

- Step 1 (config key `telemetry` and its one-time notice): `0580f0a`
- Step 2 (`TelemetrySink`, the HTTPS transport): `6959947`
- Step 3 (install id and sent markers): `b49b047`
- Step 4 (guidance rule counts at a commit): `1e70d2a`
- Step 5 (the allow-list event and the finished-run event): `ce648c4`
- Step 6 (the maintenance event): `5e6edc5`
- Step 7 (sending once, and `run_record.py telemetry`): `d4c53f8`
- Step 8 (`maint.py telemetry` and its calls in both maintenance skills): `63426db`
- Step 9 (`/ticket` sends at the merge and mentions the option): `f48428e`
- Step 10 (documentation and the README / allow-list test): `fb5cec3`

## Verification

The step 10 check (`test_telemetry_docs.py`, `test_retro_docs.py`, `test_design_docs.py`, `test_no_named_mcp.py`, `release/tests/test_manifests_agree.py`): 55 passed, and the diff of the two manifests against `origin/main` changes no `version` line.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3164 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.

## Deviations from the plan

Step 10 has none. Those of steps 1 to 9 are listed in the task sections above (one extra test helper, a stricter `TelemetryEvent.body()`, `git ls-tree` before `git show`, `TelemetryValues.counts`, `UnicodeError` caught in `Telemetry.send`, the base commit resolved to its full hash, and two wording changes in `/ticket`).

## Guidance applied

None
