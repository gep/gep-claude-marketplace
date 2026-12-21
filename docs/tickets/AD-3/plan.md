# Plan: AD-3 Richer run record: stage timing, cost, rules applied, outcome after merge

All paths below are relative to the repository root. `GD` = `plugins/gated-dev-simple-workflow`.
Repo rules for every step (CLAUDE.md): Python as classes, one class per file (module named after the class; test helpers in `GD/tests/gd_testkit/`), instance methods preferred, constants as class attributes, neutral placeholders (`PROJ-1`, `my-app`), no named MCP server, tests with every behaviour change. Never weaken an existing test: a test that pins old behaviour (version 1, the old release number) is updated to the new behaviour.

Design choices made in this plan (all inside the spec; listed so later tasks stay consistent):

- `RunRecord.KEYS` (version 2) inserts `"stages"` between `"prFeedbackRounds"` and `"guidance"`. Version 1 keys are `KEYS` without `"stages"`.
- The writer derives `round` itself (n-th run of that stage in start order). The orchestrator does not record `round`; a `round` in a `state.stageRuns` entry is ignored.
- `stage` values: `spec`, `design`, `plan`, `dev` (MODE=implement), `fix-review`, `fix-pr`, `review`. Dev stages = `dev`, `fix-review`, `fix-pr`.
- `## Guidance applied` is written by every stage agent in every run (`None` when no rule changed anything, which is always the case without `PROJECT_GUIDANCE`), as the spec says. The writer collects ids from every `## Guidance applied` section of a file (dev runs append one each).
- `outcome` keeps the exit convention of `run_record.py`: usage and errors exit 2. "No CI runs found for the merge and the period" gives `ciFailedAfterMerge: null` without a warning; only a `gh` failure or absence prints the one warning.

## Mode

keep

## Steps

### Step 1: Run record reader version 2

Tests first (`GD/tests/test_run_record.py`): the `valid()` fixture becomes a version 2 record with `stages` (two entries, one dev with tier and tokens, one review with `tier: null`, `tokens: null`) and `guidance.applied` (`{"dev": ["G-dev-2"]}`); add a `valid_v1()` fixture (today's record). New and changed cases:
- version 1 reads: `record.version == 1`, `record.stages == []`, `record.guidance["applied"] == {}`, `record.data()` equals the input (keys present only, like `design`);
- a version 1 record with `stages` or with `guidance.applied` is rejected (`unknown key`);
- version 2 without `stages` or without `guidance.applied` is rejected (`missing key`);
- unknown versions `0, 3, "2", True, 2.0, None, [2]` are rejected with `unknown version` and `this plugin reads versions 1 and 2`;
- malformed stages rejected: unknown `stage`, `round` 0 or not int, unparsable time, `startedAt > finishedAt`, entries not ordered by `startedAt`, extra/missing entry key, `tier` not a tier, a non-dev stage with a tier, `tokens` with a negative count, a bool, a float, an extra key or a missing key;
- malformed `guidance.applied` rejected: unknown role, non-list value, empty list, an id that is not `G-<that role>-<n>`;
- `RunRecord.VERSION == 2`, `RunRecord.VERSIONS == (1, 2)`; update `test_the_design_key_is_the_only_optional_key_and_follows_plan_auto_approved` accordingly; the `stages` and `guidance` properties return copies.
Also add to `GD/tests/test_maint_corpus.py` a test where the window mixes a version 1 `run.json` and a version 2 `run.json` (write real JSON texts through `MaintRepo.change_file` or a new keyword on `add_ticket`) and `TicketCorpus.tickets()` lists both (AC4).

Then implement in `GD/scripts/gated_dev/run_record/run_record.py`:
- `VERSION = 2`, `VERSIONS = (1, 2)`, `KEYS` with `"stages"` as above, `STAGE_KEYS = ("stage", "round", "startedAt", "finishedAt", "model", "tier", "tokens")`, `STAGES`, `DEV_STAGES = ("dev", "fix-review", "fix-pr")`, `TIERS = GuidanceRoles.TIERS`, `TOKEN_KEYS = ("input", "output")`, `GUIDANCE_KEYS = {1: ("commit", "files"), 2: ("commit", "files", "applied")}`.
- The version check accepts `type(version) is int and version in VERSIONS`; message `unknown version <json>; this plugin reads versions 1 and 2`. The required keys depend on the version (version 1: `KEYS` minus `stages`; `stages` is an unknown key there). `design` stays optional in both.
- New property `stages -> list[dict]` (copy; `[]` for version 1). `guidance` returns a copy with `applied: {}` added for version 1. `data()` unchanged (keys present, KEYS order).
- Validation of `stages` (time parse with `datetime.fromisoformat`, must carry a timezone) and `guidance.applied` (keys in `GuidanceRoles.ROLES`, value a non-empty list of strings matching `^G-<role>-\d+$`).

So the writer stays valid in this commit, `RunRecordWriter._record` writes `"version": RunRecord.VERSION`, `"stages": []` (in KEYS order) and `"applied": {}` inside `guidance` for now; steps 2 and 3 fill them. Update the two writer assertions `record["version"] == 1` to `== 2`.

Files: `GD/scripts/gated_dev/run_record/run_record.py`, `GD/scripts/gated_dev/run_record/run_record_writer.py`, `GD/tests/test_run_record.py`, `GD/tests/test_maint_corpus.py` (and `GD/tests/gd_testkit/maint_repo.py` only if a keyword for the `run.json` text is the cleaner way).
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_units.py plugins/gated-dev-simple-workflow/tests/test_maint_corpus.py` passes.

### Step 2: Writer: `stages` from `state.stageRuns`

Tests first: unit tests for the new class in `GD/tests/test_run_record_units.py`; writer tests in `GD/tests/test_run_record.py`:
- a state with spec, plan, dev (tier `workhorse`, tokens `{input: 1200, output: 340}`), review, fix-review (tier `godzilla`), review gives six entries in start order with rounds `spec 1, plan 1, dev 1, review 1, fix-review 1, review 2`, `startedAt <= finishedAt`, and `RunRecord(text)` accepts the written file (AC1);
- entries given out of order are sorted by `startedAt`; times with an offset are normalised to `YYYY-MM-DDTHH:MM:SSZ` UTC;
- an entry without `finishedAt`, with an unparsable time, with `finishedAt < startedAt`, with an unknown `stage` or that is not an object is dropped;
- `tokens` missing, `null`, negative, a bool, a float or with a missing key gives `null`; extra keys inside a valid `tokens` are dropped; nothing is ever computed (AC2);
- `tier` is kept only for dev stages and only when it is a tier, else `null`; `model` is a non-empty string or `null`; a `round` in the state entry is ignored;
- a state without `stageRuns` (or a non-list) gives `stages: []`;
- `tuple(record) == RunRecord.KEYS` still holds in the existing writer and `run.sh` tests.

Implement `StageRuns` in `GD/scripts/gated_dev/run_record/stage_runs.py`: `StageRuns(entries: object).stages() -> list[dict]` (entries in the `RunRecord.STAGE_KEYS` order). `RunRecordWriter._record` writes `"stages": StageRuns(state.get("stageRuns")).stages()` instead of the placeholder `[]`.

Files: `GD/scripts/gated_dev/run_record/stage_runs.py`, `GD/scripts/gated_dev/run_record/run_record_writer.py`, `GD/tests/test_run_record_units.py`, `GD/tests/test_run_record.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_units.py`.

### Step 3: Writer: `guidance.applied` from the committed stage files

Tests first:
- units for `AppliedGuidance` (`GD/tests/test_run_record_units.py`): ids under `## Guidance applied` as `- G-dev-2` bullets; `None` gives `[]`; a missing section gives `[]`; ids of another role and ids under other headings (`## Guidance not applied`, `## Steps done`) are not collected; several `## Guidance applied` sections in one file (dev runs) are united; duplicates removed; sorted naturally (`G-dev-2` before `G-dev-10`); a section in `review.md` followed by the `VERDICT:` line still reads;
- writer tests (`GD/tests/test_run_record.py`, using `RunRecordRepo.commit_file`): a committed `dev-report.md` ending with `## Guidance applied\n- G-dev-2\n` gives `guidance.applied == {"dev": ["G-dev-2"]}` (AC3); `None` or no section gives no `dev` key; a `spec.md`, `plan.md` and `review.md` with ids give `spec`, `plan`, `review` entries; ids from an earlier committed review round are kept when the last round says `None`; an uncommitted stage file is not read; no stage file gives `{}`.

Implement `AppliedGuidance` in `GD/scripts/gated_dev/run_record/applied_guidance.py`: `AppliedGuidance(text: str, role: str).ids() -> list[str]` (lines from each `## Guidance applied` heading up to the next `## ` heading; tokens matching `\bG-<role>-\d+\b`; unique; sorted with `TicketKey(id).sort_key()`). In `RunRecordWriter`: `STAGE_FILES = (("spec.md", "spec"), ("design.md", "design"), ("plan.md", "plan"), ("dev-report.md", "dev"), ("review.md", "review"))`; list the files present at HEAD with `git -C <top> ls-tree -r --name-only HEAD -- <prefix>` (no swallowed git errors), read each with `git -C <top> show HEAD:<path>`; for `review` also the texts of every round already read by `ReviewHistory` (`ReviewFile.text`). `guidance` becomes `{"commit", "files", "applied"}` with roles in `GuidanceRoles.ROLES` order, roles without ids left out.

Files: `GD/scripts/gated_dev/run_record/applied_guidance.py`, `GD/scripts/gated_dev/run_record/run_record_writer.py`, `GD/tests/test_run_record_units.py`, `GD/tests/test_run_record.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`.

### Step 4: Config key `retro.outcomeDays`

Tests first (`GD/tests/test_maint_config.py`): `RETRO` gains `"outcomeDays": 14`; `{"retro": {"outcomeDays": bad}}` for `True, 0, -1, 1.5, "7", None` is rejected with `retro.outcomeDays must be a positive integer`; a set value is merged over the defaults; `ensure_config` adds `retro.outcomeDays` to a file that lacks it (update the expectation at the `written["retro"]` assertion and the key list of that test). `test_config_template_lists_every_key_with_the_defaults` (`test_launch_units.py`) must pass unchanged once the template has the key. Add a docs assertion (in `GD/tests/test_retro_docs.py`) that `config.md` has a `retro.outcomeDays` row with default `14`.

Implement: `MaintKinds.TABLE["retro"]["defaults"]` gains `"outcomeDays": 14`; `MaintSettings.INTERVALS` gains `"outcomeDays"` (same positive-integer check); `GD/templates/config.json` `"retro": { "enabled": true, "every": 10, "autoApply": true, "outcomeDays": 14 }`; `GD/skills/ticket/references/config.md`: both JSON snippets with `retro` and a new table row `retro.outcomeDays` | `14` | days after the merge that `run_record.py outcome` looks at (reverts, follow-up fixes, CI) for the retrospective; a positive integer.

Files: `GD/scripts/gated_dev/maint/maint_kinds.py`, `GD/scripts/gated_dev/maint/maint_settings.py`, `GD/templates/config.json`, `GD/skills/ticket/references/config.md`, `GD/tests/test_maint_config.py`, `GD/tests/test_retro_docs.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_config.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_maint_due.py plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`.

### Step 5: Outcome after the merge (core classes)

Tests first in a new `GD/tests/test_run_record_outcome.py` with a new helper `GD/tests/gd_testkit/outcome_repo.py` (`OutcomeRepo`, built on `MaintRepo`: a bare origin, dated commits, `main` pushed). The helper offers: merge a ticket branch into `main` with `--no-ff` and the trailer `Ticket-Merge: <KEY>` (files: some code files plus `docs/tickets/<KEY>/run.json`); merge a ticket branch as a plain PR-style merge commit without the trailer; a squash-style single commit adding the files; a later commit touching given files with a given message at a given time; `git revert -m 1 --no-edit <merge>` (or `git revert --no-edit <commit>`) at a given time; push. Cases (AC5):
- the merge is found by the `Ticket-Merge: PROJ-1` trailer; without the trailer, by the first-parent commit that adds `docs/tickets/PROJ-1/run.json` (merge commit and squash commit); `PROJ-1` does not match a trailer `PROJ-12`; no merge raises `RunRecordError` naming the key and `origin/main`;
- the merged files are the diff of the merge against its first parent;
- a revert of the merge inside the period gives `reverted: True`; a revert after the period, or a revert of another commit, gives `False`;
- a later `fix: ...` commit touching a merged file inside the period counts 1; a commit referencing `PROJ-1` (not starting with `fix`) touching a merged file counts; `PROJ-12` in a message does not reference `PROJ-1`; a `fix:` commit touching only other files, a commit outside the period (after `days`), a merge commit and the revert commit itself do not count;
- `CiRuns` with a fake `gh_run`: a failed run (`conclusion` `failure`, `timed_out` or `startup_failure`) on the merge commit or a later first-parent commit of the period gives `True`; only successful completed runs give `False`; no runs for those commits give `None`; `gh_run` raising `RuntimeError` or `OSError`, or printing non-JSON, raises to the caller (the CLI turns it into `null` plus one warning, step 6).

Implement, each in its own file under `GD/scripts/gated_dev/run_record/`:
- `TicketMerge(base: BaseBranch, tickets_dir: str, key: str)`: `find() -> dict` `{"commit": sha, "committedAt": datetime (UTC)}` and `files(commit: str) -> list[str]`. Search 1: `git -C <root> log --first-parent --format=%H%x09%cI%x09%(trailers:key=Ticket-Merge,valueonly,separator=%x2C) <head>`, newest commit whose trailer values contain exactly `key`. Search 2: `git -C <root> log --first-parent --diff-merges=first-parent --diff-filter=A --format=%H%x09%cI <head> -- <tickets_dir>/<key>/run.json`, newest. `files`: `git -C <root> -c core.quotepath=false diff --name-only <commit>^1 <commit>`. Git runs through `base.run` in `base.root`; `head` is `base.head()`.
- `MergeOutcome(base: BaseBranch, key: str, merge: dict, files: list[str], days: int)`: `period_end` = merge time + `days`; `later()` = non-merge commits of `<merge>..<head>` (`git log --no-merges -z` or a record separator; fields hash, `%cI`, full message, `--name-only`) whose committer time is after the merge time and not after `period_end` (filter in Python, not with `--since`/`--until`); `reverted() -> bool` (a later commit whose message contains `revert`, case-insensitive, and a hex token of 7 to 40 characters that is a prefix of the merge hash); `follow_up_fixes() -> int` (later commits, not a revert of the merge, touching at least one merged file, whose subject starts with `fix` case-insensitively or whose message names the key, matched with `(?<![A-Za-z0-9-])<KEY>(?![A-Za-z0-9])`); `ci_commits() -> set[str]` (the merge commit and the first-parent commits of `<merge>..<head>` committed by `period_end`); `result(ci: bool | None) -> dict` `{"reverted", "followUpFixes", "ciFailedAfterMerge"}` in that order.
- `CiRuns(gh_run: Callable[..., str], root: str, branch: str)`: `failed(commits: set[str]) -> bool | None` from `gh run list --branch <branch> --limit 200 --json headSha,status,conclusion` (run with `cwd=root`, the `PrClient.default_run` signature); lets `RuntimeError`, `OSError` and `ValueError` propagate.

Files: `GD/scripts/gated_dev/run_record/ticket_merge.py`, `GD/scripts/gated_dev/run_record/merge_outcome.py`, `GD/scripts/gated_dev/run_record/ci_runs.py`, `GD/tests/gd_testkit/outcome_repo.py`, `GD/tests/test_run_record_outcome.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record_outcome.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`.

### Step 6: `run_record.py outcome` command

Tests first (CLI part of `GD/tests/test_run_record_outcome.py`; usage cases added to the parametrize list in `GD/tests/test_run_record.py`):
- `outcome --key PROJ-1 --cwd <repo>` prints exactly one JSON line `{"reverted": ..., "followUpFixes": ..., "ciFailedAfterMerge": ...}` (exactly these three keys) and exits 0; on the reverted fixture `"reverted": true`; with a later `fix: ...` commit `followUpFixes >= 1` (AC5);
- `--days N` overrides the config; without it the config's `retro.outcomeDays` applies (a `MaintRepo` config with `outcomeDays: 3` shortens the period), else 14;
- `gh_run` raising (missing binary as `RuntimeError` from `PrClient.default_run`, or exit 1): `ciFailedAfterMerge` is `null`, stderr has exactly one line starting with `warning:`, exit 0 (AC6);
- usage errors exit 2 with `{"outcome": "usage"}`: no `--key`, `--key` without value, `--days 0`, `--days x`, `--state` with `outcome`, `--key` with `write`, an unknown option; `write` keeps its existing behaviour and messages;
- no merge of the key: `{"outcome": "error", "message": ...}`, exit 2;
- one end-to-end run through `bash GD/scripts/run.sh GD/scripts/run_record.py outcome --key PROJ-1 --cwd <repo>` with a `FakeBin` `gh` that exits 1 placed before the real PATH (env from `IsolatedEnv.clean(Entrypoints.env())` plus the git env of the repo): exit 0, `ciFailedAfterMerge: null`, one warning line on stderr.

Implement in `GD/scripts/gated_dev/run_record/run_record_cli.py`: `COMMANDS = ("write", "outcome")`; options `--key`, `--days` (positive integer), `--cwd` (default current directory); `--state` only for `write`, `--key`/`--days`/`--cwd` only for `outcome`; `--key` required for `outcome`. Constructor gains `gh_run: Callable[..., str]` (default `PrClient.default_run` in `main`). `outcome`: `TicketProject.find_root(cwd=..., run=...)`, `TicketProject(root, run).read_config()`, base name via `project.resolve_base(ticket={}, config=config)`, `BaseBranch(root, run, name)`, days from `--days` or `config["retro"]["outcomeDays"]`, `TicketMerge`, `MergeOutcome`, `CiRuns`; a `CiRuns` failure gives `null` and one `err` line `warning: ciFailedAfterMerge unknown: <message on one line>`. `MaintError` joins the caught errors (exit 2, `{"outcome": "error"}`). Update the module docstring and `USAGE`. `GD/scripts/run_record.py` stays as it is.

Files: `GD/scripts/gated_dev/run_record/run_record_cli.py`, `GD/tests/test_run_record_outcome.py`, `GD/tests/test_run_record.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record.py plugins/gated-dev-simple-workflow/tests/test_run_record_outcome.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`.

### Step 7: Stage agents write `## Guidance applied`

Tests first (`GD/tests/test_agent_guidance.py`): the shared `## Project guidance` section (still identical in all seven agents and at most 6 lines) names `## Guidance applied`, says it lists rule ids or `None`, that it comes after `## Guidance not applied` and, in `review.md`, before the `VERDICT` line; for each of the seven agents the `## Your task` text names `` `## Guidance applied` ``; in `ticket-reviewer.md` `## Guidance applied` comes before "The last line of the file"; `references/guidance.md` names `## Guidance applied` and `guidance.applied`.

Implement: append one sentence to the shared `## Project guidance` paragraph of `GD/agents/ticket-spec.md`, `ticket-designer.md`, `ticket-planner.md`, `ticket-dev-godzilla.md`, `ticket-dev-workhorse.md`, `ticket-dev-pawn.md`, `ticket-reviewer.md` (identical text), for example: "End what you write to your stage file in every run with a `## Guidance applied` heading listing, one `- G-<role>-<n>` per line, the ids of the rules that changed what you did, or `None`; it comes after `## Guidance not applied` where both exist, in `review.md` before the `VERDICT` line, and a dev run that appends to `dev-report.md` adds its own at the end of what it appends." In each agent's `## Your task`, where the stage file's sections are listed ("plus, only when a guidance rule was not applied, `## Guidance not applied` as the last section"), add `## Guidance applied` as the final section (after `## Guidance not applied`; for the reviewer still before the `VERDICT` line; for the dev agents in the `## Report`, `## Task T<n>`, `## Review fixes round` and `## PR feedback round` texts). In `GD/skills/ticket/references/guidance.md` (section `## Precedence` or a new short section): what `## Guidance applied` is, its position, and that the run record collects the ids into `guidance.applied` (by role, sorted, roles without ids left out).

Files: `GD/agents/ticket-spec.md`, `GD/agents/ticket-designer.md`, `GD/agents/ticket-planner.md`, `GD/agents/ticket-dev-godzilla.md`, `GD/agents/ticket-dev-workhorse.md`, `GD/agents/ticket-dev-pawn.md`, `GD/agents/ticket-reviewer.md`, `GD/skills/ticket/references/guidance.md`, `GD/tests/test_agent_guidance.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_dev_agents.py plugins/gated-dev-simple-workflow/tests/test_design_agent.py plugins/gated-dev-simple-workflow/tests/test_retro_agent.py`.

### Step 8: Orchestrator records stage runs; pipeline spec describes state and run record v2

Tests first (`GD/tests/test_run_record_skill.py`):
- the "Rules that hold everywhere" list keeps `stageRuns`; kickoff step 6 writes `stageRuns: []`;
- section 4 `### Prompt` has a `**Stage runs.**` paragraph naming `state.stageRuns`, `startedAt`, `finishedAt`, `model`, `tier`, `tokens`, the stage names `fix-review` and `fix-pr`, and that tokens are never estimated (`null` otherwise);
- `pipeline-spec.md`: the state block has `"stageRuns"`; the run record shape block lists exactly `RunRecord.KEYS` in order (existing test, now version 2), has `"version": 2`, its `stages` entry has exactly `RunRecord.STAGE_KEYS` and its `guidance` has exactly `("commit", "files", "applied")`; the text names `run_record.py outcome`, `retro.outcomeDays` and that version 1 reads as `stages: []` and `guidance.applied: {}`.

Implement in `GD/skills/ticket/SKILL.md`: add `stageRuns` to the keep list of "Rules that hold everywhere"; kickoff step 6 writes `stageRuns: []`; in section 4 `### Prompt`, after the spawn sentence, a **Stage runs.** paragraph: every spawn of a stage agent (spec, designer, planner, dev in every mode, reviewer; retries, promotions and the runs of section 9b included) is one entry of `state.stageRuns`; take `startedAt` (ISO-8601 UTC, now) right before the Agent call and `finishedAt` right after it returns, whatever it returned, and append `{stage, startedAt, finishedAt, model, tier, tokens}` before handling the result; `stage` is `spec`, `design`, `plan`, `review`, or for dev its mode (`dev` for `implement`, `fix-review`, `fix-pr`); `model` the `model` passed; `tier` the dev tier, `null` for other stages; `tokens` `{input, output}` only when the Agent tool result reports input and output token counts as separate numbers, otherwise `null` (a total alone is `null`; never estimate). The run record (section 9a step 2) derives the rounds. In `GD/skills/ticket/references/pipeline-spec.md` §7: the state block and its text gain `stageRuns` (shape, "a state without it counts as `[]`", no `round` needed); the run record subsection: version 2 shape block with `"stages"` (one example entry) and `guidance.applied`, the sources (`stages` from `state.stageRuns`: dropped entries, normalised times, rounds, tier and tokens rules; `guidance.applied` from the `## Guidance applied` sections of the stage files at HEAD and every committed `review.md` round), the reader rule (versions 1 and 2; version 1 reads as `stages: []`, `guidance.applied: {}`; rejects any other version and an unknown key), and a short paragraph "Outcome after the merge" for `run_record.py outcome --key KEY [--days N] [--cwd DIR]` (merge found by `Ticket-Merge:` trailer, else the first-parent commit that adds `run.json`; period `retro.outcomeDays`, default 14; the three fields and their definitions; `null` plus one warning without `gh`; never written to `run.json`).

Files: `GD/skills/ticket/SKILL.md`, `GD/skills/ticket/references/pipeline-spec.md`, `GD/tests/test_run_record_skill.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_retro_skill.py`.

### Step 9: Retrospective uses stages, tokens, outcome and `guidance.applied`

Tests first:
- `GD/tests/test_retro_skill.py`: every `run_record.py" outcome ...` command in the retro skill parses with `RunRecordCli.parse_args` (same placeholder replacement as the existing `invocations`); section 5 runs `outcome` for every corpus ticket before section 6, saves `outcomes.json` in `<scratchpad>/retro-<n>/`, and says a failure for one ticket is one warning, not a stop; section 4 (dry run) does the same into `D/outcomes.json` (still no `fetch`, `commit`, `push`, `record`, `finish` in its code spans); the section 6 prompt block passes `OUTCOMES=` (the existing `test_the_agent_gets_only_lines_of_its_contract` then requires the contract line); section 0 lists `outcomeDays` `14` among the `retro` keys.
- `GD/tests/test_retro_agent.py`: contract line `- `OUTCOMES=<abs>` (optional)` in `CONTRACT_LINES`; `## Numbers` text names `stages`, `tokens` and the outcome fields (`reverted`, `followUpFixes`, `ciFailedAfterMerge`); `## Effect of earlier rules` names `guidance.applied` and "two consecutive windows" (keep "previous window" and "two windows").

Implement:
- `GD/skills/ticket-retro/SKILL.md`: §0 config line adds `outcomeDays` (`14`); §5 step 2 gains: for each ticket of the corpus, `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/run_record.py" outcome --key <KEY> --cwd <wt>`; collect `{"<KEY>": <its JSON line> | null}` into `<scratchpad>/retro-<n>/outcomes.json` (`<outcomes>`); a non-zero exit, `Requires Python 3.14+` or output that is not JSON for one ticket prints one warning `outcome of <KEY> skipped (<message>)` and records `null` for it; the warning the command itself prints on stderr is shown as it is; never a stop. §4 step 2 does the same into `D/outcomes.json` (read-only, so a dry run may run it). §6 prompt block gains `OUTCOMES=<outcomes>`; §4 step 6 sets `OUTCOMES=D/outcomes.json`.
- `GD/agents/ticket-retrospective.md`: contract line `OUTCOMES=<abs>` (optional): a JSON object `{"<KEY>": {reverted, followUpFixes, ciFailedAfterMerge} | null}` computed after the merge, `null` where it could not be computed; not part of `run.json`. `## Numbers`: adds time per stage (sum of `finishedAt - startedAt` per `stage`, per ticket and in total, from `stages`; "not recorded" for a version 1 record or an empty list), tokens when known (sum of `input`/`output` over the runs that have them, and how many runs had `null`), and the outcome per ticket (unknown when `null` or without `OUTCOMES`). `## Effect of earlier rules`: per rule, the tickets whose `guidance.applied` names its id; a rule that no ticket applied in this window and in the previous one (from the previous report) is named a removal candidate ("never applied in two consecutive windows"); version 1 records have no `applied` and count as unknown, not as "not applied". `## Window` also names the run record version per ticket.
- `GD/skills/ticket/references/maintenance.md` (the retrospective session, step 1 Input): the per-ticket `outcome` run and `outcomes.json`, and the retro agent's use of `stages` and `guidance.applied`.

Files: `GD/skills/ticket-retro/SKILL.md`, `GD/agents/ticket-retrospective.md`, `GD/skills/ticket/references/maintenance.md`, `GD/tests/test_retro_skill.py`, `GD/tests/test_retro_agent.py`.
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_retro_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_agent.py plugins/gated-dev-simple-workflow/tests/test_retro_docs.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`.

### Step 10: README, CLAUDE.md and the release

Tests first: `GD/tests/test_retro_docs.py` `test_plugin_json_and_catalog_agree_on_the_release` pins `1.8.0` (plugin) and `1.9.0` (`metadata.version`); a README assertion (in `test_run_record_skill.py` or `test_retro_docs.py`) that the README names `run_record.py outcome`, `retro.outcomeDays`, `## Guidance applied` and `guidance.applied`, and has a design-notes section `### Richer run record (1.8.0`.

Implement:
- `GD/README.md`: the parts table row of the run record (version 2: stage times, tokens when known, rules applied; `outcome` for the retrospective); the `run.json` paragraph after the files table; the Retrospective section (outcome after the merge, removal candidates); the maintenance config line with `retro` defaults (`outcomeDays: 14`); a new design-notes section `### Richer run record (1.8.0, December 2026)` (why: judge rule effect; version 2 and the reader of both versions; stage runs recorded by the orchestrator, rounds derived by the writer; tokens never estimated; `## Guidance applied`; outcome outside the committed record; follow-up-fix definition and its known false positives); amend the earlier note "`run.json` keeps version 1" with "(until 1.8.0, see below)" without rewriting history.
- `CLAUDE.md` (repo root): in the `gated-dev-simple-workflow` bullets, the agents bullet says each stage agent ends its stage file with `## Guidance applied`; the retrospective bullet says the session runs `run_record.py outcome` per window ticket (config `retro.outcomeDays`) and the run record is version 2 (stage runs, tokens, `guidance.applied`; the reader accepts 1 and 2).
- `GD/.claude-plugin/plugin.json`: `version` `1.8.0`; description: replace "Commits a small run record (run.json) per finished ticket for later retrospectives." with a sentence that adds stage times, token counts when known and the guidance rules each stage applied, and that the retrospective checks each ticket's outcome after the merge (reverts, follow-up fixes, CI).
- `.claude-plugin/marketplace.json`: the plugin entry's `version` and `description` identical to `plugin.json`; `metadata.version` `1.9.0`.

Files: `GD/README.md`, `CLAUDE.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `GD/tests/test_retro_docs.py`, `GD/tests/test_run_record_skill.py`.
Check: `jq . .claude-plugin/marketplace.json && claude plugin validate . && uv run pytest plugins/gated-dev-simple-workflow/tests/test_retro_docs.py plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_design_docs.py`.

## Tasks

### Task T1: Run record version 2 (reader and writer)

Steps: 1, 2, 3
Read first: `GD/scripts/gated_dev/run_record/run_record_writer.py`, `GD/scripts/gated_dev/run_record/review_file.py`, `GD/scripts/gated_dev/run_record/review_history.py`, `GD/scripts/gated_dev/guidance/guidance_roles.py`, `GD/scripts/gated_dev/ticket_key.py`, `GD/tests/gd_testkit/run_record_repo.py`, `GD/tests/gd_testkit/maint_repo.py`, `GD/skills/ticket/references/pipeline-spec.md` (section "Run record", for the current semantics only; the doc itself changes in T4).
Provides:
- `RunRecord.VERSION == 2`, `RunRecord.VERSIONS == (1, 2)`, `RunRecord.KEYS` (`"stages"` between `"prFeedbackRounds"` and `"guidance"`), `RunRecord.STAGE_KEYS == ("stage", "round", "startedAt", "finishedAt", "model", "tier", "tokens")`, `RunRecord.STAGES == ("spec", "design", "plan", "dev", "fix-review", "fix-pr", "review")`, `RunRecord.DEV_STAGES == ("dev", "fix-review", "fix-pr")`; properties `RunRecord.stages -> list[dict]` and `RunRecord.guidance -> {"commit", "files", "applied"}` (version 1: `[]` and `applied: {}`).
- `StageRuns(entries).stages() -> list[dict]` in `gated_dev/run_record/stage_runs.py`; `AppliedGuidance(text, role).ids() -> list[str]` in `gated_dev/run_record/applied_guidance.py`.
- `state.json` contract read by the writer: `stageRuns: [{stage, startedAt, finishedAt, model, tier, tokens}]` (`round` ignored).
Tier: workhorse - three test-first steps in one package with exact contracts; validation logic is detailed but local to four files plus tests.

### Task T2: Config key and outcome core

Steps: 4, 5
Read first: `GD/scripts/gated_dev/maint/base_branch.py`, `GD/scripts/gated_dev/maint/ticket_corpus.py`, `GD/scripts/gated_dev/watch/pr_client.py` (`default_run` signature), `GD/tests/gd_testkit/maint_repo.py`, `GD/tests/gd_testkit/git_repo.py`, `GD/tests/test_maint_corpus.py` (fixture style), `GD/tests/test_launch_units.py` (`test_config_template_lists_every_key_with_the_defaults`); from T1 only its `Provides:`.
Provides:
- config `retro.outcomeDays` (default 14, positive integer) in `TicketProject.read_config()["retro"]`.
- `TicketMerge(base: BaseBranch, tickets_dir: str, key: str)` with `find() -> {"commit": str, "committedAt": datetime}` (raises `RunRecordError`) and `files(commit) -> list[str]`, in `gated_dev/run_record/ticket_merge.py`.
- `MergeOutcome(base, key, merge, files, days)` with `reverted()`, `follow_up_fixes()`, `ci_commits() -> set[str]`, `result(ci) -> {"reverted", "followUpFixes", "ciFailedAfterMerge"}`, in `gated_dev/run_record/merge_outcome.py`.
- `CiRuns(gh_run, root, branch).failed(commits) -> bool | None` (raises `RuntimeError`/`OSError`/`ValueError` on a `gh` failure), in `gated_dev/run_record/ci_runs.py`.
- `OutcomeRepo` test helper in `GD/tests/gd_testkit/outcome_repo.py`.
Tier: godzilla - git history semantics (first-parent merges, `--diff-merges`, revert detection, dated periods, key boundaries) are easy to get subtly wrong and need careful temp-repo tests.

### Task T3: The `outcome` command

Steps: 6
Read first: `GD/scripts/gated_dev/run_record/run_record_cli.py`, `GD/scripts/gated_dev/maint/maint_cli.py` (`execute`: root, config and base resolution; `main`: `gh_run` injection), `GD/scripts/gated_dev/launch/ticket_project.py` (`find_root`, `read_config`, `resolve_base` only), `GD/tests/gd_testkit/fake_bin.py`, `GD/tests/gd_testkit/isolated_env.py`, `GD/tests/gd_testkit/entrypoints.py`, the end of `GD/tests/test_run_record.py` (CLI tests); from T2 only its `Provides:`.
Provides: `run_record.py outcome --key KEY [--days N] [--cwd DIR]`: one JSON line with exactly `reverted`, `followUpFixes`, `ciFailedAfterMerge`, exit 0; usage and errors exit 2 with `{"outcome": "usage" | "error", "message"}`; without a working `gh` exactly one stderr line starting `warning:`. `RunRecordCli.parse_args(argv)` accepts both commands (used by the retro skill test in T5); `RunRecordCli.COMMANDS == ("write", "outcome")`.
Tier: workhorse - one CLI extension following the existing `write` and `MaintCli` patterns, with a defined contract.

### Task T4: Stage agents and orchestrator docs

Steps: 7, 8
Read first: `GD/agents/ticket-reviewer.md`, `GD/agents/ticket-dev-workhorse.md` (the other agent files are edited with the same sentence), `GD/skills/ticket/SKILL.md` (sections "Rules that hold everywhere", 3 step 6, 4, 9a), `GD/skills/ticket/references/pipeline-spec.md` (§7), `GD/skills/ticket/references/guidance.md`, `GD/tests/test_agent_guidance.py`, `GD/tests/test_run_record_skill.py`; from T1 and T3 only their `Provides:`.
Provides: the `## Guidance applied` contract in all seven stage agents; `state.stageRuns` recorded by the orchestrator; `pipeline-spec.md` describing state `stageRuns`, run record version 2 and `run_record.py outcome`.
Tier: workhorse - documentation and prompt edits across nine files with grep tests; wording must stay identical across agents and keep existing tests green.

### Task T5: Retrospective, README, CLAUDE.md and release

Steps: 9, 10
Read first: `GD/skills/ticket-retro/SKILL.md`, `GD/agents/ticket-retrospective.md`, `GD/skills/ticket/references/maintenance.md` (the retrospective session part), `GD/tests/test_retro_skill.py`, `GD/tests/test_retro_agent.py`, `GD/tests/test_retro_docs.py`, `GD/README.md` (parts table, files table, Retrospective, maintenance config, design notes "Run record (1.3.0" and the "keeps version 1" bullet), `CLAUDE.md`; from T1 to T4 only their `Provides:`.
Provides: None.
Tier: workhorse - prompt and doc changes plus the version bump; the retro skill's per-ticket warning handling and the agent's report rules need care but no code.

## Gated operations

None

The steps only edit files in the worktree, commit locally and run local tests and checks. Nothing is pushed, deployed or deleted.

## Verification

```bash
cd /Users/gep/orca/workspaces/gep-claude-marketplace/ad-3-richer-run-record-stage-timing-cost-rule && jq . .claude-plugin/marketplace.json
cd /Users/gep/orca/workspaces/gep-claude-marketplace/ad-3-richer-run-record-stage-timing-cost-rule && claude plugin validate .
cd /Users/gep/orca/workspaces/gep-claude-marketplace/ad-3-richer-run-record-stage-timing-cost-rule && env -u TYPESAFE_API_KEY uv run pytest
cd /Users/gep/orca/workspaces/gep-claude-marketplace/ad-3-richer-run-record-stage-timing-cost-rule && uv run ruff check .
```

## Risks

- **Tokens are mostly unknown.** The Agent tool result may report only a total, or nothing. The orchestrator then records `null`. The writer never computes a value, and the retrospective reports the runs without tokens as unknown. That meets AC2, but the cost numbers may stay empty in practice.
- **The orchestrator may forget `stageRuns` or write bad entries** (it is a language model). The writer drops malformed entries and treats a missing list as `[]`. It also derives `round` itself, so a gap or a miscount in the state cannot produce an invalid record. Before writing, the writer validates through `RunRecord`.
- **Departure from the spec's state-shape assumption:** `round` is not recorded in `state.json`. The writer computes it from start order. This gives the same `run.json` field the spec asks for, with one less thing for the orchestrator to get wrong. A `round` in the state is accepted and ignored.
- **Strict version 2 reader:** an older plugin reading a version 2 file rejects it (`unknown version`). This is expected; the retro agent reads `run.json` itself. `TicketCorpus` does not parse `run.json`, and a test covers a mixed window (AC4).
- **Follow-up-fix false positives:** files that every ticket touches (for example `plugin.json` or the catalog in this repo) let an unrelated later `fix...` commit count. That follows the spec's definition. The README design notes and the retro agent text call the number an indicator, not proof.
- **Git version:** `--diff-merges=first-parent` needs git 2.31 or newer. The fallback search runs only when there is no `Ticket-Merge:` trailer. A git that is too old fails that call and gives an error result for that one ticket. The retro skill turns that into one warning.
- **CI lookup is bounded:** `gh run list --limit 200` can miss runs on a very busy base branch. Missing runs give `null` (unknown), never a false `false`.
- **`## Guidance applied` changes every stage file.** Projects without guidance get a two-line `None` section in each file. Orchestrator parsers read `## Mode`, `## Tasks`, `## Dev tier`, the `VERDICT` last line and `Chosen:` in `design.md`; none of them is affected. A test keeps the reviewer's `VERDICT` as the last line, and `ReviewFile` counts only the three finding sections.
- **Release numbers:** other tickets of the same set may bump `1.8.0` / `1.9.0` first. If `origin/main` has moved by the time of delivery, take the next minor numbers and update the pinned test the same way (one commit).
- **Mode is heavy, so review covers the doc-heavy tasks too.** The shared agent paragraph must stay identical and within 6 lines (`test_project_guidance_section_is_identical_in_all_agents`, `test_project_guidance_section_content`). T4 edits all seven files with the same sentence.

## Dev tier

godzilla - 10 steps in 5 tasks across about 35 files (Python package, tests, seven agent prompts, two skills, four references, README, CLAUDE.md, manifests); T2 holds the tricky git-history logic (merge detection, reverts, dated periods) and sets the highest tier; the other steps are spelled out with exact contracts; no gated operations, no `riskPaths` touched.
