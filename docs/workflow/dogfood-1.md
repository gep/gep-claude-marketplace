# Dogfood 1: the retrospective and the CLAUDE.md review on real tickets

Report of AD-2 (issue #55). Facts as of `origin/main` `343943d` (2026-12-21). The sources are `docs/tickets/AD-2/evidence.md`, the developer's notes in `docs/tickets/AD-2/notes/` and the stage files of AD-3, AD-7 and GH-65 on `origin/main`. A value the notes do not give is written `unknown`; nothing is estimated.

Judgement scale used below: `useful` = the change alters what an agent does and the evidence supports it; `obvious` = true, but already stated in the repository or changing nothing; `wrong` = contradicted by the base branch or the evidence.

## Verdict

Does the retrospective produce rules a developer would have written by hand? Yes.

The evidence is thin, so read this answer with its limits:

- It rests on one rule. **G-plan-1** (`docs/workflow/guidance/plan.md`, origin `(retro-1: AD-7, AD-3)`): "Write every pytest command that runs a whole plugin or the whole repo (in `## Verification` and in each step's or task's check) as `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest ...`. Ticket sessions started by the launcher set `TICKET_FLOW_KEY`, and `tests/test_notify.py::test_silent_without_ticket_flow_key` then fails for a reason unrelated to the change." This is what a developer writes after the second time the same test fails: both dev reports already carry the workaround by hand (AD-7 first ran the planned command and got "1763 passed, 1 failed"; AD-3 ran every suite with both variables unset). It is specific, it names the cause and it is short. It also shows an effect: this ticket's plan writes its pytest command that way and lists G-plan-1 under `## Guidance applied`.
- One example goes against the answer. The same rule is a workaround for a one-line defect in a test helper (`IsolatedEnv.clean` does not drop `TICKET_FLOW_KEY`, see `## Defects` #1). A developer would more likely fix the helper than write a rule about it. The retrospective says this itself ("needs a ticket", "once the fix lands, G-plan-1 can be removed"), but nothing in the flow turns that remark into a ticket. In that sense the rule a developer would write by hand is the code fix, not the guidance.
- The dry run proposed the same rule (with a narrower text) and a second pattern, **P2** (parallel tickets of one set pick the same release number), with no rule. That restraint is also what a developer would do: the collision shows only at merge time, after the stage agents are done. It has since lost its cause: since GH-65, versions are set by the release workflow, not in a PR.
- retro-1 ran on 2 tickets (AD-7, AD-3), not the 3 the ticket asks for. It ran before GH-65 completed (GH-65's `run.json` came in at `b0de757`, after the retro commit `d7727e4`). AC1 and AC2 hold on `main`, but the retrospective itself saw two tickets. There is no second retrospective in this ticket.
- G-plan-1 is already on `main`, so this ticket's own plan is its first use. One use shows the planner followed the rule; it does not show the rule paid off.

## Sessions

| session | what it produced | time (start, end, duration) | stops | plugin |
| --- | --- | --- | --- | --- |
| AD-3 | PR #61 (merged); `run.json` in `25b52c9`; heavy, 5 tasks, 1 review round (0 / 0 / 3, PASS) | 2026-12-21T13:10:10Z, 2026-12-21T14:47:57Z, 1 h 37 min 47 s | 1 (plan approval, auto-approved by config); gate and permission prompts not observed | 1.7.0 |
| AD-7 | PR #62 (merged); `run.json` in `2748a6b`; heavy, 4 tasks, 2 review rounds (r1 0 / 1 / 3 CHANGES_REQUIRED, r2 0 / 0 / 3 PASS) | 2026-12-21T13:09:56Z, 2026-12-21T15:04:49Z, 1 h 54 min 53 s | 1 (plan approval, auto-approved by config); gate and permission prompts not observed | 1.7.0 |
| GH-65 | PR #69 (merged); `run.json` in `b0de757`; heavy, 7 tasks, 1 review round (0 / 0 / 4, PASS) | 2026-12-21T15:22:55Z, 2026-12-21T21:06:18Z, 5 h 43 min 23 s | 2 (plan 1, spec 1); gate and permission prompts not observed | 1.7.0 |
| CLAUDE.md review (real) | PR #60 (merged 2026-12-21T15:31:29Z); `1fea184`: `CLAUDE.md` (3 edits), `docs/workflow/claude-md/2026-12-21.md`, `docs/workflow/maint/log.json` | launched 2026-12-21T13:09:23Z, finished 13:11:40Z (`maint.py status`), 2 min 17 s; the notes say start `unknown` | not observed | 1.7.0 (installed in its worktree) |
| `guidance.py init` | PR #64 (merged 2026-12-21T15:35:24Z); `2b2d353`: the five files under `docs/workflow/guidance/` (15 lines) | 2026-12-21 (time not observed); PR created 15:12:33Z | 0 | 1.7.0 |
| Retro dry run | `notes/retro-dry-run.md` and `.diff`, one proposed rule (G-plan-1), two patterns; nothing delivered | 2026-12-21 (start not observed); the screen showed 2 min 28 s | none seen on screen | 1.9.0 (main checkout) |
| Retro 1 (real) | PR #68 (created 15:51:56Z, merged 15:54:40Z); `d7727e4`: `guidance/plan.md` (G-plan-1), `maint/log.json`, `retro/retro-1.md` | launched 2026-12-21T15:49:12Z, finished 15:51:44Z (`maint.py status`), 2 min 32 s; the notes say start `unknown` (not opened by the orchestrator) | not observed | not observed |
| CLAUDE.md dry run | `notes/claude-md-dry-run.md`; 7 findings, 3 proposals, nothing changed | 2026-12-21 (start not observed); the screen showed 1 min 54 s | none seen on screen | 1.9.0 (main checkout) |

The three tickets ran on 1.7.0 and write run record version 1: no time per stage, no tokens, no `guidance.applied`, and `guidance.files: []` because the guidance files did not exist yet. The dry runs ran on 1.9.0 in the main checkout. So the ticket numbers (wall time, rounds, findings, stops) compare with each other, and the retro dry run against retro 1 (same corpus, same base); nothing about time per stage or tokens can be compared until records of version 2 exist. The plugin version of the real retro was not observed, so its comparison with the dry run is on the output only.

## Rules proposed

Real run = the merged retro 1 (PR #68) and the CLAUDE.md review PR #60; dry run = the two dry runs of 1.9.0. Retro rows first, then CLAUDE.md rows.

| id or finding | role or file | text (short) | evidence keys | judgement | reason |
| --- | --- | --- | --- | --- | --- |
| G-plan-1 (real, retro 1) | `guidance/plan.md` | whole-plugin or whole-repo pytest commands are written with `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY` | AD-7, AD-3 | useful | Both tickets departed from the planned command for the same reason, and AD-2's plan follows the rule. It is a workaround for defect #1 and goes away once that is fixed. |
| G-plan-1 (dry run, P1) | `guidance/plan.md` | same rule, limited to `## Verification`, step `Check:` lines and `tests/test_notify.py` | AD-7, AD-3 | useful | Same finding as the real run, same id, same origin keys. The text names one test, so it is more brittle than the real one, which covers any whole-plugin or whole-repo run. |
| P2 (dry run) | none (no rule) | parallel tickets of one set pick the same release number | AD-3, AD-7 | obvious | Any developer who merges parallel tickets expects it; the collision appears only at merge time (`7195a65`), so no stage agent can prevent it. No rule was proposed, which is right. The real run did not name it. Since GH-65 the cause is gone. |
| Finding 1, changed (real, PR #60) | `CLAUDE.md` helper names | `envs`, `fakebin`, `pythons`, `stubs` renamed to `isolated_env`, `fake_bin`, `entry_stubs` in the text | commit `f512d19` | useful | A stale name sends a reader to files that do not exist. The dry run later lists it as already fixed on `origin/main`. |
| Finding 2, changed (real, PR #60) | `CLAUDE.md` test statement | "skills and agents have none" now says tests also cover their text | WF-1, WF-4, WF-5, WF-6 (commit subjects) | useful | Corrects a false statement with commit evidence. |
| Finding 3, changed (real, PR #60) | `CLAUDE.md` run record | one bullet on the run record | WF-2, WF-3, WF-4 (commit subjects) | useful | A missing description of a shipped file; net growth 1 line, inside the budget of 40. |
| Finding 4, proposed (real) = dry-run finding 7 and proposal (c) | `CLAUDE.md` guidance | say that stage agents read `<workflowDir>/guidance/<role>.md` | WF-1, WF-4 (real); AD-3, `2b2d353` (dry run) | obvious | Both runs proposed it and applied nothing: the file already names the directory, the script and the reference. Same verdict in both runs. |
| Finding 5, proposed (real) = dry-run finding 6 and proposal (b) | `CLAUDE.md` plugin table | name the `launch` skill in the "Ships" column | `skills/launch/SKILL.md`, `b198aa7` (dry run) | obvious | True, but "launcher" in that column covers it and `/launch` is named elsewhere; both runs call the evidence weak. |
| Dry-run finding 1 and proposal (a) | `CLAUDE.md` test commands | in a launcher-started session run `env -u TICKET_FLOW_KEY uv run pytest ...` | AD-7, AD-3, `d7727e4` | useful | Matches retro 1's own note for this review, found independently by the other agent. Zero net lines. Not needed once defect #1 is fixed. The real review (13:09Z) came before retro 1 and had no way to know it. |
| Dry-run finding 2 | `CLAUDE.md` `run.sh` lookup order | lacks `.gep-sw-venv` and `bootstrap.sh` | AD-7, `00cd84a`, `622159b` | wrong | Accurate for the checkout under review, false for `origin/main` (fixed in `712bbb8`). A stale-checkout artifact; no change proposed. |
| Dry-run finding 3 | `CLAUDE.md` lines 39 to 40 | headless retro, run record version 2, `run_record.py outcome`, `## Guidance applied` | AD-7, AD-3, `39e2669`, `d9d8e38` | wrong | Already fixed on `origin/main` (`712bbb8`, `d9d8e38`). Same cause. |
| Dry-run finding 4 | `CLAUDE.md` lines 78 and 80 | "no tests" statement and helper names | `1fea184` | wrong | This is real findings 1 and 2 again, already merged in PR #60. Same cause. |
| Dry-run finding 5 | `CLAUDE.md` line 38 | run record not mentioned | `1fea184` | wrong | This is real finding 3 again, already merged. Same cause. |

The real review and the dry run disagree on 4 of the dry run's 7 findings because the dry run read a `CLAUDE.md` 46 commits behind `origin/main` (see `## Defects` #7). They agree on the two proposals that stayed proposals.

## Failures and confusing steps

1. **`tests/gd_testkit/isolated_env.py` and `tests/test_notify.py`.** In every launcher-started session `TICKET_FLOW_KEY` is set and `IsolatedEnv.clean` does not drop it, so `test_silent_without_ticket_flow_key` fails. Seen in the AD-7 and AD-3 dev reports and reproduced on this branch (1 failed, 15 passed). A defect: Defects #1.
2. **`docs/tickets/AD-3/plan.md` on `origin/main`.** It holds machine-local absolute paths in 4 lines (213 to 216), in a public repository. Neither the planner agent nor the reviewer has a rule against it; the retro dry run noticed it under `## Not changed`, retro 1 did not. A defect: Defects #2.
3. **Guidance reference and `scripts/gated_dev/guidance/retro_check.py`.** The `--retro` error table and the class docstring speak of "the four guidance files", while `GuidanceRoles.ROLES` has five roles (`spec`, `design`, `plan`, `dev`, `review`). Found by reading the retro check against the code, not in a session. A defect: Defects #3.
4. **`agents/ticket-reviewer.md` and SKILL.md section 8, `WORKFLOW_DIR`.** The reviewer names every changed path under `<workflowDir>` a `## Critical` finding, not only `guidance/`. This report is under `docs/workflow/`, so the review of this ticket will raise that finding, and it can only be passed by accepting it at H5. Expected from the documents; not yet seen in a review. A defect: Defects #4.
5. **`guidance.py init`, documented flow.** `init` writes the files into the checkout and prints them; no step takes them to the base branch. The developer made a branch and PR #64 by hand. A defect: Defects #5.
6. **`skills/ticket-retro/SKILL.md` and `skills/claude-md-review/SKILL.md`, agent spawn.** Both ask for the foreground; the notes say the retrospective agent (dry run) and the CLAUDE.md steward (dry run) ran in the background, and that the AD-2 planner did too. A defect: Defects #6.
7. **`/claude-md-review --dry-run`, SKILL.md section 6.** It runs no fetch and works on `<cwd>` as it is. The main checkout was 46 commits behind `origin/main`, so the findings covered a `CLAUDE.md` that was no longer the base branch's. A defect: Defects #7.
8. **Real CLAUDE.md review, window.** The report counts 0 tickets because no `run.json` had reached the base branch (13:09Z, before AD-3 and AD-7 finished); its findings rest on commit subjects. Not a defect: documented behaviour. It explains why both of its proposals are marked weak evidence.
9. **Retro 1 and `retro.every`.** The retrospective was not due (2 tickets, `retro.every` 10), so it needed `--force`, and it ran with 2 finished tickets before the third that AD-2 asks for. Not a defect: documented. It shapes the verdict and the `## Evidence rule`.
10. **AD-2 plan stage.** The planner's question on how to split a run-and-report ticket was not understood by the developer at first and had to be restated in plain words. One observation, no failing command; not filed as a defect.
11. **CLAUDE.md dry run.** The session said it could not tell whether the command was typed or sent by a script. No failure followed; not filed as a defect.

## Evidence rule

The rule: a new or changed guidance rule carries `(retro-<n>: KEY, KEY)` with at least two distinct keys of the window. In retro-1's window of 2 tickets this means every rule had to show in both AD-7 and AD-3.

- Passed with exactly two keys: G-plan-1 (AD-7, AD-3). It is a real, repeated cause, so the rule did not let a weak rule through here.
- Stayed in `## Not changed` because only one ticket showed it: the AD-7 CI example that was not valid on its platform (it cost a review round); the AD-3 intermediate full-suite failure caused by task order, with a doc test outside the step's file list; the AD-3 absolute path in `plan.md` (the dry run's `## Not changed` only). The first of these looks as if it would help a planner or reviewer, but one ticket cannot tell a pattern from an accident.
- Seen in both tickets but not made a rule: P2, because no stage agent can prevent it, not because of the evidence rule. Also the minor findings that ask for a sentence in the docs (both tickets, none fixed).

Answer: `about right`. A window of 2 is a weak test of the rule: with only two tickets, "two keys" means "all of them", so the rule cannot be separated from "no evidence rule". Nothing held back looks clearly missed and nothing weak got in, but two tickets cannot show how it holds when a window has ten.

## Proposals

Proposals only; this ticket changes none of them.

1. **Evidence rule.** Keep two distinct keys. Re-judge it after a window of at least 5 tickets, when it can tell a repeat from a coincidence.
2. **Code causes.** When a pattern has its cause in code (as G-plan-1 does), the retro report names it under `## Not changed` and says "needs a ticket", but no ticket follows. Let the retro report list such causes in a section the orchestrator or `/ticket-retro` prints for filing, or let `ticket-retrospective` write an issue draft. Without it the workaround rule outlives the need.
3. **Rule lifetime.** `## Effect of earlier rules` could check whether the code cause named in `## Not changed` is gone (here: `isolated_env.py` drops `TICKET_FLOW_KEY`) and offer the rule for removal. A removal condition in the rule text would help too.
4. **`retro.every` and the first window.** With 10, the first retrospective is not due at 2 or 3 tickets and needs `--force`. Either lower the threshold for a project with no log entry yet, or say in `references/maintenance.md` that the first run is expected to need `--force`.
5. **CLAUDE.md dry run.** Read the target files at the base ref (as the retro dry run does with `git archive <to>`) or print how far `<cwd>` is behind the base, instead of reviewing a stale file in silence.
6. **Limits.** `plan.md` holds one rule; the 80 lines and 6000 characters are not under pressure. No change until a role file grows.

## Defects

| # | defect | where | issue |
| --- | --- | --- | --- |
| 1 | `IsolatedEnv.clean` keeps `TICKET_FLOW_KEY`, so `test_silent_without_ticket_flow_key` fails in every launcher-started session | `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py` | draft: docs/tickets/AD-2/issues/01-isolated-env-ticket-flow-key.md |
| 2 | `docs/tickets/AD-3/plan.md` holds machine-local absolute paths in a public repo, and nothing in the planner agent or the review stops that | `docs/tickets/AD-3/plan.md`; `agents/ticket-planner.md`, `agents/ticket-reviewer.md` | draft: docs/tickets/AD-2/issues/02-plan-absolute-paths-public-repo.md |
| 3 | Docs and code comment say "the four guidance files" while there are five roles | `skills/ticket/references/guidance.md`; `scripts/gated_dev/guidance/retro_check.py` | draft: docs/tickets/AD-2/issues/03-four-guidance-files-vs-five-roles.md |
| 4 | The reviewer treats every change under `<workflowDir>` as critical, so a report there needs an H5 accept | `agents/ticket-reviewer.md`; `skills/ticket/SKILL.md` section 8 | draft: docs/tickets/AD-2/issues/04-workflow-dir-fence-covers-reports.md |
| 5 | The documented flow has no step that brings the output of `guidance.py init` to the base branch | `skills/ticket/references/guidance.md`; `scripts/guidance.py` | draft: docs/tickets/AD-2/issues/05-guidance-init-has-no-delivery-step.md |
| 6 | The retrospective agent and the CLAUDE.md steward ran in the background although the skills ask for the foreground | `skills/ticket-retro/SKILL.md`; `skills/claude-md-review/SKILL.md` | draft: docs/tickets/AD-2/issues/06-maintenance-agents-run-in-background.md |
| 7 | `/claude-md-review --dry-run` reviews a stale checkout of `CLAUDE.md` and says nothing about it until the report | `skills/claude-md-review/SKILL.md` section 6 | draft: docs/tickets/AD-2/issues/07-claude-md-dry-run-reads-stale-checkout.md |

An open CLAUDE.md review PR and a retrospective PR both write `docs/workflow/maint/log.json`; no conflict was observed (PR #60 merged at 15:31Z, before PR #68 was created at 15:51Z), so it is not listed.
