# Plan: AD-2 Prove the loop once: run the retrospective and the CLAUDE.md review on real tickets

This is a run-and-report ticket. The developer has already run the loop in their own sessions; the earlier runbook is done and is no longer part of this plan. The dev stage now only collects the evidence from `origin/main` and the developer's notes, writes `docs/workflow/dogfood-1.md` and drafts one issue per defect that is not filed yet. The orchestrator or the developer files those drafts, and a PR feedback round puts the issue numbers into the report.

Facts on `origin/main` (`d10ddcb`) when this plan was written. Step 1 checks them again and does not take them on trust:

- Run records: `docs/tickets/AD-3/run.json` (`25b52c9`), `docs/tickets/AD-7/run.json` (`2748a6b`), `docs/tickets/GH-65/run.json` (`b0de757`). All three are version 1 and ran on plugin 1.7.0.
- `docs/workflow/retro/retro-1.md` came in through PR #68 (`retro.autoApply: false`). Its window covered only AD-7 and AD-3, so retro-1 ran on 2 tickets, before GH-65 existed. Its one rule, **G-plan-1** in `docs/workflow/guidance/plan.md`, is already on `main`. AD-2 is the first ticket that runs with it (`state.json`: `guidanceFiles: ["plan.md"]`).
- `docs/workflow/maint/log.json` has one `retro` entry (`n: 1`, `baseCommit` `6e223ba`, tickets AD-7, AD-3) and one `claudeMd` entry (PR #60, report `docs/workflow/claude-md/2026-12-21.md`).
- The guidance files were scaffolded by PR #64.
- The retrospective dry run and the CLAUDE.md dry run ran in the main checkout on plugin 1.9.0. Their outputs are in `docs/tickets/AD-2/notes/` (`retro-dry-run.md`, `retro-dry-run.diff`, `claude-md-dry-run.md`), next to `notes/sessions.md`. That file has one section per session and a list of defect candidates.
- `maint.py due --kind retro` prints `since` `6e223ba…` and `tickets: 1` (GH-65).

This ticket bumps no version. Since GH-65, CLAUDE.md `## Versions (binding)` forbids changing a version by hand in a PR; the release workflow sets versions after the merge. Defects get issues. They are not fixed in this ticket.

## Acceptance criteria

- AC1: At least 3 `docs/tickets/<KEY>/run.json` files of tickets other than AD-2 are on `origin/main` (now AD-3, AD-7, GH-65). Check: `git log origin/main --diff-filter=A --name-only --format= -- 'docs/tickets/*/run.json'` lists at least 3 keys that are not AD-2.
- AC2: `docs/workflow/retro/retro-1.md` is on `origin/main`, delivered through a PR (#68) because the run used `retro.autoApply: false`.
- AC3: `docs/workflow/maint/log.json` on `origin/main` has exactly one `retro` entry (`n: 1`). `maint.py due --kind retro` reports `since` equal to that entry's `baseCommit` and counts only the `run.json` files added after it (GH-65).
- AC4: `docs/workflow/dogfood-1.md` exists and covers each of these:
  - what every session produced, with its time and number of stops;
  - every rule proposed (dry run and real run), each judged `useful`, `obvious` or `wrong` with a reason;
  - every failure or confusing step;
  - whether two tickets of evidence was too strict or too loose for a small window, and that retro-1 itself saw only two tickets;
  - proposals for the evidence rule or the limits (proposals only);
  - one explicit statement: "Does the retrospective produce rules a developer would have written by hand? Yes|No", with at least two rule examples.
- AC5: Every defect in the report's `## Defects` table has a GitHub issue number (`#N`) by the time the PR merges.
- AC6: The run used `/claude-md-review --force --dry-run` and one real CLAUDE.md review (PR #60), and the report covers both.
- AC7: Public repo hygiene holds. The branch adds no private project name, no foreign ticket key, no cloud or database id, no named MCP server and no machine-local absolute path. It changes only `docs/workflow/dogfood-1.md` and files under `docs/tickets/AD-2/`, and no version.

## Mode

keep

## Steps

### Step 1: Check the loop ran and collect the evidence

The developer has finished the loop. The dev agent never reruns any of it: no `/ticket`, `/ticket-retro`, `/claude-md-review`, `guidance.py init`, merges or config changes.

1. Run `git fetch origin main`. It only updates the remote-tracking ref. Never check out, merge or push `main`.
2. Collect the facts with read-only commands, every one run with `cd <WORKTREE> &&`. Let `S=plugins/gated-dev-simple-workflow/scripts`.
   - The run records that were added, with their keys and commits: `git log origin/main --diff-filter=A --format='%h %cI' --name-only -- 'docs/tickets/*/run.json'`.
   - The content of each record: `git show origin/main:docs/tickets/<KEY>/run.json`. Take `version`, `startedAt`, `completedAt`, `mode`, `devTier`, `tasks`, `reviewRounds`, `findings`, `decisions.count`, `warnings`, `prFeedbackRounds`, `guidance` and `pluginVersion`, and read every other key that is there.
   - The log: `git show origin/main:docs/workflow/maint/log.json`.
   - The retrospective report: `git show origin/main:docs/workflow/retro/retro-1.md`.
   - The guidance files and the commits that changed them: `git ls-tree --name-only origin/main docs/workflow/guidance/` and `git log origin/main --format='%h %s' -- docs/workflow/guidance/`. Also take the retrospective's diff on the guidance files: `git diff 6e223ba 8c64402 -- docs/workflow/guidance/`.
   - The CLAUDE.md review report: `git show origin/main:docs/workflow/claude-md/2026-12-21.md` (the path of the log's `claudeMd` entry).
   - The maintenance status: `bash $S/run.sh $S/maint.py status --cwd <WORKTREE>`.
   - The due checks: `bash $S/run.sh $S/maint.py due --kind retro --cwd <WORKTREE>` and `bash $S/run.sh $S/maint.py due --kind claude-md --cwd <WORKTREE>`.
   - The maintenance and ticket PRs: `gh pr view <N> --json number,title,state,url,createdAt,mergedAt` for #60, #61, #62, #64, #68, #69 (read-only).
   - This ticket's guidance: `guidanceCommit` and `guidanceFiles` from `docs/tickets/AD-2/state.json`.
3. Stop only if something is really missing. Today all of these hold; they fail only if `origin/main` changed under the ticket. Then write nothing and end with a `NEEDS_DECISION` block that names what is missing, with the options "wait and resume" and "write the report on partial evidence". Never make evidence up. Missing values inside the notes (for example `started: unknown`) are not a reason to stop. The report names them as unknown.
   - Fewer than 3 keys other than AD-2 in the run-record list (AC1).
   - No `retro-1.md` on `origin/main` (AC2).
   - `log.json` does not have exactly one `retro` entry (AC3).
   - One of `notes/sessions.md`, `notes/retro-dry-run.md`, `notes/retro-dry-run.diff`, `notes/claude-md-dry-run.md` is missing.
4. Write `docs/tickets/AD-2/evidence.md` with exactly these sections. Copy facts as they are and add no judgement; judgement belongs in Step 2. Do not copy absolute machine-local paths (`/Users/<name>/…`, `/home/<name>/…`); write `<WORKTREE>` or a repo-relative path.
   - `## Base`: the `origin/main` commit that was read, and the date.
   - `## Run records`: one table row per ticket with the columns key, commit that added `run.json`, record version, startedAt, completedAt, duration, mode, devTier, tasks, review rounds, findings per round, decisions (stops), warnings, pluginVersion and PR.
   - `## Retrospective`: the log entry, the report path, PR #68 (created, merged), the window (AD-7 and AD-3 only; GH-65 was not yet complete), and every rule added, changed or removed (id, role file, full text, origin keys). Add one line: AD-2 ran its plan stage with G-plan-1 (`state.json` `guidanceFiles`).
   - `## Retrospective dry run`: what the dry run proposed (patterns P1 and P2, and the rule in `notes/retro-dry-run.diff`), from `notes/retro-dry-run.*`, and how it differs from the real run.
   - `## CLAUDE.md review`: the real run is PR #60 (log entry, its report's `## Findings` and `## Changes`); then the dry-run findings and proposals from `notes/claude-md-dry-run.md`, with its note that the main checkout was 46 commits behind `origin/main`.
   - `## Due check after retro-1`: the raw JSON lines of `due` and `status`, and whether `since` equals the retro entry's `baseCommit` and `tickets` counts only GH-65 (AC3).
   - `## Developer notes`: one line per session in `notes/sessions.md`, and its defect candidates as they are written.
5. Commit the evidence file and the developer's notes together, using explicit paths:
   - `git add -- docs/tickets/AD-2/evidence.md docs/tickets/AD-2/notes`
   - then `git commit` with those paths.

Files:
- `docs/tickets/AD-2/evidence.md` (new)
- `docs/tickets/AD-2/notes/sessions.md`, `docs/tickets/AD-2/notes/retro-dry-run.md`, `docs/tickets/AD-2/notes/retro-dry-run.diff`, `docs/tickets/AD-2/notes/claude-md-dry-run.md` (written by the developer, committed here unchanged)

Check:
- `grep -c '^## ' docs/tickets/AD-2/evidence.md` prints `7`.
- The `## Run records` table has at least 3 rows that are not AD-2 (AD-3, AD-7, GH-65).
- `## Due check after retro-1` says whether AC3 holds.
- `grep -nE '/(Users|home)/[A-Za-z0-9_]' docs/tickets/AD-2/evidence.md` prints nothing.

### Step 2: Write the dogfood report

Write `docs/workflow/dogfood-1.md` from `evidence.md`, the developer's notes and the stage files of the corpus tickets. Read the stage files with `git show origin/main:docs/tickets/<KEY>/<file>`. Keep the path `docs/workflow/dogfood-1.md`. The developer decided it, knowing that the review will raise a `WORKFLOW_DIR` critical finding, which is accepted at H5.

The report has this layout. A section that has nothing in it says `_None._`.

- `# Dogfood 1: the retrospective and the CLAUDE.md review on real tickets`
- `## Verdict`: the first line is exactly `Does the retrospective produce rules a developer would have written by hand? Yes.` or `... No.` Then give at least two examples by rule id and text: one that supports the answer and, if there is one, one that goes against it. Use G-plan-1 (real run) and the dry run's proposals (P1, P2). Say plainly that retro-1 ran on 2 tickets (AD-7, AD-3), not the 3 the ticket asks for, because it ran before GH-65 completed, and that G-plan-1 is already on `main`, so this ticket's own plan is its first use.
- `## Sessions`: a table with one row per session: AD-3, AD-7, GH-65, the real CLAUDE.md review (PR #60), `guidance.py init` (PR #64), the retro dry run, the real retro (PR #68) and the CLAUDE.md dry run. Columns: session, what it produced (PR, commit, files), time (start, end, duration), stops, plugin version. Write a value the notes give as unknown as `unknown`; never estimate it. Under the table, note that the three tickets ran on 1.7.0 and the dry runs on 1.9.0, and say what that means for the comparison (for example run record version 1 versus 2).
- `## Rules proposed`: a table with one row per rule or pattern from the dry run and from the real run, and one row per CLAUDE.md change, proposal or finding (dry run and real). The columns are id or finding, role or file, text (short), evidence keys, judgement (`useful` | `obvious` | `wrong`), reason. When the dry run and the real run disagree, say so in the reason. For G-plan-1, also note that it works around a test-helper defect (see `## Defects`) and would go once that is fixed.
- `## Failures and confusing steps`: a numbered list. Each item gives where it happened (skill and section, script, agent), what happened, whether it is a defect, and its row in `## Defects`. Take every `failures:` and `confusing:` line of `notes/sessions.md` and its `## Other notes`.
- `## Evidence rule`: did the two-ticket rule (`(retro-<n>: KEY, KEY)`, at least two distinct keys) hold back useful rules or let weak ones through? In retro-1's window of 2, every rule had to show in both tickets. Name the patterns that stayed in `## Not changed` because only one ticket showed them, and the rules that passed with exactly two keys. Answer `too strict`, `too loose` or `about right`, with the reason, and say that a window of 2 is a weak test of that rule.
- `## Proposals`: changes to the evidence rule, the limits (80 lines, 6000 characters, `retro.every`) or the defaults that the run suggests. These are proposals only; this ticket changes nothing.
- `## Defects`: a table with the columns #, defect, where, issue. Issue is `#N` when the developer already filed it (notes `issues:`), otherwise `draft: docs/tickets/AD-2/issues/<nn>-<slug>.md` (Step 3).

Check each of these candidates against the evidence before listing it. List only the ones that are real, and drop the rest without comment.

- `IsolatedEnv.clean` (`plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py`) does not drop `TICKET_FLOW_KEY`, so `tests/test_notify.py::test_silent_without_ticket_flow_key` fails in every launcher-started session (notes, retro-1 `## Not changed`, AD-7 and AD-3 `dev-report.md`).
- `docs/tickets/AD-3/plan.md` on `main` holds machine-local absolute paths, and nothing in the planner agent or the review stops that in a public repo (notes; `retro-dry-run.md` `## Not changed`). Name the file and the line count only. Never copy the paths.
- `references/guidance.md` (the `--retro` error table) and the docstring of `scripts/gated_dev/guidance/retro_check.py` say "the four guidance files", while `GuidanceRoles.ROLES` has five roles.
- Writing this report under `docs/workflow/` triggers a `WORKFLOW_DIR` critical finding in the review (`agents/ticket-reviewer.md`: every changed path under `<workflowDir>` is critical). The reviewer fences the whole `<workflowDir>`, not only `guidance/`. So a dogfood or other report can only go there through an H5 accept.
- The documented flow has no step that brings the output of `guidance.py init` to the base branch; the developer made PR #64 by hand (notes).
- The retrospective agent and the CLAUDE.md steward ran in the background, although `skills/ticket-retro/SKILL.md` and `skills/claude-md-review/SKILL.md` ask for the foreground (notes).
- `/claude-md-review --dry-run` in the main checkout reviewed a `CLAUDE.md` 46 commits behind `origin/main` (notes, `claude-md-dry-run.md` `## Window`).
- An open CLAUDE.md review PR and a retrospective PR both write `docs/workflow/maint/log.json`. Keep this one only if a conflict was observed (PR #60 merged before #68).

Hygiene: use only this repository's keys (AD-*, WF-*, GH-*), PR and issue numbers, and the fictional tool names of CLAUDE.md. Copy no private project name, foreign ticket key, cloud id, MCP server name or absolute machine-local path from notes, records or transcripts.

Files:
- `docs/workflow/dogfood-1.md` (new)

Check:
- `grep -nE '^## (Verdict|Sessions|Rules proposed|Failures and confusing steps|Evidence rule|Proposals|Defects)$' docs/workflow/dogfood-1.md` prints 7 lines in this order.
- `grep -nE 'Does the retrospective produce rules a developer would have written by hand\? (Yes|No)\.' docs/workflow/dogfood-1.md` prints one line.
- Every rule id in `evidence.md` `## Retrospective` appears in `## Rules proposed`.
- `grep -niE 'mcp__[a-z]+__|supabase|gcloud|/(Users|home)/[A-Za-z0-9_]' docs/workflow/dogfood-1.md` prints nothing apart from fictional names that CLAUDE.md allows.

### Step 3: Draft one issue per defect that is not filed yet

For each row of `## Defects` whose issue is not `#N`, write `docs/tickets/AD-2/issues/<nn>-<slug>.md`:

- The first line is `# <issue title>`, and the title starts with `[gated-dev-simple-workflow]`.
- Then these sections: `## What happened` (with the evidence: file, section, command output), `## Expected`, `## Where` (repo-relative paths) and `## Found in` (link to `docs/workflow/dogfood-1.md`, AD-2, issue #55).

Make sure every draft path in the table matches a file. The orchestrator or the developer files them after the dev stage, with `gh issue create --title "<first line without '# '>" --body-file <file>`, and gives the numbers in a PR comment. The `fix-pr` round then replaces `draft: …` with `#N` (AC5). When no defect is left unfiled, the step writes nothing and makes no commit.

Files:
- `docs/tickets/AD-2/issues/*.md` (new, one per unfiled defect)
- `docs/workflow/dogfood-1.md` (only the `## Defects` table)

Check:
- The number of `draft:` cells in `## Defects` equals `ls docs/tickets/AD-2/issues/*.md | wc -l` (0 with no drafts).
- Every draft's first line starts with `# [gated-dev-simple-workflow]`.

## Tasks

### Task T1: Evidence

Steps: 1

Read first:
- `docs/tickets/AD-2/notes/sessions.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md` (sections "The committed log", "Due rules", "`maint.py`", "Retrospective session", "The CLAUDE.md review")
- `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md` (section "Run record (`run.json`)")

Provides:
- `docs/tickets/AD-2/evidence.md` with the 7 sections of Step 1, committed.
- `docs/tickets/AD-2/notes/` as the developer wrote it, committed.
- If a precondition of Step 1.3 fails, a `NEEDS_DECISION` block instead, and no commit.

Tier: workhorse - one step: read-only git, `maint.py` and `gh` reads plus one docs file. It needs care to copy facts exactly, keep paths out and stop rather than invent missing evidence.

### Task T2: Report and issue drafts

Steps: 2, 3

Read first:
- `docs/tickets/AD-2/evidence.md`
- `docs/tickets/AD-2/notes/sessions.md`, `docs/tickets/AD-2/notes/retro-dry-run.md`, `docs/tickets/AD-2/notes/claude-md-dry-run.md`
- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md` (sections "The retrospective writes guidance", "`guidance.py check --retro`")
- `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`
- `plugins/gated-dev-simple-workflow/skills/claude-md-review/SKILL.md`
- `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md` (the `WORKFLOW_DIR` rule)
- The corpus tickets' `plan.md`, `dev-report.md` and `review.md` on `origin/main` (via `git show`), only where a rule or a defect candidate cites them.

Provides:
- `docs/workflow/dogfood-1.md` with the layout of Step 2.
- `docs/tickets/AD-2/issues/<nn>-<slug>.md`, one per unfiled defect. The first line is the issue title and the rest is the body, ready for `gh issue create --title … --body-file …`.

Tier: workhorse - two docs-only steps, but judging each rule and each failure against the corpus needs real reading. No code, no gated operations.

## Gated operations

None. The dev steps run only read-only commands (`git fetch`, `git log`, `git show`, `git diff`, `git ls-tree`, the read-only `maint.py due` and `maint.py status`, `gh pr view`) and local commits. Filing the issue drafts (`gh issue create`) is done after the dev stage by the orchestrator or the developer, not by a step of this plan.

## Verification

- `cd <WORKTREE> && git diff --name-only origin/main...HEAD` lists only `docs/workflow/dogfood-1.md` and paths under `docs/tickets/AD-2/`. No `plugin.json` or `marketplace.json` appears (AC7, CLAUDE.md `## Versions (binding)`).
- `cd <WORKTREE> && bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/guidance.py check --cwd <WORKTREE>` exits 0 with no output. The report sits next to `guidance/` and must not disturb the check.
- `cd <WORKTREE> && grep -rniE 'mcp__[a-z]+__|supabase|gcloud|/(Users|home)/[A-Za-z0-9_]' docs/workflow/dogfood-1.md docs/tickets/AD-2/` prints nothing apart from fictional names that CLAUDE.md allows (AC7).
- `cd <WORKTREE> && env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -q` stays green. No plugin file changes. Note in `dev-report.md` that this command follows G-plan-1, because the report can use that as a first observation of the rule's effect.
- The checks of Steps 1 to 3.

## Risks

- **The report path triggers a critical review finding.** `docs/workflow/dogfood-1.md` sits inside `<workflowDir>`, so the reviewer names it as `## Critical`. The developer chose the path and accepts that finding at H5. Limit: the fix-review dev keeps the file where it is and does not move it; the friction itself goes into the report as a defect candidate.
- **retro-1 saw only 2 tickets.** The ticket asks for at least 3 run records before the retrospective, but retro-1 ran before GH-65 completed. Limit: the report says so in `## Verdict` and `## Evidence rule`, and does not present retro-1 as a three-ticket run. AC1 and AC2 are still met on `main`; there is no second retrospective in this ticket.
- **Mixed plugin versions.** The three tickets ran on 1.7.0 (run record version 1, no stage times, no tokens, no `guidance.applied`), the dry runs on 1.9.0, and the real retro's version was not observed. Limit: `evidence.md` records the version per session, and the report compares only like with like.
- **Thin session notes.** Some starts, stops and versions are `unknown` or "not observed". Limit: the report writes `unknown` and never estimates. Missing values do not stop Step 1.
- **The retrospective's single rule is a workaround.** G-plan-1 stands in for a test-helper fix, so judging it `useful` versus `obvious` is open. Limit: the report gives the reason and lists the helper as a defect.
- **Issue numbers are needed before the merge (AC5)**, but the dev agent may not file issues. Limit: Step 3 drafts them; the orchestrator or the developer files them; a PR feedback round adds the numbers.
- **Hygiene.** Notes and corpus files may quote transcripts with private names, and AD-3's plan holds absolute paths. Limit: Step 2's hygiene rule, the path grep in Steps 1 and 2 and in `## Verification`.
- **`origin/main` moves during the dev stage** (another ticket or a release commit). Limit: `evidence.md` `## Base` names the commit read; the report states facts as of that commit.

## Dev tier

workhorse - 3 docs-only steps in 2 tasks, with no code, no gated operations, no riskPaths and no schema. What remains open is judgement: rating each rule and each failure against the corpus, and keeping facts exact. Touches `docs/workflow/dogfood-1.md` and `docs/tickets/AD-2/` only.

## Guidance applied

- G-plan-1
