# Plan: GH-71

`GD` below stands for `plugins/gated-dev-simple-workflow`. All commands run from the worktree root.

## Acceptance criteria

- AC1: `docs/tickets/AD-3/plan.md` has no machine-local absolute path: its 4 commands under `## Verification` use `<WORKTREE>`, and nothing else in the file changes.
- AC2: `GD/agents/ticket-planner.md` tells the planner never to write an absolute machine path in `plan.md` and to write `<WORKTREE>` or a repo-relative path instead.
- AC3: `GD/agents/ticket-reviewer.md` tells the reviewer to check the committed stage files for `/Users/` and `/home/` paths and to report them as findings.

The ticket joins AC2 and AC3 with "or". The plan does both: the planner rule prevents the case that happened, and the reviewer check also covers the other stage files (`spec.md`, `design.md`, `dev-report.md`). Each is one short paragraph or bullet.

## Mode

keep

## Steps

### Step 1: Replace the machine path in the AD-3 plan

In `docs/tickets/AD-3/plan.md`, lines 213 to 216 (the `bash` block under `## Verification`), replace the absolute path between `cd ` and ` && ` with the literal text `<WORKTREE>`. The four lines become:

```text
cd <WORKTREE> && jq . .claude-plugin/marketplace.json
cd <WORKTREE> && claude plugin validate .
cd <WORKTREE> && env -u TYPESAFE_API_KEY uv run pytest
cd <WORKTREE> && uv run ruff check .
```

Change nothing else in the file. Do not touch `docs/workflow/dogfood-1.md` or `docs/tickets/AD-2/`: they describe the defect and hold no real path.

Commit subject: `docs(GH-71): replace the machine path in the AD-3 plan`.

Files: `docs/tickets/AD-3/plan.md`

Check: `git grep -nE '/(Users|home)/[A-Za-z0-9_]' -- docs` prints nothing (exit code 1), and `git diff --stat` before the commit shows 4 insertions and 4 deletions in that one file.

### Step 2: Planner rule and reviewer check, with tests

Test first. Create `GD/tests/test_stage_file_paths.py` with this content, and see it fail:

```python
"""Committed stage files hold no machine-local absolute path: the planner's rule and the reviewer's check."""

import re

import pytest

from gd_testkit import GD


def _task(name: str) -> str:
    return (GD / "agents" / f"{name}.md").read_text(encoding="utf-8").split("## Your task")[1]


def _reviewer_check() -> str:
    lines = [line for line in _task("ticket-reviewer").splitlines() if line.startswith("- no machine-local absolute path")]
    assert len(lines) == 1
    return lines[0]


def _pattern() -> re.Pattern:
    match = re.search(r"git -C <WORKTREE> grep -nE '([^']+)' -- <TICKET_DIR>", _reviewer_check())
    assert match
    return re.compile(match.group(1))


def test_planner_writes_the_placeholder_instead_of_a_machine_path():
    task = _task("ticket-planner")
    for needle in (
        "Never write an absolute path of this machine in it",
        "the literal placeholder `<WORKTREE>`",
        "repo-relative paths",
    ):
        assert needle in task, needle


def test_reviewer_reports_machine_paths_in_stage_files():
    check = _reviewer_check()
    for needle in ("`## Important` finding", "`ticket.md`", "`## Minor` finding", "never copy the path itself"):
        assert needle in check, needle


@pytest.mark.parametrize("root", ["/Users", "/home"])
def test_reviewer_pattern_finds_machine_paths(root):
    assert _pattern().search(f"cd {root}/someone/my-app && make test")


@pytest.mark.parametrize("line", ["cd <WORKTREE> && make test", "`/Users/` and `/home/` paths", "docs/tickets/PROJ-1/plan.md"])
def test_reviewer_pattern_ignores_placeholders_and_relative_paths(line):
    assert not _pattern().search(line)
```

Then make the three text changes. Each new paragraph or bullet is one physical line, as the rest of the agent files.

1. `GD/agents/ticket-planner.md`, section `## Your task`: insert this paragraph (with a blank line on each side) between the end of the `## Dev tier` bullet list and the last paragraph, which starts with "If a decision from the escalation list is needed":

   ```text
   `plan.md` is committed, often to a public repository. Never write an absolute path of this machine in it: not the real value of `WORKTREE` or `TICKET_DIR`, not a home directory, not a scratch directory. Use repo-relative paths, and where a command needs the worktree's absolute path write the literal placeholder `<WORKTREE>`. The `## Verification` commands run from the worktree root, so they need no `cd`. The final `RESULT: OK` line is not part of the file and keeps the real path.
   ```

2. `GD/agents/ticket-reviewer.md`, section `## Your task`: insert this bullet in the "Check:" list, directly after the bullet "the project's conventions in `CLAUDE.md` and `PROJECT_RULES`,":

   ```text
   - no machine-local absolute path in the committed stage files: run `git -C <WORKTREE> grep -nE '/(Users|home)/[A-Za-z0-9_]' -- <TICKET_DIR>` (exit code 1 without output means none). Each hit that is a path on someone's machine (not, for example, a URL route) is an `## Important` finding whose fix is `<WORKTREE>` or a repo-relative path; in `ticket.md`, which the dev agent does not edit, it is a `## Minor` finding. Skip hits in `review.md`, which you overwrite, and never copy the path itself into it,
   ```

3. `GD/README.md`, section `## Agents`: insert this paragraph (wrapped as shown, blank line on each side) after the paragraph that starts with "The planner lists the calls its steps need" and ends with "decided by the gate when it runs.":

   ```text
   Stage files are committed, so they should hold no machine-local absolute path:
   the planner writes `<WORKTREE>` or repo-relative paths in `plan.md`, and the
   reviewer reports `/Users/` and `/home/` paths in the ticket's stage files as
   findings.
   ```

Change no version number and no other agent file.

Commit subject: `fix(GH-71): keep machine-local paths out of committed stage files`.

Files: `plugins/gated-dev-simple-workflow/tests/test_stage_file_paths.py`, `plugins/gated-dev-simple-workflow/agents/ticket-planner.md`, `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md`, `plugins/gated-dev-simple-workflow/README.md`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` passes, and `uv run ruff check plugins/gated-dev-simple-workflow` is clean. The whole plugin suite runs longer than 2 minutes, so give the call a timeout of 10 minutes.

## Tasks

### Task T1: Clean the AD-3 plan and add the planner rule and the reviewer check

Steps: 1, 2
Read first: None
Provides: None
Tier: pawn - two steps with the exact text of every change and of the test given; no code logic, no gated operations.

## Gated operations

None

## Verification

```bash
git grep -nE '/(Users|home)/[A-Za-z0-9_]' -- docs; test $? -eq 1
claude plugin validate .
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
```

The first command succeeds only when no committed file under `docs` holds such a path, this ticket's own stage files included.

## Risks

- **The old path stays in git history.** Step 1 cleans the file on the branch and, after the merge, on `main`; earlier commits still hold it. Rewriting public history is out of scope and out of proportion for a local directory name.
- **The rule is prompt text, not a hard stop.** A model can miss it. That is why both the planner and the reviewer get it, and the reviewer gets an exact command. A light run has no reviewer, so there only the planner rule applies. A deterministic check in a script or in CI would be a larger change the ticket does not ask for.
- **False positives.** `/home/...` can be a URL route in a stage file. The bullet tells the reviewer to judge each hit instead of reporting every match.
- **An extra fix round.** An `## Important` finding costs one dev round. The planner rule should make that rare.
- **Placeholder in commands.** `cd <WORKTREE> && ...` does not run when pasted literally. The agents know the value from their prompt (AD-7's plan already used it), and the planner text says that verification commands need no `cd`.

## Dev tier

pawn - 1 task with 2 steps, all wording and the test spelled out, low risk; 5 files: one ticket document, two agent prompts, the README and one new test file.

## Guidance applied

- G-plan-1
