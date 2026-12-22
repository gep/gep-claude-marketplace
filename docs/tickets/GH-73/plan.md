# Plan: GH-73

The review fence shrinks from all of `<workflowDir>` to four directories in it: `guidance/`, `maint/`, `retro/` and `claude-md/`. These hold the guidance files and the outputs of the maintenance sessions. Any other path under `<workflowDir>`, such as `docs/workflow/dogfood-1.md`, is reviewed like any other changed file. This is the first of the two outcomes the ticket allows under "Expected".

The fence exists only as Markdown instructions (agent, skill, references). No script implements it, so no script changes.

## Acceptance criteria

- AC1: A branch whose only change under `<workflowDir>` is a file outside the four fenced directories (for example `docs/workflow/dogfood-1.md`) gets no `WORKFLOW_DIR=` line in the reviewer prompt and no fence finding, so no H5 accept is needed.
- AC2: A path added, changed, deleted or moved out of `<workflowDir>/guidance/`, `maint/`, `retro/` or `claude-md/` still gives the reviewer `WORKFLOW_DIR=` and is a `## Critical` finding.
- AC3: When a branch changes both a fenced path and another path under `<workflowDir>`, only the fenced path is a fence finding; the other is reviewed normally.
- AC4: The scope check after the spec, design, plan and review stages is unchanged: any path outside the ticket directory, all of `<workflowDir>` included, still fails the stage.
- AC5: `agents/ticket-reviewer.md`, `skills/ticket/SKILL.md`, `references/guidance.md`, `references/pipeline-spec.md`, `references/config.md` and the plugin README describe the same fence, and `guidance.md` says where a ticket's own report may go.

## Mode

keep

## Steps

Paths below are relative to `plugins/gated-dev-simple-workflow/` unless they start with `plugins/`. Keep each file's line style: `SKILL.md` and the agent file use one long line per paragraph; `guidance.md`, `pipeline-spec.md` and `README.md` wrap at about 80 columns.

### Step 1: Narrow the fence in the reviewer agent and the orchestrator skill

Test first. Create `tests/test_workflow_dir_fence.py` with plain test functions and no helper class. Take the directory names from code where a constant exists:

```python
FENCED = (GuidanceRoles.DIRECTORY, MaintLog.RELATIVE_PATH.split("/")[0], "retro", "claude-md")
```

Tests to write:

- `SKILL.md` section 8 and the task section of `agents/ticket-reviewer.md` each contain the fence command, with exactly the `FENCED` directories as pathspecs. Extract the pathspecs with a regex and compare them as a set.
- Neither file still has the old rule (`every changed path under `<dir>` is a`) or the old pathspec that ends in a bare `-- <workflowDir>`.
- The reviewer's rule says that other paths under `<dir>` are reviewed like any other file.
- Behaviour, on a real repository (`GitRepo.init_repo`, `GitRepo.git` from `gd_testkit.git_repo`): commit one file per fenced directory on `main`, branch off, then run `git diff --name-only --no-renames main...HEAD -- <pathspecs>` with the pathspecs extracted from `SKILL.md` and `<workflowDir>` replaced by `docs/workflow`. Cases:
  - only `docs/workflow/dogfood-1.md` added: prints nothing;
  - a file changed in each fenced directory (parametrized): prints that path;
  - `docs/workflow/guidance/dev.md` moved to `docs/workflow/dev.md`: prints the old path;
  - a report and a guidance file changed together: prints only the guidance file;
  - `docs/workflow/retro-notes.md` added: prints nothing (a name that only starts like a fenced directory).

Then change the texts.

`agents/ticket-reviewer.md`:

- Contract line: "- `WORKFLOW_DIR=<dir>` (optional): the project's workflow directory, repo-relative; set only when the branch changes files in one of its fenced directories (`guidance/`, `maint/`, `retro/`, `claude-md/`)."
- Check bullet: "- with `WORKFLOW_DIR=<dir>`: every path printed by `git -C <WORKTREE> diff --name-only --no-renames <BASE_BRANCH>...HEAD -- <dir>/guidance <dir>/maint <dir>/retro <dir>/claude-md` is a `## Critical` finding; stage agents never write the project guidance or the outputs of the maintenance sessions. Any other changed path under `<dir>`, for example a report the ticket asks for, is reviewed like any other file."

`skills/ticket/SKILL.md`:

- Section 8, first paragraph: replace the guidance check with "Next to it, the workflow directory check: run `git -C <wt> diff --name-only --no-renames <BASE_REF>...HEAD -- <workflowDir>/guidance <workflowDir>/maint <workflowDir>/retro <workflowDir>/claude-md` (the fenced directories: the project guidance and the outputs of the maintenance sessions). Any output adds the line `WORKFLOW_DIR=<workflowDir>` (repo-relative) to the reviewer prompt (section 4), and the reviewer names each of these paths as a critical finding; no output, no line. Any other path under `<workflowDir>`, for example a report the ticket asks for, is reviewed like any other file."
- Section 4, prompt template line `WORKFLOW_DIR=<workflowDir>`: the note becomes "(ticket-reviewer only, when the branch changes files in its fenced directories, section 8)".
- Section 4, "Scope check", second paragraph: keep the rule that a change under `<workflowDir>` fails the stage. Change only the parenthesis to "(a dev change in one of the fenced directories of section 8 is a reviewer finding wherever a review runs)".
- Section 9b step 7 refers to "the `WORKFLOW_DIR` check of section 8". Leave it as it is; it picks up the new rule.

Do not loosen any existing assertion in `tests/test_agent_guidance.py`; they should pass unchanged.

Files:
- `plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py` (new)
- `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`

Check: the new tests fail before the text changes and pass after them: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_design_skill.py`.

### Step 2: Bring the references and the README in line

Test first. In `tests/test_workflow_dir_fence.py` add a test that the section `## Stage agents never write guidance` of `references/guidance.md` has the same fence command with exactly the `FENCED` directories and mentions a report the ticket asks for. Add a parametrized test that these passages name all four directories: the `workflowDir` row of `references/config.md`, the `WORKFLOW_DIR` paragraph of `references/pipeline-spec.md`, the README section `### Project guidance`, and the README bullet `**Stage agents never write there.**`.

Then change the texts:

- `skills/ticket/references/guidance.md`, section "Stage agents never write guidance":
  - Third bullet: the new command, and "the reviewer names every path it prints as a `## Critical` finding (SKILL.md section 8)".
  - After the bullets, a short paragraph: the fence covers `guidance/` and the outputs of the maintenance sessions (`maint/`, `retro/`, `claude-md/`). A report that is a ticket's deliverable may go anywhere else, also directly under `<workflowDir>` (for example `docs/workflow/<name>.md`); it is reviewed like any other file and needs no H5 accept.
  - Last paragraph ("Change guidance by hand on the base branch..."): keep it.
- `skills/ticket/references/pipeline-spec.md`, the "Project guidance" paragraph: the reviewer prompt carries `WORKFLOW_DIR=<workflowDir>` when the branch changes files in its `guidance/`, `maint/`, `retro/` or `claude-md/` directory, and the reviewer names each such path as a critical finding. Leave the "Read-only stages" paragraph alone (AC4).
- `skills/ticket/references/config.md`, the `workflowDir` row: replace "Stage agents never change it." with "The maintenance sessions write `maint/`, `retro/` and `claude-md/` there. Stage agents never change these three or `guidance/`; any other file there, such as a report a ticket asks for, is an ordinary path." Keep the start of the row (`test_config_reference_has_the_workflow_dir_row` checks it).
- `README.md`:
  - `### Project guidance`: replace "a changed path under `workflowDir` fails the scope check or, in the branch, is a critical review finding" with text that says: in a read-only stage any changed path under `workflowDir` fails the scope check; in the branch, a changed path in its `guidance/`, `maint/`, `retro/` or `claude-md/` directory is a critical review finding; any other file there, such as a report the ticket asks for, is reviewed normally.
  - Design history, bullet "Stage agents never write there.": edit it in place, no new heading. The orchestrator passes `WORKFLOW_DIR=` only when the branch changes `guidance/`, `maint/`, `retro/` or `claude-md/`, and the reviewer names each such path as a critical finding. Add one sentence: at first the fence was the whole directory, so a report a ticket had to write there could pass only through an H5 accept.

Do not change any version, and do not edit `docs/workflow/dogfood-1.md`: it is the record of the AD-2 run.

Files:
- `plugins/gated-dev-simple-workflow/tests/test_workflow_dir_fence.py`
- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/references/config.md`
- `plugins/gated-dev-simple-workflow/README.md`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` passes, and `grep -rn "WORKFLOW_DIR" plugins/gated-dev-simple-workflow --include='*.md'` shows no text that still fences the whole directory.

## Tasks

### Task T1: Narrow the review fence and its documentation

Steps: 1, 2

Read first:
- `plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py` (section helpers and existing assertions)
- `plugins/gated-dev-simple-workflow/tests/gd_testkit/git_repo.py`
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_roles.py` (`GuidanceRoles.DIRECTORY`)
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_log.py` (`MaintLog.RELATIVE_PATH`)

Provides: None

Tier: workhorse - two small steps with the wording given, but they relax a review check that several documents must state the same way, and the git behaviour test is left to the agent.

## Gated operations

None

## Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
- `uv run ruff check .`
- `claude plugin validate .`

## Risks

- **The fence becomes too loose.** A stage agent could move guidance out of its directory and hide the change in a rename. `--no-renames` lists the old path, and a test covers it. The scope check of the read-only stages stays as wide as before.
- **A new maintenance output directory is not fenced.** The list is written out in the documents. The test takes `guidance` and `maint` from code constants; `retro` and `claude-md` have no constant, so a future maintenance kind has to extend the list by hand.
- **The documents drift apart.** The tests compare the directories in all six files with one list.
- **A ticket report inside `retro/`, `claude-md/` or `maint/`** is still critical. This is intended, and `guidance.md` names the places that are free.
- **Merge conflicts.** The open branches of GH-66 and GH-71 add bullets to the same check list in `agents/ticket-reviewer.md`, and GH-66 also edits `SKILL.md` section 8. The conflicts are textual: keep both sides.
- **PR title.** Use the `fix` type, so the release workflow makes it a patch release.

## Guidance applied

- G-plan-1
