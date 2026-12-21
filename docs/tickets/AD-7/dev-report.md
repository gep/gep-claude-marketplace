# Dev report: AD-7

## Task T1

### Steps

- Step 1, `run.sh` and `run-python.sh`: new lookup order, version check, shared folder: `00cd84a`
- Step 2, `scripts/bootstrap.sh`: `622159b`

### Checks

- Step 1: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_run_python.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`: 51 passed (old-Python tests ran, none skipped).
- Step 2: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_bootstrap.py`: 19 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: passed. `test_one_class_per_file.py`: passed.
- Whole plugin suite, `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1699 passed and 1 failed. The failure is `test_notify.py::test_silent_without_ticket_flow_key`, which comes from the environment and not from this task: this session was started by the launcher, so `TICKET_FLOW_KEY=AD-7` is set, and `IsolatedEnv.clean` does not drop it. With `env -u TICKET_FLOW_KEY`, `test_notify.py` passes (16 passed). The final verification needs the same `env -u TICKET_FLOW_KEY` when it runs in a launcher-started session.
- By hand, with the real `uv 0.12.17` in a scratch repository (private `UV_CACHE_DIR`, removed afterwards): first run `"created": true` in about 3 s, second run `"created": false`; `bin/python` resolves to `.gep-sw-venv/python/cpython-3.14.7-…/bin/python3.14`; `git status --porcelain` empty; `run.sh` reports `GATED_DEV_PYTHON_SOURCE=.gep-sw-venv` and `launch.py --ensure-config` exits 0 with it; nothing new in `~/.local/bin`.

### Deviations from the plan

- `run.sh`: when no folder location is known (no git, outside a repository), the exit-3 line lists `.gep-sw-venv` instead of `<root>/.gep-sw-venv`. The main-checkout check accepts only an absolute common dir ending in `/.git` (`case $common in /*/.git)`), so the output of an old git that does not know `--path-format` is skipped as well.
- `run.sh` and `bootstrap.sh`: `here` falls back to `.` when the script is started without a directory part (`bash run.sh`), since `${BASH_SOURCE[0]%/*}` would then be the file name.
- `bootstrap.sh` health probe: the Python probe compares its `realpath` with the `realpath` of the folder (exit 5 when outside) instead of a bash prefix check on `$dir/`, so a folder path with a symlinked component does not count as broken. The probe is one line; the reasons it reports are `not a directory`, `bin/python is missing`, `bin/python is a dangling link`, `bin/python resolves outside the folder (<path>)` and `bin/python does not run as Python 3.14+`.
- `bootstrap.sh` broken-folder line ends in `Fix: bash <here>/bootstrap.sh --force --cwd <root>` (the plan has no `--cwd`), so the fix works from any directory.
- `bootstrap.sh` failure messages: `uv python install` failing adds the hint that uv 0.8 or newer is needed (`--no-bin`). A failing `info/exclude` write after a build also removes the folder that run created.
- `FakePython` writes newlines in arguments as spaces, so each call stays one log line. It also has `probes(path)` and `runs(path)`. `FakeUv` has `call(*command)`. `install` and `venv` of the fake `uv` print a line on stdout, so the tests check that `bootstrap.sh` keeps uv's stdout off its own.

## Task T2

### Steps

- Step 3, entry stubs name `bootstrap.sh`: `75a3b4e`
- Step 4, health report in `launch.py --ensure-config`: `9ec3858`

### Checks

- Step 3: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`: 20 passed (old-Python tests ran).
- Step 4: `test_project_python.py`, `test_launch_cli.py`, `test_one_class_per_file.py` passed; `uv run ruff check .` passed.
- Whole plugin suite, `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1729 passed.

### Deviations from the plan

- `hooks/notify.py` wraps the path in `os.path.normpath`, so the message shows `<plugin>/scripts/bootstrap.sh` without `hooks/../`.
- `ProjectPython.problem()` reports a dangling link as `bin/python is a dangling link` (the plan lists no text for it; same as `bootstrap.sh`). The probe prints `X.Y` and always exits 0, because the injected `run` raises on a non-zero exit and so cannot tell a too-old Python from a broken one otherwise. Constants `MINIMUM` and `PROBE` were added.
- `ensure_config` adds the exclude line before the config checks (also when the config file already exists), so it works on every path.
