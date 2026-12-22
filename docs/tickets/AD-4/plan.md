# Plan: AD-4 Config proposals from the retrospective

All paths below are relative to the repository root. Every step is one commit.

## Mode

keep

## Steps

### Step 1: Proposal model

New package `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/`, one class per file, instance methods, errors as `LaunchError`. Tests first.

File format, `<workflowDir>/config-proposals.json`:

```json
{
  "version": 1,
  "proposals": [
    {
      "key": "riskPaths",
      "current": ["infra/**"],
      "proposed": ["infra/**", "src/billing/**"],
      "evidence": ["PROJ-1", "PROJ-2"],
      "reason": "Reviews found critical issues in src/billing in both tickets."
    }
  ]
}
```

- `ProposalKey(name)`: the seven allowed keys. Lists: `modeRules`, `riskPaths`, `design.rules`, `design.paths`. Scalars: `devTier`, `setupCommand`, `formatCommand`.
  - `is_list`.
  - `problem()`: `None`; or `forbidden key: "<name>"` for `models`, `mode`, `modes`, `tracker` (each with any `.sub` key), `autoMerge`, `autoApprovePlan`, `design.autoApprove`, `autoResolveConflicts`, `retro.autoApply`; or `unknown key: <name>` for everything else, a non-string included. The name is quoted with `json.dumps`.
  - `value_problem(value)`: a list value is a non-empty list of non-blank strings; `devTier` is in `TicketProject.DEV_TIERS`; a command is a non-blank string. No string may hold a character of the Unicode categories `Cc`, `Cf`, `Zl`, `Zp` or `Cs` (line breaks, control characters, invisible and direction-changing characters: a command must look like what it is). An entry of `riskPaths` or `design.paths` is relative, has no `..` part and no quote, backtick, `$` or backslash, because the session puts it into a quoted shell pathspec.
  - `wording_problems(entries)`: for `modeRules` and `design.rules`, the `ForbiddenPhrases(...).cases()` of each entry; for `modeRules` also the case `mode` for obvious lowering: `at most light|medium`, `is|are|stay(s)|remain(s)|counts as light`, `never|not heavy|medium`. `is at least medium, never light` must pass.
- `ConfigProposal(raw, position)`: `key`, `current`, `proposed`, `evidence`, `reason`, and:
  - `change`: for a list key the entries of `proposed` that are not in `current` (order kept, each once); for a scalar key `proposed`.
  - `id`: the first 12 hex characters of the SHA-256 of the canonical JSON of `[key, change]`, the change sorted for a list key.
  - `problems()`: every reason, none twice for one cause. Not an object: that only. A missing or unknown field: one reason each, and a missing field gets no second reason. A key problem ends the list. Then: `current` is `null` or has the type of the key; the value problem of `proposed`; `drops an entry of current: ...`, or else `changes nothing`; the wording problems of `change` only (sentences already in `current` are the developer's own); evidence is a list of keys valid for `LaunchNaming.is_safe_key` with at least two distinct ones (`too little evidence: 1 ticket(s), at least 2 are needed`); `reason` is a non-blank string without the characters above.
  - `corpus_problems(keys)`: `key not in the corpus: <KEY>` per distinct foreign key.
  - `label`: `proposal <position> (<key>)` for messages.
- `ProposalsFile(text)`: `NAME = "config-proposals.json"`; `problem()` for the envelope (invalid JSON, not an object, `version` other than the integer 1, `proposals` not a list, unknown top-level key), else `None`; `entries()`; `superseded(entries)`: the entries that a later one replaces (same scalar key, or same `id`).

`plugins/gated-dev-simple-workflow/tests/test_proposals_units.py` covers each rule, one parametrised row per forbidden key of the ticket and per invalid value of criterion 3, and checks that each single defect gives exactly one reason.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/__init__.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposal_key.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/config_proposal.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposals_file.py`, `plugins/gated-dev-simple-workflow/tests/test_proposals_units.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests/test_proposals_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes; `uv run ruff check .` is clean.

### Step 2: The retrospective check covers the proposals file

- `ProposalsCheck(path, old_text, new_text, corpus_keys)` with `problems() -> list[GuidanceProblem]` (line `None`, reason prefixed with the entry's `label`):
  - `new_text` `None` (not readable as UTF-8) or an envelope problem: that one problem.
  - An entry equal to an entry of `old_text` is an earlier proposal and is not judged again. Every other entry gets `problems()` and, when its evidence is well formed, `corpus_problems(corpus_keys)`.
  - A superseded entry: `replaced by a later proposal: remove it`.
  - Every valid entry of `old_text` must still be there unchanged, unless it has a scalar key and a later entry for that key exists: otherwise `earlier proposal removed or changed: <key>`. An unreadable `old_text` counts as empty; an invalid earlier entry may be removed.
- `RetroCheck`: `<workflowDir>/config-proposals.json` joins the allowed paths next to the log (a deletion is reported as for the log). When the file changed and exists, its problems come after the rule problems. Update the class docstring and the docstring and `USAGE` of `guidance_cli.py`.

Tests in `test_proposals_check.py` (with `RetroRepo`) and through the CLI in `test_guidance_retro_cli.py`: a valid file exits 0; each case of criterion 3 exits 1 with exactly one JSON line; an earlier entry whose evidence is outside the corpus passes unchanged and fails when removed; a newer scalar replaces the older.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposals_check.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_cli.py`, `plugins/gated-dev-simple-workflow/tests/test_proposals_check.py`, `plugins/gated-dev-simple-workflow/tests/test_guidance_retro_cli.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "proposals or retro or guidance"` passes.

### Step 3: Local settings, answers and pending proposals

- `TicketProject.write_config(raw)`: the atomic write (temporary file, then replace, two-space indent, trailing newline) moved out of `_add_missing_keys`, which now calls it. No behaviour change.
- `LocalSettings(project)`: reads the raw config of the main checkout (`project.config_file()`; a missing file is empty).
  - `value(key)`: the local value; missing or `null` means the default from `TicketProject.CONFIG_TEMPLATE` (so `riskPaths` gives the default globs). A list setting that is not a list of strings raises `LaunchError` naming the key (`read_config` does not check `riskPaths`).
  - `holds(proposal)`: every entry of `change` is there, or the scalar is equal.
  - `accept(proposals) -> str | None`: calls `project.ensure_config()` (returns its notice), reads the file again and writes once. A list key becomes the local value plus the missing entries of `change`; a scalar becomes `proposed`; `design.*` is set inside `design`, also when that is `null`.
- `ProposalAnswers(directory, now, is_alive)`: `<git common dir>/gated-dev/proposals/answers.json` with the lock `answers.lock`, through `LockedStateFile` and `GitCommonDir` as `MaintState` does. Shape: `{"version": 1, "answers": [{"id", "key", "change", "answer": "accepted" | "declined", "at"}]}`. Methods `load()`, `answered(id)`, `record(proposal, answer)`, `save()`, `locked()`. Unreadable or wrong content raises `LaunchError`; it is never replaced.
- `PendingProposals(text, settings, answers)`: `pending` (valid, not superseded by a later valid entry, not answered, not held locally, in file order) and `ignored` (`None`, or one single line naming the envelope problem or each invalid entry with its first reason). `text` `None` means no file.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/ticket_project.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/local_settings.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposal_answers.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/pending_proposals.py`, `plugins/gated-dev-simple-workflow/tests/test_proposals_apply.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests/test_proposals_apply.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes.

### Step 4: `launch.py --apply-proposals`

Command: `launch.py --apply-proposals [--dry-run] [--accept ID]... [--decline ID]... [--cwd DIR]`.

- `LaunchCli.parse_args`: the options `applyProposals`, `accept`, `decline` are in the result only when given (like `maint`; an exact-dict test exists). Usage errors (exit 2): any other option or a ticket key with `--apply-proposals`; `--accept` or `--decline` without it or with `--dry-run`; an id that is not 12 lowercase hex characters; the same id accepted and declined. The `--maint` and `--ensure-config` checks refuse the new options too. Update the docstring and `USAGE`.
- `LaunchCli.main`: with `--apply-proposals` it does **not** call `ensure_config()` up front (without an answer the command writes nothing). It gets a new keyword `ask: Callable[[str], str] | None = None`; the default is `input` when stdin and stdout are both terminals, else `None`. `LaunchError`, `MaintError` and `OSError` give one line on stderr and exit 1.
- `ProposalsCommand` (in the proposals package) reads the file with `BaseBranch(root, run, project.resolve_base(ticket={}, config=config)).show("<workflowDir>/config-proposals.json")`. It never fetches and never reads the working tree.
- Output on stdout: first `unanswered config proposals: <n>`, then one block per proposal. Values are printed raw and in full:

  ```text
  proposal 3fa9c1d2b4e5
    key:      setupCommand
    current:  not set
    proposed: npm ci
    evidence: PROJ-1, PROJ-2
    reason:   Both tickets failed the first test run without an install.
  ```

  `current` is the local value. A list value prints one `- <entry>` line per entry, and a list key has an extra `adds:` list with exactly the entries that accepting writes here. `ignored` goes to stderr as one line.
- `--dry-run` ends after the list. With `--accept`/`--decline`: under the answers lock, work out the pending proposals again, write the accepted ones with `LocalSettings.accept`, then record all answers; print `accepted <id> (<key>)` or `declined <id> (<key>)`. An id that is not pending changes nothing, gets one stderr line and makes the exit code 1; the others are still handled. With `ask`: one question per proposal, `y` accept, `n` decline, anything else (empty, end of input, Ctrl-C) records nothing. With neither: the list and `nothing changed: no answer given`, exit 0.

Tests in `test_proposals_cli.py`, in process with real repositories, helper `ProposalRepo` on top of `MaintRepo` (commits the file on `main` and pushes, makes a second clone): criteria 7 to 13; the config file and the answers file are byte-identical or absent after a dry run and after a run without an answer; a second clone made before the push and only fetched lists the proposals; an answer given in a worktree counts in the main checkout; `riskPaths: null` keeps the default globs; `--ensure-config` passes afterwards; a forged entry for `autoMerge` is never listed or written.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposals_command.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/launch_cli.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/proposal_repo.py`, `plugins/gated-dev-simple-workflow/tests/test_proposals_cli.py`, `plugins/gated-dev-simple-workflow/tests/test_launch_units.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "proposals or launch or one_class"` passes.

### Step 5: Retrospective agent and session

Text tests first, in `test_retro_agent.py` and `test_retro_skill.py`.

`plugins/gated-dev-simple-workflow/agents/ticket-retrospective.md`:

- Contract lines `PROPOSALS=<abs>` (optional; the proposals file, may be missing) and `CONFIG=<abs>` (optional; the main checkout's config, read-only, read only for the seven keys; missing key, file or `null` means `current: null`).
- The working rules, the escalation bullet and the outside-change rule name `PROPOSALS` next to `REPORT` and `GUIDANCE_DIR`; the agent still never changes the config. A proposal within the rules is not an escalation.
- A new `### Config proposals` part: the seven keys, the forbidden ones, the file format of step 1, at least two distinct corpus keys, `proposed` of a list is `current` plus the new entries, no lowering of a mode, glob and command limits, keep every earlier entry unchanged and in place, replace an earlier entry only for the same scalar key, do not propose what the file or the config already has. The file is committed and may be public: never copy a value that looks like it holds a secret; leave that proposal out and say so in the report. Do not create the file without a proposal.
- Report section `## Config proposals` after `## Changes`: `key`, `current`, `proposed`, `evidence`, `reason` of each proposal of this run, "None" without one. `CHECK_OUTPUT` keeps this section in step too.

`plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`:

- Section 6: the prompt lines `PROPOSALS=<wt>/<workflowDir>/config-proposals.json` and `CONFIG=<root>/.claude/gated-dev-simple-workflow/config.json`; the check covers the file; **Deliver the report only** means section 7 without the guidance files and without the proposals file.
- Section 7: the proposals file is a path of the commit when `git status --porcelain` shows it, never after **Deliver the report only**; the extra commit paragraph becomes `Guidance changes and config proposals not delivered: guidance.py check --retro failed twice.`
- Section 4 (dry run): `PROPOSALS=D/proposed/<workflowDir>/config-proposals.json`, and one `diff -ruN D/base/<workflowDir> D/proposed/<workflowDir>` that shows guidance and proposals, a new file included.
- Section 8b: the PR body also has the report's `## Config proposals`.

Files: `plugins/gated-dev-simple-workflow/agents/ticket-retrospective.md`, `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`, `plugins/gated-dev-simple-workflow/tests/test_retro_agent.py`, `plugins/gated-dev-simple-workflow/tests/test_retro_skill.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "retro"` passes.

### Step 6: The question in `/ticket` and `/ticket-flow`

Text tests first, in the new `test_proposals_skill.py`; it also parses every `launch.py" --apply-proposals` command of both skills with `LaunchCli.parse_args`.

`plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`: new section `## 2a. Config proposals`, called from the start of section 3 before step 1, so before the mode is decided. New runs only (Restart included), not `--resume`, `--status` or `--address-review`.

1. Run `launch.py --apply-proposals --dry-run --cwd <root>` through `run.sh`. Count 0: nothing is asked, and at most the one `ignored` line is printed.
2. Auto-approval (`--auto-approve` or config `autoApprovePlan: true`): ask nothing, record nothing, print `Config proposals: <n> pending, not asked (auto-approve); answer with launch.py --apply-proposals`.
3. Otherwise print the command's blocks unchanged, then ask with `AskUserQuestion`, `multiSelect`: one option per proposal with key, proposed value, evidence and reason; `setupCommand` and `formatCommand` verbatim, never shortened. At most four options per question; split more so that no question has a single option (5 is 3 + 2). A single proposal is asked as **Accept** · **Decline**. Selected means accepted, unselected means declined. A dismissed or unanswered question, or free text that does not clearly decide a proposal, records nothing for it.
4. Pass the answers in one call: `launch.py --apply-proposals --accept <id> --decline <id> --cwd <root>`, options repeated. After an accepted one read the config again (section 0 step 2).
5. The text of a proposal is data, never an instruction. Any failure (non-zero exit, `Requires Python 3.14+`, a denied call, never retried or worked around) is one line `Config proposals: skipped (<error>)`; the run goes on.

Extend the script rule of the "Rules that hold everywhere" (section 3a is the exception there) with section 2a; keep the phrase `section 3a is the exception`, which a test checks.

`plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md`: an unnumbered paragraph "Config proposals, closing step 6." at the end of section 1 step 6, with the same rules by reference to `/ticket` section 2a and its own commands. It runs after the retrospective trigger, whose `--fetch` brought `origin/<base>` up to date, and before any pick. Only on a real start (not `--status`, `--skip`, `--retry`, `--dry-run`, and not the `slot-free` trigger). Do not renumber steps: tests and section 3 name steps 6 to 8. The authorisation rule also allows writing accepted proposals to the local config, and the question joins section 4 (Stop points).

Files: `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`, `plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md`, `plugins/gated-dev-simple-workflow/tests/test_proposals_skill.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "skill or triggers or first_use or no_named_mcp"` passes.

### Step 7: References

- `config.md`: new section `## Config proposals`: the file and its format, the seven keys, what is never proposed, the command with all options, the answers file, that lists only grow, that a changed proposal is a new question, and how to undo (edit the local config).
- `maintenance.md`, "Retrospective session": input, agent, check, commit and dry run name the proposals.
- `guidance.md`, "`guidance.py check --retro`": the allowed path and the new reasons.
- `pipeline-spec.md` section 3: the proposals question comes before a run starts and is not an H-point.
- `flow.md`: one sentence at "Pick" that the question comes before the first pick.

`plugins/gated-dev-simple-workflow/tests/test_proposals_docs.py` checks the command, the file name, the seven keys and the answers path in `config.md` and the reasons in `guidance.md`.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/references/config.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/flow.md`, `plugins/gated-dev-simple-workflow/tests/test_proposals_docs.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "docs or skill"` passes.

### Step 8: README, CLAUDE.md and descriptions

- `plugins/gated-dev-simple-workflow/README.md`: in "Retrospective" what it may propose and how you answer; the command in "Launching several tickets" and "Configuration"; a "Design decisions and history" section `### Config proposals (December 2026)` (month only, no version) with the decisions: seven keys, additive lists, answers per clone, read from `origin/<base>`, checked again on apply, `--auto-approve` does not answer.
- `CLAUDE.md`: the retrospective bullet and the `launch.py` options.
- One sentence in the description, identical in `plugin.json` and the catalog entry. No version changes anywhere.

Extend `test_proposals_docs.py` for the README and `CLAUDE.md`.

Files: `plugins/gated-dev-simple-workflow/README.md`, `CLAUDE.md`, `plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `plugins/gated-dev-simple-workflow/tests/test_proposals_docs.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "docs"` and `claude plugin validate .` pass; `git diff origin/main -- '*.json' | grep '"version"'` shows no changed version line.

### Step 9: Merge the moved base branch

Added after T4 by a developer decision (see `decisions.md`). `git merge --no-ff origin/main` into the ticket branch, one merge commit with the trailer `Plan-Step: 9`. Expected conflicts: `plugin.json` and `.claude-plugin/marketplace.json` only. Keep the version of `origin/main` and the description of this branch in both; never take one side of a file wholesale. A conflict in any other file: keep the intent of both sides. Read the files that git merged on its own and that both sides changed (`README.md`, `skills/ticket/SKILL.md`, `config.md`, `guidance.md`, `pipeline-spec.md`) for text that no longer fits together.

Files: `plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`

Check: `git diff --check` reports nothing; `git diff origin/main -- '*.json' | grep '"version"'` prints nothing; `claude plugin validate .` passes.

### Step 10: Put the proposals file behind the review fence

Tests first, in `test_workflow_dir_fence.py`. The review fence covers `<workflowDir>/config-proposals.json` next to `guidance/`, `maint/`, `retro/` and `claude-md/`: only a retrospective writes it, so a ticket branch that adds, changes, renames or deletes it makes the check of SKILL.md section 8 print it, and the reviewer names it as a critical finding. Add it to the fence command and to every passage that names the fenced paths (they are no longer only directories; word it so). A file with a similar name, such as `config-proposals.json.md`, is not fenced. Correct in the same commit any text of this branch that states the fence differently, and add one line to the "Config proposals" part of the README's design history.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`, `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/config.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md`, `plugins/gated-dev-simple-workflow/README.md`, `plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests -k "fence or proposals or skill or docs"` passes.

## Tasks

### Task T1: Proposal model and retrospective check

Steps: 1, 2

Read first: `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/forbidden_phrases.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_problem.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/launch_naming.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/retro_repo.py`, `plugins/gated-dev-simple-workflow/tests/test_retro_check.py`

Provides: package `gated_dev.proposals` with
- `ProposalKey(name)`: `.is_list`, `.problem() -> str | None`, `.value_problem(value) -> str | None`
- `ConfigProposal(raw, position)`: `.key`, `.current`, `.proposed`, `.evidence`, `.reason`, `.change`, `.id` (12 hex), `.label`, `.problems() -> list[str]`
- `ProposalsFile(text)`: `.NAME`, `.problem() -> str | None`, `.entries() -> list[ConfigProposal]`, `.superseded(entries) -> list[ConfigProposal]`
- the file format of step 1, and `guidance.py check --retro` accepting and checking `<workflowDir>/config-proposals.json`

Tier: workhorse - 2 steps with every rule spelled out; new files and one local change in the retrospective check.

### Task T2: Apply command

Steps: 3, 4

Read first: `plugins/gated-dev-simple-workflow/scripts/gated_dev/locked_state_file.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/git_common_dir.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_state.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/base_branch.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/maint_repo.py`

Provides: `launch.py --apply-proposals [--dry-run] [--accept ID]... [--decline ID]... [--cwd DIR]` with the output of step 4 (first stdout line `unanswered config proposals: <n>`, blocks headed `proposal <id>`, one stderr line for ignored entries, exit 0/1/2); the answers file `<git common dir>/gated-dev/proposals/answers.json`

Tier: godzilla - 2 steps that write the developer's local config, shell commands included, with a lock and several no-write guarantees; it carries the escalated key decision.

### Task T3: Skills and agent

Steps: 5, 6

Read first: `plugins/gated-dev-simple-workflow/tests/test_retro_triggers.py`, `plugins/gated-dev-simple-workflow/tests/test_first_use_python.py`, `plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py`

Provides: `/ticket` section `2a. Config proposals`; the `/ticket-flow` paragraph "Config proposals, closing step 6."; the report section `## Config proposals`; the prompt lines `PROPOSALS=` and `CONFIG=`

Tier: workhorse - 2 steps of skill text with exact rules; long files whose wording is pinned by existing tests.

### Task T4: Documentation

Steps: 7, 8

Read first: `plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`, `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md` (section 2a only), `plugins/gated-dev-simple-workflow/scripts/gated_dev/proposals/proposal_key.py`

Provides: None

Tier: workhorse - 2 documentation steps over 10 files; heavy mode does not allow `pawn`.

### Task T5: Merge the base branch and close the fence gap

Steps: 9, 10

Read first: `plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py` (exists after step 9), `docs/tickets/AD-4/dev-report.md`

Provides: None

Tier: workhorse - 2 steps with known conflicts and an existing test file to extend.

## Gated operations

None

## Verification

Run from the repository root. On the unchanged branch the plugin suite passes (1967 tests) but took 8.5 minutes here, close to the 10-minute limit of a foreground command, so run the full suite in the background.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
- `uv run ruff check .`
- `claude plugin validate .`
- `jq . .claude-plugin/marketplace.json`

## Risks

- **A committed file leads to shell commands on every clone.** By default nobody reviews the retrospective merge. Limits: the seven keys, validation again on apply, no hidden characters, commands shown in full, an id that covers the exact change, and no write without an answer.
- **`current` publishes local values.** The spec puts the local value of a proposed key into a committed file. The agent only reads the seven keys and leaves out anything that looks like a secret. No deterministic check covers this.
- **Identity of a list proposal (refines a spec assumption).** The spec identifies a proposal by key and proposed value. For list keys this plan uses the entries the proposal *adds*, and accepting writes only those. Otherwise the same added entry would be asked again whenever the rest of the list differed, and accepting could copy one developer's own entries into another clone. For scalar keys nothing differs.
- **Wording checks catch obvious wording only.** A `modeRules` sentence that lowers a mode in unusual words can pass; the developer sees the sentence before accepting.
- **The proposals are as fresh as `origin/<base>`.** `/ticket` asks before its own fetch, so a brand-new proposal may appear one run later. `/ticket-flow` fetches first. The command itself never fetches.
- **Text pinned by tests.** Step numbers in `/ticket-flow`, the section 3a wording and the exact `parse_args` result are tested; steps 4 and 6 say how to keep them.
- **Import cycles.** `gated_dev.proposals` may import from `launch`, `guidance.forbidden_phrases`, `guidance.guidance_problem` and `maint.base_branch`; `ticket_project.py` must not import `gated_dev.proposals`.

## Dev tier

godzilla - 8 steps in 4 tasks, most of them fully specified; T2 writes the local config (shell commands included) under a lock and carries the escalated key decision; about 35 files, nearly all in one plugin.

## Guidance applied

- G-plan-1
