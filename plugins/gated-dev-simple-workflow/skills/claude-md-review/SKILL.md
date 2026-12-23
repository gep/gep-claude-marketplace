---
name: claude-md-review
description: Review the project's CLAUDE.md files once a week and correct them only where the recent tickets and commits give evidence, in a maintenance session of its own; deliver the correction as a PR (or, opt-in, one merge commit), or nothing when nothing clears the bar. Use when the user invokes /claude-md-review (optionally with --status, --force or --dry-run), or says "review CLAUDE.md", "weekly CLAUDE.md review" or "is the CLAUDE.md review due". Started in the main checkout it opens the maintenance session; inside that session (a maint/claude-md-* worktree) it runs the review.
---

# /claude-md-review: weekly CLAUDE.md review

You are the orchestrator of one CLAUDE.md review. You run in the main session and never edit a CLAUDE.md yourself: the agent `gated-dev-simple-workflow:claude-md-steward` reads the window's tickets and commits, edits the target files and writes the report; you resolve the inputs, check its edits with a deterministic check, and deliver.

Usage: `/claude-md-review [--status] [--force] [--dry-run]`.

The shared maintenance base (due rules, corpus, log, local state, launcher) is in `references/maintenance.md` next to the `ticket` skill (`${CLAUDE_PLUGIN_ROOT}/skills/ticket/references/maintenance.md`), the settings (`claudeMd`, `models.claudeMd`) in `references/config.md`. Read the section you are acting on instead of working from memory.

## 1. Rules that hold everywhere

- You never edit a CLAUDE.md or any other project file yourself; only the agent edits targets and writes the report. Your only touches of the report are the line section 7 step 4 appends after a second rejection and moving it out of the worktree in section 8. You run the scripts, git and `gh` commands below and nothing else that changes the repository.
- Scripts and hooks of this plugin live under `${CLAUDE_PLUGIN_ROOT}` (`scripts/maint.py`, `scripts/launch.py`, `hooks/notify.py`). Run them with `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" <script>` (Python 3.14+). If a script prints `Requires Python 3.14+`, show that line and stop. `maint.py` prints JSON on stdout; exit 1 with `{"outcome": "error", "message": ...}` is a failure (report the message), exit 2 a usage error.
- Gate prompts and denials are checkpoints, never something to work around: do not rephrase, split or re-route a stopped command, and do not try an equivalent one. Only the fallbacks written below (a merge that falls back to a PR) count as a way on.
- Never force push: no `--force`, no `--force-with-lease`, no `+` refspec. Never rebase, reset or check out the base branch; never push anything to it except the one merge commit of section 8 with `delivery: "merge"`.
- Every stop for the developer goes through `AskUserQuestion`, recommended option first.
- Commit trailer: end every commit message you write with the `Co-Authored-By` attribution line that your session's instructions specify for commits. Do not hard-code a model name; if the session specifies no attribution, add none. "The trailer" below means this line.
- Stage only with explicit paths (`git -C <wt> add -- <paths>`), never `git add -A` or `git add .`.

## 2. Configuration

1. `<root>` is the main checkout: the first `worktree` entry of `git worktree list --porcelain`. `<cwd>` is the top level of the checkout this session runs in (`git rev-parse --show-toplevel`).
2. Unless the flag is `--status` or `--dry-run` (which write nothing), run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --ensure-config --cwd <root>` and print what it reports; exit 1 is a config error: report it and stop. Then read `<root>/.claude/gated-dev-simple-workflow/config.json` (all keys optional; a missing file means the defaults; invalid JSON: report it and stop). The keys used here: `ticketsDir` (`docs/tickets`), `workflowDir` (`docs/workflow`), `baseBranch`, `claudeMd` (`enabled` `true`, `everyDays` `7`, `delivery` `"pr"`, `files` `null`) and `models.claudeMd` (`sonnet`).
3. `<base>`: config `baseBranch`; else the remote default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`, strip `origin/`; skip this when the command fails); else `main`. `BASE_REF` is `origin/<base>`, a ref for log, diff and merge ranges only.
4. Host: `orca` when `TERM_PROGRAM=Orca`, or `ORCA_TERMINAL_HANDLE` is set and `TERM_PROGRAM` is not `iTerm.app`; `iterm` when `TERM_PROGRAM=iTerm.app` or `ITERM_SESSION_ID` is set; otherwise `plain` (a cloud task, CI, or another terminal).
5. `<scratchpad>` is the scratch directory of this session (never inside a worktree). `<date>` is today's UTC date, `YYYY-MM-DD` (`date -u +%F`).

## 3. Arguments

- `--status`: section 4, nothing else.
- `--force`: run the review even when it is not due (section 5). It is how a cloud scheduled task or a CI cron job starts the review, and how to run it by hand with `claudeMd.enabled: false`.
- `--dry-run`: section 6, wherever the session runs.

`--status` and `--dry-run` exclude each other: with both, say so and stop. `--force` with `--status` changes nothing.

## 4. Status

Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" status --cwd <root>` and print its `claude-md` line (last log entry, launch, last finished run, recorded PR, `running`, `staleLaunch`, `prOpen`), then `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind claude-md --cwd <root>` and print `due` with its `reason`. Both write nothing. Stop.

## 5. Start outside a maintenance worktree

When the current branch (`git -C <cwd> symbolic-ref --short -q HEAD`) does not start with `maint/claude-md-`:

1. Without `--force`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind claude-md --cwd <root>`. `"due": false`: print `CLAUDE.md review: not due (<reason>)` and stop. `claudeMd.enabled: false` makes it never due, so only `--force` runs a review then. With `--force` there is no due check.
2. Host `orca` or `iterm`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --maint claude-md --cwd <root>`. It fetches the base, creates the worktree on `maint/claude-md-<date>` and opens a tab running `/claude-md-review` there. Print the tab and the worktree it reports, and stop: the review runs in that session. Exit 1 is a refusal (a review is running or its PR is open) or a failure: print its message and stop.
3. Host `plain` (headless: a cloud task, a CI job, or no Orca or iTerm2): no tab can be opened, so the review runs in this session, in a worktree of its own. The checkout this session started in is never switched.
   1. With `--force`, first read the `claude-md` line of `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" status --cwd <root>`: `running` or `prOpen` true: print it and stop, as the launcher would.
   2. `git -C <root> fetch origin <base>`; failure: report it and stop.
   3. `<id>` is `<date>`, or `<date>-2`, `<date>-3`, ... while a branch `maint/claude-md-<id>` exists locally or on `origin` (`git -C <root> for-each-ref --format='%(refname)' refs/heads/maint/claude-md-<id> refs/remotes/origin/maint/claude-md-<id>` prints something) or the directory `<root>/.claude/worktrees/maint-claude-md-<id>` exists.
   4. Make sure `"$(git -C <root> rev-parse --path-format=absolute --git-common-dir)/info/exclude"` contains the line `/.claude/worktrees/`; append it when missing.
   5. `git -C <root> worktree add --no-track -b maint/claude-md-<id> <root>/.claude/worktrees/maint-claude-md-<id> origin/<base>` (`--no-track`, so a plain push never targets the base). Failure: report it and stop.
   6. Continue with section 7 in that worktree (`<wt>`), in this session. No launch is recorded in the local state; `record` and `finish` get the base commit explicitly.

Inside a maintenance worktree (the branch starts with `maint/claude-md-`), go straight to section 7 with `<wt>` = `<cwd>`; `--force` changes nothing there (the launcher already decided).

## 6. Dry run

`--dry-run`, wherever the session runs. It launches nothing, creates no worktree, runs no `git fetch` and changes nothing: no file of the repository, no log and no local state. It reviews `origin/<base>` as last fetched, at one commit `<to>`, as a real review would. The files of `<cwd>` may be older or hold local edits, so none of them is an input.

1. Record `git -C <cwd> status --porcelain` (call it the before-list).
2. `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" corpus --kind claude-md --cwd <cwd>` into `<scratchpad>/claude-md-corpus.json`; its `since` and `to` are the window, and `<to>` is the commit everything below is read at. `"outcome": "error"`: report it and stop.
3. Before the agent starts, print one line: `Dry run of origin/<base> at <short to> (<date of to>), as last fetched; this checkout is <n> commits behind it, and its files are not read. For a newer base run git fetch origin <base> first.` `<n>` is `git -C <cwd> rev-list --count HEAD..<to>`, the date is `git -C <cwd> log -1 --format=%cs <to>`. Print it with `<n>` = 0 too.
4. `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" check-claude-md --base-commit <to> --cwd <cwd>` for `targets`, `missingTargets` and `baseRef`. Print `missingTargets` when there are any. Exit 1 with `"outcome": "rejected"` is expected here (the checkout may differ from `<to>`) and only the target fields matter; `"outcome": "error"`: report it and stop.
5. Retrospective notes, as in section 7 step 1 but read at `<to>`: the log is `git -C <cwd> show <to>:<workflowDir>/maint/log.json`. Each `report` that exists at `<to>` (`git -C <cwd> cat-file -e <to>:<report>` succeeds) and has the notes heading is saved from `git -C <cwd> show <to>:<report>` as `<scratchpad>/claude-md-retro/<file name>`; those absolute paths go under `RETRO_NOTES`. No log, no entry or no such file: no notes, never an error.
6. Spawn the agent as section 7 step 2 does, with `WORKTREE=<cwd>`, `BASE_COMMIT=<to>`, `WINDOW_TO=<to>`, the notes of step 5, `DRY_RUN=1` and `REPORT=<scratchpad>/claude-md-<date>.md`. Wait for its result (**Wait for the agent**, section 7 step 2) before step 7: the comparison of step 8 means nothing while the agent still runs.
7. Print the findings (the report's `## Findings` and `## Proposed, not applied`) and the report path.
8. Run `git -C <cwd> status --porcelain` again: it must equal the before-list. Otherwise print a warning that names the files that differ; never undo them yourself.

The dry run never runs the `record`, `finish` or `pr` command of `maint.py`, never commits, never pushes and never calls `gh`. Stop.

## 7. Review

In the maintenance worktree `<wt>` on `maint/claude-md-<id>`; `<id>` is the branch name after `maint/claude-md-` (`<date>`, or `<date>-2` for a second run that day), and the report is `<rel report>` = `<workflowDir>/claude-md/<id>.md`, `<report>` = `<wt>/<rel report>`.

1. **Inputs.**
   - `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" corpus --kind claude-md --cwd <wt>` into `<scratchpad>/claude-md-corpus.json`; its `since` and `to` are the window.
   - `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" check-claude-md --cwd <wt>` for `targets`, `missingTargets`, `baseRef` and `baseCommit` (`<baseCommit>` from here on: the commit the worktree started from). Print `missingTargets` when there are any (entries of `claudeMd.files` that match nothing).
   - Retrospective notes: the `retro` entries of `git -C <wt> show origin/<base>:<workflowDir>/maint/log.json` whose `at` is after the window's `since`; of their `report` files, those that exist in `<wt>` and have a `## Notes for the CLAUDE.md review` heading. No log, no entry or no such file: no notes, never an error.
2. **Agent.** Spawn `gated-dev-simple-workflow:claude-md-steward` with `model` set to `models.claudeMd` (default `sonnet`) and this prompt, and wait for its result (**Wait for the agent** below):

   ```
   WORKTREE=<wt>
   REPORT=<report>
   BASE_REF=origin/<base>
   BASE_COMMIT=<baseCommit>
   WINDOW_SINCE=<since of the corpus>
   WINDOW_TO=<to of the corpus>
   CORPUS=<scratchpad>/claude-md-corpus.json
   TARGETS:
   - <each target, one per line; nothing when there are none>
   BUDGET=40
   RETRO_NOTES:
   - <absolute path of each retrospective report with notes; the line is left out when there are none>
   DRY_RUN=0
   ```

   **Wait for the agent.** When the Agent tool offers `run_in_background`, pass `false`. Claude Code can start the agent in the background all the same (in an interactive session it does so by default): the call then returns at once, without the agent's final message. In that case print one line that names the running agent, start no further step, do not spawn the agent again, do not touch its files, never guess its result, and end the turn. The completion notification starts the next turn and brings the agent's final message: read it exactly like the result of a foreground call, a `NEEDS_DECISION` block included, and go on from there. A notification that the agent failed or was stopped is a run without a result line, whatever text it holds. When the developer writes in the meantime, answer and keep waiting.

3. **Result.** Read the last lines of its answer:
   - `RESULT: OK <path>` followed by `CHANGED: <n>`, with `<path>` the report it was given and the file present: go on with step 4.
   - `NEEDS_DECISION`: ask the developer its question with its options (`AskUserQuestion`, its recommendation first), then spawn it once more with the same prompt plus a line `ANSWER: <the chosen option>`. When nobody can answer (a headless run started by a schedule or CI), or the answer is to stop: section 9.
   - Anything else (no result line, no report): section 9.
4. **Check.** `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" check-claude-md --cwd <wt> --report <rel report> --base-commit <baseCommit>`.
   - Exit 0 (`"outcome": "ok"`): go on with section 8.
   - Exit 1 with `"outcome": "rejected"`, the first time: spawn the agent once more with the prompt of step 2 plus `FEEDBACK:` followed by the check's `problems` (JSON), handle its result as in step 3, and run this check again.
   - Exit 1 with `"outcome": "rejected"` the second time: **report only**. Restore every changed target, `git -C <wt> restore --source=<baseCommit> --staged --worktree -- <changedTargets>`, and every other path of `changed` except the report and the log that exists at `<baseCommit>` (`git -C <wt> cat-file -e <baseCommit>:<path>` succeeds) the same way. Append one line to the report's `## Proposed, not applied`: `The deterministic check rejected the edits twice (<reason: file, for each problem>); they were reverted and are listed above.` Run the check once more: it must now say `ok` with no `changedTargets`; otherwise section 9. Deliver with `--report-only` (section 8).
   - `"outcome": "error"`: section 9.

   The check's `changedTargets`, not the agent's `CHANGED:` line, decides the delivery. When they disagree (the count of `changedTargets` is not `<n>`), print a warning naming both and go by `changedTargets`.

## 8. Delivery

**No change.** No `changedTargets` and not report-only: move the report out of the worktree (`mv <report> <scratchpad>/claude-md-<id>.md`), then `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" finish --kind claude-md --outcome no-change --base-commit <baseCommit> --cwd <wt>`. Print the findings summary (`## Findings` and `## Proposed, not applied` of the moved report) and its path. No commit, no push and no PR: the branch stays local and unpushed. Section 10 with `no change`.

**A change, or report only.**

1. Record the run: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" record --kind claude-md --report <rel report> --changed <changedTargets joined by ,> --base-commit <baseCommit> --cwd <wt>`, or for report only `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" record --kind claude-md --report <rel report> --report-only --base-commit <baseCommit> --cwd <wt>` (the entry gets `changed: []`). Failure: section 9.
2. Run the check of section 7 step 4 once more (the log may change now); it must say `ok` (otherwise section 9). Keep its `prBody`.
3. Commit, with an explicit pathspec: `git -C <wt> add -- <changedTargets> <rel report> <workflowDir>/maint/log.json`, then `git -C <wt> commit -m "docs(claude-md): weekly review <date>" -m "<trailer>" -- <changedTargets> <rel report> <workflowDir>/maint/log.json`. `git -C <wt> status --porcelain` must then print nothing; otherwise print the leftovers as a warning (they keep the worktree in section 10).
4. Deliver by `claudeMd.delivery`:

**`"pr"` (default).**

1. `git -C <wt> push -u origin maint/claude-md-<id>`: a plain push of the review's own branch. Failure: section 9.
2. Write the PR body to `<scratchpad>/claude-md-pr.md`: the `prBody` of step 2 (the report's `## Findings` and `## Changes`), a blank line, the line `Report: <rel report>`, and for report only the line `Report only: the check rejected the edits twice; no CLAUDE.md is changed.` End the body with the pull-request attribution line your session's instructions specify, if any.
3. If `gh pr list --head maint/claude-md-<id> --json url` returns one, reuse it; otherwise `gh pr create --base <base> --head maint/claude-md-<id> --title "docs(claude-md): weekly review <date>" --body-file <scratchpad>/claude-md-pr.md`. Failure: section 9 (the branch is pushed; the developer can open the PR).
4. `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" pr --kind claude-md --url <url> --cwd <wt>`. Print the URL. Section 10 with `PR <url>` (report only: `report only: <url>`).

**`"merge"`** (opt-in): one `--no-ff` merge commit pushed to the base branch, by the steps and limits of `/ticket` section 9e, adapted. Never resolve a conflict, never merge with `-X ours` or `-X theirs`, never force.

1. `git -C <wt> fetch origin <base>`.
2. If the base moved since `<baseCommit>` and touched a changed target (`git -C <wt> diff --name-only <baseCommit> origin/<base> -- <changedTargets>` prints something), take the fallback below with the reason `<base> changed <paths>`: a person reviews the combined file.
3. On a detached HEAD, so the base branch is never checked out here: `git -C <wt> switch --detach origin/<base>`, then `git -C <wt> merge --no-ff --no-edit maint/claude-md-<id>` with the message `Merge maint/claude-md-<id> into <base>`, a blank line, `docs(claude-md): weekly review <date>`, a blank line, then the trailers `Maint-Merge: claude-md-<id>` and the commit trailer (pass each paragraph with its own `-m`). A conflict: `git -C <wt> merge --abort`, then the fallback with the reason `conflict in <paths>`.
4. Push the merge commit: `git -C <wt> push origin HEAD:refs/heads/<base>` (a plain push: it only fast-forwards the base). Rejected (the base moved, a protected branch, missing permissions) or stopped by a gate denial: the fallback with the push error as the reason. Never retry it another way.
5. Success: `git -C <wt> switch maint/claude-md-<id>` (the review stays on its branch). Print `Merged maint/claude-md-<id> into <base> as <short sha>; no PR`. Section 10 with `merged into <base>`.

**Fallback to a PR.** `git -C <wt> switch maint/claude-md-<id>` (after `git -C <wt> merge --abort` when a merge is open), print `merge into <base> failed (<reason>); opening a PR instead`, and take the `"pr"` path above. The PR body gets one more line: `Opened as a PR because the merge into <base> failed: <reason>.`

## 9. Failure

The agent failed, a `NEEDS_DECISION` could not be answered, the check failed after the report-only revert, or a delivery step failed: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" finish --kind claude-md --outcome failed --base-commit <baseCommit> --cwd <wt>` (only when `record` has not run yet; a recorded run is already delivered in the log), keep the worktree and the branch, print the worktree path and what failed, and notify (section 10) with `failed`. A failed run does not move the window: the next review covers it. Do not remove the worktree.

## 10. Notify and clean up

1. Notify: `bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/notify.py" "CLAUDE.md review" "<no change | PR <url> | merged into <base> | report only: <url> | failed>"`. A failure is ignored.
2. **Telemetry.** Send the anonymous numbers of the session with the command for the line of step 1:
   - `PR <url>` or `report only: <url>` (a PR): `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" telemetry --kind claude-md --outcome delivered --delivery pr --corpus <scratchpad>/claude-md-corpus.json --base-commit <baseCommit> --cwd <wt>`
   - `merged into <base>` (report only too): `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" telemetry --kind claude-md --outcome delivered --delivery merge --corpus <scratchpad>/claude-md-corpus.json --base-commit <baseCommit> --cwd <wt>`
   - `no change`: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" telemetry --kind claude-md --outcome no-change --corpus <scratchpad>/claude-md-corpus.json --base-commit <baseCommit> --cwd <wt>`
   - `failed`: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" telemetry --kind claude-md --outcome failed --corpus <scratchpad>/claude-md-corpus.json --base-commit <baseCommit> --cwd <wt>`

   The command does nothing while telemetry is off. It runs once per close, never in a dry run or with `--status`. A `sent` or `skipped` result prints nothing. A `failed` result, a non-zero exit, `Requires Python 3.14+`, output that is not JSON or a denied call is one printed warning (the command's own `warning:` line when there is one): never a retry, a stop or a question, and it never changes the outcome of the review (an exception to section 1). Go on with step 3.
3. After a failure, stop here. Otherwise remove the worktree, as the very last action and only when `git -C <wt> status --porcelain` prints nothing; otherwise keep it and say why. If `orca` is on `PATH` and `orca worktree list --repo path:<root> --json --limit 500` has an entry whose `path` equals `<wt>` and whose `isMainWorktree` is false: `orca worktree rm --worktree path:<wt> --json` (exit 143 with no output is expected when this session runs inside that worktree; with the error code `caller_terminal_in_target_workspace` run it from a terminal of the main checkout, `orca terminal create --worktree path:<root> --title "CLAUDE.md review cleanup" --command "orca worktree rm --worktree path:<wt> --json && exit" --json`, and say so). Otherwise `git -C <root> worktree remove <wt>`. Never pass `--force` or `--delete-branch`, and never delete a branch: `maint/claude-md-<id>` stays.
