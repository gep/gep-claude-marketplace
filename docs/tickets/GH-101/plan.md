# Plan: GH-101 Retrospective: notes for the plugin

## Mode

keep

## Steps

Paths in the text are relative to `plugins/gated-dev-simple-workflow/` (Python
modules to its `scripts/gated_dev/`); `Files:` has the repo-relative paths.
Python style of `CLAUDE.md` applies: classes, one class per file, instance
methods, constants as class attributes. Write the tests of a step first, see
them fail, then implement.

### Step 1: The classes that read and check the section

Pure text classes, not wired in yet.

1. `ProtectedText` (`maint/protected_text.py`): make the fence scan reusable
   without a behaviour change. `_fenced(lines)` becomes the public
   `fenced() -> list[bool]` over `self.LINES.findall(self.text)`; `_scan` calls
   it. The existing tests of the class stay as they are.
2. `ReportSection(text, name)` (`guidance/report_section.py`): one `## <name>`
   section of a report.
   - `lines() -> list[tuple[int, str, bool]] | None`: line number (1-based, in
     the report), the line without its line break, and whether it is fenced;
     `None` without the heading. The heading is an unfenced line that is
     exactly `## <name>` after `rstrip()`. The section ends at the next unfenced
     ATX heading of level 1 or 2 (`ProtectedText.HEADING`) or at the end.
   - `repeated() -> list[int]`: the line numbers of further such headings.
3. `PluginNote(line, slug, body)` (`guidance/plugin_note.py`): one note. `line`
   is the line of its `### ` heading, `body` the `(number, line, fenced)` tuples
   after it.
   - Constants: `AREAS = ("spec", "design", "plan", "dev", "review",
     "orchestrator", "flow", "maint", "config", "docs")`,
     `ITEMS = ("What happened", "Numbers", "Suggested change",
     "Why not guidance or config")`, `EVIDENCE = "Evidence"`, `MIN_KEYS = 2`.
   - An item is an unfenced line `- <label>: <value>` at column 0 with a label of
     `ITEMS`, exact spelling; the indented lines after it (space or tab) belong
     to its value. Evidence is a single unfenced line `Evidence: <value>` at
     column 0, without continuation. Blank lines are ignored. The order of the
     parts is not checked.
   - A value is empty when it holds no letter or digit
     (`not any(char.isalnum() for char in value)`): blank, `-`, `...` and
     invisible characters only are all empty.
   - Evidence keys: split at `,`, strip, drop blank ones, make distinct in order.
   - `problems(corpus_keys) -> list[tuple[int, str]]` (line, reason) in the
     order of the table below.
4. `PluginNotes(path, text, corpus_keys)` (`guidance/plugin_notes.py`):
   `SECTION = "Notes for the plugin"`, `NONE = ("None", "None.", "_None._")`,
   `problems() -> list[GuidanceProblem]`. A note starts at an unfenced `### `
   line (or a bare `###`, whose slug is empty). All notes are judged in one call.

Reasons, exact text (`<slug>` is `(no slug)` when empty):

| Reason | When | Line |
| --- | --- | --- |
| `missing section: ## Notes for the plugin` | no heading; nothing else is reported | none |
| `repeated section: ## Notes for the plugin` | a second heading (only the first section is read) | the second heading |
| `empty section: ## Notes for the plugin (write None when there are no notes)` | only blank lines | the heading |
| `None together with a note` | a `None` form before the first note | that line |
| `text outside a note` | any other non-blank line before the first `### ` line, fenced lines included; one problem per run of such lines | first line of the run |
| `note slug must be <area>/<kebab-case>: <slug>` | the slug does not fully match `[a-z0-9-]+/[a-z0-9]+(-[a-z0-9]+)*` | the `### ` line |
| `unknown area: <slug>: the area must be one of spec, design, ...` | the form is right, the area is not in `AREAS` | the `### ` line |
| `missing part: <slug>: <label>` | one per absent label, `Evidence` included | the `### ` line |
| `empty part: <slug>: <label>` | the value is empty (an empty `Evidence` gives this reason only) | the part |
| `repeated part: <slug>: <label>` | a label a second time | the second one |
| `text outside the parts of the note: <slug>` | any other non-blank line in the note, one per run, `None` after a note included | first line of the run |
| `too little evidence: <slug> names 1 ticket(s), at least 2 are needed` | fewer than two distinct keys | the `Evidence` line |
| `key not in the corpus: <slug>: <key>` | one per unknown key, also when two others are valid | the `Evidence` line |

What the check does not read, and what then happens (say this in the class
docstring of `PluginNotes`, short):
- the content of a value: a project name, ticket key, path or quote in it passes
  (the agent rule covers it, PF-6 adds the scrub), as does a value such as `TBD`;
- an `Evidence:` line indented under an item is part of that item, so the note
  then lacks its `Evidence` part and fails;
- the position of the section, the other sections, and two notes with one slug;
- an unclosed code fence hides every heading after it, so the section is missing.

Tests, `tests/test_plugin_notes.py`, calling `PluginNotes(...).problems()` and
comparing `(line, reason)`. Passing: the three `None` forms; one note; two notes;
a wrapped item; three keys; parts in another order; the section as the last one
in the report; a fenced copy of the heading before the real section. Rejected, one
case each at least: no heading; heading only inside a fence; heading at another
level (`### Notes for the plugin`); repeated heading; empty section; `none`,
`N/A` and "Nothing to report this time."; `None` followed by a note; `None` after
a note; prose before the first note; a fenced note; each of the five parts missing
and each empty (parametrized over `ITEMS` and `Evidence`); a value of `-` and one
of only `\u200b`; a misspelled label (`Suggested changes`); a bold label
(`- **Numbers:** 3`); `- Evidence: ...` as a list item; a repeated part; text after
the `Evidence` line; an unknown area (`tests/x`); slug forms `plan`,
`Plan/known-flag`, `plan/Known-Flag`, `plan/known_flag`, `plan/a--b`, `plan/a/b`,
`plan/` and an empty heading; evidence with one key, with the same key twice, with
an unknown key next to two valid ones, `PROJ-1 and PROJ-2`, and a key with
`\u200b` in it; two broken notes, whose problems are all reported in file order.
Each area of `AREAS` passes (parametrized). `ReportSection` gets its own few cases
in the same file (line numbers, end at `# ` and `## `, fences).

Files: `plugins/gated-dev-simple-workflow/tests/test_plugin_notes.py`,
`plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/protected_text.py`,
`plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/report_section.py`,
`plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/plugin_note.py`,
`plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/plugin_notes.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_plugin_notes.py plugins/gated-dev-simple-workflow/tests/test_claude_md_units.py plugins/gated-dev-simple-workflow/tests/test_claude_md_check.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes, and `uv run ruff check .` prints `All checks passed!`.

### Step 2: The check in `guidance.py check --retro`

- `RetroCheck.problems()`: after the path problems, a missing report still gives
  only `missing report: <path>`. An existing report that
  `WorktreeDiff.new_text` cannot read (it returns `None` for text that is not
  UTF-8) gives one problem `not a readable UTF-8 file`. Otherwise the problems of
  `PluginNotes(self.report, text, self.corpus_keys)` follow, before the rule
  problems. Extend the class docstring and the docstring of `problems()`; keep the
  phrase `the five guidance role files` in the class docstring (a test pins it).
- `GuidanceCli`: the module docstring and the `--retro` entry of `USAGE` say that
  the report needs its `## Notes for the plugin` section, `None` or complete
  notes with two ticket keys of the corpus. No new option.
- `RetroRepo` (testkit): a method `report_text(notes: str = "None") -> str` that
  returns a minimal report of run `n` with the section. The two `deliver` helpers
  and every other test that writes `# Retrospective 3\n` as the report of the run
  use it (the base commit's `retro-2.md` stays without the section, which shows
  that earlier reports are not checked again).
- New cases in `test_retro_check.py`: a report without the section; an unreadable
  report (bytes `\xff\xfe`); note problems come after the path problems and before
  the rule problems; a missing report reports no section problem (existing test
  still compares the full list). In `test_guidance_retro_cli.py`: a complete note
  exits 0 without output; no section, one evidence key, a key outside the corpus
  and two broken notes exit 1 with exactly one JSON line per problem, each with
  `file` equal to the report path; `USAGE` names `Notes for the plugin`.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`,
`plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_cli.py`,
`plugins/gated-dev-simple-workflow/tests/gd_testkit/retro_repo.py`,
`plugins/gated-dev-simple-workflow/tests/test_retro_check.py`,
`plugins/gated-dev-simple-workflow/tests/test_guidance_retro_cli.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_retro_check.py plugins/gated-dev-simple-workflow/tests/test_guidance_retro_cli.py plugins/gated-dev-simple-workflow/tests/test_guidance_bootstrap_cli.py plugins/gated-dev-simple-workflow/tests/test_bootstrap_check.py plugins/gated-dev-simple-workflow/tests/test_guidance.py plugins/gated-dev-simple-workflow/tests/test_guidance_snapshot.py plugins/gated-dev-simple-workflow/tests/test_worktree_diff.py plugins/gated-dev-simple-workflow/tests/test_retro_docs.py` passes.

### Step 3: The agent writes the section

`agents/ticket-retrospective.md`:

- A new subsection `### Notes for the plugin` between `### Config proposals` and
  `### The report`, with these rules (criterion 10 of the spec):
  - a note is only about the fixed part, the part the plugin ships: agent files,
    skills, scripts, defaults. What a guidance rule or a config key can solve
    becomes a rule or a proposal, or stays in the report as before;
  - at least two distinct tickets of `CORPUS`; `ABORTED:` directories are never
    evidence. One ticket only: the observation goes to `## Not changed`;
  - the slug `<area>/<short-pattern>` in kebab case and the ten areas, in the
    order of `PluginNote.AREAS`;
  - the five labelled parts, exactly as spelled; a long item continues on indented
    lines; `Evidence:` is one line of its own, only keys and commas; no other
    text in the section;
  - the note text (slug included) is neutral: no project name, ticket key, path,
    or quote from a ticket, a commit or a review. The ticket keys stand only in
    the `Evidence:` line, which stays in the project's report and is never sent
    anywhere;
  - `None` alone when there are no notes; most windows have none;
  - `guidance.py check --retro` rejects a report without the section or with an
    incomplete note;
  - you change nothing of the plugin.
- One example note in a fenced `markdown` block with invented neutral content and
  `Evidence: PROJ-1, PROJ-2`. Start the block at its `### ` line and do not write
  the `## Notes for the plugin` heading in it: the test helper `_section` ends a
  section at any line that starts with `## `.
- `### The report`: an item ``- `## Notes for the plugin`: `` between
  `## Notes for the CLAUDE.md review` and `## Not changed`, pointing to the
  subsection, "None" without a note.
- The write targets, the contract lines and the frontmatter stay as they are.

`tests/test_retro_agent.py`: the heading in `REPORT_HEADINGS`; a parametrized test
of the rules above; each `PluginNote.AREAS` entry and each label is named in the
subsection; the example block, put under the heading, has no problem in
`PluginNotes` with the corpus `PROJ-1`, `PROJ-2` (the way
`test_the_example_file_is_a_valid_proposals_file` does it for proposals). The new
helper that cuts out the subsection must read up to `### The report`, because the
example holds a `### ` line itself.

Files: `plugins/gated-dev-simple-workflow/agents/ticket-retrospective.md`,
`plugins/gated-dev-simple-workflow/tests/test_retro_agent.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_retro_agent.py plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_claude_md_limit_text.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py` passes.

### Step 4: Skill, references, README, CLAUDE.md and history

- `skills/ticket-retro/SKILL.md`, section 6, the line that starts `The check:`:
  add to its list that the report must have its `## Notes for the plugin` section,
  `None` or complete notes with two corpus keys. The retry, **Deliver the report
  only** and the PR body (section 8b) stay as they are.
- `skills/ticket/references/maintenance.md`, "Retrospective session": add
  `Notes for the plugin` to the section list of step 2, with one or two sentences
  (observations only a change of the shipped plugin solves; local to the report,
  nothing sends them); add the section to what step 3 fails on.
- `skills/ticket/references/guidance.md`: in "The retrospective writes guidance"
  one item that says what guidance and config cannot solve goes to
  `## Notes for the plugin`, with the format block from the spec; in
  "`guidance.py check --retro`" the reasons of step 1 (and `not a readable UTF-8
  file` for the report) as a small table like the one for proposals, with a
  sentence on what the check does not read (the wording of a note).
  `test_proposals_docs.py` and `test_ticket_init_docs.py` read the same section;
  keep their phrases. Both section helpers skip fenced blocks, so the format block
  may hold its `## ` line.
- `README.md`, "### Retrospective": a short paragraph on the section, and that the
  check covers it.
- `CLAUDE.md`, the "Retrospective" bullet only: the section and the class
  `PluginNotes` in the description of the check. No other line changes.
- `docs/history.md`: a new last entry `### Notes for the plugin (December 2026)`
  (month, no version) with the decisions: a fixed, checked format because a later
  step reads it; keys only in the `Evidence:` line, so the note text can leave the
  project without them; neutral wording is an agent rule and not a check; text the
  format does not know is a problem, so nothing stands unread in a note; earlier
  reports are not checked again.
- Tests: `test_retro_docs.py` (each of the four documents and the history entry
  name the section; `guidance.md` names every reason prefix of step 1, every area
  and every label), `test_retro_skill.py` (the `The check:` line names it).
- Do not change the description in `plugin.json` or the catalog, and no version.
- Rule G-dev-1 of the project guidance applies to sentences such as "never sent":
  true today, because the PR body lists its sections and telemetry sends numbers
  only.

Files: `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`,
`plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md`,
`plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`,
`plugins/gated-dev-simple-workflow/README.md`,
`plugins/gated-dev-simple-workflow/docs/history.md`,
`CLAUDE.md`,
`plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`,
`plugins/gated-dev-simple-workflow/tests/test_retro_skill.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_retro_docs.py plugins/gated-dev-simple-workflow/tests/test_retro_skill.py plugins/gated-dev-simple-workflow/tests/test_proposals_docs.py plugins/gated-dev-simple-workflow/tests/test_ticket_init_docs.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py plugins/gated-dev-simple-workflow/tests/test_telemetry_docs.py` passes.

## Tasks

### Task T1: The check of the section

Steps: 1, 2

Read first: `docs/tickets/GH-101/spec.md`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/bootstrap_check.py` (a report check with sections), `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/worktree_diff.py` (`new_text`), `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_problem.py`

Provides: `gated_dev.guidance.plugin_note.PluginNote` with `AREAS`, `ITEMS`, `EVIDENCE`, `MIN_KEYS`; `gated_dev.guidance.plugin_notes.PluginNotes(path: str, text: str, corpus_keys: frozenset[str]).problems() -> list[GuidanceProblem]` with `SECTION` and `NONE`; the reason texts of the table in step 1; `RetroRepo.report_text(notes: str = "None") -> str`

Tier: workhorse - 2 steps with the format, reasons and test cases spelled out; new parsing code, but local to one package

### Task T2: The agent, the skill and the documents

Steps: 3, 4

Read first: `docs/tickets/GH-101/spec.md`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/plugin_note.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/plugin_notes.py`, `plugins/gated-dev-simple-workflow/tests/test_proposals_docs.py`, `plugins/gated-dev-simple-workflow/tests/test_ticket_init_docs.py`

Provides: None

Tier: workhorse - 2 steps of text in seven Markdown files that must agree with the code and are pinned by tests; wording is left open

## Gated operations

None

## Verification

Run from the worktree root. The first command takes about 10 minutes (3949 passed
in 9:54 on the unchanged branch), the limit of a foreground command: run it in the
background.

```bash
env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -q
uv run ruff check .
claude plugin validate .
jq . .claude-plugin/marketplace.json > /dev/null
git diff origin/main -- plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'
```

The last command prints nothing and exits 1 (seen on the unchanged branch).
`ruff format` is not a check of this repository (it would rewrite 297 files); do not run it.

## Risks

- **A strict format fails a good report.** Unknown text in a note, a bold label or
  a wrapped `Evidence:` line is a problem, although the spec names only missing or
  empty parts. It keeps text from standing unread in a note that a later step
  sends. Limited by the example in the agent file, which a test runs through the
  check, by reasons that name the note and the line, and by the existing retry with
  `CHECK_OUTPUT`.
- **The check reads form, not meaning.** A project name or key in the note text
  passes. The spec leaves that to the agent rule and to PF-6; the documents say so
  and do not promise more.
- **`ProtectedText` guards the CLAUDE.md review.** Its fence scan becomes public
  without a change of behaviour; its existing tests run in step 1.
- **Tests with minimal reports.** A report without the section now fails, so each
  test that writes one must use `RetroRepo.report_text`; the full suite shows a
  missed one.
- **Between steps 2 and 3** the check asks for a section the agent does not know.
  Both ship in one PR, so no release has only one of them.
- **The base may move.** PF tickets of the same set change the same README,
  references and `CLAUDE.md`. Edits stay inside the retrospective sections, and the
  manifests are not touched.

## Dev tier

workhorse - 4 steps in 2 tasks; format, reasons and tests are fixed by the plan, only wording and small code details are open; low risk (a local report check, no gated operation); about 18 files, 5 of them code, the rest tests and Markdown

## Guidance applied

- G-plan-2
- G-plan-4
