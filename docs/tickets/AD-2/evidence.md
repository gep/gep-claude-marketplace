# Evidence: AD-2

Facts copied from `origin/main`, the maintenance scripts, `gh pr view` and the developer's notes. No judgement here; the judgement is in `docs/workflow/dogfood-1.md`. Machine-local paths in command output are written as `<MAINT-WORKTREE>`.

## Base

- `origin/main` read: `343943d` (`chore(release): gated-dev-simple-workflow v1.10.0`), fetched with `git fetch origin main` on 2026-12-21.
- The plan was written at `d10ddcb` (merge of PR #69). `343943d` is the release commit after it; it adds no `run.json`, no `retro` or `claudeMd` log entry and no guidance file. Every fact below holds at `343943d`.
- Preconditions of Step 1.3: 3 keys other than AD-2 with a `run.json` (AD-3, AD-7, GH-65); `docs/workflow/retro/retro-1.md` exists; `docs/workflow/maint/log.json` has exactly one `retro` entry; the four notes files exist.

## Run records

Added to `origin/main`, from `git log origin/main --diff-filter=A --name-only -- 'docs/tickets/*/run.json'`. All three records are `version` 1. None has stage times, tokens or `guidance.applied`.

| key | commit that added `run.json` | version | startedAt | completedAt | duration | mode | devTier | tasks | review rounds | findings per round (critical / important / minor, verdict) | decisions (stops) | warnings | pluginVersion | PR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AD-3 | `25b52c9` (2026-12-21T15:48:01+01:00) | 1 | 2026-12-21T13:10:10Z | 2026-12-21T14:47:57Z | 1 h 37 min 47 s | heavy | godzilla | 5: T1 workhorse, T2 godzilla, T3 workhorse, T4 workhorse, T5 workhorse | 1 | r1: 0 / 0 / 3, PASS | 1 (plan) | none | 1.7.0 | #61 |
| AD-7 | `2748a6b` (2026-12-21T16:04:49+01:00) | 1 | 2026-12-21T13:09:56Z | 2026-12-21T15:04:49Z | 1 h 54 min 53 s | heavy | godzilla | 4: T1 godzilla, T2 workhorse, T3 workhorse, T4 workhorse | 2 | r1: 0 / 1 / 3, CHANGES_REQUIRED; r2: 0 / 0 / 3, PASS | 1 (plan) | none | 1.7.0 | #62 |
| GH-65 | `b0de757` (2026-12-21T22:06:21+01:00) | 1 | 2026-12-21T15:22:55Z | 2026-12-21T21:06:18Z | 5 h 43 min 23 s | heavy | godzilla | 7: T1 to T4 workhorse, T5 godzilla, T6 and T7 workhorse | 1 | r1: 0 / 0 / 4, PASS | 2 (plan 1, spec 1) | none | 1.7.0 | #69 |

Other keys in each record, as they are: `modeHistory: []`, `planAutoApproved: true`, `design: {ran: false, concept: null, revisions: 0, autoApproved: false}`, `delivery: "pr"`, `devTierHistory: []`, `prFeedbackRounds: 0`, `guidance: {commit: null, files: []}`, `baseBranch: "main"`.

Pull requests (`gh pr view`):

| PR | title | created | merged |
| --- | --- | --- | --- |
| #60 | docs(claude-md): weekly review 2026-12-21 | 2026-12-21T13:11:57Z | 2026-12-21T15:31:29Z |
| #61 | feat(AD-3): Richer run record: stage timing, cost, rules applied, outcome after merge | 2026-12-21T14:48:19Z | 2026-12-21T15:13:05Z |
| #62 | feat(AD-7): Portability: project-local Python in `.gep-sw-venv` and headless maintenance | 2026-12-21T15:05:14Z | 2026-12-21T15:21:18Z |
| #64 | docs(AD-2): scaffold the stage agents' guidance files | 2026-12-21T15:12:33Z | 2026-12-21T15:35:24Z |
| #68 | docs(retro): retrospective 1 | 2026-12-21T15:51:56Z | 2026-12-21T15:54:40Z |
| #69 | feat(GH-65): Bump plugin and marketplace versions in CI after merge, never in PRs | 2026-12-21T21:06:46Z | 2026-12-21T21:13:29Z |

All six are `MERGED`.

## Retrospective

- Log entry (`docs/workflow/maint/log.json`, the only `retro` entry): `n: 1`, `at: 2026-12-21T15:51:44Z`, `baseCommit: 6e223ba54be6446c3adb26006002be9483d4039c`, `tickets: ["AD-7", "AD-3"]`, `report: docs/workflow/retro/retro-1.md`.
- Report: `docs/workflow/retro/retro-1.md`, added by commit `d7727e4` (`docs(retro): retrospective 1`, 2026-12-21T16:51:44+01:00), which changed `guidance/plan.md`, `maint/log.json` and `retro/retro-1.md` (93 insertions).
- Delivery: PR #68 (`maint/retro-1`), created 2026-12-21T15:51:56Z, merged 2026-12-21T15:54:40Z; merge commit `8c64402`. The run used `retro.autoApply: false`, so it was a PR and not a merge commit.
- `maint.py status` for the retro (paths shortened): `launch.launchedAt 2026-12-21T15:49:12Z` (branch `maint/retro-1`), `finished.finishedAt 2026-12-21T15:51:44Z`, `outcome: delivered`, `prUrl` PR #68. Launch to finish: 2 min 32 s.
- Window: AD-7 and AD-3 only (report `## Window`). GH-65 was not complete when it ran (its `run.json` came in at `b0de757`, after the retro commit). Both tickets: run record version 1, `guidance.commit: null`, `guidance.files: []`, plugin 1.7.0, ran without guidance.
- Report numbers (`## Numbers`): 2 heavy; 0 mode raises; 9 tasks (2 godzilla, 7 workhorse); 0 tier promotions; review rounds 3; findings 0 / 1 / 9 (the report notes that the AD-7 round 2 minor findings are the round 1 ones carried over, 6 distinct minor); 0 verification failures; 0 PR feedback rounds; 2 stops (both plan approval, auto-approved); wall time AD-7 1 h 55 min, AD-3 1 h 38 min; time per stage and tokens not recorded (version 1); outcomes 0 reverts, 0 follow-up fixes, 0 CI failures.
- Patterns in the report: one, "Plan verification commands fail in launcher-started sessions (role: plan)", evidence AD-7 and AD-3 (`plan.md` `## Verification`, `dev-report.md`), and `isolated_env.py` still dropping only `GATE_*`, `TYPESAFE_*`, `CLAUDE_PROJECT_DIR`.
- Rules added, changed or removed (`git show d7727e4 -- docs/workflow/guidance/`): one rule added, none changed, none removed.

| id | role file | full text | origin keys |
| --- | --- | --- | --- |
| G-plan-1 | `docs/workflow/guidance/plan.md` | Write every pytest command that runs a whole plugin or the whole repo (in `## Verification` and in each step's or task's check) as `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest ...`. Ticket sessions started by the launcher set `TICKET_FLOW_KEY`, and `tests/test_notify.py::test_silent_without_ticket_flow_key` then fails for a reason unrelated to the change. | `(retro-1: AD-7, AD-3)` |

- Not changed (report `## Not changed`), by title: test helper fix (code, both tickets); documented config example not valid on its platform (AD-7 only); minor findings that ask for a sentence in the docs (both tickets, none fixed); intermediate full-suite failure caused by task order (AD-3 only); reading the outcome numbers; run record version; stops for the developer; aborted runs (none passed).
- Notes for the CLAUDE.md review (report): `## Test and validate` says to run the suite with `env -u TYPESAFE_API_KEY`; in a launcher-started session `TICKET_FLOW_KEY` must be unset too.
- Guidance files on `origin/main` (`git ls-tree`): `design.md`, `dev.md`, `plan.md`, `review.md`, `spec.md`, scaffolded by commit `2b2d353` (PR #64, merge `6e223ba`); `plan.md` changed again by `d7727e4`. `dev.md` holds only the title and the format comment.
- AD-2 ran its plan stage with G-plan-1 (`docs/tickets/AD-2/state.json`: `guidanceCommit` `d7727e4294a6030d8db0931d07f186af14f29513`, `guidanceFiles: ["dev.md", "plan.md"]`).

## Retrospective dry run

Source: `docs/tickets/AD-2/notes/retro-dry-run.md` and `retro-dry-run.diff`. Main checkout, plugin 1.9.0, nothing delivered. Its report is also titled "Retrospective 1".

- Window: AD-7 (`2748a6b`) and AD-3 (`25b52c9`); `from` null, `to` `6e223ba54be6446c3adb26006002be9483d4039c`; both ran without guidance, plugin 1.7.0.
- Numbers: the same as the real run (3 review rounds; findings 0 / 1 / 6 in round 1 and 0 / 0 / 3 in round 2; 2 stops; wall time 1 h 54 min and 1 h 38 min; 0 outcome problems). It lists the AD-7 round 1 findings as 0 / 1 / 3 and AD-3 as 0 / 0 / 3.
- P1 (plan): the planned test command fails in a launcher-started session. Evidence as in the real run, with AD-7 final verification "1763 passed, 1 failed" and the AD-3 dev reports running with both variables unset. Change: new rule G-plan-1 in `plan.md`.
- P2 (plan, dev): parallel tickets of one set pick the same release number. Evidence: AD-3 `plan.md` `## Risks`; AD-7 `review.md` round 2 (plugin 1.8.0, metadata 1.9.0, same numbers as AD-3); merge commit `7195a65` on the AD-7 branch resolved conflicts in `marketplace.json`, `plugin.json`, `CLAUDE.md`, the README history and `tests/test_retro_docs.py`. Change: none, because both plans already put the bump and its pinned test in one last step and the collision shows only at merge time.
- The rule it proposed (`retro-dry-run.diff`, against `docs/workflow/guidance/plan.md`):
  `- **G-plan-1** In `## Verification`, and in every step `Check:` that runs the whole plugin suite or `tests/test_notify.py`, write the pytest command as `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest ...`: the dev session is started by the launcher with `TICKET_FLOW_KEY` set, `IsolatedEnv.clean` keeps it, and `test_notify.py::test_silent_without_ticket_flow_key` then fails on the session, not on the change. (retro-1: AD-7, AD-3)`
- Notes for the CLAUDE.md review (dry run): two. The test command note (same as the real run), and that tickets of one set bump the same plugin and `metadata.version` numbers, so the later ticket renumbers at merge (AD-3, AD-7, `7195a65`).
- Not changed (dry run): AD-7 CI example not checked against the tool's rules (one ticket); AD-3 doc test outside the step's file list pinned old wording, and a shape test stayed red from T1 to T4 (one ticket); AD-3 `plan.md` `## Verification` has an absolute machine-local worktree path where AD-7 used `<WORKTREE>`; many "choices left open by the plan" deviations in both dev reports (AD-7 T1: 6; AD-3 T2: 6), none led to a finding; no aborted runs.
- Difference from the real run: (1) the dry run proposes two patterns, P1 and P2 (P2 with no change), and the real run names one pattern; (2) the dry run's G-plan-1 text is shorter and limits itself to `## Verification`, step checks and `tests/test_notify.py`, the real one covers "every pytest command that runs a whole plugin or the whole repo"; (3) the dry run's `## Not changed` lists the AD-3 absolute path and the deviation counts, which the real report does not name; the real report has entries the dry run lacks (test helper fix, minor findings that ask for a sentence in the docs, reading the outcome numbers, run record version, stops for the developer); (4) the dry run gives two CLAUDE.md notes, the real run one; (5) both use the same rule id, same origin keys, same evidence.
- Session facts (notes): plugin 1.9.0 in the main checkout, screen shows 2 min 28 s, no stops seen on screen; the agent ran in the background.

## CLAUDE.md review

### Real run: PR #60

- Log entry (`claudeMd`): `at 2026-12-21T13:11:40Z`, `baseCommit b29f0d8a3411edffe2bdcacdc59c9fc4295aca6b`, `changed: ["CLAUDE.md"]`, `report: docs/workflow/claude-md/2026-12-21.md`.
- Delivery: PR #60 `maint/claude-md-2026-12-21`, created 2026-12-21T13:11:57Z, merged 2026-12-21T15:31:29Z; merge commit `cf87d20`; the file change is in `1fea184` (`docs(claude-md): weekly review 2026-12-21`). `maint.py status`: `launchedAt 2026-12-21T13:09:23Z`, `finishedAt 2026-12-21T13:11:40Z`, `outcome: delivered`. Launch to finish: 2 min 17 s.
- Report `## Window`: `origin/main` from 2026-12-14T13:09:35Z to `b29f0d8`, 0 tickets (none), 130 commits. The corpus lists no ticket "because it counts a ticket only when its `run.json` reaches the base branch, and no `run.json` is committed". Findings rest on commits and files at `b29f0d8`; keys are taken from commit subjects.
- `## Findings` (5):
  1. Stale `CLAUDE.md:80`: helper names `envs`, `fakebin`, `pythons`, `stubs`; three were renamed to `isolated_env`, `fake_bin`, `entry_stubs` (f512d19). Action: changed.
  2. Stale `CLAUDE.md:78`: skills and agents "have none" tests, though tests now read those files (WF-1, WF-4, WF-5, WF-6). Action: changed.
  3. Missing `CLAUDE.md:38`: the run record is not mentioned (WF-2, WF-3, WF-4). Action: changed.
  4. Missing `CLAUDE.md:40`: stage agents read `<workflowDir>/guidance/<role>.md` on top of their agent file; not described (WF-1, WF-4). Action: proposed.
  5. Contradiction `CLAUDE.md:21`: the shipped skills list does not name the `launch` skill. Action: proposed.
- `## Changes` (`CLAUDE.md`): helper names updated; "have none" now says tests also cover the text of skills and agents; one bullet added for the run record. Net growth 1 line, within the budget of 40.
- `## Proposed, not applied`: a bullet on project guidance (not applied, the file already names the directory, the script and the reference, and the corpus lists no ticket); naming the `launch` skill in the "Ships" column (weak evidence).
- `## Notes for the retrospective`: none.

### Dry run: `/claude-md-review --force --dry-run`

Source: `docs/tickets/AD-2/notes/claude-md-dry-run.md`. Main checkout, plugin 1.9.0, no file changed.

- Window: `origin/main` from 2026-12-14T15:55:03Z to `8c64402`: 2 tickets (AD-7, AD-3), 176 commits. Targets: `CLAUDE.md`. Retrospective notes: none passed (retro-1 has a section for this review; it was read as part of the window).
- The checkout under review was at `b29f0d8`, 46 commits behind `origin/main`, so its `CLAUDE.md` was older than the one on the base branch, which already holds the previous review (`1fea184`) and the documentation updates of AD-7 and AD-3.
- Findings (7):
  1. Missing `CLAUDE.md:78` (base line 79): the test commands do not say that in a launcher-started session `tests/test_notify.py::test_silent_without_ticket_flow_key` fails unless `TICKET_FLOW_KEY` is unset; `IsolatedEnv.clean` does not drop it, at `8c64402` too. Evidence: AD-7 and AD-3 `dev-report.md`, `isolated_env.py`, `test_notify.py`, `d7727e4`. Action: proposed.
  2. Stale `CLAUDE.md:44`: the `run.sh` lookup order and error line lack `.gep-sw-venv` and `bootstrap.sh`. Evidence: AD-7, `00cd84a`, `622159b`. Action: none, already fixed on `origin/main` (`712bbb8`).
  3. Missing `CLAUDE.md:39`, `CLAUDE.md:40`: headless retrospective, run record version 2, `run_record.py outcome`, `## Guidance applied`. Evidence: AD-7, AD-3, `39e2669`, `d9d8e38`. Action: none, already fixed (`712bbb8`, `d9d8e38`).
  4. Stale `CLAUDE.md:78`, `CLAUDE.md:80`: "no tests" statement and three helper names. Action: none, already fixed (`1fea184`).
  5. Missing `CLAUDE.md:38`: run record not mentioned. Action: none, already fixed (`1fea184`).
  6. Contradiction `CLAUDE.md:21` (base line 21): the shipped skills list does not name `launch` (changed in this window by AD-7, `b198aa7`). Action: proposed.
  7. Missing `CLAUDE.md` base line 40: stage agents read `<workflowDir>/guidance/<role>.md`; not said. Evidence: AD-3 (`1138b36`), `2b2d353`. Action: proposed.
- `## Changes`: none.
- Proposed, not applied (3): (a) after the `gated-dev-simple-workflow` test command, add that in a launcher-started session it runs as `env -u TICKET_FLOW_KEY uv run pytest ...`, net growth 0 lines, "the strongest of the proposals", not needed once the test helper drops the variable; (b) name the `launch` skill in the "Ships" column, weak evidence; (c) a short note that stage agents read `<workflowDir>/guidance/<role>.md`, weak evidence.
- `## Notes for the retrospective`: none.
- Differences from the real run: the real run found 5 findings in a window with 0 tickets, changed `CLAUDE.md` in 3 places and proposed 2 things; the dry run, on a checkout 46 commits behind, found 7 findings of which 4 were already fixed on `origin/main`, changed nothing and proposed 3. Real findings 1, 2 and 3 (changed in PR #60) show up in the dry run as already fixed on `origin/main` (its findings 4, 4 and 5); real findings 4 and 5 (proposed) are the dry run's findings 7 and 6, proposed again. Only the dry run's finding 1 (`TICKET_FLOW_KEY`) and its finding 2 and 3 (already fixed) are new.

## Due check after retro-1

Raw output, run in `<WORKTREE>` on `origin/main` `343943d` (paths shortened):

```json
{"kind": "retro", "due": false, "reason": "1 completed tickets since 6e223ba, fewer than 10", "enabled": true, "running": false, "prOpen": false, "tickets": 1, "every": 10, "since": "6e223ba54be6446c3adb26006002be9483d4039c"}
{"kind": "claude-md", "due": false, "reason": "last run 0.3 days ago, less than 7", "enabled": true, "running": false, "prOpen": false, "lastAt": "2026-12-21T13:11:40Z", "ageDays": 0.34, "everyDays": 7}
```

`maint.py status`:

```json
{"kind": "retro", "enabled": true, "log": {"n": 1, "at": "2026-12-21T15:51:44Z", "baseCommit": "6e223ba54be6446c3adb26006002be9483d4039c", "tickets": ["AD-7", "AD-3"], "report": "docs/workflow/retro/retro-1.md"}, "state": {"launch": {"launchedAt": "2026-12-21T15:49:12Z", "branch": "maint/retro-1", "worktree": "<MAINT-WORKTREE>", "baseCommit": "6e223ba54be6446c3adb26006002be9483d4039c"}, "finished": {"finishedAt": "2026-12-21T15:51:44Z", "baseCommit": "6e223ba54be6446c3adb26006002be9483d4039c", "outcome": "delivered"}, "covered": {"finishedAt": "2026-12-21T15:51:44Z", "baseCommit": "6e223ba54be6446c3adb26006002be9483d4039c"}, "prUrl": "https://github.com/gep/gep-claude-marketplace/pull/68"}, "running": false, "staleLaunch": null, "prOpen": false}
{"kind": "claude-md", "enabled": true, "log": {"at": "2026-12-21T13:11:40Z", "baseCommit": "b29f0d8a3411edffe2bdcacdc59c9fc4295aca6b", "changed": ["CLAUDE.md"], "report": "docs/workflow/claude-md/2026-12-21.md"}, "state": {"launch": {"launchedAt": "2026-12-21T13:09:23Z", "branch": "maint/claude-md-2026-12-21", "worktree": "<MAINT-WORKTREE>", "baseCommit": "b29f0d8a3411edffe2bdcacdc59c9fc4295aca6b"}, "finished": {"finishedAt": "2026-12-21T13:11:40Z", "baseCommit": "b29f0d8a3411edffe2bdcacdc59c9fc4295aca6b", "outcome": "delivered"}, "covered": {"finishedAt": "2026-12-21T13:11:40Z", "baseCommit": "b29f0d8a3411edffe2bdcacdc59c9fc4295aca6b"}, "prUrl": "https://github.com/gep/gep-claude-marketplace/pull/60"}, "running": false, "staleLaunch": null, "prOpen": false}
```

AC3 check:

- `log.json` has exactly one `retro` entry (`n: 1`): holds.
- `due` reports `since` `6e223ba54be6446c3adb26006002be9483d4039c`, equal to that entry's `baseCommit`: holds.
- `due` reports `tickets: 1`, and the only `run.json` added after `6e223ba` on `origin/main` is GH-65 (`b0de757`); AD-3 (`25b52c9`) and AD-7 (`2748a6b`) were added before it and are not counted: holds. The retro is not due (1 of 10).

## Developer notes

From `docs/tickets/AD-2/notes/sessions.md`, one line per session (values as written there):

- AD-3: started 2026-12-21T13:10:10Z; ended 2026-12-21T14:47:57Z (`completedAt`); stops: `run.json` records 1 decision, gate and permission prompts not observed; plugin 1.7.0; produced PR #61, merged; failures not observed; confusing not observed; issues none filed.
- AD-7: started 2026-12-21T13:09:56Z; ended 2026-12-21T15:04:49Z (`completedAt`); stops: 1 decision recorded, gate and permission prompts not observed; plugin 1.7.0; produced PR #62, merged, 2 review rounds; failures not observed; confusing not observed; issues none filed.
- CLAUDE.md review: started unknown; ended log entry 2026-12-21T13:11:40Z; stops not observed; plugin 1.7.0 (installed in its worktree); produced PR #60, merged, `docs/workflow/claude-md/2026-12-21.md`; failures not observed; confusing not observed; issues none filed.
- `guidance.py init`: started 2026-12-21; ended 2026-12-21; stops 0; plugin 1.7.0; produced PR #64 (five guidance files); failures none; confusing: the documented flow has no step that brings the output to the base branch; a branch and PR were made by hand.
- retro dry run: started 2026-12-21 (exact time not observed); ended 2026-12-21 (screen shows 2m 28s); stops none seen on screen; plugin main checkout install 1.9.0; produced `notes/retro-dry-run.md` and `.diff`, one proposed planner rule (G-plan-1), nothing delivered; failures none; confusing: the retrospective agent ran in the background although the skill asks for the foreground (the planner of AD-2 did the same); issues none filed yet.
- retro 1 (real run): started unknown (not opened by the orchestrator); ended PR #68 created 2026-12-21T15:51:56Z, merged the same day; stops not observed; plugin version not observed; produced PR #68 (`guidance/plan.md` G-plan-1, `maint/log.json`, `retro/retro-1.md`); failures none observed; confusing: ran with 2 finished tickets, before the third ticket the AD-2 ticket asks for; issues none filed.
- CLAUDE.md dry run: started 2026-12-21 (exact time not observed); ended 2026-12-21 (screen shows 1m 54s); stops none seen on screen; plugin main checkout install 1.9.0; produced `notes/claude-md-dry-run.md`, three proposed additions, nothing changed; failures none; confusing: the session said it could not tell whether the command was typed or sent by a script; the main checkout was 46 commits behind `origin/main`; the steward agent ran in the background; issues none filed.
- GH-65: started 2026-12-21T15:22:55Z; ended 2026-12-21T21:06:18Z (`completedAt`); stops: 2 decisions recorded, gate and permission prompts not observed; plugin 1.7.0; produced PR #69, merged, heavy mode, 1 review round; failures not observed; confusing not observed; issues none filed.

`## Other notes` as written:

- AD-2: the planner's question on how to split a run-and-report ticket was not understood by the developer on first asking and had to be restated in plain words.
- AD-2: the retrospective is not due at 2 completed tickets (`retro.every` 10), so the run needs `--force`.

`## Defect candidates (not filed yet)` as written:

- `test_notify.py::test_silent_without_ticket_flow_key` fails when `TICKET_FLOW_KEY` is set, as in every launcher-started session: `IsolatedEnv.clean` does not drop it. Reproduced on the AD-2 branch: 1 failed, 15 passed.
- `docs/tickets/AD-3/plan.md` on main holds machine-local absolute paths (4 matching lines); the repo is public.
