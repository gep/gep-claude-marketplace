# Plan GH-66: CLAUDE.md never exceeds 200 lines

`<P>` below is `plugins/gated-dev-simple-workflow`. "Over the limit" means `len(text.splitlines()) > 200`. Acceptance criteria (AC1 to AC16) are in `spec.md`.

## Mode

keep

## Steps

### Step 1: `ClaudeMdLimit` class

Write `test_claude_md_limit.py` first (real repository through `gd_testkit.maint_repo.MaintRepo`), then the class. Follow the style of `claude_md_check.py` (docstrings, `_git` with `--no-optional-locks -C <worktree>`, `MaintError` on undecodable output).

```python
class ClaudeMdLimit:
    LINES = 200
    NAME = "CLAUDE.md"
    REASON = "over-limit"

    def __init__(self, worktree: str | Path, run: ProcessRunner.Run) -> None: ...
    def working_tree(self) -> list[dict[str, Any]]: ...        # [{"file": repo-relative path, "lines": n}], over-limit files only, sorted by path
    def commit(self, ref: str) -> list[dict[str, Any]]: ...    # the same for the tree of a commit
    def applies_to(self, path: str) -> bool: ...               # the file name is exactly CLAUDE.md
    def excess(self, text: str) -> int | None: ...             # the line count when above LINES, else None
    def detail(self, lines: int) -> str: ...                   # "201 lines, limit 200"
```

- `worktree` is the top level of a checkout. The class takes no config, so no setting can narrow it (AC2). It writes nothing.
- `working_tree()`: `git ls-files -z --cached --others --exclude-standard -- ':(glob)**/CLAUDE.md'` (matches the root too), de-duplicated (an unmerged path is listed several times). Read each file as UTF-8. Skip an entry that is not a file (deleted, dangling link) and a symlink that resolves outside the worktree. An unreadable or non-UTF-8 file is a `MaintError` naming it, never a silent pass.
- `commit(ref)`: resolve with `git rev-parse --verify --quiet <ref>^{commit}`; failure is `MaintError(f"unknown ref {ref!r}")`. Then `git ls-tree -r -z <sha>` (`<mode> <type> <object>\t<path>`; `ls-tree` does not support glob pathspecs, so filter in Python) and `git cat-file blob <object>` for each match.
- A symlink in a commit has mode `120000` and its blob is the target path. Follow it inside the tree: walk the path component by component, replace a component that is itself a `120000` entry by its target, handle `.` and `..`, stop after 40 links. A target that is absolute, leaves the repository, loops or is missing from the tree is skipped, like in the working tree.

Tests: 200 lines not listed and 201 listed with its count, at the root, in `apps/web/` and at `.claude/CLAUDE.md`, in both modes; a last line without a newline counts; `CLAUDE.local.md`, `claude.md.txt` and `MY-CLAUDE.md` never listed; an untracked file is listed in working-tree mode, an ignored one is not; a file below `docs/tickets/` is listed; `commit("HEAD")` ignores uncommitted edits; a `CLAUDE.md` symlink to a 201-line `AGENTS.md` is listed in both modes, also through a symlinked directory; dangling and looping links do not fail; a directory with a non-ASCII name; an unknown ref raises `MaintError`; a non-UTF-8 file raises `MaintError`; `LINES == 200`; no key of `templates/config.json`, at any depth, contains `limit` or `lines` (case-insensitive), and its `claudeMd` keys are exactly `enabled`, `everyDays`, `delivery`, `files` (AC3).

Files:
- `<P>/scripts/gated_dev/maint/claude_md_limit.py`
- `<P>/tests/test_claude_md_limit.py`

Check: `uv run pytest <P>/tests/test_claude_md_limit.py <P>/tests/test_one_class_per_file.py` passes.

### Step 2: `over-limit` problem in `check-claude-md`

In `ClaudeMdCheck`, use one `ClaudeMdLimit` and add `{file, reason: ClaudeMdLimit.REASON, detail: limit.detail(n)}` for every **target** named `CLAUDE.md` that is over the limit in the working tree, **changed or not**. Today `run()` only inspects changed targets, so unchanged ones need their own pass. Report each file once; a deleted target gets only `deleted-target`. A target from `claudeMd.files` with another name is not limited. The problem does not depend on `budget`; `over-budget` is unchanged and may appear next to it. `changedTargets` keeps its meaning (an unchanged over-limit target is not in it). Update the class docstring.

Tests first, in `test_claude_md_check.py`: 201 lines within the budget rejected with exactly that detail, 200 accepted; `budget=1000` does not remove it; a target with 230 lines at the base rejected when unchanged, rejected when grown, accepted at 200 or fewer; a listed target with another name and 230 lines not reported; a target over the limit at the base, edited and then restored gives `outcome: rejected`, `changedTargets: []` and only `over-limit` problems (the state step 4 relies on).

Files:
- `<P>/scripts/gated_dev/maint/claude_md_check.py`
- `<P>/tests/test_claude_md_check.py`

Check: `uv run pytest <P>/tests/test_claude_md_check.py <P>/tests/test_claude_md_units.py` passes.

### Step 3: subcommand `check-claude-md-limit [--ref REF] [--cwd DIR]`

In `maint_cli.py`: add the command to `COMMANDS` and `ALLOWED` (`ref`, `cwd` only), `--ref` to `VALUE_OPTIONS`, and update the module docstring and `USAGE`. A `--ref` value starting with `-` is a usage error (it must not reach git as an option).

Dispatch it at the very top of `execute`, before `find_root`, `ensure_config` and `read_config`: it needs only `git -C <cwd> rev-parse --show-toplevel`, so a config file, valid or not, cannot affect it and nothing is written.

| Case | stdout | Exit |
| --- | --- | --- |
| all within the limit | `{"command": "check-claude-md-limit", "outcome": "ok"}` | 0 |
| over the limit | one line per file and nothing else: `{"command": "check-claude-md-limit", "outcome": "over-limit", "file": "...", "lines": 201, "limit": 200}` | 1 |
| unknown ref, git failure, unreadable file, not a repository | `{"outcome": "error", "message": ...}` (existing handler) | 1 |
| usage error (`--budget`, `--report`, `--base-commit`, `--kind`, `--ref` without a value) | `{"outcome": "usage", ...}` (existing handler) | 2 |

Tests first, in `test_maint_cli.py`: the four rows; two over-limit files give two lines; `--ref HEAD` differs from the working tree when there are uncommitted edits; run from a subdirectory with `--cwd`; an invalid `config.json` and a `claudeMd` with `files: []` or `enabled: false` change nothing; no config, state or other file is created; the usage cases added to the existing parametrised list; `--ref` with `check-claude-md` is a usage error; `--help` names the command.

Files:
- `<P>/scripts/gated_dev/maint/maint_cli.py`
- `<P>/tests/test_maint_cli.py`

Check: `uv run pytest <P>/tests/test_maint_cli.py` passes; `bash <P>/scripts/run.sh <P>/scripts/maint.py check-claude-md-limit --ref HEAD` prints the `ok` line and exits 0.

### Step 4: CLAUDE.md review (steward and skill)

Tests first, in `test_claude_md_review_skill.py`.

`agents/claude-md-steward.md`:
- `## Rules for edits`, new rule: a target named `CLAUDE.md` never ends above 200 lines, whatever the evidence, a retrospective note or an `ANSWER:` says; the limit is fixed and applies on top of `BUDGET`.
- A target above 200 at `BASE_COMMIT` is first condensed to 200 or fewer, before anything is added. Only non-protected text is condensed or removed; the evidence is the limit. This is the one exception to "Remove a line only with proof that it is stale" and to "Change the lines a finding needs"; say so in those two rules. Condense first (same facts in fewer lines), then remove what the repository itself shows best. List under `## Changes` what was condensed or removed.
- No overflow goes into another always-loaded file (a second `CLAUDE.md`, `CLAUDE.local.md`, an `@import`ed file). What does not fit goes under `## Proposed, not applied`, there also as a proposal for a normal doc the CLAUDE.md would link to (the steward may not create that doc).
- When protected text alone keeps a target above 200: leave that target unchanged and name the file, its line count and that the developer has to resolve it by hand, under `## Proposed, not applied`.
- Add `Over the limit` to the finding kinds in `## What to look for` and in the report layout; `### Second pass`: cut an `over-limit` target to 200 lines or fewer.

`skills/claude-md-review/SKILL.md`:
- Section 7 step 1: this first check may exit 1 with `rejected` when a target is already over the limit. When every problem is `over-limit`, that is expected: use its inputs and go on. `error`, or any other problem, goes to section 9.
- Section 7 step 4, second rejection: after the restore the check must say `ok` with no `changedTargets`, **or** `rejected` with an empty `changedTargets` and only `over-limit` problems (targets that were already over the limit at `<baseCommit>`). Anything else: section 9. For each remaining `over-limit` problem append one more line to `## Proposed, not applied`: `` `<file>` has <n> lines (limit 200) and the review could not bring it under the limit; the developer has to resolve it by hand.`` Adapt the sentence in section 1 that allows only one appended line.
- Section 8 step 2: `ok`, or for report only the same exception. PR body for report only: add the same line per file. The print and the notification stay `report only`.
- Do not mention `check-claude-md-limit` in this skill (`test_skill_names_every_maint_command_it_needs` lists its exact commands).

Files:
- `<P>/agents/claude-md-steward.md`
- `<P>/skills/claude-md-review/SKILL.md`
- `<P>/tests/test_claude_md_review_skill.py`

Check: `uv run pytest <P>/tests/test_claude_md_review_skill.py` passes.

### Step 5: agent instructions (dev tiers, planner, reviewer, retrospective)

Create `test_claude_md_limit_text.py` first; steps 6 to 8 extend it.

**Three dev agents**, the same text in each (`test_bodies_identical_outside_level`):
- `### Rules`, new bullet: no commit of yours leaves a `CLAUDE.md` you change above 200 lines, whatever the ticket, the plan, a finding, PR feedback or `DECISIONS` asks. Make room by condensing or removing other text of that file, never inside a keep block (`<!-- gated-dev: keep -->` to `<!-- gated-dev: end -->`) or a section whose heading contains `(binding)`. Never move the overflow into another always-loaded file (a second `CLAUDE.md`, `CLAUDE.local.md`, an `@import`ed file); put it in a normal doc the CLAUDE.md links to. Never offer an option that exceeds the limit.
- Prompt contract, after the `FEEDBACK=` bullet: `CLAUDE_MD_LIMIT:` (optional, with `MODE=fix-review` or `fix-pr`) followed by one line per file, `- <file>: <n> lines, limit 200`, with ` in the merge with <BASE_BRANCH>` appended when the count is that of the merge result. With it, `REVIEW_ROUND` and `FEEDBACK` are not required; adapt the "is missing" paragraph.
- New subsection `### CLAUDE.md limit round` after `### MODE=fix-pr`: with `CLAUDE_MD_LIMIT:` the run does only this, not the findings or feedback items. Bring every named file to 200 lines or fewer under the rule above. These files are in scope even when the plan does not list them. For a merge count, trim the branch by at least the surplus, in lines the base did not change since the merge base (`git diff HEAD...<BASE_BRANCH> -- <file>`), so the merge does not conflict. Commit as `fix(<KEY>): bring CLAUDE.md under the line limit` with the trailer `Limit-Fix: claude-md` plus the attribution line. Run the plan's verification (same 2 attempts and question). Append `## CLAUDE.md limit fix` to `dev-report.md` (per file: lines before and after, what was condensed, removed or moved, and what protected text prevents), ending with its own `## Guidance applied`; commit as `docs(<KEY>): update dev report for the CLAUDE.md limit`; end with `RESULT: OK`. When protected text makes 200 impossible, trim nothing in that file, say so in the report and still end with `RESULT: OK`: the orchestrator's check decides and asks.

**Planner**: under the `## Steps` rules, a step that adds to a `CLAUDE.md` must leave it at 200 lines or fewer, even when the ticket asks for more; plan what to condense in the same step (no protected text) or a normal doc the CLAUDE.md links to, never another always-loaded file.

**Reviewer**: new check bullet: every file named `CLAUDE.md` on the branch (`git -C <WORKTREE> ls-files -- ':(glob)**/CLAUDE.md'`), changed or not, with more than 200 lines is a `## Critical` finding, also with `REVIEW_SINCE`; no plan, decision or feedback item excuses it. Overflow moved into another always-loaded file is an `## Important` finding.

**Retrospective**: in the `## Notes for the CLAUDE.md review` bullet, when there are notes the section starts with the line `The CLAUDE.md review applies these notes only within the 200-line limit of a CLAUDE.md.` Keep "You do not change CLAUDE.md."

Files:
- `<P>/agents/ticket-dev-godzilla.md`, `<P>/agents/ticket-dev-workhorse.md`, `<P>/agents/ticket-dev-pawn.md`
- `<P>/agents/ticket-planner.md`
- `<P>/agents/ticket-reviewer.md`
- `<P>/agents/ticket-retrospective.md`
- `<P>/tests/test_claude_md_limit_text.py`

Check: `uv run pytest <P>/tests/test_claude_md_limit_text.py <P>/tests/test_dev_agents.py <P>/tests/test_agent_guidance.py <P>/tests/test_design_agent.py <P>/tests/test_retro_agent.py` passes.

### Step 6: limit check in `/ticket`

Extend `test_claude_md_limit_text.py` first, then edit `skills/ticket/SKILL.md`.

New section `## 8a. CLAUDE.md limit check`, between sections 8 and 9:

- Rule: no commit in which a file named `CLAUDE.md` has more than 200 lines is pushed or merged. It holds in every mode (`light` included), with and without `--auto-approve` and `--auto-merge`, in feedback rounds, after **Accept as is** (H5), and whatever a ticket, plan, comment or the developer says. Nothing configures it.
- Command, run on the commit that would be pushed: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" check-claude-md-limit --ref HEAD --cwd <wt>`.
- Exit 0: go on. Any other exit, for whatever reason, blocks the push and the merge.
- `"outcome": "over-limit"` lines, the first time in this push or merge attempt: one fix round. It does not change `reviewRound`. Spawn the dev agent (section 4: tier, promotion, stage run) with `MODE=fix-review` on `devTier`, or in section 9b `MODE=fix-pr` on the round's tier, plus the `CLAUDE_MD_LIMIT:` lines. Handle the result as in section 7 without the `Plan-Step:` check; a run without a commit is not a failure, the check decides. Then verification and the check run again: continue at section 9a step 1, or in section 9b at step 8.1. With `autoMerge`, set `stage: "review"` and go through section 8 first (it returns through 9a), so nothing reaches the base branch without a review.
- Over the limit again after that round: stop. Print one line per file, `<file>: <n> lines, limit 200`, and that nothing was pushed or merged, then ask: **Shorten it by hand, then check again (recommended)** · **Another fix round** · **Abort** (section 10). No option pushes or merges; a free-text request to do so gets this rule and the same question again.
- Any other non-zero exit: `Requires Python 3.14+` follows the first-use rule; otherwise show the message and ask **Retry** · **Abort**. There is no Skip.

Call sites (keep the step numbers of 9a; `test_run_record_skill.py` pins them):

| Where | Change |
| --- | --- |
| Section 4 prompt block | add `CLAUDE_MD_LIMIT:` (dev only, section 8a) with its line format, before `DECISIONS:` |
| Section 8, H5 **Accept as is** | does not waive the limit (section 8a) |
| 9a intro | "no subagent" gets the exception of the fix round of section 8a |
| 9a step 3 | after the clean-tree check and before both the branch to 9e and the push |
| 9b intro and step 8.1 | after the clean-tree check, before the push; allow the 8a fix round among its subagents |
| 9e intro | same exception to "no subagent" |
| 9e step 4 | on the merge commit, **always**, also when the verification re-run is not needed. Over the limit: `git -C <wt> switch <branch>` first (the merge commit is dropped), then the 8a fix round with the merge suffix on its lines |
| 9e step 5 | push only a merge commit that passed step 4; each retry goes through steps 2 to 4 again |
| 9e steps 4 and 5, **Open a PR instead** | state that it continues at section 9a step 2 as in step 3, so the check runs before that push |

Tests: section 8a has the command, "every mode", both flags and H5, and the stop's options contain no push or merge; in 9a and 9b the reference to section 8a comes before `push -u origin` and `push with a plain`; in 9e it comes before `git -C <wt> push origin HEAD:refs/heads/<baseBranch>` and says it always runs; every `git ... push` of the ticket branch in the skill sits in a section that references 8a; the section 4 block has `CLAUDE_MD_LIMIT:`; the command parses with `MaintCli.parse_args`.

Files:
- `<P>/skills/ticket/SKILL.md`
- `<P>/tests/test_claude_md_limit_text.py`

Check: `uv run pytest <P>/tests/test_claude_md_limit_text.py <P>/tests/test_run_record_skill.py <P>/tests/test_design_skill.py <P>/tests/test_run_sh.py <P>/tests/test_retro_triggers.py` passes.

### Step 7: this repository (binding rule and CI)

- Root `CLAUDE.md`: new section `## CLAUDE.md size (binding)` after `## Python style (binding)`: every `CLAUDE.md` of this repo has at most 200 lines, no exception and no setting; condense or link to a normal doc, never move the overflow into another always-loaded file; the check command; CI enforces it. In the maintenance bullet name `check-claude-md-limit` next to `check-claude-md`, and in the plan-approval bullet say that `/ticket` runs it before every push and merge. The file has 96 lines now.
- `.github/workflows/test.yml`, job `python` (it has Python 3.14+ and runs on `push` and `pull_request`), after `uv sync`: step `CLAUDE.md line limit` running `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py check-claude-md-limit --ref HEAD`. The `test` job has no Python 3.14, so do not put it there.
- Tests: the root file has a `(binding)` heading whose section names 200; `ClaudeMdLimit(<repo root>, ProcessRunner.default_run).working_tree()` is empty; the workflow's `python` job contains the command. Read the workflow as text; PyYAML is not a dependency.

Files:
- `CLAUDE.md`
- `.github/workflows/test.yml`
- `<P>/tests/test_claude_md_limit_text.py`

Check: `uv run pytest <P>/tests/test_claude_md_limit_text.py` passes, and the CI command exits 0 locally.

### Step 8: documentation

- `references/maintenance.md`: a `check-claude-md-limit [--ref REF]` row in the `maint.py` table (output lines, exit codes 0, 1 and 2, no config read); add it to the "write nothing" sentence; an `over-limit` row in the reasons table (changed or not, independent of `--budget`, only files named `CLAUDE.md`); in **Flow**, trimming first, and the report-only delivery with remaining `over-limit` problems.
- `references/pipeline-spec.md`: a row in §2 Principles; in §3 the limit stop next to the conflict paragraph (options, no waiver); in §5 the `complete` and `addressing_review` rows and the paragraph on fix rounds (`CLAUDE_MD_LIMIT:`, `Limit-Fix:`); one sentence in §5a.
- `README.md`: the limit in `### CLAUDE.md review`; in `### Auto-merge (no PR)` and `### After the PR is open` the check before the push; a short `### CLAUDE.md line limit` subsection after `### After the PR is open` (rule, command with `bash scripts/run.sh`, exit codes, what happens when it cannot be fixed); a history entry `### CLAUDE.md line limit (1.10.0, December 2026)` before `## Requirements` with the decisions: constant instead of a setting, checked on the commit that is pushed, the whole branch and not only the ticket's files, protected text never trimmed, report only instead of a failure. Use the version step 9 sets.
- Tests: needles for each file in `test_claude_md_limit_text.py`; add `over-limit` to the reasons in `test_maintenance_reference_documents_the_review`.

Files:
- `<P>/README.md`
- `<P>/skills/ticket/references/maintenance.md`
- `<P>/skills/ticket/references/pipeline-spec.md`
- `<P>/tests/test_claude_md_limit_text.py`
- `<P>/tests/test_claude_md_review_skill.py`

Check: `uv run pytest <P>/tests/test_claude_md_limit_text.py <P>/tests/test_claude_md_review_skill.py <P>/tests/test_retro_docs.py <P>/tests/test_design_docs.py <P>/tests/test_no_named_mcp.py` passes.

### Step 9: version and description

First read the version rule in the root `CLAUDE.md`. While it says to bump (issue 65 is still open): plugin `1.9.0` to `1.10.0` in `plugin.json` and the catalog entry, `metadata.version` `1.10.0` to `1.11.0`, and the two pinned versions in `test_retro_docs.py`. If the rule has changed to "never change versions", change only the descriptions and drop the number from the README heading.

Add the same sentence to both descriptions, after the CLAUDE.md review sentence: "Never pushes or merges a CLAUDE.md over 200 lines: a fixed limit, checked before every push and merge."

Files:
- `<P>/.claude-plugin/plugin.json`
- `.claude-plugin/marketplace.json`
- `<P>/tests/test_retro_docs.py`

Check: `claude plugin validate .` passes; `uv run pytest <P>/tests/test_retro_docs.py <P>/tests/test_design_docs.py` passes.

## Tasks

### Task T1: deterministic check

Steps: 1, 2, 3

Read first: `<P>/tests/gd_testkit/maint_repo.py`, `<P>/scripts/gated_dev/maint/base_branch.py`, `<P>/scripts/gated_dev/maint/maint_error.py`, `<P>/scripts/gated_dev/process_runner.py`, `<P>/templates/config.json`

Provides: `ClaudeMdLimit(worktree, run)` in `gated_dev.maint.claude_md_limit` with the signatures of step 1; `check-claude-md` problems `{file, reason: "over-limit", detail: "<n> lines, limit 200"}` for changed and unchanged targets; `maint.py check-claude-md-limit [--ref REF] [--cwd DIR]` with the output and exit codes of the step 3 table.

Tier: workhorse - new class and CLI command with exact contracts; symlink handling needs care

### Task T2: CLAUDE.md review

Steps: 4

Read first: `<P>/scripts/gated_dev/maint/claude_md_check.py`

Provides: review behaviour for the docs: over-limit targets are trimmed first; after a second rejection the report-only delivery accepts an empty `changedTargets` with only `over-limit` problems.

Tier: workhorse - prompt text with a changed acceptance rule, pinned by tests

### Task T3: ticket pipeline

Steps: 5, 6

Read first: `<P>/tests/test_dev_agents.py`, `<P>/tests/test_run_record_skill.py`

Provides: section `## 8a. CLAUDE.md limit check` in `skills/ticket/SKILL.md`; the prompt lines `CLAUDE_MD_LIMIT:` / `- <file>: <n> lines, limit 200`; the trailer `Limit-Fix: claude-md`; the test file `<P>/tests/test_claude_md_limit_text.py`.

Tier: workhorse - several prompt files and call sites, all spelled out

### Task T4: repository rule, CI, docs and release

Steps: 7, 8, 9

Read first: `<P>/skills/ticket/SKILL.md` (sections 8a, 9a, 9b, 9e), `<P>/skills/claude-md-review/SKILL.md` (sections 7 and 8), `<P>/tests/test_design_docs.py`

Provides: None

Tier: workhorse - mostly documentation, but it touches `.github/workflows/**` (a risk path)

## Gated operations

None

## Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
- `uv run ruff check .`
- `claude plugin validate .`
- `jq -e . .claude-plugin/marketplace.json`
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py check-claude-md-limit --ref HEAD`

The tests of this plugin alone took about 6 minutes on the unchanged branch (1967 passed); run the suite in the background.

## Risks

- **Pipeline enforcement is prompt text.** The orchestrator, not a hook, runs the check. Limited by a single definition (section 8a), a check on the exact commit to be pushed, tests on the order of check and push at every site, and CI in this repository.
- **A file already over the limit on the base branch** blocks unrelated tickets until it is trimmed (a spec assumption). The fix round names the files as in scope, and the stop says exactly what is too long.
- **The merge result is over the limit although both sides are not** (9e). The fix has to land on the ticket branch, so the dev agent gets the merged count and trims lines the base did not change. If that is not enough, the run stops.
- **Extra review with auto-merge.** After a limit fix the run goes through section 8 again. The spec does not ask for it; it keeps the existing rule that nothing reaches the base branch without a review (R5).
- **The review skill now sees `rejected` in places that used to be `ok`** (the first input check and the check before the commit). Step 4 covers both; missing one would turn a report-only review into a failure.
- **False passes.** Undecodable files and git errors fail closed (exit 1). Symlinks that leave the repository are not measured.
- **Version conflicts** with parallel PRs or issue 65. Step 9 reads the rule in force when it runs.

## Dev tier

workhorse - 9 steps with contracts and texts spelled out, about 25 files, mostly Markdown and tests; the risk is consistency between call sites, which tests pin

## Guidance applied

- G-plan-1
