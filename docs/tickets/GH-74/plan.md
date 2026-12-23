# Plan: GH-74

The guidance reference gets the missing step: how the files `guidance.py init` created reach the base branch, on a branch of their own and through a PR. `init` itself names that step on stderr when it created files. `SKILL.md` and the README point to it.

This is the first of the two outcomes the ticket allows under "Expected". A `--pr` mode or a launcher kind is not built: `init` runs about once per project, `/ticket-init` already delivers seeded guidance as a PR, and `init` would otherwise need its own push, `gh` and failure handling. `--pr` can still be added later without undoing anything here.

## Acceptance criteria

- AC1: `references/guidance.md` describes, right after `init`, how the created files reach the base branch: a branch of their own from `origin/<base>`, a commit of the guidance directory only, a push and a PR. It says why: a ticket reads the copy in its worktree, so the files count only once they are on the base branch.
- AC2: The documented git commands work as written in a checkout where `init` already ran and which has other uncommitted changes. Only the guidance files are committed.
- AC3: `guidance.py init` prints one line on stderr naming the next step when it created at least one file, and nothing when it created none. Stdout stays one `{"created": ...}` JSON line per file and the exit codes do not change.
- AC4: `skills/ticket/SKILL.md` section 3 step 6 (Guidance) and the README section "Project guidance" say that files not yet on the base branch do not count, and point to the description of AC1.

## Mode

keep

## Steps

Paths in the text are relative to `plugins/gated-dev-simple-workflow/`. Keep each file's line style: `SKILL.md` has one long line per paragraph; `guidance.md` and `README.md` wrap at about 80 columns.

### Step 1: `guidance.py init` names the next step

Test first, in `tests/test_guidance.py` next to the other `init` tests, using `GuidanceCliRunner().run(...)`, which returns `(code, stdout lines, stderr lines)`:

- a first `init` exits 0, every stdout line parses as JSON with the single key `created`, and stderr is exactly `[GuidanceCli.INIT_NEXT]`;
- an `init` that creates only some of the files (one role file exists) prints the same single stderr line;
- `INIT_NEXT` contains `base branch`, `PR` and `references/guidance.md`;
- `GuidanceCli.USAGE` names every `<role>.md` of `GuidanceRoles.ROLES` in its `init` line.

The existing `test_a_second_init_prints_nothing_and_changes_nothing` stays unchanged and covers the silent case.

Then, in `scripts/gated_dev/guidance/guidance_cli.py`:

- Add the class attribute

  ```python
  INIT_NEXT = (
      "Next: commit these files on a branch of their own and open a PR; tickets read them only once they are on the "
      'base branch (references/guidance.md, "From init to the base branch")'
  )
  ```

- In `execute`, `init` branch: keep the list `create()` returns, print the JSON lines as now, then call `self.err(self.INIT_NEXT)` when the list is not empty.
- `USAGE`: the `init` line lists only four files today; make it `spec.md, design.md, plan.md, dev.md, review.md` and add that the created files count only once they are on the base branch.
- Module docstring: the sentence about `init` also says that it prints the next step on stderr when it created a file.

Do not change `GuidanceScaffold` or the entry stub `scripts/guidance.py`.

Files:
- `plugins/gated-dev-simple-workflow/tests/test_guidance.py`
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_cli.py`

Check: the new tests fail before the code change; afterwards `uv run pytest plugins/gated-dev-simple-workflow/tests/test_guidance.py plugins/gated-dev-simple-workflow/tests/test_guidance_retro_cli.py plugins/gated-dev-simple-workflow/tests/test_guidance_bootstrap_cli.py` passes.

### Step 2: Document the way from `init` to the base branch

Test first. Create `tests/test_guidance_init_docs.py` (plain test functions, no helper class):

- `references/guidance.md` has the heading `### From init to the base branch` inside the section ``## `guidance.py` ``, and its first `bash` block has, in this order, `git fetch`, `git switch`, `guidance.py" init`, `git add`, `git commit`, `git push` and `gh pr create`.
- Behaviour on a real repository: `GitRepo.init_repo(tmp_path / "repo", origin=tmp_path / "origin.git")`; run `init` first, then change the tracked `README.md` and add an unrelated untracked file. Take the `git ` lines of the block, replace `<base>` with `main` and `<workflowDir>` with `docs/workflow`, split them with `shlex.split` and run them in order with `GitRepo.git`. Then `git diff --name-only origin/main HEAD` lists exactly the five guidance files, the bare origin has the branch `docs/guidance-files`, and the `README.md` change and the unrelated file are still uncommitted. No `gh` call is run.
- The section text says not to run it in a ticket worktree and names `/ticket-init`.
- The `**Guidance**` paragraph of `SKILL.md` section 3 and the README section `### Project guidance` both name `guidance.py init` and `From init to the base branch`; the README links to the anchor `guidance.md#from-init-to-the-base-branch`.

Then change the texts.

`skills/ticket/references/guidance.md`, section ``## `guidance.py` ``: extend the `init` paragraph (after "holds no rules") with one sentence: when it created a file, it also prints the next step on stderr. Directly after that paragraph, before `## How the orchestrator uses it`, add:

````markdown
### From init to the base branch

The files `init` creates are ordinary uncommitted files of the checkout it ran
in. A ticket reads the copy in its own worktree, which starts from the base
branch, so guidance counts only once it is on the base branch. Bring it there
on a branch of its own, outside a ticket run. In the main checkout, with
`<base>` the base branch (`baseBranch`, by default the default branch of
`origin`):

```bash
git fetch origin <base>
git switch --no-track -c docs/guidance-files origin/<base>
bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/guidance.py" init
git add -- <workflowDir>/guidance
git commit -m "docs: add the guidance files of the stage agents" -- <workflowDir>/guidance
git push -u origin docs/guidance-files
gh pr create --base <base> --fill
```
````

Follow the block with short text that says:

- When `init` already ran, the new files move to the branch with `git switch`, and running `init` again changes nothing. Other uncommitted changes stay uncommitted.
- Rules can be written before the commit (origin `(manual)`); run `check` first. Files without rules may be merged too and filled later by hand or by a retrospective.
- `git switch -` returns to the earlier branch. Tickets started after the merge use the files; a running ticket does not.
- Do not do this in a ticket worktree: there a change in `guidance/` is a critical review finding ([below](#stage-agents-never-write-guidance)).
- A later change by hand takes the same way, without `init`.
- To have the first rules proposed from the repository instead of writing them, use `/ticket-init`, which opens its own PR ([below](#the-bootstrap-writes-guidance)).

In the section "Stage agents never write guidance", last paragraph, change "Change guidance by hand on the base branch, outside a ticket run" to "Change guidance by hand outside a ticket run, on a branch of its own ([From init to the base branch](#from-init-to-the-base-branch))". Keep the rest of that paragraph and the fence command as they are (`tests/test_workflow_dir_fence.py` checks the section).

`skills/ticket/SKILL.md`, section 3 step 6, the `**Guidance**` paragraph: append, on the same line, "Files that exist only in the main checkout, for example fresh from `guidance.py init`, are not in `<wt>` and do not count in this run; the developer brings them to the base branch with a PR of their own (`references/guidance.md`, From init to the base branch), and this run never copies or commits them." Keep the existing sentences and section 3b unchanged.

`README.md`, `### Project guidance`, directly after the code block with `init` and `check`: "The files count only once they are on the base branch, because each ticket reads the copy in its own worktree. After `guidance.py init`, commit them on a branch of their own and open a PR: [From init to the base branch](skills/ticket/references/guidance.md#from-init-to-the-base-branch)."

Do not change any version or `docs/workflow/dogfood-1.md` (the record of the AD-2 run).

Files:
- `plugins/gated-dev-simple-workflow/tests/test_guidance_init_docs.py` (new)
- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`
- `plugins/gated-dev-simple-workflow/README.md`

Check: the new tests fail before the text changes; afterwards `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` passes.

## Tasks

### Task T1: Name and document the step after `guidance.py init`

Steps: 1, 2

Read first:
- `plugins/gated-dev-simple-workflow/tests/gd_testkit/guidance_cli_runner.py`
- `plugins/gated-dev-simple-workflow/tests/gd_testkit/git_repo.py`
- `plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py` (pattern: commands taken from the docs and run on a real repository; existing assertions on the texts)

Provides: None

Tier: workhorse - two small steps with most of the wording given; the test that runs the documented git commands is left to the agent.

## Gated operations

None

The new test pushes only to a bare repository in pytest's temporary directory, from inside the test process, so an approval gate does not see it. The `git push` and `gh pr create` lines in the documentation are text for the developer; no step runs them.

## Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
- `uv run ruff check .`
- `claude plugin validate .`

## Risks

- **Documentation instead of automation.** The developer still runs the commands. The stderr line limits this: whoever runs `init` without reading the reference sees the next step. If the developer prefers `init --pr`, that is a larger change (push, `gh`, fallback without `gh`) and needs a new plan.
- **A reader of the output of `init`.** Stdout stays JSON lines only; the hint goes to stderr. No skill, agent or script in the plugin calls `init`.
- **The branch step in the main checkout.** `git switch` refuses, and changes nothing, when `origin/<base>` already has one of the untracked files or when uncommitted changes conflict. The planner tried the git commands in a scratch repository with an uncommitted change and an unrelated untracked file; only the guidance file was committed.
- **Texts checked by other tests.** `guidance.md`, `SKILL.md` and the README are covered by `test_agent_guidance.py`, `test_workflow_dir_fence.py`, `test_ticket_init_docs.py`, `test_ticket_init_triggers.py` and `test_run_sh.py`. The changes only add text, apart from one sentence, and the full plugin suite runs in step 2. No existing assertion is loosened.

## Dev tier

workhorse - 2 small steps in 1 task, wording largely fixed, low risk (one stderr line, documentation and tests), 6 files; one behaviour test is left open.

## Guidance applied

- G-plan-1
