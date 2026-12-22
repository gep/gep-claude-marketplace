# Retrospective 2

## Window

- Tickets, in corpus order: GH-65, AD-2, AD-1, GH-71, GH-70, GH-73, AD-4, AD-5, GH-66, GH-72.
- Base commits: `from` `6e223ba54be6446c3adb26006002be9483d4039c`, `to` `782ad8da8583276655ff0fe0ea2c73463c4a5cc5` on `origin/main`.
- Guidance commit `d7727e4` below is `d7727e4294a6030d8db0931d07f186af14f29513` (retrospective 1). At that commit only `plan.md` held a rule (G-plan-1).

| Ticket | Commit read | Run record `version` | `guidance.commit` | `guidance.files` | Plugin |
| --- | --- | --- | --- | --- | --- |
| GH-65 | `b0de757` | 1 | `null` | `[]` | 1.7.0 |
| AD-2 | `16ea67d` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| AD-1 | `48c452d` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-71 | `6b178a5` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| GH-70 | `8ed62be` | 2 | `d7727e4` | dev, plan | 1.9.0 |
| GH-73 | `cc75554` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| AD-4 | `6a5d6a1` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| AD-5 | `e02d40c` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-66 | `01bdfd0` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-72 | `3a58ff1` | 2 | `d7727e4` | dev, plan | 1.9.0 |

All stage files and run records were read at `to`; "Commit read" is the corpus commit that completed the ticket.

## Numbers

### Per ticket

Findings are critical / important / minor per round.

| Ticket | Mode | Dev tier; tasks | Review rounds | Findings | PR feedback rounds | Stops (`decisions.count`) |
| --- | --- | --- | --- | --- | --- | --- |
| GH-65 | heavy | godzilla; 1 godzilla, 6 workhorse | 1 | r1 0/0/4 PASS | 0 | 2 (spec 1, plan 1) |
| AD-2 | medium | workhorse; 2 workhorse | 2 | r1 1/1/2 CHANGES_REQUIRED, r2 1/0/2 PASS | 0 | 4 (plan 2, review 2) |
| AD-1 | heavy | godzilla; 1 godzilla, 5 workhorse | 2 | r1 0/1/6 CHANGES_REQUIRED, r2 0/0/7 PASS | 0 | 1 (plan) |
| GH-71 | medium | pawn; 1 pawn | 1 | r1 0/0/3 PASS | 0 | 1 (plan) |
| GH-70 | light | pawn; 1 pawn | 0 | none | 0 | 1 (plan) |
| GH-73 | medium | workhorse; 1 workhorse | 1 | r1 0/0/3 PASS | 0 | 1 (plan) |
| AD-4 | heavy | godzilla; 1 godzilla, 4 workhorse | 2 | r1 0/1/4 CHANGES_REQUIRED, r2 0/0/5 PASS | 0 | 3 (spec 1, plan 1, dev 1) |
| AD-5 | heavy | godzilla; 1 godzilla, 4 workhorse | 1 | r1 0/0/3 PASS | 1 | 2 (spec 1, plan 1) |
| GH-66 | heavy | workhorse; 4 workhorse | 4 | r1 0/0/3 PASS, r2 0/2/6 CHANGES_REQUIRED, r3 0/0/7 PASS, r4 0/0/2 PASS | 2 | 5 (plan 1, complete 1, addressing_review 3) |
| GH-72 | light | pawn; 1 pawn | 0 | none | 0 | 1 (plan) |
| **Total** | 5 heavy, 3 medium, 2 light | 33 tasks: 4 godzilla, 26 workhorse, 3 pawn | 14 | 2/5/57; 4 CHANGES_REQUIRED | 3 | 21 |

- Mode raises (`modeHistory`): 0 in every ticket. Tier promotions (`devTierHistory`): 0 in every ticket.
- Verification failures (`verification failed:` promotions, warnings): 0; `warnings` is `[]` in every record.
- 10 of the 21 stops are plan approvals, auto-approved by config. The other 11 were developer decisions: GH-65 1, AD-2 3, AD-4 2, AD-5 1, GH-66 4.
- The two critical findings are one finding of AD-2 (report under `docs/workflow/`), accepted by the developer and listed again in round 2. The minor total counts findings carried over into later rounds each time.

### Time per stage

Minutes, sum of `finishedAt - startedAt` over the stage runs.

| Ticket | spec | plan | dev | review | fix-review | fix-pr | Sum | Runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GH-65 | not recorded (version 1) | | | | | | | |
| AD-2 | not recorded (`stages` is empty) | | | | | | | |
| AD-1 | 1.4 | 5.8 | 124.4 | 22.0 | 508.3 | - | 662.0 | 11 |
| GH-71 | - | 4.0 | 30.3 | 1.2 | - | - | 35.5 | 3 |
| GH-70 | - | 7.1 | 17.6 | - | - | - | 24.6 | 2 |
| GH-73 | - | 1.8 | 19.1 | 6.1 | - | - | 27.0 | 3 |
| AD-4 | 1.8 | 11.6 | 70.1 | 15.2 | 15.3 | - | 114.0 | 11 |
| AD-5 | 1.8 | 9.6 | 56.5 | 11.2 | - | - | 79.1 | 9 |
| GH-66 | 1.1 | 9.5 | 39.8 | 42.2 | 6.7 | 23.7 | 123.0 | 13 |
| GH-72 | - | 0.6 | 10.2 | - | - | - | 10.9 | 2 |
| **Total** | 6.2 | 49.9 | 367.9 | 98.1 | 530.2 | 23.7 | 1076.1 | 54 |

The AD-1 fix-review run is not 508 minutes of work: it started at 01:40Z, its fix commit `85575c6` is from 01:43Z, and the run ended at 10:08Z. The cause of the gap is not recorded. Without that run the total is 567.8 minutes.

Tokens: unknown. All 54 recorded runs have `tokens: null`.

### Outcome after the merge

No ticket was reverted and CI failed after no merge (`ciFailedAfterMerge: false` for all ten). `followUpFixes`: GH-65 2, GH-71 2, GH-73 5, the other seven 0; 9 in total. The commits behind it that `git log` shows on the same files are the ordinary work of other tickets of this window (for example `a9611a3` GH-72, `85575c6` AD-1, `b94396d` and `2b17103` AD-4, `feeb9a5` GH-71), not repairs of the three tickets. `b94396d` is the closest to a consequence: it adds AD-4's own new file to the fence GH-73 had narrowed.

### Compared with the previous window

| | Window 1 (2 tickets) | Window 2 (10 tickets) |
| --- | --- | --- |
| Modes | 2 heavy | 5 heavy, 3 medium, 2 light |
| Mode raises / tier promotions | 0 / 0 | 0 / 0 |
| Review rounds per ticket | 1.5 (3) | 1.4 (14) |
| Findings critical / important / minor | 0 / 1 / 9 | 2 / 5 / 57 |
| Important findings per ticket | 0.5 | 0.5 |
| Verification failures | 0 | 0 |
| PR feedback rounds | 0 | 3 (two tickets) |
| Stops, without plan approvals | 0 | 11 |
| Reverted / follow-up fixes / CI failures | 0 / 0 / 0 | 0 / 9 / 0 |
| Time per stage, tokens | not recorded | times for 8 of 10 tickets, tokens unknown |

The windows differ in size and in modes, so only the per-ticket values compare.

## Patterns

### Checks in the plan that cannot give the output the plan expects (role: plan)

- AD-4: the plan has `git diff origin/main -- '*.json' | grep '"version"'` "prints nothing" (steps 8 and 9). `dev-report.md`: "It prints two unchanged context lines, so only added and removed lines were counted."
- GH-65: the plan expects from its version grep over `release/tests` "only the test_gate_hook.py:340 comment". `dev-report.md`: "`release/tests` also matches, because the release tooling's own tests use such numbers as fixture inputs".
- AD-2: the hygiene grep over the ticket directory "prints nothing". `dev-report.md`: "Two hits remain", one of them "the lines that quote the grep pattern itself" in `plan.md`.

Each time the dev stage had to interpret a check that failed as written. Change: **G-plan-2**.

### Tests that list a whole set are missing from the step's files (role: plan)

- AD-1 `dev-report.md`: "existing tests changed beyond the ones the steps name" (the `status` lines, the kind list, the added config keys), and for the new agent "`test_agent_guidance.py` is not in the file list of step 8".
- GH-66 `dev-report.md`: "Step 3 also changes one line of ... `test_retro_skill.py` (not listed in the plan)", which "compares the retrospective skill's commands with every `MaintCli.COMMANDS`".
- AD-4 `dev-report.md`: "the first full run at dfe8df9 failed one test, `test_documented_invocations_run`: it runs every `launch.py` line of the README with `--dry-run`".

The cost was small each time, but in three tickets a planned file list or check did not cover a known test. Change: **G-plan-3**.

### New checks of agent-written text had an obvious way through (role: plan)

- AD-1 review round 1, Important: "only rules are compared, so free text before the first rule is checked neither against the base nor for forbidden wording". The dev stage had already noted it in task T2 and left it to "the developer's review of the PR".
- AD-4 review round 1, Important: "the check accepts plainly worded `modeRules` sentences that lower a mode", with seven examples such as "copy changes can be light". Round 2, minor: "the hidden-character categories let some invisible characters pass".

Both findings cost a fix round and a second review; they are two of the four CHANGES_REQUIRED verdicts of the window. Both plans listed the patterns to match, but not the paraphrases or the parts left unread. Change: **G-plan-4**.

### Merging the base conflicts in both manifests (role: plan)

A replay with `git merge-tree` of the 12 base merges on the ticket branches of this window: 8 conflict in both `plugin.json` and `marketplace.json` (AD-1 four times, GH-66 twice, AD-4 and AD-5 once each). Since GH-65 the release workflow changes `version` after each merge, directly next to the `description` line these tickets changed.

- AD-4 `decisions.md` (dev): "it conflicts with this branch in plugin.json and marketplace.json"; answer "main's versions, AD-4's descriptions".
- GH-66 `decisions.md` (complete): "branch conflicts with origin/main (issue 65) in marketplace.json and plugin.json"; the same answer. Asked again in `addressing_review`: "PR #78 conflicts with main again".
- AD-1 and AD-5 changed both descriptions too, and their base merges (`eb888d2`, `fc11282`, `0854770`, `7242a1d`; `273280a`) conflict in both files.

Three developer stops asked about this and got the same answer. Change: **G-plan-5**, which states the conflict and its resolution in `## Risks`. It does not take the question away from the developer.

### Shipped text that promises more than the code does (role: dev)

- GH-66 review round 2, Important: "the published guarantee is false". The description said "Never pushes or merges a CLAUDE.md over 200 lines ... checked before every push and merge", after the round had removed the check from the CLAUDE.md review. In the last round a minor finding of the same kind stays: "the review has no such limit".
- AD-4 review round 2, minor: "`references/config.md` and the retrospective agent say no string has an invisible character", while some pass the check.
- Same direction, without a cost: GH-73 review, README text that "does not say which stages, so it can read as if a report written by a dev stage fails".

Change: **G-dev-1**.

## Effect of earlier rules

**G-plan-1** (retro-1, unset `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` in planned pytest commands) worked, and its cause is now fixed.

- Applied (`guidance.applied` names it): AD-2, AD-1, GH-71, GH-73, AD-4, AD-5, GH-66, GH-72 (8 of the 9 tickets with a version 2 record).
- Not applied, on purpose: GH-70, the ticket that fixes the cause. Its plan says the rule's command "would hide the defect this ticket fixes".
- Unknown: GH-65 (version 1, ran without guidance). It shows the old problem once more: "2141 passed and 1 failed ... this session sets `TICKET_FLOW_KEY=GH-65`".
- Effect: in window 1 the planned command failed or had to be changed in 2 of 2 tickets; in this window no ticket that ran with the rule reports the `test_notify.py` failure. The GH-71 dev report quotes the old form of the command as the plan's, although the committed plan has the new one.
- State now: GH-70 (merged as `dd81137`) made `IsolatedEnv.clean` drop `TICKET_FLOW_KEY`, and its whole suite passed with the variable set ("2813 passed, 1 skipped"). Retrospective 1 and the GH-70 ticket both say that the rule goes once this fix lands. The `TYPESAFE_API_KEY` half is already in `CLAUDE.md`.

The rule is removed because it is obsolete, not because it had no effect. No other rule existed, so there is no candidate for "never applied in two consecutive windows".

## Changes

- `plan.md`:
  - removed **G-plan-1** (cause fixed by GH-70);
  - added **G-plan-2** (fit "prints nothing" checks to the real output), `(retro-2: AD-4, GH-65, AD-2)`;
  - added **G-plan-3** (list the tests that enumerate a whole set), `(retro-2: AD-1, GH-66, AD-4)`;
  - added **G-plan-4** (state what a new check does not read and list inputs it must reject), `(retro-2: AD-1, AD-4)`;
  - added **G-plan-5** (name the manifest conflict and its resolution under `## Risks`), `(retro-2: AD-1, AD-4, AD-5, GH-66)`.
- `dev.md`: added **G-dev-1** (check absolute sentences in shipped text against the code), `(retro-2: GH-66, AD-4)`.
- `spec.md`, `review.md`, `design.md`: no change.
- Merged or changed rules: none. `(manual)` rules: none exist, so there are no proposals.

## Notes for the CLAUDE.md review

- `## Test and validate` does not say how long the suite takes. Plans measured the `gated-dev-simple-workflow` suite alone at 6 to 8.5 minutes (GH-70 "6:20", AD-5 "6 minutes", GH-66 "about 6 minutes", AD-4 "8.5 minutes here, close to the 10-minute limit of a foreground command"). A sentence such as "run the whole suite in the background" would spare each planner from measuring it.
- `## Versions (binding)` does not say how to merge `main` into a branch that changed a description: keep the base's `version` values and the branch's `description`, in both manifests (AD-4, GH-66 `decisions.md`). Once CLAUDE.md says it, G-plan-5 can go.
- The note of retrospective 1 about `env -u TICKET_FLOW_KEY` is obsolete since GH-70; the command in `CLAUDE.md` (`env -u TYPESAFE_API_KEY`) is enough.

## Not changed

- **Scope of a ticket that is larger than the developer wanted (GH-66 only).** The ticket itself asked for the class, the subcommand, the CI step and the pipeline check. After a PASS review the developer wrote "I don't need all those complex changes", and later "I am not sure why did you add those changes here". Two feedback rounds and three of the four review rounds followed, and two files outside `docs/tickets` remained. One ticket; watch for a second one before a spec or plan rule about offering a smaller variant.
- **Minor findings that stay open.** AD-1 (6), AD-4 (4) and GH-66 (5) carried minor findings into the next round unfixed, as the pipeline intends. The only one a later ticket took up is the wrong count of guidance role files that the AD-1 review also named; GH-72 fixed it in `retro_check.py`, from an issue AD-2 had already filed. No rule.
- **Accepted critical finding repeated (AD-2 only).** Round 2 listed the accepted `docs/workflow/` finding again. GH-73 narrowed the fence, so this case is gone. The GH-73 review names the remaining gap: an accepted fenced change is reported again in a `REVIEW_SINCE` round.
- **Outdated line in the ticket text (AD-1, AD-2, AD-4, AD-5).** These tickets say "the plugin version is bumped in `plugin.json` and the catalog". Every spec or plan noticed that `CLAUDE.md` forbids it and nobody changed a version. It costs nothing now; the text of the open tickets of the set could be corrected by hand.
- **Files the class rule forces (GH-65, AD-5).** `git_hub_pulls.py` instead of the planned `github_pulls.py`, and `capture_handler.py` as an extra helper. The rule is in `CLAUDE.md` and a test catches it at once.
- **Python style findings (GH-71, AD-4).** Loose helper functions in a test file and a new `@staticmethod`, both minor. `CLAUDE.md` already covers both.
- **Parallel tickets on the same documents.** AD-1 merged the base four times, with up to 18 conflicting files, because AD-4, AD-5, GH-66 and GH-73 changed the same skills, references and README. This is about the order in which tickets run, not about a stage agent's work.
- **Gaps in the run records.** No token counts in any run, no stage runs in AD-2 (the reason is not recorded), and one stage run with an idle gap of hours (AD-1). Times per stage are therefore a rough guide.
- **`design.md` in the guidance directory.** It exists and holds no rule; no ticket ran a design stage.
- Aborted runs: none were passed to this retrospective.
