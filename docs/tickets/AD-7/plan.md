# Plan: AD-7 Portability: project-local Python in `.gep-sw-venv` and headless maintenance

All paths are relative to the repo root; `GD` = `plugins/gated-dev-simple-workflow`.

## Mode

keep

## Steps

### Step 1: `run.sh` and `run-python.sh`: new lookup order, version check, shared folder

Write the tests first. Add a test helper `FakePython` in `GD/tests/gd_testkit/fake_python.py` (one class). It writes an executable wrapper at a given path. The wrapper's shebang is the absolute path of `bash` (the PATH under test holds only fakes). Each call appends `<wrapper path>\t<args>` to a shared `calls.log`.
- A "new" wrapper `exec`s `Pythons.require_new_python(os.environ)`.
- An "old" wrapper answers the version probe (any argv containing `version_info`) with exit 1. Any other call records the args and exits 97, so a test can show it was never run as the interpreter.

Extend `test_run_sh.py` and `test_run_python.py`. Each new test passes `cwd=` to a temporary repo (`GitRepo.init_repo`, linked worktree via `GitRepo.add_worktree`) and adds `git` to the fake PATH with `FakeBin.link("git")`. Never run with the pytest cwd: this repo's real main checkout may hold a `.gep-sw-venv`. The cases:
- `GATE_INFRA_PYTHON` wins over `.gep-sw-venv`. It is then the only candidate: when it is unusable, `python3` is never run (this keeps `test_explicit_interpreter_wins_and_a_broken_one_is_silent`).
- `<main>/.gep-sw-venv/bin/python` wins over `python3.14` and `python3`. Check this from the main checkout, from a linked worktree and from a subdirectory. Only the venv wrapper gets the script argv.
- An old `python3` (FakePython "old") is probed only. With nothing else available, `run.sh` exits 3 with one stderr line that names `bootstrap.sh`, and `run-python.sh` is silent with exit 0. Keep the existing `old_python` fixture tests too.
- A broken folder (`.gep-sw-venv/` without `bin/python`) is skipped. With nothing else available, the line names `bootstrap.sh --force`. When `python3.14` exists, it is used.
- Outside a git repository, or without `git` on PATH, the folder step is skipped silently.
- `GATED_DEV_PYTHON_SOURCE` reaches the script: `GATE_INFRA_PYTHON`, `.gep-sw-venv`, `python3.14` or `python3`.
- Update `TOO_OLD` in `test_run_sh.py` to the new message.

Then rewrite `GD/scripts/run.sh` (bash only, no external tool except `git`):
1. `here` is the absolute directory of the script: `cd "${BASH_SOURCE[0]%/*}" && pwd` in a subshell.
2. `usable <py>` is `"$py" -I -B -c 'import sys; sys.exit(sys.version_info < (3, 14))' >/dev/null 2>&1`.
3. When `GATE_INFRA_PYTHON` is non-empty, it is the only candidate. If unusable, print one line: `Requires Python 3.14+, GATE_INFRA_PYTHON=<value> is not one. Fix: point GATE_INFRA_PYTHON at a Python 3.14+, or unset it and run: bash <here>/bootstrap.sh` and exit 3.
4. Otherwise run `common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"`, only when `command -v git` succeeds. When `${common##*/}` is `.git`, the folder is `${common%/.git}/.gep-sw-venv`. Any other result (no repo, a bare repo, a submodule, an old git) skips the folder step.
5. Candidates in order: `<folder>/bin/python` (when the folder exists), then `command -v python3.14`, then `command -v python3`. The first usable one wins.
6. Nothing fits: print one line `Requires Python 3.14+, none found (<folder>/.gep-sw-venv, python3.14, python3). Fix: bash <here>/bootstrap.sh` and exit 3. When the folder exists but its `bin/python` is unusable, the line says `<folder> is broken` and the fix is `bash <here>/bootstrap.sh --force`.
7. Then `export GATED_DEV_PYTHON_SOURCE=<source>` and `exec "$py" -I "$@"`.

Update the header comment. `hooks/run-python.sh` keeps delegating unchanged. Only its header comment changes, to name the new order.

Files: `GD/scripts/run.sh`, `GD/hooks/run-python.sh`, `GD/tests/gd_testkit/fake_python.py`, `GD/tests/test_run_sh.py`, `GD/tests/test_run_python.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_run_python.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py` passes.

### Step 2: `scripts/bootstrap.sh`

Write the tests first. Add a test helper `FakeUv` in `GD/tests/gd_testkit/fake_uv.py` (one class). It writes an executable `uv` into a `FakeBin` directory whose shebang is the real Python 3.14 run with `-I`, the same way as the `FakeBin` stubs. It appends each argv as one JSON line to `uv-calls.jsonl`, ignores the global `--no-config`, and handles three commands:
- `python install ... --install-dir D ... 3.14`: creates `D/cpython-3.14.0-fake/bin/python3.14` (a `FakePython` "new" wrapper), the link `D/cpython-3.14-fake -> D/cpython-3.14.0-fake`, and `D/.lock`.
- `python find ...`: prints `$UV_PYTHON_INSTALL_DIR/cpython-3.14-fake/bin/python3.14`.
- `venv ... --python P D`: creates `D/bin/python -> P` (absolute) and `D/pyvenv.cfg`. Without `--allow-existing` it fails when `D` is not empty, the way real uv does.

`FAKE_UV_FAIL=install|venv` makes that command exit 1 after it has written part of its output.

New `GD/tests/test_bootstrap.py`. The PATH is a `FakeBin` holding links to `git`, `mkdir`, `rm` and the fake `uv`, and no `python3.14`. `HOME` is a temporary dir, set through `GitRepo.git_env`. Cases:
- **Create** (AC1, AC2, AC5). Exit 0. stdout is exactly one JSON line `{"python": "<root>/.gep-sw-venv/bin/python", "created": true}`. `os.path.realpath` of it lies inside `<root>/.gep-sw-venv/`. `<root>/.gep-sw-venv/python/` holds the interpreter. The install call has `--no-bin` and `--install-dir <root>/.gep-sw-venv/python`. The venv call has `--allow-existing` and `--python <found interpreter>`. `.git/info/exclude` has `/.gep-sw-venv/` once. `git status --porcelain` is empty in the main checkout and in a linked worktree.
- **From a linked worktree** (`--cwd <wt>`, and as cwd). The folder is created in the main checkout and nowhere in the worktree.
- **End to end** (AC1). After bootstrap, with no `python3.14`/`python3` on PATH: `bash GD/scripts/run.sh GD/scripts/launch.py --ensure-config --cwd <root>` exits 0, from the main checkout and from a linked worktree. `bash GD/hooks/run-python.sh GD/hooks/notify.py` with `GATED_DEV_NOTIFY=0` exits 0. The `calls.log` of the bootstrapped interpreter shows both script paths.
- **Idempotent** (AC6). A second run prints `"created": false` and makes no `uv` call. A snapshot of the folder (relative path, type, link target, size, `st_mtime_ns` of every entry, `os.walk` with `followlinks=False`) is the same before and after. The exclude line is not duplicated.
- **No `uv`** (AC7). Exit 3, exactly one stderr line with the install hint (`https://docs.astral.sh/uv/`), empty stdout, no folder, `.git/info/exclude` unchanged, `HOME` still empty (no profile written).
- **Broken folder** (AC8). With `bin/python` deleted, a run without `--force` exits 1 with one line naming `bootstrap.sh --force` and changes nothing. A run with `--force` rebuilds and prints `"created": true`.
- **Failure cleanup.** With `FAKE_UV_FAIL=install` or `venv`, the exit is 1, the uv error goes to stderr, and the partly created folder is removed. A folder that existed before is never removed without `--force`.
- **Usage errors.** Outside a git repository: exit 1 with one line. An unknown argument: exit 2 with the usage line.

**The `uv` options, as checked.** I checked these against the `uv` docs (Context7 `/astral-sh/uv`: `PythonInstallArgs`, the 0.8.0 changelog, "Minor version directories") and against `uv 0.12.17 --help`. I also ran them once in a scratch directory with a private `UV_CACHE_DIR`, then removed the directory:

```bash
uv --no-config python install --no-bin --install-dir "$dir/python" 3.14
UV_PYTHON_INSTALL_DIR="$dir/python" uv --no-config python find --managed-python --no-project --no-python-downloads 3.14
uv --no-config venv --no-project --allow-existing --no-python-downloads --python "$interp" "$dir"
```

What the scratch run showed:
- `python find` printed `$dir/python/cpython-3.14-<platform>/bin/python3.14`. That path goes through uv's minor-version link to `cpython-3.14.7-<platform>`.
- `$dir/bin/python` is an absolute symlink to that interpreter. `realpath` resolves it to `$dir/python/cpython-3.14.7-<platform>/bin/python3.14`, which is inside the folder.
- `pyvenv.cfg` `home` points inside the folder.
- The venv also writes its own `.gitignore` (`*`) and a `CACHEDIR.TAG`.

Why these options:
- `--no-bin` is required. Since uv 0.8, `python install` also puts `python3.14` into `~/.local/bin` by default, and that touches a directory on `PATH`.
- `--install-dir` requires `UV_PYTHON_INSTALL_DIR` for any later discovery, so `python find` gets it.
- `--allow-existing` is needed because the venv goes into the folder that already holds `python/`.
- A probe with `-I -B` writes nothing into the folder. A plain run writes `__pycache__` into the stdlib. So every probe in `run.sh`, `bootstrap.sh` and the health check uses `-I -B`.

Then write `GD/scripts/bootstrap.sh`. It uses bash only, plus `git`, `uv`, `mkdir` and `rm`.

Usage: `bootstrap.sh [--cwd DIR] [--force]`. `--cwd` defaults to `.`. Exit codes: 0 ok, 1 failure, 2 usage, 3 no `uv`.

1. Main checkout: `git -C "$cwd" rev-parse --path-format=absolute --git-common-dir`. When the result does not end in `/.git`, fail with exit 1 and one line ("needs a non-bare git checkout"). `root=${common%/.git}`, `dir=$root/.gep-sw-venv`.
2. Health probe of `$dir/bin/python`: `-I -B -c` prints `os.path.realpath(sys.argv[1])` and exits non-zero below 3.14. The folder is healthy when the probe exits 0 and the printed path starts with `$dir/`.
3. Healthy and no `--force`: make sure the exclude line is there, print `{"python": "$dir/bin/python", "created": false}`, exit 0. `uv` is not needed for this.
4. The folder exists, is not healthy, and there is no `--force`: print one stderr line `<dir> is broken (<why>). Fix: bash <here>/bootstrap.sh --force`, exit 1.
5. `command -v uv` fails: print one stderr line `bootstrap.sh: uv not found; install it (https://docs.astral.sh/uv/getting-started/installation/), then run bash <here>/bootstrap.sh again`, exit 3. Nothing is created.
6. `--force` with an existing folder: `rm -rf -- "$dir"`. Guard it with `[[ $dir == */.gep-sw-venv && -n $root ]]`.
7. Run the three `uv` commands from "The `uv` options, as checked" above, in that order. Send uv's stdout to stderr so stdout stays one JSON line. When any of them fails, or the post-build probe fails, run `rm -rf -- "$dir"` (only the folder this run created) and exit 1.
8. Add `/.gep-sw-venv/` to `$common/info/exclude` unless the line is there. Create `info/` when needed and add a newline first when the file does not end in one. Same rule as `TicketProject._exclude`.
9. Print `{"python": "<dir>/bin/python", "created": true}`. Escape `\` and `"` in the path.

The script never runs `uv python install` with `--default`, never writes `PATH` or a profile, and never installs `uv`. The `rm -rf` runs inside the script, so an approval gate does not see it on its own. The tests run it only on temporary directories.

Files: `GD/scripts/bootstrap.sh`, `GD/tests/gd_testkit/fake_uv.py`, `GD/tests/test_bootstrap.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_bootstrap.py` passes.

### Step 3: entry stubs name `bootstrap.sh`

The seven stubs `GD/scripts/{launch,watch_pr,flow,maint,guidance,run_record}.py` and `GD/hooks/notify.py` still check the version when started directly. Change their message to `Requires Python 3.14+, found %d.%d at %s. Fix: bash %s` with the absolute path of `scripts/bootstrap.sh`:
- in `scripts/`: `os.path.join(os.path.dirname(os.path.abspath(__file__)), "bootstrap.sh")`;
- in `hooks/notify.py`: through `os.pardir, "scripts"`.

The stubs must still parse as Python 3.7. Write the test change first: `EntryStubs.TOO_OLD` in `GD/tests/gd_testkit/entry_stubs.py` matches the new text.

Files: `GD/scripts/launch.py`, `GD/scripts/watch_pr.py`, `GD/scripts/flow.py`, `GD/scripts/maint.py`, `GD/scripts/guidance.py`, `GD/scripts/run_record.py`, `GD/hooks/notify.py`, `GD/tests/gd_testkit/entry_stubs.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py` passes (with an old Python available, `OLD_PYTHON` or `python3.9`+).

### Step 4: health report in `launch.py --ensure-config`

Write the tests first in a new `GD/tests/test_project_python.py`. Cases:
- the source label comes from `GATED_DEV_PYTHON_SOURCE`, or is `started directly` without it;
- no folder: one `python:` line only;
- folder healthy;
- `bin/python` missing;
- a dangling link;
- a link resolving outside the folder;
- a probe that fails or reports < 3.14.

Each broken case gives the second line with `--force`. The probe goes through an injected `run`, so no real interpreter is needed. Add cases to `GD/tests/test_launch_cli.py` with `LaunchProject`:
- `--ensure-config` and `--ensure-config --dry-run` print the `python:` line on stdout; check whether any existing test asserts an empty stdout, and adapt it;
- a broken `<root>/.gep-sw-venv` adds the fix line and keeps exit 0;
- a real `--ensure-config` adds `/.gep-sw-venv/` to `.git/info/exclude` when the folder exists, and does not when it is absent;
- a ticket launch (not `--ensure-config`) prints no `python:` line.

New class `ProjectPython` in `GD/scripts/gated_dev/project_python.py`, one class with instance methods:
- Constants: `FOLDER = ".gep-sw-venv"`, `EXCLUDE = "/.gep-sw-venv/"`, `SOURCE_ENV = "GATED_DEV_PYTHON_SOURCE"`, `BOOTSTRAP = Path(__file__).resolve().parents[1] / "bootstrap.sh"`.
- `__init__(self, root, *, executable: str, version: tuple[int, int, int], env: Mapping[str, str], run: ProcessRunner.Run)`.
- `problem(self) -> str | None`: `None` when the folder is absent or healthy, else the reason (`bin/python is missing`, `bin/python resolves outside the folder (<path>)`, `bin/python does not run`, `bin/python is Python X.Y`). When `executable` resolves to the folder's own `bin/python`, there is no probe. Otherwise run `[bin/python, -I, -B, -c, <probe>]`; a `LaunchError` counts as `does not run`.
- `lines(self) -> list[str]`:
  - `python: <executable> (<x.y.z>, <source>)`;
  - with a problem, also `python: <root>/.gep-sw-venv is broken (<reason>); fix: bash <BOOTSTRAP> --force --cwd <root>`.

`LaunchCli.main`:
- with `opts["ensureConfig"]`, before `return 0`, print `ProjectPython(root, executable=sys.executable, version=tuple(sys.version_info[:3]), env=env, run=run).lines()` through `out`, for real and dry runs alike;
- `TicketProject.ensure_config` calls `self._exclude(ProjectPython.EXCLUDE)` when `<root>/.gep-sw-venv` exists, so it is idempotent and skipped on a dry run, because a dry run does not call it.

Update the docstring and `USAGE` text of `--ensure-config` ("also reports the Python in use").

Files: `GD/scripts/gated_dev/project_python.py`, `GD/scripts/gated_dev/launch/launch_cli.py`, `GD/scripts/gated_dev/launch/ticket_project.py`, `GD/tests/test_project_python.py`, `GD/tests/test_launch_cli.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_project_python.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes.

### Step 5: first use in `/ticket`, `/ticket-flow`, `/launch`; interpreter in `/ticket --status`

Write the test first: new `GD/tests/test_first_use_python.py`. For each of the three SKILL.md files it checks:
- the text contains `**Create \`.gep-sw-venv\` now`, `**Abort**`, `bootstrap.sh" --cwd <root>` and the sentence ``--auto-approve` does not answer``;
- every `bootstrap.sh"` span has only the flags `--cwd` and `--force`;
- `/ticket` section 2 runs `launch.py" --ensure-config --dry-run --cwd <root>`, parsed with `LaunchCli.parse_args` (the `ensureConfig` and `dryRun` options set).

Skill text. Add one paragraph, **No Python 3.14 (first use)**, in each skill's rules, in place of "show that line and stop":
- When a script exits 3 with `Requires Python 3.14+`, ask with `AskUserQuestion`: **Create `.gep-sw-venv` now (recommended)** · **Abort**. `--auto-approve` does not answer this question.
- Create: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/bootstrap.sh" --cwd <root>`. Add `--force` when the line says `bootstrap.sh --force`. Print its JSON line, run the failed command again and go on.
- A bootstrap exit 3 (no `uv`) or any other failure, a second `Requires Python 3.14+`, or Abort: show the line and stop.
- When the line names `GATE_INFRA_PYTHON`, do not ask: show it and stop.
- Read-only modes (`/ticket --status`, `/ticket-flow --status` and `--dry-run`) never ask: they show the line and stop.

Changes per file:
- `GD/skills/ticket/SKILL.md`:
  - section 0 rule (line 33): keep the exception for 3a and 9d;
  - section 0 step 2: replace "show that line and go on with the file as it is" with the first-use question;
  - section 2: add "the interpreter: the `python:` lines of `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --ensure-config --dry-run --cwd <root>` (read-only), or its `Requires Python 3.14+` line".
- `GD/skills/ticket-flow/SKILL.md`: the rules bullet.
- `GD/skills/launch/SKILL.md`: the intro line. The question may come at the dry run of step 1, because that is the start of the launch.

Files: `GD/skills/ticket/SKILL.md`, `GD/skills/ticket-flow/SKILL.md`, `GD/skills/launch/SKILL.md`, `GD/tests/test_first_use_python.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_first_use_python.py plugins/gated-dev-simple-workflow/tests/test_run_sh.py` passes (the latter keeps "no direct Python" in the docs).

### Step 6: headless `/ticket-retro --force` and the retro triggers

Write the tests first. Extend `GD/tests/test_retro_skill.py`, section `3. Where it runs`:
- the host rule (`TERM_PROGRAM`, `ORCA_TERMINAL_HANDLE`, `ITERM_SESSION_ID`, `plain`);
- the refusal from `maint.py" status --cwd <root>` (`running`, `prOpen`) even with `--force`;
- `git -C <root> fetch origin <base>`;
- `<n>` from the status log entry + 1;
- the id loop over local and `origin` branches and the directory;
- the `/.claude/worktrees/` exclude line;
- exactly `git -C <root> worktree add --no-track -b maint/retro-<id> <root>/.claude/worktrees/maint-retro-<id> origin/<base>`;
- "never switched";
- "section 5 ... in this session".

Extend `GD/tests/test_retro_triggers.py`. Both triggers (`/ticket` 9d step 4, `/ticket-flow` 1 step 6):
- name the plain-host path `/ticket-retro --force` "in this session" and a fourth line `Retrospective run in this session: <branch>`;
- keep the existing commands, lines and "never a stop" rules (the existing assertions stay);
- in `/ticket-flow`, `--dry-run` never runs it.

`GD/skills/ticket-retro/SKILL.md`:
- **Section 0:**
  - add `<base>` (config `baseBranch`; else `git symbolic-ref --short refs/remotes/origin/HEAD` without `origin/`; else `main`), as in `/claude-md-review` section 2 step 3;
  - add the host rule of `/claude-md-review` section 2 step 4 (environment only);
  - add the rule: "When nobody can answer a question (a CI job or a scheduled task), take its Abort option (section 10)".
- **Section 3, "Due, or `--force`":**
  - Host `orca`/`iterm` keeps `launch.py --maint retro --cwd <root>`.
  - Host `plain` gets numbered steps mirroring `/claude-md-review` section 5 step 3:
    1. status refusal (`running` or `prOpen`: print and stop; `--force` never overrides);
    2. `git -C <root> fetch origin <base>` (failure: report and stop);
    3. `<n>` = `n` of the `retro` log entry of `maint.py" status --cwd <root>` + 1 (1 without one; status reads the log from `origin/<base>`);
    4. `<id>` = `<n>`, `<n>-2`, ... while `maint/retro-<id>` exists locally or on `origin`, or `<root>/.claude/worktrees/maint-retro-<id>` exists;
    5. exclude line `/.claude/worktrees/`;
    6. the `worktree add` above;
    7. continue with section 5 in `<wt>`, in this session. No launch is recorded; section 5 step 1 then takes `HEAD`.
  - Update the "the retrospective runs in the new tab" sentence accordingly.
- **Section 5 intro:** `<wt>` is the worktree of section 3 (headless) or `git rev-parse --show-toplevel`.

`GD/skills/ticket/SKILL.md` 9d step 4 and `GD/skills/ticket-flow/SKILL.md` 1 step 6, on `"due": true`:
- host `orca`/`iterm` (environment rule): launch as now;
- host `plain`: run the retrospective in this session with the `ticket-retro` skill and `--force`. Its section 3 headless path creates the worktree. Print `Retrospective run in this session: <branch> (<merged as <sha> | PR <url> | no tickets | aborted>)` and go on;
- the retrospective's own questions are its own;
- an abort or a failure of it is the warning line; the trigger itself still never stops and never asks;
- `/ticket-flow` `--dry-run` only prints what would run.

Keep the renumbering asserted by the trigger tests (steps 3/4/5 of 9d; steps 6/7/8 of the flow start).

Files: `GD/skills/ticket-retro/SKILL.md`, `GD/skills/ticket/SKILL.md`, `GD/skills/ticket-flow/SKILL.md`, `GD/tests/test_retro_skill.py`, `GD/tests/test_retro_triggers.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_retro_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_triggers.py plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py` passes.

### Step 7: `references/maintenance.md`: headless launch and a tested CI cron example

Write the test first: new `GD/tests/test_scheduling_example.py`. It extracts the single ```` ```yaml ```` block of the `## Scheduling` section, then reads the `run:` steps line by line (no YAML library) and checks:
- every `bash "$PLUGIN/scripts/<name>"` names a file that exists in `GD/scripts/`;
- `maint.py` argv parses with `MaintCli.parse_args` (use the `_maint_cli()` pattern of `test_retro_skill.py`), with `"$GITHUB_WORKSPACE"` replaced;
- `bootstrap.sh` has only `--cwd`/`--force`;
- the `bootstrap.sh` line comes before the first `run.sh` line;
- `due --kind retro` and `due --kind claude-md` both appear;
- the `claude` calls use `-p`, `--plugin-dir "$PLUGIN"` and prompts ending in `ticket-retro --force` and `claude-md-review --force`;
- no `--force` on any `git push` and no named MCP server.

Doc changes:
- **`## Launch`:** outside Orca and iTerm2, `launch.py --maint` still needs `--dry-run`, but `/ticket-retro --force` and `/claude-md-review --force` run headless: worktree `maint/<kind>-<id>` under `<root>/.claude/worktrees/`, in the same session, no launch recorded.
- **`## Scheduling`:**
  - Option 1: on a plain host the retro trigger runs the retrospective in the session; the CLAUDE.md trigger is still only a "skipped" line there.
  - Option 3: the example, a GitHub Actions workflow for the project repo, with:
    - `schedule` cron + `workflow_dispatch`;
    - `permissions: contents: write, pull-requests: write`;
    - `env` `ANTHROPIC_API_KEY` secret, `GH_TOKEN: ${{ github.token }}`, `PLUGIN: ${{ runner.temp }}/gep-claude-marketplace/plugins/gated-dev-simple-workflow`;
    - steps:
      1. `actions/checkout@v4` with `fetch-depth: 0`;
      2. `astral-sh/setup-uv@v6`;
      3. install Claude Code (the command from the current Claude Code docs) and `git clone --depth 1 https://github.com/gep/gep-claude-marketplace "$RUNNER_TEMP/gep-claude-marketplace"`;
      4. `bash "$PLUGIN/scripts/bootstrap.sh" --cwd "$GITHUB_WORKSPACE"`;
      5. a git identity;
      6. per kind: `if bash "$PLUGIN/scripts/run.sh" "$PLUGIN/scripts/maint.py" due --kind <kind> --fetch --cwd "$GITHUB_WORKSPACE" | jq -e '.due' >/dev/null; then claude -p "/gated-dev-simple-workflow:<skill> --force" --plugin-dir "$PLUGIN" --permission-mode acceptEdits --allowedTools ...; fi`.
  - Before writing the `--allowedTools` syntax, check it with `claude --help`, which is read-only. Today `-p`, `--plugin-dir`, `--permission-mode` and `--allowedTools` exist.
  - Say that the CI clone has no local config, so the defaults apply. Developers who leave maintenance to CI set `retro.enabled: false` / `claudeMd.enabled: false` in their local clone. Neutral names only.
- **`## Retrospective session`:** the headless path and the Abort-when-unanswerable rule.

Files: `GD/skills/ticket/references/maintenance.md`, `GD/tests/test_scheduling_example.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_scheduling_example.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py` passes.

### Step 8: docs sync and version bump

Write the test change first: `GD/tests/test_retro_docs.py::test_plugin_json_and_catalog_agree_on_the_release` expects plugin `1.8.0` and catalog `metadata.version` `1.9.0`. Add to `test_first_use_python.py`: the README documents `bootstrap.sh`, `.gep-sw-venv` and the lookup order, and the root `CLAUDE.md` names `bootstrap.sh`.

Then update:
- **`GD/README.md`:**
  - Notifications: the hook's lookup order.
  - Maintenance sessions / Retrospective: headless `--force`.
  - Requirements: `bash scripts/bootstrap.sh` with `uv` first, then the manual alternatives.
  - "One Python launcher": keep it as history.
  - New history section `### Project-local Python and headless maintenance (1.8.0, December 2026)`: why `.gep-sw-venv` is in the main checkout, why `--no-bin`, why `GATE_INFRA_PYTHON` does not fall through, `-I -B` probes, inline retro on a plain host.
- **`GD/skills/ticket/references/config.md`:** the `retro.enabled` / `claudeMd.enabled` row mentions CI with a local `false`. The `.gep-sw-venv` folder is next to the config, git-ignored the same way.
- **`GD/skills/ticket/references/guidance.md`:** exit-3 row (`run.sh` message names `bootstrap.sh`).
- **Root `CLAUDE.md`:**
  - the `run.sh` bullet: order `GATE_INFRA_PYTHON`, `<main>/.gep-sw-venv/bin/python`, `python3.14`, `python3`; older than 3.14 skipped; exit-3 line names `bootstrap.sh`; `scripts/bootstrap.sh` creates the folder with `uv`;
  - the maintenance bullet: headless `/ticket-retro --force`.
- **Version:** `GD/.claude-plugin/plugin.json` `1.7.0` → `1.8.0`, and `.claude-plugin/marketplace.json` gated-dev entry `1.8.0` with the same description and `metadata.version` `1.8.0` → `1.9.0`. The description adds one sentence: "Finds a project-local Python 3.14 in .gep-sw-venv, created with uv by scripts/bootstrap.sh, and runs /ticket-retro headless outside Orca and iTerm2."

Files: `GD/README.md`, `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/guidance.md`, `CLAUDE.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `GD/tests/test_retro_docs.py`, `GD/tests/test_first_use_python.py`

Check: `jq . .claude-plugin/marketplace.json`, `claude plugin validate .`, and `uv run pytest plugins/gated-dev-simple-workflow` pass.

## Tasks

### Task T1: Interpreter lookup and bootstrap

Steps: 1, 2

Read first: `GD/tests/gd_testkit/fake_bin.py`, `GD/tests/gd_testkit/pythons.py`, `GD/tests/gd_testkit/git_repo.py`, `GD/tests/gd_testkit/isolated_env.py`, `GD/scripts/gated_dev/launch/ticket_project.py` (only `_exclude`), the paragraph "The `uv` options, as checked" in step 2 of this plan.

Provides:
- `bash GD/scripts/run.sh <script> [args]`. Order: `GATE_INFRA_PYTHON` (sole candidate when set), `<main>/.gep-sw-venv/bin/python`, `python3.14`, `python3`; each probed with `-I -B -c` for >= 3.14. It exports `GATED_DEV_PYTHON_SOURCE` ∈ {`GATE_INFRA_PYTHON`, `.gep-sw-venv`, `python3.14`, `python3`}. Exit 3 with one stderr line starting `Requires Python 3.14+, ` and naming `bootstrap.sh` (`bootstrap.sh --force` for a broken folder).
- `bash GD/scripts/bootstrap.sh [--cwd DIR] [--force]`. stdout is one line `{"python": "<root>/.gep-sw-venv/bin/python", "created": true|false}`. Exit codes: 0 ok, 1 failure (broken folder without `--force`: one line naming `--force`), 2 usage, 3 no `uv`.
- Test helpers `gd_testkit.fake_python.FakePython` and `gd_testkit.fake_uv.FakeUv`.

Tier: godzilla - every script and the hook start through `run.sh`; the shell logic (git common dir, version probes, cleanup with `rm -rf`, JSON on stdout) and the faithful fakes for `uv` and old interpreters are easy to get subtly wrong.

### Task T2: Stub messages and health report

Steps: 3, 4

Read first: `GD/scripts/gated_dev/launch/launch_cli.py`, `GD/scripts/gated_dev/process_runner.py`, `GD/tests/gd_testkit/launch_project.py`, `GD/tests/test_entry_stubs.py`

Provides:
- `gated_dev.project_python.ProjectPython(root, *, executable, version, env, run)` with `.problem() -> str | None` and `.lines() -> list[str]`, and constants `FOLDER`, `EXCLUDE`, `SOURCE_ENV`, `BOOTSTRAP`.
- `launch.py --ensure-config [--dry-run] --cwd <root>` prints on stdout `python: <exe> (<x.y.z>, <source>)` and, for a broken folder, `python: <root>/.gep-sw-venv is broken (<reason>); fix: bash <GD>/scripts/bootstrap.sh --force --cwd <root>`. The exit code is unchanged.

Tier: workhorse - one new class, a CLI addition and a mechanical message change in seven stubs, all fully specified.

### Task T3: Skill texts: first use and headless retrospective

Steps: 5, 6

Read first: `GD/skills/claude-md-review/SKILL.md` (sections 2 and 5, the headless pattern), `GD/skills/ticket-retro/SKILL.md`, `GD/skills/ticket/SKILL.md` (sections 0, 2, 3a, 9d), `GD/skills/ticket-flow/SKILL.md`, `GD/skills/launch/SKILL.md`, `GD/tests/test_retro_skill.py`, `GD/tests/test_retro_triggers.py`

Provides: The SKILL texts with the first-use question and the headless retro path. Section numbers stay as they are, so the later docs can refer to `/ticket-retro` section 3 (headless) and `/ticket` 9d step 4.

Tier: workhorse - Markdown and doc tests that follow an existing pattern (`/claude-md-review` section 5 step 3), but in three skills whose step numbering is asserted by tests.

### Task T4: Maintenance reference, CI example, docs and release

Steps: 7, 8

Read first: `GD/skills/ticket/references/maintenance.md`, `GD/tests/test_retro_docs.py`, `GD/tests/test_retro_skill.py` (`_maint_cli`, `invocations`), `GD/README.md` (sections "Maintenance sessions", "Retrospective", "Notifications", "Design decisions and history", "Requirements"), root `CLAUDE.md`

Provides: None

Tier: workhorse - documentation, one extraction test and a version bump; the CI example needs care with the Claude Code flags.

## Gated operations

None. The steps only edit files in the worktree, run the test suite, `ruff`, `jq` and `claude plugin validate`, and commit locally. `bootstrap.sh --force` and the failure cleanup run `rm -rf` inside the script, which no gate sees on its own. The tests run them only on temporary directories.

## Verification

```bash
cd <WORKTREE>
claude plugin validate .
jq . .claude-plugin/marketplace.json
uv run ruff check .
uv run pytest plugins/gated-dev-simple-workflow
env -u TYPESAFE_API_KEY uv run pytest
```

Optional, by hand, for AC1 with the real `uv`. Never run it with this repo as `--cwd`: that would create the folder in this clone's main checkout.

```bash
S=$(mktemp -d); git -C "$S" init -q; git -C "$S" commit -q --allow-empty -m init
bash plugins/gated-dev-simple-workflow/scripts/bootstrap.sh --cwd "$S"
bash plugins/gated-dev-simple-workflow/scripts/bootstrap.sh --cwd "$S"   # "created": false
(cd "$S" && bash <WORKTREE>/plugins/gated-dev-simple-workflow/scripts/run.sh <WORKTREE>/plugins/gated-dev-simple-workflow/scripts/launch.py --ensure-config --cwd "$S")
git -C "$S" status --porcelain   # empty
```

## Risks

- **Tests reaching the real main checkout.** This repo's main checkout may already hold a `.gep-sw-venv`. Every new `run.sh`, `run-python.sh` and `bootstrap.sh` test passes an explicit `cwd` in a temporary repo and links `git` into the fake PATH only there. The existing tests keep a PATH without `git`, so the folder step is skipped.
- **`GATE_INFRA_PYTHON` does not fall through.** When it is set but unusable, `run.sh` exits 3 instead of trying the folder. This keeps the existing "explicit wins" test and the meaning of an explicit choice. The ticket says "`GATE_INFRA_PYTHON` still wins", and the message names the variable, so the skills do not offer the bootstrap for it.
- **`uv` versions.** `--no-bin` exists only since uv 0.8, the version that made the `~/.local/bin` install the default. An older uv rejects it: the error passes through (exit 1), and the README tells you to update `uv`. `--no-config` keeps a project's `uv.toml` and `UV_PYTHON` pins out of the build, together with explicit targets.
- **Main checkout detection.** It needs git >= 2.31 for `--path-format=absolute`. A repository whose common dir is not `<checkout>/.git` (bare repo, `--separate-git-dir`, submodule) skips the folder in `run.sh`, and `bootstrap.sh` refuses with one line. The Python health check uses `TicketProject.find_root`, which equals `<common>/..` for normal checkouts.
- **Startup cost.** Each script start runs one extra `-I -B -c` probe, about 30 ms. That is acceptable for skills and the `Notification` hook.
- **`--force` deletes.** `rm -rf` is guarded by the folder name and a non-empty root. Failure cleanup removes only a folder this run created.
- **Headless retro records no launch.** This mirrors `/claude-md-review` section 5 step 3. A second headless start in parallel is not refused by `running`. The worktree directory and the branch-exists checks still give it a new id.
- **Inline retrospective blocks the session.** On a plain host the trigger in `/ticket` 9d and `/ticket-flow` runs the whole retrospective before the cleanup or the next pick goes on. This is the spec's working assumption for open question 1. The retrospective's own questions are the only new stops, and in CI an unanswerable question ends as Abort.
- **CLAUDE.md trigger stays as is.** I read AC10 and the ticket's "the retrospective is skipped" as the retro triggers only. The CLAUDE.md review triggers keep their `skipped` line on a plain host, because the `/claude-md-review` headless path is out of scope. A reviewer who reads AC10 more widely should raise it at plan approval.
- **CI example.** Claude Code's install command and flag syntax can change. The test checks only what the repo controls: script paths, `maint.py` arguments, bootstrap first, prompts. `--allowedTools` is checked against `claude --help` when it is written. No provider or MCP names appear.
- **Version pins.** `test_retro_docs.py` pins the release. It moves to 1.8.0 / 1.9.0 in step 8, together with `plugin.json` and the catalog, so the suite stays green.

## Dev tier

godzilla - 8 steps in 4 tasks touching about 35 files: two launch scripts that every script and hook depend on, a new bootstrap script with careful shell semantics (common dir, `-I -B` probes, guarded `rm -rf`, one-line JSON), new test fakes for `uv` and old interpreters, a new Python class, and coordinated changes to five skills, the references, the README, CLAUDE.md and the release metadata. T1 needs godzilla; the other tasks are workhorse.
