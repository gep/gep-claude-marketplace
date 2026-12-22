# Plan: GH-76, the CLAUDE.md dry run reads the base ref

Paths are repo-relative; `<plugin>` is `plugins/gated-dev-simple-workflow`.

Approach: of the two options the ticket allows, the dry run reads at the base ref. It pins one commit `<to>`, the corpus's `to`: the head of `origin/<base>` as last fetched. Targets, repository facts and retrospective notes are all read at `<to>`. It also prints one line before the agent starts, with that commit and how far the checkout is behind it. A warning alone would leave the wrong findings in the report.

Reading only the target text at the base ref is not enough. The steward checks "does this path exist" with `ls` and `git ls-files` in `WORKTREE`. A new CLAUDE.md compared with an old tree would give new false `Stale` findings.

No Python changes: `maint.py check-claude-md --base-commit <sha>` already resolves the targets in the tree of that commit.

## Acceptance criteria

- AC1: With `--dry-run`, the target list is resolved at `<to>`, not at the merge base of the checkout's `HEAD`.
- AC2: With `--dry-run`, the steward reads the targets, the ticket files and the repository facts behind its findings (does a path, script or manifest entry exist) at `<to>` through git objects, never from the files of the checkout. Line numbers in the report are those at `<to>`.
- AC3: Retrospective notes are also read at `<to>`, so a report missing from a stale checkout still counts.
- AC4: Before the agent starts, the dry run prints the commit it reviews, that this is the base as last fetched, and how many commits `<cwd>` is behind it.
- AC5: The dry run still runs no `git fetch`, creates no worktree and changes no repository file, log or local state. The real review (`DRY_RUN=0`) behaves as before.
- AC6: `maintenance.md`, the README and `docs/history.md` describe the new behaviour, and tests cover the skill text, the agent text and the target resolution from a stale checkout.

## Mode

keep

## Steps

### Step 1: The skill's dry run pins and passes the base commit

Tests first.

1. In `<plugin>/tests/test_maint_cli.py`, after `test_check_claude_md_compares_with_the_merge_base_when_the_base_moved`, add a test for a stale checkout. It passes without a code change and guards what the skill relies on:
   - `wt = claude_md_worktree(h)`; then in `h.repo.root` add `apps/web/CLAUDE.md`, commit it and push `main` (same `h.repo.git` calls as the neighbouring tests).
   - `check-claude-md --cwd <wt>` gives `targets == ["CLAUDE.md"]`.
   - `check-claude-md --base-commit <h.repo.head()> --cwd <wt>` gives `targets == ["CLAUDE.md", "apps/web/CLAUDE.md"]`, `baseCommit == h.repo.head()`, exit 1 and `outcome == "rejected"` (not `"error"`).
2. In `<plugin>/tests/test_claude_md_review_skill.py`, next to `test_dry_run_delivers_nothing`, add `test_dry_run_reads_everything_at_the_base_commit`. On `_section(_text(SKILL), "6. Dry run")` it asserts:
   - these are present: `check-claude-md --base-commit <to> --cwd <cwd>`, `BASE_COMMIT=<to>`, `WINDOW_TO=<to>`, `WORKTREE=<cwd>`, `rev-list --count HEAD..<to>`, `git -C <cwd> show <to>:<workflowDir>/maint/log.json`, `as last fetched`, "runs no `git fetch`";
   - `It works on `<cwd>` as it is` is absent;
   - the `rev-list --count` line comes before `Spawn the agent`.

Then rewrite section 6 of `<plugin>/skills/claude-md-review/SKILL.md`. Keep the heading `## 6. Dry run` and the closing paragraph ("The dry run never runs the `record`, ..."). Content:

- Intro: keep "launches nothing, creates no worktree, runs no `git fetch` and changes nothing: ...". Replace "It works on `<cwd>` as it is." with: "It reviews `origin/<base>` as last fetched, at one commit `<to>`, as a real review would. The files of `<cwd>` may be older or hold local edits, so none of them is an input."
- Step 1: the before-list, unchanged.
- Step 2: the `corpus` command, unchanged, plus: its `since` and `to` are the window, and `<to>` is the commit everything below is read at. `"outcome": "error"`: report it and stop.
- Step 3 (new): print one line before the agent starts: `Dry run of origin/<base> at <short to> (<date of to>), as last fetched; this checkout is <n> commits behind it, and its files are not read. For a newer base run git fetch origin <base> first.` `<n>` is `git -C <cwd> rev-list --count HEAD..<to>`, the date is `git -C <cwd> log -1 --format=%cs <to>`. Print it with `<n>` = 0 too.
- Step 4: `check-claude-md --base-commit <to> --cwd <cwd>` (through `run.sh` as today) for `targets`, `missingTargets` and `baseRef`. Print `missingTargets` when there are any. `"outcome": "rejected"` is expected (the checkout may differ from `<to>`) and only the target fields matter; `"outcome": "error"`: report it and stop.
- Step 5 (new): retrospective notes as in section 7 step 1, but read at `<to>`: the log is `git -C <cwd> show <to>:<workflowDir>/maint/log.json`. Each `report` that exists at `<to>` (`git -C <cwd> cat-file -e <to>:<report>` succeeds) and has the notes heading is saved from `git -C <cwd> show <to>:<report>` as `<scratchpad>/claude-md-retro/<file name>`; those absolute paths go under `RETRO_NOTES`. No log, entry or file: no notes, never an error.
- Step 6: spawn the agent as section 7 step 2 does, with `WORKTREE=<cwd>`, `BASE_COMMIT=<to>`, `WINDOW_TO=<to>`, the notes of step 5, `DRY_RUN=1` and `REPORT=<scratchpad>/claude-md-<date>.md`.
- Steps 7 and 8: the former steps 5 and 6, unchanged.

Do not change section 7. Avoid the word `telemetry`, `gh` in backticks, `launch.py` and `worktree add` in section 6: existing tests forbid them there.

Files: `<plugin>/tests/test_maint_cli.py`, `<plugin>/tests/test_claude_md_review_skill.py`, `<plugin>/skills/claude-md-review/SKILL.md`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_cli.py plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py` passes; the new skill test fails before the SKILL.md edit.

### Step 2: The steward reads git objects in a dry run

Test first, in `<plugin>/tests/test_claude_md_review_skill.py`: `test_agent_reads_the_base_commit_in_a_dry_run`. It asserts:

- the agent's `Inputs` section contains `### Dry run`;
- that subsection contains `git -C <WORKTREE> show <BASE_COMMIT>:<path>`, `git -C <WORKTREE> ls-tree -r --name-only <BASE_COMMIT>`, `git -C <WORKTREE> grep -n <pattern> <BASE_COMMIT>` and `never from the files in `WORKTREE``;
- the `BASE_COMMIT` line of the prompt contract mentions `DRY_RUN=1`.

Then edit `<plugin>/agents/claude-md-steward.md`:

- Prompt contract, `WORKTREE`: with `DRY_RUN=1` it is the checkout the skill runs in, used only as the repository for git commands; its files may be older than the base.
- Prompt contract, `BASE_COMMIT`: add that with `DRY_RUN=1` it equals `WINDOW_TO` and is the commit you read everything at (see "Dry run" under "Inputs").
- Working rules: add `git grep` to the list of read-only commands.
- End of `## Inputs`: add `### Dry run`. With `DRY_RUN=1` the checkout may be behind the base branch or hold local edits, so read every target, ticket file and repository fact at `BASE_COMMIT`, never from the files in `WORKTREE`. Give the three commands above for a file's text, for whether a path exists, and for a search. This replaces every read of `WORKTREE` files, `ls` and `git ls-files` named elsewhere in the agent file. Findings cite the line numbers at `BASE_COMMIT`. `REPORT`, `CORPUS` and the `RETRO_NOTES` files are read as given. In the report, `## Window` gets the sentence `Dry run: read at <BASE_COMMIT, short>; no file was changed.`
- "What to look for", **Stale**: after "does the path exist in `WORKTREE` (`ls`, `git ls-files`)" add "(with `DRY_RUN=1`: at `BASE_COMMIT`)".

`DRY_RUN=0` wording stays as it is. The five report headings and the final line do not change. `test_agent_never_commits_or_pushes` rejects any `git ... commit|push|add|restore|reset|switch|checkout` text in this file.

Files: `<plugin>/tests/test_claude_md_review_skill.py`, `<plugin>/agents/claude-md-steward.md`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py plugins/gated-dev-simple-workflow/tests/test_claude_md_limit_text.py` passes.

### Step 3: Documentation

Test first: in `test_maintenance_reference_documents_the_review` and `test_readme_documents_the_review` (same test file), also assert `as last fetched` in the review section.

- `<plugin>/skills/ticket/references/maintenance.md`, "The CLAUDE.md review", paragraph **Dry run**: it reviews `origin/<base>` as last fetched, reading targets, repository and retrospective notes at that commit through git objects, not from the checkout's files; it prints that commit and how many commits the checkout is behind; local edits and unpushed commits to a CLAUDE.md are not covered.
- `<plugin>/README.md`, "CLAUDE.md review", bullet **Looking first**: `--dry-run` reviews the base branch as last fetched (not the files of your checkout), writes the report to the scratchpad and changes no file.
- `<plugin>/docs/history.md`, "CLAUDE.md review", interpretation 7: keep the statement and add that since December 2026 it reads everything at `origin/<base>` as last fetched, because an old checkout gave findings the base branch had already fixed.

Keep `as last fetched` on one line in both files, because the tests match plain text. Do not touch any version, and add no new history heading.

Files: `<plugin>/tests/test_claude_md_review_skill.py`, `<plugin>/skills/ticket/references/maintenance.md`, `<plugin>/README.md`, `<plugin>/docs/history.md`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` passes.

## Tasks

### Task T1: Dry run at the base ref: skill, agent, docs

Steps: 1, 2, 3

Read first: `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md` (section 4, the sibling dry run that reads at `<to>`)

Provides: None

Tier: workhorse - three small steps, but the wording of two prompts decides the behaviour and must stay consistent between skill and agent

## Gated operations

None

## Verification

```bash
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
claude plugin validate .
```

Optional manual check, because no test runs the agent: in a checkout some commits behind `origin/main`, run `/claude-md-review --dry-run` with this branch's plugin. The line from step 1 appears before the agent starts, no finding is marked as already fixed on `origin/main`, and `git status --porcelain` is unchanged.

## Risks

- **The agent still reads a checkout file out of habit.** The rule has its own subsection that says it replaces the other reads, and the skill passes `BASE_COMMIT=<to>`. Tests check the text, not the behaviour; the manual check covers that.
- **`origin/<base>` itself can be old**, because the dry run does not fetch. That stays on purpose (it changes nothing); the printed line gives the commit, its date and the fetch command.
- **Local CLAUDE.md edits are no longer reviewed by a dry run.** This matches the real review, which starts from `origin/<base>`, and the docs say so.
- **The base ref moves while the dry run works.** Every read after the corpus uses the hash `<to>`, not `origin/<base>`.
- **Retrospective notes (AC3) are not named in the ticket.** They are included because they have the same cause: today the list comes from `origin/<base>` but the files from the checkout.

## Dev tier

workhorse - 3 steps in one task; the texts are outlined but prompt wording is left to the dev; low risk (Markdown and tests, no change to shipped Python); 7 files

## Guidance applied

- G-plan-1
