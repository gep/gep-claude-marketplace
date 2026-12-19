# Plan: WF-2 Committed run record (`run.json`) per ticket

All paths below are repo-relative; `GD` = `plugins/gated-dev-simple-workflow`. New Python follows CLAUDE.md: classes with instance methods, one class per file (module named after the class), constants as class attributes, few `@staticmethod`/`@classmethod`. Tests come first in every code step. New package: `GD/scripts/gated_dev/run_record/` (mirrors `gated_dev/guidance/`).

Record design fixed by this plan (spec "In scope" 1 to 9, "Assumptions"):

- New `state.json` keys: `startedAt` (ISO-8601 UTC, kickoff), `guidanceCommit` (sha or `null`, kickoff), `guidanceFiles` (list of guidance file names such as `plan.md`, appended when a prompt gets `PROJECT_GUIDANCE=`). States without them give `startedAt: null`, `guidance: {"commit": null, "files": []}`.
- `run.json` key order (exactly): `version` (1), `ticket`, `title`, `baseBranch`, `startedAt`, `completedAt`, `mode` (state `mode`, `heavy` when absent), `modeHistory` (entries keep `from`, `to`, `by`, `stage`, `reason` when present; `at` dropped), `planAutoApproved` (`state.planAutoApproved is True`), `delivery` (`"merge"` when `state.autoMerge is True`, else `"pr"`), `devTier` (string or `null`), `tasks` (`[{"task": "T1", "tier": "pawn"}]` from `taskTiers`, natural order via `TicketKey`), `devTierHistory` (keep `from`, `to`, `stage`, `task`, `reason` when present; `at` dropped), `reviewRounds` (= `len(findings)`), `findings` (`[{"round", "critical", "important", "minor", "verdict"}]`, one per commit that adds or changes `review.md` in `<baseRef>..HEAD`, oldest first, numbered from 1), `decisions` (`{"count": n, "byStage": {stage: n}}`, keys sorted, an entry without `stage` counts as `"unknown"`), `warnings` (keep `stage`, `command`, `reason`, `file` when present; `at` dropped), `prFeedbackRounds` (number of tracked files `pr-feedback-<n>.md` in the ticket dir, `git ls-files`), `guidance` (`{"commit", "files"}`, files sorted and unique), `pluginVersion` (`version` of the plugin's own `.claude-plugin/plugin.json`).
- Never in the record: `worktree`, `host`, `watch`, `tracker`, `rules`, `merge`, `prUrl`, decision texts, any `at`. Every string goes through a path scrubber: the worktree path becomes repo-relative (`<wt>/x` -> `x`, `<wt>` alone -> `.`), the home directory becomes `~`, any remaining absolute path token becomes `<path>`.
- Serialisation: `json.dumps(record, indent=2, ensure_ascii=False) + "\n"`, insertion order as above (no `sort_keys`).
- Idempotence: the writer compares the new record with the existing `run.json` as parsed data, ignoring `completedAt`. Equal: the file is not touched (outcome `unchanged`; a formatter's whitespace survives). Different, missing or unreadable: written with `completedAt` = now (outcome `written`).
- Commit subject in SKILL.md section 9a: `docs(<KEY>): add run record` when the file is not yet tracked, `docs(<KEY>): update run record` when it is; section 9b always `docs(<KEY>): update run record`.
- Writer failure (exit 2, `Requires Python 3.14+`) is not a stop: a `run-record` warning, the run continues without a record (like a failed guidance check).
- Spec AC 7 names the reviewer text while "Out of scope" says the agents are not changed. This plan follows AC 7 narrowly: one check line in `agents/ticket-reviewer.md` only; spec, planner and dev agents stay unchanged.

## Mode

keep

## Steps

### Step 1: `RunRecord` reader and `RunRecordError`

Write the tests first in `GD/tests/test_run_record.py` (reader part), then the classes.

- `RunRecordError(Exception)` in `run_record_error.py`: the message is what the CLI prints.
- `RunRecord` in `run_record.py`: `RunRecord(text: str)` parses and validates in the constructor and raises `RunRecordError` on: invalid JSON (`invalid JSON: <detail>`), a non-object (`not a JSON object`), no `version` (`missing version`), a `version` other than the integer 1 (`unknown version <v>; this plugin reads version 1`), a missing key (`missing key <k>`), an unknown key (`unknown key <k>`), a wrongly typed value (`<k>: expected <type>`). Never returns partial data. Type rules: ints with `type(x) is int` (bool is not an int); `startedAt`, `devTier` and `guidance.commit` string or null; `mode` in heavy/medium/light; `delivery` in pr/merge; `modeHistory`, `devTierHistory`, `warnings` lists of objects with string values; `tasks` list of `{task: str, tier: str}`; `findings` list of objects with exactly `round`, `critical`, `important`, `minor` (non-negative ints) and `verdict` (`PASS`, `CHANGES_REQUIRED` or null); `reviewRounds` and `prFeedbackRounds` non-negative ints; `decisions` exactly `{count: int, byStage: {str: int}}`; `guidance` exactly `{commit, files: [str]}`.
- Class attributes `VERSION = 1` and `KEYS` (the key order above). Properties named in `Provides` of task T1; `data()` returns a deep copy in key order.
- `__init__.py` with a one-line docstring.

Tests: a full valid record round-trips through every property and `data()`; each rejection case above (parametrised) raises `RunRecordError` whose message names the problem; `version: 2`, `version: "1"` and `version: true` are rejected.

Files: `GD/scripts/gated_dev/run_record/__init__.py`, `GD/scripts/gated_dev/run_record/run_record.py`, `GD/scripts/gated_dev/run_record/run_record_error.py`, `GD/tests/test_run_record.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes; `uv run ruff check .` clean.

### Step 2: `ReviewFile` counts and `PathScrubber`

Tests first in `GD/tests/test_run_record_units.py`.

- `ReviewFile(text)` in `review_file.py`: `counts()` returns `{"critical": n, "important": n, "minor": n}`: the lines starting with `- ` between `## Critical` / `## Important` / `## Minor` and the next `## ` heading ("None" counts 0; `## Guidance not applied` and other sections are not counted; a missing section counts 0). Property `verdict`: `PASS` or `CHANGES_REQUIRED` from the last non-empty line `VERDICT: <x>`, `None` otherwise.
- `PathScrubber(worktree: str | None, home: str | None)` in `path_scrubber.py`: `text(value)` replaces `<worktree>/` with `` and a bare `<worktree>` with `.`, then `<home>` with `~`, then every remaining token matching POSIX `(?<![\w.~:/-])/[^\s/'"`]+/[^\s'"`]*` (at least two segments, so `/ticket` and URLs stay) or Windows `(?<![\w])[A-Za-z]:[\\/][^\s'"`]*` with `<path>`. `value(obj)` applies `text` to every string in nested dicts and lists (keys untouched) and returns a new object.

Tests: counts for a review with findings in all three sections, one with "None" everywhere, one with a `## Guidance not applied` section and extra `- ` lines in it; verdict PASS / CHANGES_REQUIRED / missing. Scrubber: worktree prefix, bare worktree, home, a leftover `/var/x/y` and `C:\x` become `<path>`, `https://github.com/a/b`, `pawn -> workhorse`, `a/b` and `/ticket` are unchanged.

Files: `GD/scripts/gated_dev/run_record/review_file.py`, `GD/scripts/gated_dev/run_record/path_scrubber.py`, `GD/tests/test_run_record_units.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes; ruff clean.

### Step 3: `ReviewHistory` and `RunRecordWriter`

Tests first. Add the test helper `RunRecordRepo` (`GD/tests/gd_testkit/run_record_repo.py`, built on `GitRepo`): a temp repo with a `main` commit, a ticket branch `PROJ-1/demo`, a ticket dir `docs/tickets/PROJ-1/`, methods to commit a `review.md` text, commit a `pr-feedback-<n>.md`, and write an (untracked) `state.json` from a dict; fixture states use `baseRef: "main"`.

- `ReviewHistory(worktree: str, review_path: str, base_ref: str, run: ProcessRunner.Run)` in `review_history.py`: `rounds()` returns a `ReviewFile` per commit of `git -C <wt> log --reverse --diff-filter=AM --format=%H <base_ref>..HEAD -- <review_path>`, read with `git -C <wt> show <sha>:<review_path>`, oldest first.
- `RunRecordWriter` in `run_record_writer.py`: `RunRecordWriter(state_path: Path, *, run: ProcessRunner.Run, plugin_json: Path, now: Callable[[], datetime], home: str | None)`. It reads `state.json` (must be a JSON object with string `ticket`, `title`, `baseBranch`; `baseRef` defaults to `origin/<baseBranch>`; any other problem raises `RunRecordError`), finds the worktree with `git -C <ticket dir> rev-parse --show-toplevel` and the ticket dir prefix with `--show-prefix`, counts tracked `pr-feedback-<n>.md` with `git -C <wt> ls-files -- <prefix>`, reads `pluginVersion` from `plugin_json`. `build()` returns the record dict (key order of the design above, scrubbed with `PathScrubber(<toplevel and state.worktree>, home)`, `completedAt` set by `write`). `write()` returns `("written" | "unchanged", <run.json path>)`, applying the idempotence rule above, and validates the output through `RunRecord` before writing (a writer bug can never produce an unreadable file). Git failures (`LaunchError` from the runner) become `RunRecordError` with the git message.

Tests (real temp git repo, fixed clock): fixture states for light mode without review (`reviewRounds: 0`, `findings: []`), a raised mode (`modeHistory` entry kept, `at` dropped), a tier promotion (`devTierHistory` with `task`, `tasks` from `taskTiers` in natural order `T2` before `T10`), two review rounds (two `findings` entries with counts and verdicts of the two committed `review.md` versions; a later uncommitted edit of `review.md` is ignored), skipped checks (`warnings` without `at`), a state without `startedAt` (`startedAt: null`, no error), `prFeedbackRounds` = 2 with two committed feedback files (an untracked third is not counted), `delivery` `merge` with `autoMerge: true`, `guidance` from `guidanceCommit`/`guidanceFiles` and the default without them, `decisions.byStage` counts. AC 4: a state with `worktree`, `host`, `watch`, `tracker`, decision texts and a warning whose `command`/`reason` contain the worktree path and the home directory: the output text contains none of the worktree path, the home path, the decision texts or the keys `worktree`, `host`, `watch`, and no string value (walked recursively) starts with `/` or a drive letter. Idempotence: `write()` twice gives `unchanged` and byte-identical content even with a later clock; a whitespace-reformatted file is left as is; a changed state gives `written` with the new `completedAt`; an unreadable existing file is replaced. `pluginVersion` equals the real `GD/.claude-plugin/plugin.json` version.

Files: `GD/scripts/gated_dev/run_record/review_history.py`, `GD/scripts/gated_dev/run_record/run_record_writer.py`, `GD/tests/gd_testkit/run_record_repo.py`, `GD/tests/test_run_record.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes; ruff clean.

### Step 4: `run_record.py write` CLI and entry stub

Tests first.

- `RunRecordCli` in `run_record_cli.py`, modelled on `GuidanceCli`: `run_record.py write --state <path>`; `--help` prints `Usage: run_record.py ...` and exits 0. Success prints one JSON line `{"outcome": "written" | "unchanged", "file": "<repo-relative path of run.json>"}` and exits 0. Usage errors (no command, unknown command, missing `--state` or its value, unknown option) print `{"outcome": "usage", "message": ...}`, the usage text on stderr, exit 2. `RunRecordError`, `LaunchError`, `OSError` print `{"outcome": "error", "message": ...}`, exit 2. `plugin_json` defaults to the plugin root found from the module's own path (`Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"`), `home` to `os.path.expanduser("~")`, `now` to UTC now (`%Y-%m-%dT%H:%M:%SZ`). Module-level `main()` like `guidance_cli.main`.
- Entry stub `GD/scripts/run_record.py`: a copy of `scripts/guidance.py` that imports `gated_dev.run_record.run_record_cli.main`.
- Test kit: add the stub to `EntryStubs.STUBS` (`(GD / "scripts" / "run_record.py", "run_record")`) and `Entrypoints.run_record()`; add `test_314_run_record_stub_hands_over_to_the_real_package` (P15, `--help`) to `test_entry_stubs.py`.
- Root `pyproject.toml`: add `scripts/run_record` to the `{...}` list of the gated-dev per-file-ignores (`UP031`, `UP036`), as for the other stubs.
- AC 1 test in `test_run_record.py`: `bash GD/scripts/run.sh GD/scripts/run_record.py write --state <tmp repo>/docs/tickets/PROJ-1/state.json` (via subprocess with `Entrypoints.env()`) creates `run.json`, valid JSON with `"version": 1` and every key of `RunRecord.KEYS` in order; a second run prints `unchanged` and leaves the bytes identical. CLI unit tests for usage, error (missing state file, state not an object) and help, in process.

Files: `GD/scripts/gated_dev/run_record/run_record_cli.py`, `GD/scripts/run_record.py`, `GD/tests/gd_testkit/entry_stubs.py`, `GD/tests/gd_testkit/entrypoints.py`, `GD/tests/test_entry_stubs.py`, `GD/tests/test_run_record.py`, `pyproject.toml`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes; `uv run ruff check .` clean.

### Step 5: Orchestrator and reviewer texts

Tests first: new `GD/tests/test_run_record_skill.py` (helpers `_section`/`_subsection` as in `test_agent_guidance.py`; module-level functions only, no helper class needed) asserting the texts below. Then edit `GD/skills/ticket/SKILL.md`:

- "Rules that hold everywhere": add `startedAt`, `guidanceCommit` and `guidanceFiles` to the keys every `state.json` write keeps; name `scripts/run_record.py` among the plugin scripts.
- Section 3 step 6: the state gets `startedAt` (ISO-8601 UTC, now) and `guidanceCommit` (`git -C <wt> log -1 --format=%H -- <workflowDir>/guidance/`, `null` when it prints nothing) and `guidanceFiles: []`.
- Section 4 "Project guidance": when the `PROJECT_GUIDANCE=` line is added, append `<role>.md` to `state.guidanceFiles` unless it is already there.
- Scope check: `<ticketsDir>/<KEY>/run.json` is the orchestrator's file like `decisions.md`: a stage agent that creates or changes it fails the stage like a path outside the directory; only the orchestrator writes it (section 9a).
- Section 9a: insert a new step 2 **Run record** between verification (step 1) and the clean-tree check (now step 3); renumber the later steps (3 -> 4, 4 -> 5, 5 -> 6). Step 2 text: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/run_record.py" write --state <TICKET_DIR>/state.json`; it writes `run.json` from `state.json`, the committed `review.md` rounds and `pr-feedback-<n>.md` files and prints `{"outcome": "written" | "unchanged", "file"}`; `unchanged`, or `git -C <wt> status --porcelain -- <file>` empty: no commit (a re-run creates no empty commit); otherwise format `run.json` and commit it alone with an explicit pathspec, `git -C <wt> add -- <file>` then `git -C <wt> commit -m "docs(<KEY>): add run record" -m "<trailer>" -- <file>` (`docs(<KEY>): update run record` when the file was already tracked); exit 2 or `Requires Python 3.14+` is not a stop: append `{stage: "run-record", command: "run_record.py write", reason: <message>, at}` to `state.warnings`, print it, continue without a record. Both delivery paths carry the commit: it is made before the push (step 3) and before section 9e. The `## Spec & plan` bullet (now step 4) links `run.json` (when it exists) next to `ticket.md`, `spec.md` and `plan.md`.
- Update every cross-reference to the renumbered steps: the `pr-body` row of the section 0a table (`section 9a step 4`), section 9e intro (`entered from section 9a step 3`), 9e step 3 (`the PR title of section 9a step 5`), 9e step 3 "Open a PR instead" (`continue at section 9a step 2 (run record, push and PR; the PR shows the conflict)`, so `delivery` becomes `pr`). Check with `grep -n "9a,\? step" GD/skills/ticket/SKILL.md GD/skills/ticket/references/*.md` that each reference points at the intended step; `section 9a, step 1` (verification) stays.
- Section 9: stage `complete` re-runs section 9a; the run record step then finds the record unchanged and makes no commit (no empty commit).
- Section 9b step 8.1: after the verification, write the record as in section 9a step 2 with the subject `docs(<KEY>): update run record` (it recomputes `prFeedbackRounds`, `findings`, `warnings`, `completedAt`), then the clean-tree check and the plain push, so the commit goes out with the round's commits. A round without a `change` item (which skips verification and push) still writes and commits the record after step 5; that commit stays local like the round's `pr-feedback-<n>.md` commit and goes out with the next push.
- `GD/agents/ticket-reviewer.md`, the check list of `## Your task`: one bullet saying `TICKET_DIR/run.json` is written only by the orchestrator (commits `docs(<KEY>): add run record` / `update run record`); any other change to it is a `## Critical` finding. No other agent file changes.

Tests assert: section 3 names `startedAt`, `guidanceCommit`, `guidanceFiles`; section 4 names `guidanceFiles`; the scope check names `run.json`; in section 9a the order verification step < `scripts/run_record.py" write --state` < `docs(<KEY>): add run record` < "The tree must be clean" < `git -C <wt> push -u origin`, and the `## Spec & plan` bullet names `run.json`; section 9b contains `docs(<KEY>): update run record` before `push with a plain`; section 9 mentions the run record and "no empty commit"; 9e's "Open a PR instead" continues at `section 9a step 2`; the section 0a `pr-body` row names the step that holds `## Spec & plan`; the reviewer text names `run.json`; the run_record.py invocation passes `test_run_sh.py`'s check (through `run.sh`).

Files: `GD/skills/ticket/SKILL.md`, `GD/agents/ticket-reviewer.md`, `GD/tests/test_run_record_skill.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py` passes.

### Step 6: Reference docs and README

Tests first (append to `GD/tests/test_run_record_skill.py`), then the docs:

- `GD/skills/ticket/references/config.md` "Files per ticket": row `` | `run.json` | orchestrator (run record) | in the complete stage and after each PR feedback round | `` before `state.json`.
- `GD/README.md`: the same row in the "Ticket files and run state" table; a row `Run record (`scripts/run_record.py`)` in the "What ships" table ("Writes the committed `run.json` of a finished run; later tools read it through `RunRecord`."); one sentence after the table saying what `run.json` holds and that it carries no absolute path, host or user name; a design-notes subsection `### Run record (1.3.0, December 2026)` after the guidance one (why: `state.json` vanishes with the worktree; decisions: deterministic writer, not a subagent; counts from git history of `review.md`; no texts or paths; `completedAt` kept when nothing else changed so resume makes no empty commit; reader `RunRecord` is the only way to read it; writer failure is a warning).
- `GD/skills/ticket/references/pipeline-spec.md`: stage table row `complete` writes `run.json` (own commit, before the push or the auto-merge) and reads the `review.md` history; row `addressing_review` adds the `run.json` update; §7 state JSON gets `"startedAt"`, `"guidanceCommit"`, `"guidanceFiles"` with one sentence each (a state without them: `null` / `[]`); a new short subsection in §7, "Run record (`run.json`)", with the JSON shape (the key order of this plan, example values with placeholders `PROJ-1`, `main`), the sources of each derived field, what is left out, the idempotence rule, and that only the orchestrator writes it.

Tests assert: the config.md and README rows match `^\| \`run.json\` \| orchestrator[^|]*\| in the complete stage and after each PR feedback round \|$`; README has the `### Run record (1.3.0` heading and names `scripts/run_record.py`; pipeline-spec.md names `startedAt`, `guidanceCommit`, `guidanceFiles`, `run.json`, and its shape block lists exactly `RunRecord.KEYS` in order (parse the first ```` ```json ```` block that contains `"pluginVersion"`, `json.loads` it after replacing placeholder values if needed, or match the keys with a regex); `templates/config.json` is untouched (no new config key).

Files: `GD/skills/ticket/references/config.md`, `GD/skills/ticket/references/pipeline-spec.md`, `GD/README.md`, `GD/tests/test_run_record_skill.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py` passes.

### Step 7: Version bump

Base branch values: plugin 1.2.0, marketplace `metadata.version` 1.3.0. Set `GD/.claude-plugin/plugin.json` `version` to `1.3.0`; the catalog entry in `.claude-plugin/marketplace.json` to `1.3.0`; `metadata.version` to `1.4.0`. Extend the description (identical in both files) with one sentence before "Needs Python >= 3.14.": "Commits a small run record (run.json) per finished ticket for later retrospectives." No other change.

Files: `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
Check: `jq . .claude-plugin/marketplace.json` succeeds; `jq -r '.version' plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json` prints `1.3.0`; `jq -r '.metadata.version, (.plugins[] | select(.name=="gated-dev-simple-workflow") | .version)' .claude-plugin/marketplace.json` prints `1.4.0` and `1.3.0`; `jq -e --slurpfile p plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json '(.plugins[] | select(.name=="gated-dev-simple-workflow") | .description) == $p[0].description' .claude-plugin/marketplace.json` prints `true`; `claude plugin validate .` passes.

## Tasks

### Task T1: Reader and parsing units

Steps: 1, 2
Read first: `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_problem.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_file.py`, `plugins/gated-dev-simple-workflow/tests/test_guidance.py` (first 80 lines), `plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`, `docs/tickets/WF-2/spec.md`, the design notes at the top of this plan
Provides:
- `gated_dev.run_record.run_record_error.RunRecordError(Exception)`.
- `gated_dev.run_record.run_record.RunRecord(text: str)` (raises `RunRecordError`); class attributes `VERSION = 1`, `KEYS: tuple[str, ...]` = `("version", "ticket", "title", "baseBranch", "startedAt", "completedAt", "mode", "modeHistory", "planAutoApproved", "delivery", "devTier", "tasks", "devTierHistory", "reviewRounds", "findings", "decisions", "warnings", "prFeedbackRounds", "guidance", "pluginVersion")`; properties `version`, `ticket`, `title`, `base_branch`, `started_at`, `completed_at`, `mode`, `mode_history`, `plan_auto_approved`, `delivery`, `dev_tier`, `tasks`, `dev_tier_history`, `review_rounds`, `findings`, `decisions`, `warnings`, `pr_feedback_rounds`, `guidance`, `plugin_version`; `data() -> dict` (deep copy, key order `KEYS`).
- `gated_dev.run_record.review_file.ReviewFile(text: str)`: `counts() -> dict[str, int]` with keys `critical`, `important`, `minor`; property `verdict -> str | None`.
- `gated_dev.run_record.path_scrubber.PathScrubber(worktree: str | None, home: str | None)`: `text(value: str) -> str`, `value(obj) -> obj`.
Tier: workhorse - two commit-sized units with precise rules but strict validation and regex edge cases; heavy mode needs at least workhorse.

### Task T2: Writer, git history and CLI

Steps: 3, 4
Read first: `plugins/gated-dev-simple-workflow/scripts/guidance.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_cli.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/process_runner.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/ticket_key.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/git_repo.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/guidance_cli_runner.py`, `plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`, `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md` §7 (state shape), the design notes at the top of this plan
Provides:
- `gated_dev.run_record.review_history.ReviewHistory(worktree: str, review_path: str, base_ref: str, run: ProcessRunner.Run)`: `rounds() -> list[ReviewFile]`.
- `gated_dev.run_record.run_record_writer.RunRecordWriter(state_path: Path, *, run, plugin_json: Path, now: Callable[[], datetime], home: str | None)`: `build() -> dict`, `write() -> tuple[str, Path]` (`"written"` or `"unchanged"`).
- `gated_dev.run_record.run_record_cli.RunRecordCli`, module `main()`.
- Command: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/run_record.py" write --state <abs TICKET_DIR>/state.json` -> one stdout line `{"outcome": "written" | "unchanged", "file": "<ticketsDir>/<KEY>/run.json"}`, exit 0; `{"outcome": "usage" | "error", "message": ...}`, exit 2; `--help` -> `Usage: run_record.py ...`, exit 0.
- Output file `<ticketsDir>/<KEY>/run.json` next to `state.json`.
- Test kit: `gd_testkit.run_record_repo.RunRecordRepo`, `Entrypoints.run_record()`.
Tier: workhorse - git history reading, path scrubbing of real values and the idempotence rule need care, but the contracts are fully specified; heavy mode needs at least workhorse.

### Task T3: Orchestrator and reviewer texts

Steps: 5
Read first: `plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py`, `plugins/gated-dev-simple-workflow/tests/test_run_sh.py` (the docs check at its end), `plugins/gated-dev-simple-workflow/skills/ticket/references/modes.md` §8 and §10 (only for cross-references), the design notes at the top of this plan
Provides: SKILL.md section 9a step 2 is the run record step (steps 3 to 6 follow); state keys `startedAt`, `guidanceCommit`, `guidanceFiles` as described in SKILL.md section 3 step 6 and section 4.
Tier: workhorse - one long orchestration file with renumbered steps and cross-references that must stay consistent; heavy mode needs at least workhorse.

### Task T4: Reference docs, README and version

Steps: 6, 7
Read first: `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md` sections 3, 9a, 9b (as changed by T3), `plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py` (from T3), `plugins/gated-dev-simple-workflow/scripts/gated_dev/run_record/run_record.py` (`KEYS` only), CLAUDE.md "Adding or changing a plugin"
Provides: None
Tier: workhorse - documentation and version edits fully spelled out; heavy mode needs at least workhorse.

## Gated operations

None

## Verification

Run from the worktree (`cd <WORKTREE> &&`):

1. `env -u TYPESAFE_API_KEY uv run pytest --ignore=plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` (whole suite of both plugins; `test_flow_wait.py` fails in any linked worktree, known issue #41).
2. `test_flow_wait.py` on its own in a fresh clone of the ticket branch outside the repo: `git clone -q --branch WF-2/committed-run-record-run-json-per-ticket <WORKTREE> <scratchpad>/wf2-clone && cd <scratchpad>/wf2-clone && env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_wait.py`. A pass there is recorded as a warning with #41; a failure there is a real failure.
3. `uv run ruff check .`
4. `jq . .claude-plugin/marketplace.json`
5. `claude plugin validate .`
6. `git diff --check origin/WF-1/project-guidance-layer-for-the-stage-age...HEAD`

## Risks

- Renumbering section 9a breaks cross-references (section 0a `pr-body` row, section 9e intro, step 3 and the "Open a PR instead" fallback). Step 5 lists every reference found by grep and the tests pin the important ones.
- An auto-merge that falls back to a PR would keep `delivery: "merge"`. The fallback now continues at section 9a step 2, so the record is rewritten with `delivery: "pr"` (an `update run record` commit) before the push.
- A formatter (`formatCommand`) reformatting `run.json` would make every re-run look changed. The writer compares parsed data, not bytes, and leaves an equal file untouched.
- `completedAt` would change on every run and create empty-looking commits on resume. It is kept when everything else is unchanged; a test pins it.
- Absolute paths or user names leaking through warning texts (`command` like `cd /abs && ...`, Python error messages). Every string is scrubbed (worktree, home, generic absolute paths) and a test checks a state built to leak them. Free text in `reason` may still name things that are not paths (for example tracker messages); the record keeps `reason` as recorded, which the spec accepts.
- Review rounds come from `<baseRef>..HEAD`; a missing `baseRef` locally (fresh clone before the fetch of section 9) makes the writer fail. The skill turns that into a `run-record` warning, not a stop, and section 9 re-fetches nothing new, so the risk is a missing record, never a wrong one.
- A round with no `change` item in section 9b does not push; its record commit stays local until the next push, the same as the round's `pr-feedback-<n>.md` commit today.
- Spec conflict between AC 7 ("reviewer/agent texts") and "Out of scope" ("agents are not changed"): only the reviewer gets one check line; the other five agent files are unchanged, so `test_agent_guidance.py` (identical guidance sections) and `test_dev_agents.py` stay green.
- `test_flow_wait.py` fails in linked worktrees (#41); verification deselects it and runs it in a fresh clone instead.
- New entry stub must parse on Python 3.7 and pass ruff: it is a copy of `scripts/guidance.py`, added to `EntryStubs.STUBS` and to the ruff per-file-ignores.

## Dev tier

workhorse - 7 steps in 4 tasks touching about 20 files (new `run_record` package with 6 classes, entry stub, test kit, SKILL.md, reviewer, three docs, versions); each step's contract is spelled out, the trickiest parts (git history of `review.md`, path scrubbing, idempotence, renumbered SKILL.md steps) are bounded and tested; no gated operations, no `riskPaths`, no schema or security change; heavy mode needs at least workhorse.
