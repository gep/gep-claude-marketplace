# PR feedback round 1

- PR: https://github.com/gep/gep-claude-marketplace/pull/78
- Collected: 2026-12-22T10:13:59Z
- Base commit: 01bdfd07bac457519566c6159375a5653bd64d3f

## Item 7946645485

- Source: comment
- Author: gep
- Created: 2026-12-22T10:10:23Z
- Location: n/a
- Thread: none
- Body: "I don't need all those complex changes. Only pipeline and retrospective agent should be affected"
- Class: change
- Plan: cut the change back as below. The developer chose this scope (`decisions.md`, 2026-12-22T10:13:59Z); it replaces every acceptance criterion of `spec.md` and step of `plan.md` that asks for something removed here (AC1 to AC9, AC13 and AC14 no longer apply; AC10 to AC12 and AC15 apply in the reduced form below). Deleting the tests of removed code is part of the item.

`<P>` is `plugins/gated-dev-simple-workflow`.

### 1. Restore to the state of 343943d5b67370c6b1f06a7f324795d36e6a74d9

`git restore --source=343943d5b67370c6b1f06a7f324795d36e6a74d9 -- <paths>` (files that do not exist there: `git rm`):

- `CLAUDE.md`, `.github/workflows/test.yml`
- `<P>/agents/claude-md-steward.md`, `<P>/skills/claude-md-review/SKILL.md`
- `<P>/scripts/gated_dev/maint/claude_md_check.py`, `<P>/scripts/gated_dev/maint/maint_cli.py`
- `<P>/skills/ticket/references/maintenance.md`
- `<P>/tests/test_claude_md_check.py`, `<P>/tests/test_claude_md_review_skill.py`, `<P>/tests/test_maint_cli.py`, `<P>/tests/test_retro_skill.py`
- the three `<P>/agents/ticket-dev-*.md`, `<P>/skills/ticket/SKILL.md`, `<P>/skills/ticket/references/pipeline-spec.md`, `<P>/README.md` (then edit them as below)
- remove `<P>/scripts/gated_dev/maint/claude_md_limit.py`, `<P>/tests/test_claude_md_limit.py`

### 2. Keep as it is

- `<P>/agents/ticket-retrospective.md`
- The added sentence in both plugin descriptions. No version changes.

### 3. Stage agents: one short bullet each

- Three dev agents (identical text), under `### Rules`: no commit leaves a `CLAUDE.md` above 200 lines, whatever the ticket, plan or feedback asks; make room by condensing or removing other text of that file (never keep blocks or `(binding)` sections), and never move the overflow into another always-loaded file. No new prompt line, mode, subsection or trailer.
- `ticket-planner.md`: keep the current bullet, shortened to one or two sentences if it is longer.
- `ticket-reviewer.md`: a `CLAUDE.md` over 200 lines is a `## Critical` finding. One or two sentences.

### 4. `<P>/skills/ticket/SKILL.md`: a short section 8a

`## 8a. CLAUDE.md line limit`, between sections 8 and 9, at most about 10 lines:

- No `CLAUDE.md` has more than 200 lines in a commit that is pushed or merged: every mode, every flag, whatever anyone asks. Not configurable.
- The check, on the commit to be pushed: `git -C <wt> grep -c '' HEAD -- ':(glob)**/CLAUDE.md'` prints `HEAD:<path>:<lines>` per file (exit 1 with no output: there is none, go on). No Python and no new script.
- Over 200: write `TICKET_DIR/claude-md-limit.md` in the format of a PR feedback file (section 9b step 5) with one `change` item, id `claude-md-limit`, naming each file and its line count; commit it; run the dev agent once with `MODE=fix-pr` and `FEEDBACK=` that file (existing contract, nothing new in the dev agents). Then repeat the verification and the check.
- Still over: push and merge nothing, print each file with its line count and ask **Shorten it by hand, then check again (recommended)** · **Abort**. No option pushes or merges.

One short reference to section 8a at each place that pushes: 9a step 3 (before the push and before going to 9e), 9b step 8.1 (before the push), 9e step 4 (on the merge commit, always; when over, `git switch <branch>` first, then the fix on the ticket branch, then step 2 again). Adjust "no subagent" in 9a and 9e only as far as needed for the fix run.

### 5. Docs and tests

- `README.md`: two or three sentences where the pipeline's push is described; no history entry. `pipeline-spec.md`: one sentence or table row.
- `<P>/tests/test_claude_md_limit_text.py`: replace by a small file (about 60 lines at most) that checks: section 8a has the command and 200 and offers no push or merge; 9a, 9b and 9e refer to 8a before their push; the dev, planner, reviewer and retrospective agents name the 200-line limit.
