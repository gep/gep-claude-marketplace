# Dev report: AD-1

## Task T1

Due rule and maintenance kind.

Steps done:

- Step 1 (`retro.firstAfter`): 3d94366
- Step 2 (maintenance kind `bootstrap`): fb5553a

Checks:

- Plugin test suite before the first change: 1967 passed.
- Step 1 check (`test_maint_config.py`, `test_maint_due.py`, `test_maint_cli.py`, `test_launch_units.py`): 574 passed.
- Step 2 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2012 passed.
- `uv run ruff check .`: passed.

Deviations from the plan (existing tests changed beyond the ones the steps name; each follows directly from the planned behaviour):

- `test_due_fetch_sees_the_ticket_that_only_the_remote_has` (step 1): 9 tickets without a retro entry are now due. Its setup sets `retro.firstAfter: 10`; its assertions are unchanged.
- `test_status_prints_one_line_per_kind_with_log_state_running_and_pr` (step 2): `status` prints a third line, for `bootstrap`.
- `test_a_table_passed_to_the_constructor_adds_a_kind` and `test_ensure_config_adds_the_missing_maintenance_keys_and_keeps_the_set_ones` (step 2): the kind list and the added keys now include `bootstrap`.

## Guidance applied

None

## Task T2

Guidance origin and bootstrap check.

Steps done:

- Step 3 (the `bootstrap` origin): 132d8d7
- Step 4 (`WorktreeDiff`): 7370841
- Step 5 (`guidance.py check --bootstrap`): b688eba

Checks:

- Plugin test suite before the first change of this task: 2012 passed.
- Step 3 check (`test_guidance.py`, `test_guidance_rules.py`, `test_retro_check.py`): 133 passed.
- Step 4 check (`test_worktree_diff.py`, `test_retro_check.py`, `test_guidance_retro_cli.py`, with `test_one_class_per_file.py`): 100 passed.
- Step 5 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2142 passed. After moving the new option checks into `parse_args` (no new classmethod), the guidance tests and the repo-wide text tests ran again: 261 passed.
- `uv run ruff check .`: passed.

Deviations from the plan:

- `WorktreeDiff` has one method beyond the list of step 4, `outside(changes, free=, kept=)`: the rule for changed paths, shared by `RetroCheck` and `BootstrapCheck` instead of written twice. Messages are unchanged.
- `--files` with a path that is not a directory is an error (exit 2); the plan does not say.
- No existing assertion changed; existing test files only got new cases.

Note for later tasks and the review: every check of a guidance file (this one and the retrospective's) reads the rules only. Free text before the first rule is allowed by the file format and is checked neither for evidence nor for forbidden phrases, so the developer's review of the PR is the safeguard there.

## Guidance applied

None

## Task T3

Merged PRs and config proposal.

Steps done:

- Step 6 (`maint.py merged-prs`): 2ff35d4
- Step 7 (`maint.py config-proposal`): 2c4ab3d

Checks:

- Plugin test suite before the first change of this task: 2142 passed.
- Step 6 check (`test_merged_prs.py`, `test_maint_cli.py`, `test_retro_skill.py`): 162 passed.
- Step 7 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2220 passed.
- `uv run ruff check .`: passed.
- Read-only run of `maint.py merged-prs` in this repository: `available: true`, 30 pull requests, newest merge first, inline comments read.

Deviations from the plan (choices inside step 7):

- The two commands must be printable text (`str.isprintable`), which is stricter than "single line": control and bidirectional characters that could hide part of a command from the developer are refused too.
- A "repo path" as evidence of a command is one word that is not absolute, not a URL and has no `..` part; any `#<digit>` anywhere in the evidence of a command refuses the proposal. Existence is not checked (the plan does not ask).
- A proposal entry has exactly `value` and `evidence`; other fields are an error.
- `ensure_config` runs only with `--apply` and only when a named key differs from its current value, so applying an unchanged key never rewrites the file.

Note for later tasks and the review: `gh pr list` orders by creation date, so `merged-prs` holds the most recently created merged pull requests (sorted by merge date), not strictly the most recently merged ones. The command is the one the plan gives.

## Guidance applied

None

## Task T4

Agent and skill.

Steps done:

- Step 8 (agent `ticket-bootstrap`): f5b1749
- Step 9 (skill `/ticket-init`): c16ded0

Checks:

- Step 8 check (`test_ticket_init_agent.py`, `test_no_named_mcp.py`, with `test_agent_guidance.py` and `test_one_class_per_file.py`): 98 passed.
- Step 9 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2293 passed.
- `uv run ruff check .`: passed. `claude plugin validate .` and the same for the plugin directory: passed.
- The commands of the skill's sections 2 (plain host), 3, 4, 5, 6, 7 step 1 and 8 ran by hand in a throwaway repository with a local remote and hand-written agent output: both checks, record, one commit, push, apply of one key, and the refusal after the merge behaved as the text says. Not run: the agent itself, `gh pr create`, and the config question.

Deviations from the plan:

- `test_agent_guidance.py` is not in the file list of step 8. Its test that every `ticket-*` agent is a guidance agent lists the maintenance agents by name, so `ticket-bootstrap` is added there.
- The proposal is validated together with the files (skill section 5: `config-proposal --proposal`, read-only), so an invalid proposal gets the one retry before the report is committed. If only the proposal still fails, the run is delivered and no config question is asked.
- Resume (skill section 4) also needs a commit ahead of `origin/<base>`: the subject alone would match the base's own commit from an earlier run on a `--force` run.
- Before the record step the skill checks that the agent made no commit, so the PR has exactly one.
- The dry run prints `diff -ruN` instead of `diff -ru`: on a first run every role file is new, and without `-N` diff prints only its name.
- The agent treats a PR title or body, like an outsider's comment, as never the only evidence for a rule, because `merged-prs` does not say who wrote them. It shows a current config value that holds a secret or a local path as `(set, not shown)`, because the report is committed.

Notes for later tasks and the review:

- Section 4 of `/ticket-retro` uses `diff -ru` and so has the same gap for a role file that is new in a dry run. Not changed here (outside this task).
- There are five role files (`design.md` included). The docstring of `BootstrapCheck` and the usage text of `guidance.py` still say four; the code uses all roles.

## Guidance applied

None

## Task T5

Triggers and the retrospective.

Steps done:

- Step 10 (the trigger line): 6aea240
- Step 11 (the retrospective treats bootstrap rules as its own): 371c7f2

Checks:

- Step 10 check (`test_ticket_init_triggers.py`, `test_retro_skill.py`, `test_retro_triggers.py`, `test_claude_md_review_skill.py`, `test_first_use_python.py`): 146 passed.
- Step 11 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2308 passed.
- `uv run ruff check .`: passed.
- A first full run before the edits was stopped unfinished, because it already picked up the new failing tests.

Deviations from the plan:

- None. The hint of `/ticket-flow` also runs with `--dry-run`: the step excludes only `--status`, `--skip` and `--retry`, and the check is read-only apart from the fetch that the retrospective check of a dry run already does.

## Guidance applied

None

## Steps done

- Step 1 (`retro.firstAfter`): 3d94366
- Step 2 (maintenance kind `bootstrap`): fb5553a
- Step 3 (the `bootstrap` origin): 132d8d7
- Step 4 (`WorktreeDiff`): 7370841
- Step 5 (`guidance.py check --bootstrap`): b688eba
- Step 6 (`maint.py merged-prs`): 2ff35d4
- Step 7 (`maint.py config-proposal`): 2c4ab3d
- Step 8 (agent `ticket-bootstrap`): f5b1749
- Step 9 (skill `/ticket-init`): c16ded0
- Step 10 (the trigger line): 6aea240
- Step 11 (the retrospective and bootstrap rules): 371c7f2
- Step 12 (references): 9799c4e
- Step 13 (README, CLAUDE.md, descriptions): 15ee486

## Verification

Run on the tree of 15ee486.

- `uv sync`: ok.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2326 passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3172 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed (also for the plugin directory, with its existing warning that the plugin has no icon).
- `jq . .claude-plugin/marketplace.json`: ok.
- `git diff origin/main...HEAD` of the catalog and `plugin.json`: no `version` line changed.
- Read-only smoke test: `launch.py --maint bootstrap --dry-run` planned `maint/bootstrap-<date>` with `"/ticket-init"` and model `opus`; `maint.py due --kind bootstrap` gave `due: true`, `guidanceDir: true`; `maint.py merged-prs` gave `available: true` with 30 pull requests; `maint.py config-proposal` listed the five keys with their current values.
- A first run of both test commands had one failure, in the new `test_ticket_init_docs.py` itself (it looked for a shorter spelling of a command than `CLAUDE.md` uses); the needle was corrected and both commands run again.

Not run: a live `/ticket-init` or `/ticket-init --dry-run` (criteria 8, 9 and 12 end to end), as the plan says.

## Deviations from the plan

The deviations of tasks T1 to T5 are listed in their sections above. Task T6:

- The step 12 commit holds `test_ticket_init_docs.py` without the cases for step 13, which the step 13 commit adds, so each commit passes its own tests.
- `references/guidance.md` said the retrospective check allows "four guidance files"; it now says five, which is what the code does.
- The README also names `/ticket-init` in the headless sentence, the first-use Python sentence and the sentence on who writes guidance.

Notes for the review:

- The docstring of `BootstrapCheck` and the usage text of `guidance.py` still say four guidance role files (noted in T4); scripts are outside this task.
- The dry run of `/ticket-retro` still uses `diff -ru`, which names a new role file without showing its text (noted in T4).

## Guidance applied

None

## Review fixes round 1

Findings fixed (`review.md`, `## Important`; there was no critical one):

- `scripts/gated_dev/guidance/bootstrap_check.py:104` (free text before the first rule was not checked): 85575c6. `check --bootstrap` now compares the free text of every role file with the base and reports each differing line as `free text added: <line>` (with its line number) or `free text removed: <line>`; a changed line gives both. A new role file may hold its title and rules only, a deleted file reports its lost free text, and the dry run (`--files`) checks the same. Blank lines and trailing spaces do not count. `GuidanceFile.free_text()` is new and comes from the same pass as the format problems and the rules. Tests are in `test_bootstrap_check.py` and `test_guidance_rules.py`; the "free text" paragraph and the problem table of `references/guidance.md`, the README and section 5 of the skill say the same.

This replaces the notes in T2 that free text is not checked: that no longer holds for the bootstrap. The retrospective's check (`check --retro`) still reads the rules only; the finding does not cover it and it is not changed here.

The minor findings are left alone.

Verification, run on the tree of 85575c6:

- `uv sync`: ok.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2345 passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3191 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: ok.
- `git diff origin/main...HEAD` of the catalog and `plugin.json`: no `version` line changed.
- Read-only smoke test: `launch.py --maint bootstrap --dry-run` planned `maint/bootstrap-<date>` with `"/ticket-init"`; `maint.py due --kind bootstrap` gave `due: true`, `guidanceDir: true`; `maint.py merged-prs` gave `available: true` with 30 pull requests; `maint.py config-proposal` listed the five keys.

## Guidance applied

None
