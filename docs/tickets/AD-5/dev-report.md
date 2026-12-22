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
