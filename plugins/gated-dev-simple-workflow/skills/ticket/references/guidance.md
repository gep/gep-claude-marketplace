# Project guidance

Every stage agent has two parts. The **fixed part** is the agent file this
plugin ships (`agents/ticket-*.md`): the prompt contract, the stop points,
the scope, the final line. It is the same in every project. The **project
guidance** is a short committed file per role with this project's own rules
(conventions, checks to run, things to avoid), which the agent reads on top
of the fixed part. Guidance adds rules; it never changes the pipeline.

## Location

`<workflowDir>/guidance/<role>.md`, where `workflowDir` is a config key
(default `docs/workflow`, [config.md](config.md)): a repo-relative directory
that is committed with the code, so every clone and every ticket branch has
the same guidance. It must not lie inside `.claude/gated-dev-simple-workflow/`
(git-ignored), and it and `ticketsDir` must not contain each other or be
equal, so a ticket's own stage files never lie under `workflowDir`.

A missing directory, a missing file or a file with nothing but whitespace
means no guidance for that role. The orchestrator always reads the copy in
the ticket worktree, so a ticket runs with the guidance of the branch it
started from.

| Agent | Role | File |
| --- | --- | --- |
| `ticket-spec` | `spec` | `<workflowDir>/guidance/spec.md` |
| `ticket-designer` | `design` | `<workflowDir>/guidance/design.md` |
| `ticket-planner` | `plan` | `<workflowDir>/guidance/plan.md` |
| `ticket-dev-godzilla` | `dev` | `<workflowDir>/guidance/dev.md` |
| `ticket-dev-workhorse` | `dev` | `<workflowDir>/guidance/dev.md` |
| `ticket-dev-pawn` | `dev` | `<workflowDir>/guidance/dev.md` |
| `ticket-reviewer` | `review` | `<workflowDir>/guidance/review.md` |

Every dev mode (`implement`, `fix-review`, `fix-pr`) uses `dev.md`; the
reviewer uses `review.md` in the review stage and in a PR feedback round.
No other file is read: any other entry in `guidance/` is a format problem.

## Format

```markdown
# Guidance: dev

Rules for every dev tier. Text before the first rule is context for the agent.
<!-- Comments like this one are free text too. -->

- **G-dev-1** Run `make lint` in the changed package before each commit. (manual)
- **G-dev-2** A new API handler gets a contract test next to it, in the same
  commit as the handler. (retro-1: PROJ-12)
- **G-dev-3** Regenerate generated clients with the project's generator, never
  edit them by hand. (retro-2: PROJ-12, PROJ-17)

## pawn

- **G-dev-4** Copy the fixtures of the nearest existing test instead of writing new ones. (manual)
```

- **Title.** The first non-empty line is exactly `# Guidance: <role>`, with
  the role of the file name. No other `# ` heading.
- **Free text.** Anything between the title and the first rule: context the
  agent reads with the rules. HTML comments are free text.
- **Rules.** A rule is a list item that starts at column 0 with `- `, plus its
  indented continuation lines. It starts with its id `**G-<role>-<n>**`
  (the file's role, `<n>` a positive integer, unique in the file) and ends
  with its origin in parentheses, on its last line:
  - `(manual)`: written by a person;
  - `(retro-<n>: KEY, KEY)`: came out of retrospective `<n>` over the named
    tickets (one or more keys, comma-separated);
  - `(bootstrap: <evidence>, <evidence>)`: seeded by `/ticket-init` from the
    repository as it was. One or more evidence items, comma-separated: a
    `#<number>` of a pull request, or a repo-relative path without spaces,
    commas or parentheses that does not start with `#` (a file elsewhere is
    cited through its nearest parent directory without them). `check` tests only
    this format, never whether the evidence exists, so a file moved later causes
    no problem at a ticket kickoff. `(bootstrap)` and `(bootstrap: )` are a rule
    without origin.
  After the first rule or `## ` heading, every non-empty line is a rule, an
  indented continuation line or an allowed heading; other text is a problem.
- **Tier sections.** Only `dev.md` may have `## godzilla`, `## workhorse` and
  `## pawn` sections. A dev agent follows the rules before the first `## `
  heading and the rules under its own tier's heading. No other `## ` heading
  is allowed, in any file.
- **Limits.** At most 80 lines and 6000 characters per file (both included).
  Guidance goes into every prompt of its role: keep it short and specific.

## `guidance.py`

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" check [--cwd DIR]
bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" init [--cwd DIR]
```

`--cwd DIR` is any directory inside a checkout (default: the current one).
The files are read and written in that checkout (a linked worktree reads its
own copy); `workflowDir` comes from the main checkout's config.

`check` reads `<workflowDir>/guidance/` and prints one JSON line per problem,
`{"file": "<workflowDir>/guidance/<name>", "line": <n or null>, "reason": "..."}`.
The problems: missing title (none, or another role's), rule without id,
rule without origin, duplicate id, over 80 lines, over 6000 characters,
unexpected heading, text outside a rule, unknown file name, unreadable file.

| Exit | Meaning |
| --- | --- |
| 0 | No problems, or no `guidance/` directory; no output. |
| 1 | Problems; one JSON line each. |
| 2 | Usage error (`{"outcome": "usage", ...}`) or another failure such as an invalid `workflowDir` or a directory outside a git repository (`{"outcome": "error", ...}`). |
| 3 | `Requires Python 3.14+` (from `run.sh`; the line names `scripts/bootstrap.sh`, which creates `.gep-sw-venv`). |

`init` creates the missing files of the five roles, each with the title and
one comment line that shows the rule format, and prints
`{"created": "<workflowDir>/guidance/<role>.md"}` for each. It never changes
an existing file. A freshly created file passes `check` and holds no rules.
When it created a file, it also prints the next step on stderr.

### From init to the base branch

The files `init` creates are ordinary uncommitted files of the checkout it ran
in. A ticket reads the copy in its own worktree, which starts from the base
branch, so guidance counts only once it is on the base branch. Bring it there
on a branch of its own, outside a ticket run. Run the block in the main
checkout, in a plain shell, after replacing the placeholders:

- `<base>`: the base branch (`baseBranch`, by default the default branch of
  `origin`).
- `<plugin>`: the absolute path of this plugin's directory, the one that holds
  `scripts/run.sh` (for an installed plugin, below `~/.claude/plugins/cache/`).
- `<workflowDir>`: the configured `workflowDir` (default `docs/workflow`).

```bash
git fetch origin <base> &&
git switch --no-track -c docs/guidance-files origin/<base> &&
bash "<plugin>/scripts/run.sh" "<plugin>/scripts/guidance.py" init &&
git add -- <workflowDir>/guidance &&
git commit -m "docs: add the guidance files of the stage agents" -- <workflowDir>/guidance &&
git push -u origin docs/guidance-files &&
gh pr create --base <base> --fill
```

- The lines are chained with `&&`: the first command that fails stops the
  rest. `git switch` fails, and changes nothing, when the branch already exists
  or when `origin/<base>` already has one of the untracked files.
- When `init` already ran, the new files move to the branch with `git switch`,
  and running `init` again changes nothing. Other uncommitted changes stay
  uncommitted.
- Rules can be written before the commit (origin `(manual)`); run `check`
  first. Files without rules may be merged too and filled later by hand or by a
  retrospective.
- `git switch -` returns to the earlier branch. Tickets started after the merge
  use the files; a running ticket does not.
- Do not do this in a ticket worktree: there a change in `guidance/` is a
  critical review finding ([below](#stage-agents-never-write-guidance)).
- A later change by hand takes the same way, without the `init` line, with a
  branch name that does not exist yet (in the `switch` and the `push` line) and
  a commit message that says what changed.
- To have the first rules proposed from the repository instead of writing them,
  use `/ticket-init`, which opens its own PR
  ([below](#the-bootstrap-writes-guidance)).

## How the orchestrator uses it

1. **Kickoff** (SKILL.md section 3, step 6): when `<wt>/<workflowDir>/guidance/`
   exists, it runs `guidance.py check --cwd <wt>`. Each problem becomes a
   warning `{stage: "guidance", command: "guidance.py check", reason: "<file>: <reason>", file, at}`
   in `state.warnings`. A failed check (exit 2, or no Python 3.14) becomes one
   warning without a file, and no guidance is passed in that run. A problem is
   never a stop: the run goes on without the flagged file. `--status` shows
   the warnings, and the PR lists them under `## Skipped checks`.
2. **Prompts** (SKILL.md section 4): a stage prompt gets the line
   `PROJECT_GUIDANCE=<wt>/<workflowDir>/guidance/<role>.md` (absolute) when
   that file is usable: it exists, holds more than whitespace, and no
   `stage: "guidance"` warning of the run names it. Otherwise the line is
   absent and the prompt is exactly as without guidance.

Fix a flagged file on the base branch and run `check` again; the next
ticket picks it up. A running ticket keeps the result
of its kickoff check.

## Precedence

The fixed part, the ticket, the approved plan and `DECISIONS` win over a
guidance rule that disagrees with them. A rule that would skip a check, answer
a stop point, get around an approval gate, change the agent's final line or
widen its scope is ignored, and the agent names it with its id under a
`## Guidance not applied` heading at the end of its stage file (`spec.md`,
`plan.md`, `dev-report.md`, or `review.md` before the `VERDICT` line).

## Guidance applied

The opposite list is `## Guidance applied`. Every stage agent ends what it
writes to its stage file, in every run and with or without guidance, with this
heading and one `- G-<role>-<n>` line per rule that changed what it did, or
`None` (always the case without `PROJECT_GUIDANCE`). It comes after
`## Guidance not applied` where both exist and, in `review.md`, before the
`VERDICT` line; a dev run that appends to `dev-report.md` (a task, a review
fix round, a PR feedback round) adds its own section at the end of what it
appends. The run record (SKILL.md section 9a step 2) collects the ids of every
such section of the stage files at HEAD, and of every committed `review.md`
round, into `guidance.applied`: by role (`spec`, `design`, `plan`, `dev`,
`review`), only ids of that role, sorted, roles without ids left out. The
retrospective uses it to see which rules were applied.

## Stage agents never write guidance

The six stage agents never change guidance; people do, on purpose, or the
bootstrap and the retrospective sessions below. It is not a side effect of a
ticket:

- the agents' fixed part says never to change the guidance file or anything
  else in its directory;
- after the spec, plan and review stages the scope check fails on any path
  outside the ticket directory, `<workflowDir>` included (SKILL.md section 4);
- before each review the orchestrator runs
  `git -C <wt> diff --name-only --no-renames <BASE_REF>...HEAD -- <workflowDir>/guidance <workflowDir>/maint <workflowDir>/retro <workflowDir>/claude-md <workflowDir>/bootstrap <workflowDir>/config-proposals.json`;
  when it prints anything, the reviewer prompt gets
  `WORKFLOW_DIR=<workflowDir>` and the reviewer names every path it prints as
  a `## Critical` finding (SKILL.md section 8).

The fence covers `guidance/` and the outputs of the maintenance sessions
(`maint/`, `retro/`, `claude-md/`, `bootstrap/` and the file
`config-proposals.json`, which only a retrospective writes). A report that is a
ticket's deliverable may go anywhere else, also directly under `<workflowDir>` (for example
`docs/workflow/<name>.md`); it is reviewed like any other file and needs no H5
accept.

Change guidance by hand outside a ticket run, on a branch of its own
([From init to the base branch](#from-init-to-the-base-branch)); inside a
run such a change is a critical finding like any other (H5 lets the developer
accept it).

## The retrospective writes guidance

The first of the two automatic writers is the retrospective session
(`/ticket-retro`, [maintenance.md](maintenance.md#retrospective-session)); the
second is the bootstrap [below](#the-bootstrap-writes-guidance). Neither is a
ticket run or one of the six stage agents above. The retrospective's agent
(`ticket-retrospective`) may change only the files in `<workflowDir>/guidance/`
(and write its report `<workflowDir>/retro/retro-<n>.md` and the
[config proposals](config.md#config-proposals)):

- A rule it adds or changes has the origin `(retro-<n>: KEY, KEY)` with this
  run's `<n>` and at least two distinct keys of the tickets it read. A pattern
  seen in one ticket stays in the report.
- It never edits, moves out or removes a `(manual)` rule; a change to one is
  only a proposal in the report. It may change, merge or remove `retro-<n>`
  rules and `bootstrap` rules, and removes one that shows no effect after two
  windows. A changed `bootstrap` rule takes this run's `retro-<n>` origin; the
  retrospective never writes a `bootstrap` origin.
- A rule never skips or answers a stop point, gets around the approval gate,
  changes the result protocol or the final line, widens the scope, lowers a
  mode, removes a check or names a model. These stay precedence rules for
  every agent too (above).
- What guidance and config cannot solve, because only a change of the part the
  plugin ships would (agent files, skills, scripts, defaults), goes to the
  report's `## Notes for the plugin`. The section holds `None` (also `None.` or
  `_None._`) or one or more notes in this format:

```markdown
## Notes for the plugin

### <area>/<short-pattern>

- What happened: <neutral words>
- Numbers: <how many tickets of the window, which stage>
- Suggested change: <change to the shipped part>
- Why not guidance or config: <reason>

Evidence: PROJ-1, PROJ-2
```

`<area>` is one of `spec`, `design`, `plan`, `dev`, `review`, `orchestrator`,
`flow`, `maint`, `config` and `docs`; `<short-pattern>` is kebab case. A long
item continues on indented lines, `Evidence:` is one line, and it names at least
two tickets of the window. The note text names no project, ticket key, path or
quote: that is a rule of the agent, which `guidance.py check --retro` does not
check (it reads the form only). The keys stand in the `Evidence:` line, so the
text can be read without them. The notes stay in the project's report unless the
developer turns `pluginFeedback` on and sends a note: a local check for the
project's names runs first, and the `Evidence:` line is never sent
([Sending notes of the
retrospective](../../../README.md#sending-notes-of-the-retrospective)).

Before delivery the session runs `guidance.py check --retro` (below). The
change arrives as one merge commit or as a PR; undo it with
`git revert -m 1 <merge commit>` or `git revert <commit>`.

### `guidance.py check --retro`

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" check --retro --corpus FILE --report PATH [--cwd DIR]
```

`--corpus` is the document `maint.py corpus --kind retro` printed; `--report`
is the repo-relative path `<workflowDir>/retro/retro-<n>.md` (the `<n>` is the
number new rules must carry). Both are required with `--retro`, and neither is
allowed without it; `--retro` is allowed only with `check`. After the format
check above it compares the working tree (committed, uncommitted and untracked
files) with `git merge-base HEAD origin/<base>`, so a base branch that moved
since the launch shows no foreign changes. More problems, same JSON lines and
exit codes:

| Reason starts with | Problem |
| --- | --- |
| `changed outside the allowed paths` | A path other than the five guidance role files, the report, `<workflowDir>/maint/log.json` and `<workflowDir>/config-proposals.json` (an earlier report included), or one of the last two deleted. |
| `missing report` | The report does not exist. |
| `manual rule changed` / `manual rule removed` | A `(manual)` rule of the merge base has another text or origin, or is gone. Moving it to another tier section is allowed. |
| `rule origin must be` | A new or changed rule without this run's `(retro-<n>: ...)`, a `bootstrap` origin included. An unchanged `bootstrap` rule is no problem, and removing one is allowed. |
| `too little evidence` | Fewer than two distinct ticket keys. |
| `key not in the corpus` | A key that is not a ticket of the window. |
| `forbidden rule` | The rule matches a forbidden case (skip, stop-point, gate, final-line, scope, mode, remove-check, model). The list catches obvious wording only; the precedence rules above still apply to everything else. |

The report of the run must be UTF-8 text and hold the section
`## Notes for the plugin` ([above](#the-retrospective-writes-guidance));
earlier reports are not read. These problems come after the path problems and
before the rule problems:

| Reason starts with | Problem |
| --- | --- |
| `not a readable UTF-8 file` | The report is not UTF-8 text. |
| `missing section: ## Notes for the plugin` | No such heading outside a code fence. Nothing else of the section is reported. |
| `repeated section` | A second such heading; only the first section is read. |
| `empty section` | The section has only blank lines. |
| `None together with a note` | A `None` form before the first note. |
| `text outside a note` | Another line before the first `### ` line; without a note, anything beside one `None`. One problem per run of such lines. |
| `note slug must be` / `unknown area` | The `### ` line is not `<area>/<kebab-case>`, or the area is not one of the ten. |
| `missing part` / `empty part` / `repeated part` | One of the four items or `Evidence` is absent, has no letter or digit, or stands twice. |
| `text outside the parts of the note` | Another non-blank line in the note, a `None` included. One problem per run of such lines. |
| `too little evidence` / `key not in the corpus` | Fewer than two distinct keys on the `Evidence:` line, or a key that is not a ticket of the window. |

The check reads the form only, not the wording of a note: a project name, ticket
key, path or quote in a value passes, as does `TBD`. An `Evidence:` line
indented under an item counts as part of that item, so the note then lacks its
`Evidence` part. The position of the section, the other sections and two notes
with one slug are not judged. An unclosed code fence hides the headings after
it, so the section is then missing.

A changed `<workflowDir>/config-proposals.json`
([config.md](config.md#config-proposals)) is checked too; these problems have no
line. An entry that was already in the file at the merge base is not judged
again: its tickets are of an earlier window. The reasons of the file as a whole:

| Reason starts with | Problem |
| --- | --- |
| `not a readable UTF-8 file` / `not valid JSON` / `not a JSON object` | The file cannot be read as a JSON object. |
| `unknown top-level key` / `version must be 1` / `proposals must be a list` | The file is not `{"version": 1, "proposals": [...]}`. |
| `earlier proposal removed or changed` | A valid earlier entry is gone or differs. Only a newer proposal for the same scalar key takes its place. |

The reasons of one entry start with `proposal <position> (<key>): `, then:

| Reason starts with | Problem |
| --- | --- |
| `not a JSON object` / `missing field` / `unknown field` | The entry does not have exactly `key`, `current`, `proposed`, `evidence` and `reason`. |
| `forbidden key` / `unknown key` | A key that is never proposed, or one outside the seven. |
| `current must be` / `invalid proposed value` | A value of the wrong type, not a `devTier`, an empty command, a hidden or line-break character, a path that does not fit the limits. |
| `changes nothing` / `drops an entry of current` | A list may only gain entries, and a proposal must change something. |
| `forbidden wording` | An added `modeRules` or `design.rules` sentence matches a forbidden case. The list catches obvious wording only. A `modeRules` sentence may name `light` only as `never light` or `not light`. |
| `evidence must be a list of ticket keys` / `too little evidence` / `key not in the corpus` | Fewer than two distinct keys of the window. |
| `reason must be a non-blank string` / `reason holds` | No reason, or one with a hidden or line-break character. |
| `replaced by a later proposal` | A later entry has the same scalar key or adds the same entries; remove the earlier one. |

Without `--retro`, `check` and `init` behave as described above.

## The bootstrap writes guidance

The second automatic writer is the bootstrap session (`/ticket-init`,
[maintenance.md](maintenance.md#bootstrap-session)), which runs once when a
project starts to use the pipeline. Its agent (`ticket-bootstrap`) reads the
repository and its last merged pull requests and writes the first rules into the
role files (and its report `<workflowDir>/bootstrap/report.md`):

- A rule it adds or changes has the origin `(bootstrap: <evidence>)` whose paths
  exist on the base branch and whose pull request numbers were read.
- It never edits, moves out or removes a `(manual)` or `retro-<n>` rule. It may
  replace or remove earlier `bootstrap` rules (a `--force` run).
- The same limits as for the retrospective: a rule never skips or answers a stop
  point, gets around the approval gate, changes the result protocol or the final
  line, widens the scope, lowers a mode, removes a check or names a model.

The change always arrives as a pull request, never as a merge: the developer's
review of it is the approval of the seeded rules. The free text of a file
(before the first rule) stays exactly as it is on the base branch: the stage
agents read it too and it carries no evidence, so the check reports every line
of it that was added, changed or removed. A new role file holds its title and
rules only.

### `guidance.py check --bootstrap`

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" check --bootstrap --prs FILE --report PATH [--files DIR] [--cwd DIR]
```

`--prs` is the document `maint.py merged-prs` printed; only `available` and the
numbers in `prs` are used. `--report` must be
`<workflowDir>/bootstrap/report.md`. `--bootstrap` and `--retro` exclude each
other, `--prs` and `--files` belong to `--bootstrap`, and both need `check`.
After the format check it compares the working tree with
`git merge-base HEAD origin/<base>`. `--files DIR` is the form of the dry run:
the proposed `<workflowDir>/...` files are read below `DIR` (the format check
included), the comparison base is the head of `origin/<base>` and the changed
paths of the checkout are not looked at. More problems, same JSON lines and exit
codes:

| Reason starts with | Problem |
| --- | --- |
| `changed outside the allowed paths` | A path other than the five guidance role files, the report and `<workflowDir>/maint/log.json` (a deleted report or log counts). |
| `missing report` | The report does not exist. |
| `report section missing: ## <name>` | The report lacks `## Sources`, `## Rules seeded`, `## Config proposed` or `## Not enough evidence` (headings inside code fences do not count). |
| `report does not say that pull requests were not read` | `available` is false and `## Sources` has no line starting `Pull requests: not read`. |
| `manual rule changed` / `manual rule removed` | A `(manual)` rule of the base has another text or origin, or is gone. Moving it to another tier section is allowed. |
| `retro rule changed` / `retro rule removed` | The same for a `retro-<n>` rule. |
| `free text added` / `free text removed` | A line before the first rule that the base does not have, or one that is gone; a changed line gives both. |
| `rule origin must be (bootstrap: <path or #PR>)` | A new or changed rule with another origin. |
| `evidence not found` | A path of the evidence that does not exist in the base tree. |
| `pull request not read` | A `#<n>` of the evidence that is not in `prs`. |
| `forbidden rule` | The rule matches a forbidden case, as in the retrospective check. |

The last four apply to new and changed rules only: unchanged earlier
`bootstrap` rules are left alone, so a `--force` run does not fail on a pull
request that is no longer among the last ones.
