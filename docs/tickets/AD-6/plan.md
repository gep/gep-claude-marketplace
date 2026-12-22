# Plan AD-6: scaffolding audit and README diet

Paths are repo-relative. `GD` stands for `plugins/gated-dev-simple-workflow`, `<WORKTREE>` for the root of the ticket worktree.

## Acceptance criteria

1. `maint.py audit [--window N]` prints a Markdown table on stdout with one row per stage, mode and tier that ran: runs, time, tokens, what the step changed, and a result. A test compares the exact table for fixture records.
2. A review that never found anything is `no-effect` from N runs on (default 10) and is not marked at N-1 runs. Tested with the default and with `--window 3`.
3. With no run records the command prints the table header only and exits 0.
4. Version 1 records work: missing fields print `unknown`, and a step whose window holds such a record is never `no-effect`.
5. The command reads run records from `origin/<base>` only and writes nothing.
6. The retrospective report has a `## Scaffolding` section with the audit's `no-effect` lines and a proposal for each; without any it says `_None._`. Config changes go only through the existing config-proposal channel, and nothing is switched off automatically.
7. `docs/scaffolding-review.md` (repo root) lists the questions to ask of the cross-install numbers at each release, and the rule that a step is removed only with numbers.
8. The plugin README is shorter: "Design decisions and history" lives in `GD/docs/history.md` and text that the references already hold is cut. Every relative link and anchor in the README, the moved file, the skills and the agents resolves, checked by a test.
9. The existing README tests keep checking what they check; only the history checks read the new file.
10. No stage, tier or mode is removed. No version number changes.

How this plan reads three points of the ticket:

- **`--window N`.** The ticket uses one N for the window and for the threshold. Per step, the audit takes the newest tickets that ran the step until they hold N runs. The row covers those tickets, and `no-effect` needs at least N runs in them. So a step that *stopped* changing anything is found, even if it did something long ago.
- **"The plugin version is bumped".** The later, binding rule "Versions" in `CLAUDE.md` forbids it (the release workflow does it). Only the descriptions change.
- **`tests/test_readme.py`.** It exists only in `destructive-guard` and stays untouched. For this plugin the rule applies to the tests that read `GD/README.md`.

## Mode

keep

## Steps

### Step 1: The audit classes

Tests first: new `GD/tests/test_audit_units.py`, with records built as JSON and parsed by `RunRecord`. Put the record builder in `GD/tests/gd_testkit/audit_record.py` (class `AuditRecord`: a valid version 2 record with overrides, and its version 1 form without `stages` and `guidance.applied`). Step 2 uses it too.

New package `GD/scripts/gated_dev/audit/`, one class per file, standard library only:

- `step_use.py`, `StepUse`: what one ticket says about one step. Fields: `group` (`stage`, `mode`, `tier`), `name`, `runs: int | None`, `seconds: int | None`, `tokens` (one `{input, output}` or `None` per run), `changes: dict[str, int | None] | None` (`None`: this step has no measure; a `None` value: that number is unknown), `complete: bool` (false when the record has no stage runs).
- `design_recommendation.py`, `DesignRecommendation(text)`: property `concept`, the letter in the first non-empty line under `## Recommendation` of `design.md` (`Concept B`, also with `*` or backticks around it), else `None`.
- `audit_ticket.py`, `AuditTicket(record: RunRecord, design: str | None = None)`: method `uses() -> list[StepUse]`.
- `step_audit.py`, `StepAudit(uses: list[StepUse], window: int)`: the uses of one step, newest ticket first. Properties `result` and `cells`.
- `scaffolding_audit.py`, `ScaffoldingAudit(tickets: list[AuditTicket], window: int)`: newest ticket first. Method `table() -> str`.

Rules of `AuditTicket`, for a record with stage runs (`record.stages` not empty):

| Step | Runs | Changes |
| --- | --- | --- |
| `stage spec` | its entries in `stages` | `decisions`: `decisions.byStage.spec` |
| `stage design` | same | `other concept`: 1 when `design.concept` differs from the recommendation in `design.md`, 0 when equal, unknown when either is missing; `revisions` |
| `stage review` | same | `critical`, `important`, `minor` summed over `findings`; `rounds`: `reviewRounds` |
| `stage plan`, `dev`, `fix-review`, `fix-pr` | same | not measured |
| `mode <m>` | 1 for the final mode and for each mode named in `modeHistory` | `raised from`, `raised to` |
| `tier <t>` | the dev-stage runs with that tier | `promoted from`, `promoted to`, `demoted from`, `demoted to`, from `devTierHistory`, with the order `pawn` < `workhorse` < `godzilla` |

- `rounds` is context: it is printed and never counts as a change.
- A zero severity count is unknown when `findings` is empty or a round has `verdict: null` (a review file that could not be parsed counts 0 findings).
- Time is the sum of `finishedAt - startedAt`. The time and tokens of a raised ticket count for the mode it ended in; an earlier mode gets 0.
- A tier also appears when only `devTierHistory` names it (0 runs). Tier or mode names outside the known ones are ignored.
- A record without stage runs (version 1, or version 2 with `stages: []`) has `complete=False` and unknown runs, time and tokens for its stages and tiers. What the record does hold is kept: decisions, findings, raises, tier moves. Its steps are: `spec` when the mode is `heavy`, `design` when `design.ran`, `plan` and `dev` always, `review` when `reviewRounds` > 0, the tiers of `tasks` and `devTier`, and its modes with 1 run each.

Rules of `StepAudit`:

- Window: take uses from the newest on until their known runs reach N. Everything in the row covers only these.
- `result`, first match wins: `not measured` (no measure), `changed` (any change above 0), `unknown` (a use with `complete=False`, or an unknown change), `too few runs` (runs < N), `no-effect`.
- `cells`: a number, `<number> + unknown` when a part is missing, `unknown` when nothing is known. Time is `<h>h <mm>m`, rounded down. Tokens are `<input> / <output>`. Changed is `decisions 2` or `critical 0, important 1, minor 3, rounds 2`, and `-` when not measured.

`table()` prints these two header lines, then the rows in the order of `RunRecord.STAGES`, `RunRecord.MODES`, `RunRecord.TIERS`, only for steps with a use:

```text
| Step | Runs | Time | Tokens in / out | Changed | Result |
| --- | --- | --- | --- | --- | --- |
| stage review | 10 | 2h 05m | unknown | critical 0, important 0, minor 0, rounds 10 | no-effect |
```

Cases to test: every row of the table above; every `result` and its precedence; N-1, N and N+1 runs; a ticket with several runs of a step; an old finding outside the window (`no-effect`) and inside it (`changed`); version 1 only, version 1 mixed with version 2, and `stages: []`; a raised ticket; a promotion and a demotion; partial tokens; `verdict: null`; a design with an equal, another and an unreadable recommendation; no tickets.

Files:

- `GD/scripts/gated_dev/audit/__init__.py`, `step_use.py`, `design_recommendation.py`, `audit_ticket.py`, `step_audit.py`, `scaffolding_audit.py` (new)
- `GD/tests/gd_testkit/audit_record.py`, `GD/tests/test_audit_units.py` (new)

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_audit_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes.

### Step 2: The `maint.py audit` command

Tests first: new `GD/tests/test_audit_cli.py` against a `MaintRepo`, calling `MaintCli.main` as the harness in `test_maint_cli.py` does. `MaintRepo.add_ticket` writes a minimal invalid `run.json`; use `change_file` to put a valid one there.

- New `GD/scripts/gated_dev/audit/audit_records.py`, `AuditRecords(base: BaseBranch, corpus: TicketCorpus, warn: Callable[[str], None])`: method `tickets() -> list[AuditTicket]`, newest first (the reverse of `corpus.tickets()`). It reads `run.json` with `base.show`, and `design.md` only when the record says a design ran. A record that `RunRecord` rejects is skipped with one line on stderr: `warning: <KEY>: run.json not read (<reason>)`.
- `maint_cli.py`: command `audit`, option `--window` (a positive integer, else a usage error; default `StepAudit.WINDOW = 10`), also `--cwd`. Run it as soon as `base` exists, before the local state and the log are read. It prints the table line by line and returns 0. Update the module docstring and `USAGE`: `audit` prints a Markdown table, not JSON; its errors are JSON as for every command.
- `maintenance.md`: a row for `audit [--window N]` in the `maint.py` table; the sentence on JSON output and the list of commands that write nothing; a new section `## The audit` with the columns, the window rule, what counts as a change per step, the five results, the version 1 rule, and what `no-effect` means for a mode or tier (never raised, never promoted: the choice was never corrected).

Cases to test: the exact table for a small fixture repository; a never-finding review with 9 and 10 tickets, and 2 and 3 with `--window 3`; no tickets (header only, exit 0); version 1 records; one unreadable record among good ones; a record that exists only on an unmerged branch or in the working tree is not read; `--window 0`, `-1`, `x` and `--window` on another command exit 2; no file changes in the repository or its git common directory; `USAGE` and `maintenance.md` name the command. `test_retro_skill.py::test_the_skill_uses_every_command_it_needs` expects every `maint.py` command in the skill; leave `audit` out there in this step, and step 3 takes that exception away.

Files:

- `GD/scripts/gated_dev/audit/audit_records.py` (new), `GD/scripts/gated_dev/maint/maint_cli.py`
- `GD/skills/ticket/references/maintenance.md`
- `GD/tests/test_audit_cli.py` (new), `GD/tests/test_retro_skill.py`

Check:

- `uv run pytest plugins/gated-dev-simple-workflow/tests -k "audit or maint"` passes, and so does `test_retro_skill.py`.
- `cd <WORKTREE> && bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py audit` prints a table for this repository.

### Step 3: `## Scaffolding` in the retrospective report

Tests first, in `test_retro_agent.py` (contract line, heading order, the rules below) and `test_retro_skill.py` (command, prompt line, dry run, PR body; remove the `audit` exception of step 2).

`GD/agents/ticket-retrospective.md`:

- Prompt contract, after `OUTCOMES`: `` `AUDIT=<abs>` (optional) ``, the table `maint.py audit` printed, over the newest runs of each step and not only this window. A missing line means no audit.
- Report, between `## Changes` and `## Config proposals`: `` `## Scaffolding` ``: one item per `no-effect` row of `AUDIT`, with the step, its runs, time and tokens, and a proposal the developer can judge. Example: "light mode is never raised and its PRs get no feedback: consider rules that send more tickets to light". Rows with another result are not listed. `_None._` without such a row or without `AUDIT`.
- Rules for the section: a proposal is a suggestion, and nothing is switched off. A change to one of the seven keys that meets the rules of Config proposals (two corpus tickets included) also goes to `PROPOSALS` and `## Config proposals`. Anything else stays in this section only: a rule that lowers a mode, `mode`, `modes`, or dropping a stage or tier. A `no-effect` line is never evidence for a guidance rule that skips a stage, a review or a check.

`GD/skills/ticket-retro/SKILL.md`:

- Section 0: `maint.py audit` prints a Markdown table instead of JSON.
- Section 5, new step 7: run `maint.py audit --cwd <wt>` with the usual `run.sh` prefix and save its stdout as `<scratchpad>/retro-<n>/audit.md` (`<audit>`). A non-zero exit or `Requires Python 3.14+` is one warning, `audit skipped (<message>)`, and the prompt has no `AUDIT` line. Never a stop.
- Section 4 step 6: also the audit of section 5 step 7 with `--cwd <root>`, saved as `D/audit.md`; step 7 passes `AUDIT=D/audit.md`. Keep the existing step numbers. The dry-run test forbids some words in code spans, see `test_dry_run_writes_and_delivers_nothing`.
- Section 6: `AUDIT=<audit>` in the prompt block after `OUTCOMES`.
- Section 8b: `## Scaffolding` in the PR body between `## Changes` and `## Config proposals`.

`maintenance.md`, section "Retrospective session": the audit in **Input**, `Scaffolding` in the section list of **Agent**, and the PR body.

Files: `GD/agents/ticket-retrospective.md`, `GD/skills/ticket-retro/SKILL.md`, `GD/skills/ticket/references/maintenance.md`, `GD/tests/test_retro_agent.py`, `GD/tests/test_retro_skill.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests -k "retro or audit or maint or proposals"` passes.

### Step 4: `docs/scaffolding-review.md`

Test first: new `GD/tests/test_scaffolding_review.py`. The document exists at the repo root and has the headings below. Every code span in the "Numbers" column is a name in `RunEvent.FIELDS` or `MaintEvent.FIELDS`, or a prefix with `.*` that matches at least one of them. The phrase "only with numbers" is there.

One page for the plugin's author, in plain English:

- `## When`: at each release that has new cross-install numbers; without numbers the answer is "not yet".
- `## Where the numbers come from`: the opt-in telemetry events (the README's Telemetry section names the fields) and `maint.py audit` in one's own repositories. Only installs that turned telemetry on are in them.
- `## Questions`: a table with the columns Question, Numbers, Points to removal when. At least:
  - Is the spec stage worth it? Medium runs without one: compare heavy and medium by `findings.critical`, `findings.important`, `reviewRounds`, `prFeedbackRounds`, and look at `stops.spec`.
  - Are three tiers better than two? `devTier`, the `taskTiers.*` fields, `promotions.from`, `promotions.to`, `stages.tier`, `stages.seconds`.
  - Does the review find anything, per mode? `findings.*`, `reviewRounds`, `prFeedbackRounds`.
  - Is light ever raised? `mode`, `raises.from`, `raises.by`.
  - Which stop points are always answered the same way? The `stops.*` fields give counts only. The answers never leave a machine, so read `decisions.md` in one's own repositories for them.
- `## Rule`: a stage, tier, mode or stop point is removed only with numbers. The pull request that removes it names the runs, the installs, the period and what the step changed in them. Few runs or one install are not enough: keep the step and ask again next time.

Files: `docs/scaffolding-review.md` (new), `GD/tests/test_scaffolding_review.py` (new)

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_scaffolding_review.py` passes.

### Step 5: Move the history out of the README, with a link check

Tests first:

- New `GD/tests/gd_testkit/markdown_links.py`, `MarkdownLinks(path)`: method `broken() -> list[str]`, every relative link of the file whose target file or heading anchor does not exist. Skip fenced code, inline code and URLs with a scheme. Anchors follow GitHub: lower case, drop everything but word characters, `-` and spaces, spaces to `-`, `-1`, `-2` for repeats.
- New `GD/tests/test_doc_links.py`: `broken()` is empty for `GD/README.md`, `GD/docs/**/*.md`, `GD/skills/**/*.md` and `GD/agents/*.md`; the README links to `docs/history.md`; the README has no `### <title> (..., <month> 2026)` heading; a small sample with a missing file, a missing anchor and a repeated heading proves the checker.
- `gd_testkit/__init__.py`: add `HISTORY = GD / "docs" / "history.md"`.

Then:

- `GD/docs/history.md` (new): the title `# gated-dev-simple-workflow: design decisions and history`, the intro (`This file` instead of `This section`), then every `###` section of the README's "Design decisions and history" word for word and in order, from "Origin and binding decisions" to "Telemetry (December 2026)". Change only links that pointed into the README or the plugin: `../README.md#running-a-whole-parent`, `../README.md#telemetry`, `../skills/ticket/references/modes.md`. Links between history sections stay.
- `GD/README.md`: under the heading `## Design decisions and history` keep two sentences that link to `docs/history.md`.
- Fix the two links `#claude-md-review` in the README. They are broken today; the anchor of "CLAUDE.md review" is `#claudemd-review`.
- Point only the history checks at `HISTORY`, with the same assertions: the `ReleaseNotes(...)` uses in `test_retro_docs.py`, `test_claude_md_review_skill.py`, `test_first_use_python.py`, `test_run_record_skill.py` and `test_design_docs.py` (also `_design_notes` and the heading test); the section `### Config proposals (December 2026)` in `test_proposals_docs.py`; `### Telemetry (December 2026)` in `test_telemetry_docs.py`; the passage `readme history` and `test_readme_history_of_the_proposals_names_the_fence` in `test_workflow_dir_fence.py` (its end marker becomes the next `### ` or the end of the file). Checks of README text stay on the README.
- Files that scanned the README for unwanted text also scan the new file: `DOCS` in `test_retro_docs.py`, the glob in `test_run_sh.py`, and `plugins/*/docs/**/*.md` in `release/tests/test_release_docs.py`.
- Name the text neutrally in `gd_testkit/release_notes.py` (docstrings and parameter name).
- `CLAUDE.md`: "Work in progress" says the history of `gated-dev-simple-workflow` is in `plugins/gated-dev-simple-workflow/docs/history.md`, and that of `destructive-guard` in its README.

Files:

- `GD/docs/history.md` (new), `GD/README.md`, `CLAUDE.md`
- `GD/tests/gd_testkit/__init__.py`, `GD/tests/gd_testkit/markdown_links.py` (new), `GD/tests/gd_testkit/release_notes.py`
- `GD/tests/test_doc_links.py` (new) and the test files named above

Check:

- This diff shows only the changed link lines (run it with `bash`, before step 7 adds an entry):

  ```bash
  P=plugins/gated-dev-simple-workflow
  diff <(git show origin/main:$P/README.md | sed -n '/^### Origin and binding decisions/,/^## Requirements/p' | sed '$d') <(sed -n '/^### Origin and binding decisions/,$p' $P/docs/history.md)
  ```

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow release` passes.

### Step 6: Cut what the references already say

The README keeps what a user needs to choose, start, stop, undo and turn things off, plus a link to the reference. Before you cut a sentence, find its fact in the reference; when it is missing there, move it there first. No test changes in this step: the README tests name what has to stay.

| README section | Cut | The facts are in |
| --- | --- | --- |
| Ticket files and run state | the field lists of `run.json` and `state.json`; keep the files table, the stage sentence and "no absolute path" | `pipeline-spec.md` section 7 |
| Running a whole parent | the bullets from "Pick (Jira)" to "State" and "Known limits"; keep both flows, the front matter example, the commands and one paragraph on slots and on keeping the session open | `flow.md`, `config.md#flow`; move the known limits to a new `## Known limits` in `flow.md` |
| Configuration | the sub-keys of `design`, `modes`, `retro` and `claudeMd`; keep one line and a link each | `config.md` |
| Jira | the "Customise" list and the failure rules; keep the requirement, the minimal config and the status table | `config.md#tracker-jira`, `jira.md` |
| Maintenance sessions, Retrospective, CLAUDE.md review | how the sessions work inside: headless worktree steps, delivery fallbacks, check details; keep what it does, the commands, what it may change, how to turn it off and undo it, and how to answer config proposals | `maintenance.md`, `guidance.md`, `config.md#config-proposals` |

Leave the diagrams, Modes, Auto-merge, Project guidance, Launching, Notifications, Agents, Requirements and Install as they are. Leave Telemetry too: its tables are the reference, and `config.md` links to them.

Write links as Markdown links, so the link test covers them.

Files: `GD/README.md`, `GD/skills/ticket/references/flow.md`, and `pipeline-spec.md`, `config.md`, `jira.md`, `maintenance.md` in the same directory only where a fact was missing

Check: `wc -l plugins/gated-dev-simple-workflow/README.md` is below 1000 (1902 before the ticket), and `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` passes without a change to a test file.

### Step 7: Document the audit

Tests first, in `test_audit_cli.py`: the README, `CLAUDE.md` and the plugin description name the audit; `history.md` has the new heading.

- `GD/README.md`: `audit` in the "Maintenance CLI" row of the parts table. In "Retrospective", the `Scaffolding` part of the report and two sentences on `maint.py audit [--window N]` with the command line, linked to `maintenance.md#the-audit`.
- `GD/docs/history.md`: a last section `### Scaffolding audit (December 2026)` with the decisions: read-only, and nothing is switched off; the window per step; version 1 records are unknown; the recommendation is read from `design.md`, so `run.json` keeps its version; suggestions that would lower a mode stay in the report, because the config proposals refuse them.
- `CLAUDE.md`: `audit` and the package `scripts/gated_dev/audit/` in the "Maintenance base" item, `## Scaffolding` in the "Retrospective" item, and `docs/scaffolding-review.md` (removing a stage, tier or mode needs numbers).
- `GD/.claude-plugin/plugin.json` and the catalog entry in `.claude-plugin/marketplace.json`: the same new sentence after the one on config proposals: "Its report names the stages, tiers and modes that changed nothing lately (maint.py audit), as suggestions only." Do not touch any version.

Files: `GD/README.md`, `GD/docs/history.md`, `CLAUDE.md`, `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `GD/tests/test_audit_cli.py`

Check: the commands of `## Verification`, and `git diff origin/main -- '*.json' | grep '"version"'` shows no added or removed line.

## Tasks

### Task T1: The audit command

Steps: 1, 2

Read first:

- `GD/scripts/gated_dev/run_record/run_record.py`
- `GD/scripts/gated_dev/maint/ticket_corpus.py`, `GD/scripts/gated_dev/maint/base_branch.py`
- `GD/tests/test_maint_cli.py` (the `Harness` class), `GD/tests/gd_testkit/maint_repo.py`

Provides:

- `maint.py audit [--window N] [--cwd DIR]`: the Markdown table on stdout with the columns `Step`, `Runs`, `Time`, `Tokens in / out`, `Changed`, `Result`; results `changed`, `no-effect`, `unknown`, `too few runs`, `not measured`; exit 0, errors as JSON with exit 1 or 2.
- `maintenance.md` section `## The audit` (anchor `#the-audit`).
- `GD/tests/test_audit_cli.py`, which step 7 extends.

Tier: workhorse - 2 steps with the rules written out, in new files plus one command; the counting of unknown data needs care, but nothing is written or shared.

### Task T2: Retrospective section and the author's review document

Steps: 3, 4

Read first:

- `GD/scripts/gated_dev/proposals/proposal_key.py` (what the proposal check refuses)
- `GD/scripts/gated_dev/telemetry/run_event.py` and `GD/scripts/gated_dev/telemetry/maint_event.py` (`FIELDS`)
- `maintenance.md` section `## The audit`

Provides: the report section `## Scaffolding` between `## Changes` and `## Config proposals`; `docs/scaffolding-review.md`.

Tier: workhorse - 2 steps of prompt and document text with given content; the skill tests pin wording and step numbers.

### Task T3: Move the history

Steps: 5

Read first: None

Provides: `GD/docs/history.md`; `gd_testkit.HISTORY`; `gd_testkit.markdown_links.MarkdownLinks(path).broken() -> list[str]`; `GD/tests/test_doc_links.py`; the README section `## Design decisions and history` as a pointer.

Tier: workhorse - 1 step, a mechanical move of about 830 lines, but nine test files have to be split between the README and the new file without losing a check.

### Task T4: Shorten the README and document the audit

Steps: 6, 7

Read first:

- `GD/skills/ticket/references/flow.md`, `config.md`, `jira.md`, `maintenance.md`, `pipeline-spec.md` section 7
- `GD/tests/test_retro_docs.py`, `test_proposals_docs.py`, `test_claude_md_review_skill.py` (the documentation part), `test_design_docs.py`, `test_telemetry_docs.py` (what the README must keep)

Provides: None

Tier: workhorse - 2 steps; what to cut is listed per section, but each cut needs a check against the reference.

## Gated operations

None

## Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
- `uv run ruff check .`
- `claude plugin validate .`
- `jq . .claude-plugin/marketplace.json`
- `cd <WORKTREE> && bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py audit` prints a table and exits 0; `git status --porcelain` is the same before and after.

## Risks

- **A wrong `no-effect` leads to a wrong proposal.** Missing data never counts as zero: version 1 records, empty `stages`, an unparsed review and an unreadable recommendation all give `unknown`. The retrospective only suggests, and removing a step is out of scope.
- **`no-effect` reads differently for modes and tiers.** There it means the choice was never corrected, not that the mode or tier is useless. `maintenance.md` and the agent text say so.
- **The ticket's own example does not fit the proposal channel.** "Send more tickets to light" lowers a mode, which `guidance.py check --retro` refuses on purpose. Such a suggestion stays in `## Scaffolding`; the check is not loosened.
- **The design row needs `design.md` on the base branch.** `run.json` does not hold the recommendation. A new key would change the record version, so the audit reads the stage file and says `unknown` without it.
- **A cut in the README loses a fact.** Step 6 moves a missing fact to the reference before cutting, and no README test may change in that step.
- **Old links into the README history** from outside this repository land on the pointer section, not on the single entry.
- **Other open branches that add a history entry to the README** conflict with the move. Put their entry at the end of `docs/history.md`.
- **PR title.** Use the `feat` type, so the release workflow makes it a minor release.

## Dev tier

workhorse - 7 steps in 4 tasks, about 40 files, most of them documents and tests; the audit rules are written out, the command is read-only, and no gated operation, schema or security change is involved.

## Guidance applied

- G-plan-1
