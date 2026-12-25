# Retrospective 3

## Window

- Tickets, in corpus order: AD-6, GH-63, GH-67, GH-85, GH-74, GH-76, GH-75, PF-4, PF-1, GH-102.
- Base commits: `from` `782ad8da8583276655ff0fe0ea2c73463c4a5cc5`, `to` `2888c978f33e016561467b762ae368bb03ff9a80` on `origin/main`.
- Guidance commit `d7727e4` below is `d7727e4294a6030d8db0931d07f186af14f29513` (retrospective 1, only G-plan-1); `6e921f5` is `6e921f5bcead298dfa4ca05a9f0f6f3305420eb3` (retrospective 2: G-plan-2 to G-plan-5, G-dev-1).

| Ticket | Commit read | Run record `version` | `guidance.commit` | `guidance.files` | Plugin |
| --- | --- | --- | --- | --- | --- |
| AD-6 | `73b8eab` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| GH-63 | `812b5ec` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-67 | `8adae8d` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-85 | `ec37fb5` | 2 | `d7727e4` | dev, plan, review, spec | 1.9.0 |
| GH-74 | `de72bf5` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| GH-76 | `fc2acba` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| GH-75 | `6b7eb65` | 2 | `d7727e4` | dev, plan, review | 1.9.0 |
| PF-4 | `53727e3` | 2 | `6e921f5` | dev, plan, review, spec | 1.9.0 |
| PF-1 | `944a12b` | 2 | `6e921f5` | dev, plan, review, spec | 1.9.0 |
| GH-102 | `f286e46` | 2 | `6e921f5` | dev, plan, review, spec | 1.18.1 |

All stage files and run records were read at `to`, earlier review rounds from the git history; "Commit read" is the corpus commit that completed the ticket.

**Only three of the ten tickets ran with the rules of retrospective 2.** Its commit is from 2026-12-22 14:27Z, but its PR #87 was merged on 2026-12-25 at 16:01Z. The first seven tickets ran in between, with the one rule that retrospective 2 had removed as obsolete.

## Numbers

### Per ticket

Findings are critical / important / minor per round.

| Ticket | Mode | Dev tier; tasks | Review rounds | Findings | PR feedback rounds | Stops (`decisions.count`) |
| --- | --- | --- | --- | --- | --- | --- |
| AD-6 | medium | workhorse; 4 workhorse | 2 | r1 0/2/4 CHANGES_REQUIRED, r2 0/0/5 PASS | 1 | 1 (plan) |
| GH-63 | heavy | godzilla; 1 godzilla, 4 workhorse | 4 | r1 0/2/2, r2 0/1/3, r3 0/1/4 CHANGES_REQUIRED, r4 0/0/3 PASS | 0 | 9 (spec 5, plan 1, dev 1, review 2) |
| GH-67 | heavy | godzilla; 1 godzilla, 3 workhorse | 1 | r1 0/0/4 PASS | 0 | 4 (spec 3, plan 1) |
| GH-85 | heavy | godzilla; 1 godzilla, 2 workhorse | 3 | r1 0/1/3, r2 0/1/4 CHANGES_REQUIRED, r3 0/0/5 PASS | 0 | 3 (spec 2, plan 1) |
| GH-74 | medium | workhorse; 1 workhorse | 3 | r1 0/1/1, r2 1/0/2 CHANGES_REQUIRED, r3 0/0/2 PASS | 0 | 1 (plan) |
| GH-76 | medium | workhorse; 1 workhorse | 1 | r1 0/0/2 PASS | 0 | 1 (plan) |
| GH-75 | medium | workhorse; 1 workhorse | 1 | r1 0/0/4 PASS | 0 | 2 (plan) |
| PF-4 | heavy | workhorse; 3 workhorse | 2 | r1 1/0/2 CHANGES_REQUIRED, r2 0/0/4 PASS | 0 | 1 (plan) |
| PF-1 | heavy | workhorse; 3 workhorse | 3 | r1 0/0/4 PASS, r2 0/1/2 CHANGES_REQUIRED, r3 0/0/2 PASS | 1 | 2 (plan 1, addressing_review 1) |
| GH-102 | heavy | workhorse; 2 workhorse | 1 | r1 0/0/3 PASS | 0 | 2 (spec 1, plan 1) |
| **Total** | 6 heavy, 4 medium | 27 tasks: 3 godzilla, 24 workhorse | 21 | 2/10/65; 10 CHANGES_REQUIRED | 2 | 26 |

- Mode raises (`modeHistory`): 0 in every ticket. Tier promotions (`devTierHistory`): 0 in every ticket.
- Verification failures (`verification failed:` promotions, warnings): 0; `warnings` is `[]` in every record.
- 10 of the 26 stops are plan approvals, auto-approved by config. Of the other 16, one (GH-63, 16:52Z) was answered by the orchestrator from an earlier decision. PF-4 has one more decision, written after its run record (18:49Z, a merge conflict of the PR).
- The minor total counts findings carried over into later rounds each time.

### Time per stage

Minutes, sum of `finishedAt - startedAt` over the stage runs.

| Ticket | spec | plan | dev | review | fix-review | fix-pr | Sum | Runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AD-6 | - | 5.6 | 64.4 | 22.5 | 14.4 | - | 106.9 | 8 |
| GH-63 | 2.6 | 9.7 | 197.9 | 57.6 | 82.2 | - | 350.1 | 18 |
| GH-67 | 2.2 | 12.9 | 55.3 | 3.8 | - | - | 74.3 | 8 |
| GH-85 | 2.1 | 4.6 | 176.0 | 58.5 | 74.3 | - | 315.6 | 11 |
| GH-74 | - | 1.6 | 80.0 | 22.9 | - | - | 104.5 | 7 |
| GH-76 | - | 1.9 | 26.9 | 2.2 | - | - | 30.9 | 3 |
| GH-75 | - | 2.8 | 17.8 | 2.1 | - | - | 22.8 | 4 |
| PF-4 | 1.3 | 10.8 | 60.1 | 5.4 | 35.3 | - | 112.9 | 8 |
| PF-1 | 1.4 | 15.3 | 31.1 | 8.6 | 19.5 | 23.4 | 99.3 | 10 |
| GH-102 | 2.0 | 6.2 | 32.6 | 12.5 | - | - | 53.3 | 6 |
| **Total** | 11.6 | 71.5 | 742.1 | 196.1 | 225.8 | 23.4 | 1270.5 | 83 |

- GH-74 recorded its two fix rounds as `dev` (33.7 minutes), so its fix-review time is in the dev column.
- Two dev runs are mostly idle: GH-63 round 7 (145.4 minutes; its merge commit `793d238` is from 16:56Z, the run ended at 19:17Z) and GH-85 round 3 (143.8 minutes; `5ba685c` is from 17:06Z, the next commit `bba2c44` from 19:16Z). Both cover the same two hours; the cause is not recorded.

Tokens: unknown. All 83 recorded runs have `tokens: null`.

### Outcome after the merge

- AD-6: `reverted: false`, `followUpFixes` 11, `ciFailedAfterMerge: true` (the bad merge under Not changed).
- The other nine: `reverted: false` and `ciFailedAfterMerge: false`. `followUpFixes`: GH-63 4, GH-67 2, GH-85 2, GH-74 2, GH-76 2, GH-75 1, PF-4 0, PF-1 0, GH-102 0; with AD-6, 24 in total.
- The `fix` commits that `git log` shows on the same files are the ordinary work of later tickets (for example `50ddf60` and `101daaf` PF-1, `61db136` GH-75). The one real repair on them is `d010c7e` (GH-85), and it repairs AD-6 (see Not changed).

### Compared with the previous window

| | Window 2 (10 tickets) | Window 3 (10 tickets) |
| --- | --- | --- |
| Modes | 5 heavy, 3 medium, 2 light | 6 heavy, 4 medium |
| Mode raises / tier promotions | 0 / 0 | 0 / 0 |
| Review rounds per ticket | 1.4 (14) | 2.1 (21) |
| CHANGES_REQUIRED verdicts | 4 | 10 |
| Findings critical / important / minor | 2 / 5 / 57 | 2 / 10 / 65 |
| Important findings per ticket | 0.5 | 1.0 |
| Verification failures | 0 | 0 |
| PR feedback rounds | 3 (two tickets) | 2 (two tickets) |
| Stops, without plan approvals | 11 | 16 |
| Reverted / follow-up fixes / CI failures | 0 / 9 / 0 | 0 / 24 / 1 (AD-6) |
| Stage time | 1076.1 min, 54 runs, 8 tickets | 1270.5 min, 83 runs, 10 tickets |

The rise comes from the seven tickets that ran without the rules of retrospective 2: 9 important and 1 critical finding, against 1 important and 1 critical in the three that had them. The groups are small and their tickets differ, so this is a hint, not proof.

## Patterns

### Outside text kept out in one place and let through in the next (role: plan)

- GH-63 spent four review rounds, 82 minutes of fixes and two decisions largely on one question, one place per round. Round 1, Important: "`candidates` prints the `title` of issues by untrusted authors". Round 2, Important: "the parent and blocker reads (lines 58-59) have no filter ... the titles are written into `ticket.md`". Round 3, Important: "with a GitHub tracker `<title>` is the issue title, outside text ... so backticks or `$(...)` in it run in the orchestrator's shell". The code of rounds 2 and 3 was already in the diff of round 1. The plan named the risk ("Outside text reaches the agents (security)") but only for the flow and the comments.
- GH-102 review, minor: "the parent and blocker filters (also line 67) null a title by author and repository only, so a run of another issue whose parent or blocker is an unaccepted `plugin-feedback` issue by a trusted author copies that title into its `ticket.md`". The new gate covered the flow and left the same two reads out.

Change: **G-plan-8**, a list of every place that handles the field, written before the code.

### Commands nobody ran the way their reader does (roles: dev, review)

- GH-74 review round 2, Critical: "the documented block does not work as written (AC2): `CLAUDE_PLUGIN_ROOT` is not set in the developer's shell ... `tests/test_guidance_init_docs.py:69` sets the variable and so hides it". Round 1 had seen it and called it minor, "harmless when `init` already ran"; the fix of round 1 (chaining with `&&`) made it fatal. Round 1 also found that "the block does not stop when `git switch` fails".
- PF-1 review round 2, Important: "'`0` when the call succeeded' passes a failed declared check that ends in `grep`, `test` and the like, because the Bash tool reports their exit code 1 as success ... the driver-run version had the same gap and the first review missed it". The dev agent confirmed it only then: "a miss of `grep -q` ... a false `test` and `[`, a `find` on a missing path, a differing `diff` ... were all reported as success".

Each cost a further fix round and review. Changes: **G-dev-2** (run it as the reader does before the commit) and **G-review-1** (run it in the first review round, and how to rate it).

### Merging the base conflicts at the same places (role: plan)

A replay with `git merge-tree` of the ten base merges on the ticket branches of this window:

| Place | Merges with a conflict there |
| --- | --- |
| Both plugin manifests | 7 of 10: AD-6, GH-63 twice, GH-85 twice, GH-67 twice |
| `CLAUDE.md` | 5 of 10: AD-6, GH-63 twice, GH-85, GH-67 |
| End of `docs/history.md` of the workflow plugin | 4 of 10: GH-85, GH-67, GH-75, PF-4 |

- The history is a new place: AD-6 moved it to a file of its own, and every ticket adds its section at the end. The merges say the same each time: "both sections kept" (GH-67), "kept both new sections, main's first" (GH-75), "both new sections kept, preflight checks first" (PF-4).
- Cost: two decisions in GH-63, one in PF-4 ("PR #106 conflicts with main in the workflow plugin history: resolve it on the ticket branch?"), and in GH-85 a whole review round (Important: "the branch no longer merges into `origin/main`").
- GH-102 put its entry as a bullet into an existing section and needed no base merge.

GH-85 made the pipeline resolve such conflicts on an open PR by itself, reading `plan.md` for it, so a line under `## Risks` now also reaches the resolver. Change: **G-plan-7** replaces G-plan-5 and adds the history.

### Version checks that compare with a base that has moved (role: plan)

- GH-63 dev report: "The version check of step 10 (`git diff origin/main -- '*.json' | grep '"version"'`) does print lines, because `origin/main` got newer releases after the branch point."
- AD-6 dev report: "Against `origin/main`, which has released since, the version fields differ", and "The plan's history diff names `origin/main`, which has moved since the branch was made. It was run against the merge base."

Neither ticket had G-plan-2, but its own example has the same flaw, and the plans of PF-1 and GH-102 copied it with two dots. PF-4 wrote `origin/main...HEAD`. Change: **G-plan-6** replaces G-plan-2.

### Plans that ask for loose helper functions in tests (role: plan)

- The plans of GH-74 and GH-75 ask for "plain test functions, no helper class", the plan of PF-1 for "a small local `_section` / `_step` function, as `test_ticket_init_triggers.py` does".
- The reviews then report them against the class rule of `CLAUDE.md`: GH-74 ("module-level helper functions ... the plan asked for plain functions"), GH-75 ("`_text` and `_section` are loose module-level helpers"), GH-102 ("`_section` is a loose helper function"). GH-71 had the same finding in the previous window.

Only minor findings, but they come back in every window and each ticket writes the same reader again: the plugin's tests hold about 50 functions named `section`, `block` or `text`. Change: **G-plan-9**.

## Effect of earlier rules

Three tickets ran with these rules (PF-4, PF-1, GH-102). For the other seven they count as unknown, not as "not applied".

| Rule | Applied by | Effect | Result |
| --- | --- | --- | --- |
| G-plan-2 | PF-4, PF-1, GH-102 | Good: none of the three reports a check that could not give its output (three tickets in window 2). Its example breaks once the base has moved. | Replaced by G-plan-6 |
| G-plan-3 | PF-1 | Good as far as seen: PF-1 added a config key and listed the tests; no unlisted test was changed in the three tickets. The other two added nothing the rule names. | Kept |
| G-plan-4 | PF-4, PF-1, GH-102 | Mixed: PF-1 and GH-102 have no finding on a check that lets values through. PF-4 has a critical one in spite of the rule (see Not changed). | Kept |
| G-plan-5 | none | No occasion: none of the three tickets changed a plugin description. Four of the other seven did, without the rule, and met the conflict in seven merges. | Replaced by G-plan-7 |
| G-dev-1 | PF-4, PF-1, GH-102 | Good: no important finding on an untrue sentence in the three tickets (one in window 2, and one in AD-6 without the rule). PF-1 and PF-4 list kept or narrowed sentences in their dev reports. | Kept |

- **G-plan-1** was removed by retrospective 2 and still guided seven tickets of this window, all of which applied it. It did no harm.
- No rule is a removal candidate: none has gone two consecutive windows with a chance to be applied. No `(manual)` or `bootstrap` rule exists.

## Changes

- `plan.md`:
  - G-plan-2 changed; it is now **G-plan-6** `(retro-3: GH-63, AD-6)`: compares with the base by three dots, after the commit.
  - G-plan-5 changed; it is now **G-plan-7** `(retro-3: GH-63, GH-67, GH-75, GH-85, PF-4)`: also covers the end of `docs/history.md`, and keeps the description additions of both sides.
  - added **G-plan-8** (list every place that handles outside text), `(retro-3: GH-63, GH-102)`;
  - added **G-plan-9** (a reader class in `gd_testkit` for Markdown tests), `(retro-3: GH-74, GH-75, GH-102)`.
- `dev.md`: added **G-dev-2** (run a documented command as its reader does), `(retro-3: GH-74, PF-1)`.
- `review.md`: added **G-review-1** (run documented command blocks in the first round), `(retro-3: GH-74, PF-1)`.
- `spec.md`, `design.md`: no change.
- Removed without a replacement, merged: none. `(manual)` rules: none exist, so there are no proposals.

## Scaffolding

The rows are over the newest runs of each step, not only this window. `no-effect` for a mode or tier means the choice was never corrected, not that it is useless.

- **mode heavy**: 10 runs, 33h 03m, tokens unknown. Never raised from or to. Suggestion: look at whether small heavy tickets such as GH-102 (53 minutes, one review round, no important finding) would have done as well in medium; the only stage they would lose is the spec, and its question in GH-102 did change the ticket. Nothing here supports a lower mode for GH-63 or GH-85.
- **tier godzilla**: 11 runs, 6h 01m, tokens unknown. Never promoted to or demoted from. Suggestion: keep it. The audit counts recorded promotions only; the second fix round of GH-74 ran on this tier without an entry in `devTierHistory`, so its use as the higher tier is not visible in the row.
- **tier workhorse**: 11 runs, 3h 21m, tokens unknown. Never promoted from. Suggestion: none beyond watching; 24 of the 27 tasks of this window ran on it without a verification failure.

## Config proposals

None. No mode was raised, no tier promoted, no run failed for a missing setup, and the critical findings (GH-74, PF-4) lie in different areas, so no setting was what was wrong.

## Notes for the CLAUDE.md review

The CLAUDE.md review applies these notes only within the 200-line limit of a CLAUDE.md.

- `## Test and validate` still does not say how long the suite takes, and it has grown: the full run took 15 min 16 s (GH-75) and 17 min 30 s to 17 min 51 s (PF-1), the workflow plugin alone 8 min 49 s (GH-67). A foreground command ends after 10 minutes, so the full run belongs in the background.
- Nothing says how to merge `main` into a ticket branch: in both manifests the base's `version` with the description additions of both sides, in `docs/history.md` both sections with the base's first. Once `CLAUDE.md` says it, G-plan-7 can go.
- `CLAUDE.md` itself conflicted in five of the ten base merges: the bullets of the workflow plugin are single long lines that most tickets edit. Shorter bullets, one per topic, would conflict less.
- `## Python style` forbids loose helper functions, the existing tests hold many, and the reviewer reports new ones each time. One sentence on whether the rule covers small readers inside a test file would settle it.

## Not changed

- **A bad merge that broke the base (AD-6 only).** The plan, the dev report and the review of AD-6 all said that the bootstrap entry of the base belongs in `docs/history.md`. The merge `e898ca7` kept it in the README as well, `main` then failed `test_the_readme_holds_no_history_section`, and GH-63, GH-85 and GH-74 each removed the section on their own branch, next to a repair PR (#89). The stage files hold no verification after that merge. One cause; the merge is the orchestrator's work, which guidance does not reach. Since GH-85 its resolution section asks for the verification before the push.
- **A critical gap in spite of G-plan-4 (PF-4 only).** The rule was applied, and still "a second URL in the same run is never checked", in "common Markdown forms". The missing case is two values next to each other, the first allowed and the second not. If a second ticket shows it, add that case to G-plan-4.
- **The first review round misses what a later one finds.** GH-63 (rounds 2 and 3), GH-74 and PF-1 have important or critical findings on code that round 1 had read. G-review-1 covers the commands. For the GH-63 kind, one place of a problem named and its siblings not, there is one ticket; watch for a second one before a review rule about it.
- **A design choice the developer changed on the PR (PF-1).** The spec read "as `setupCommand` does" as "the driver session runs each command" and did not ask; after a PASS review the developer wrote "I need the preflight checks to be done in a separate dedicated subagent". One fix-pr run and two review rounds followed. GH-66 of the previous window is similar. One ticket in this corpus; a third case would justify a spec rule about asking.
- **Spec questions that paid off.** GH-63 (5), GH-67 (3), GH-85 (2) and GH-102 (1) settled scope before the plan. No spec rule is needed.
- **Minor findings that stay open.** They are carried on as intended. GH-74 shows the risk: a minor finding left alone became critical through the next fix. G-review-1 raises the rating for that kind only.
- **Commit ids in the dev report (GH-102 only).** The first version recorded a commit that "is on no branch". It was corrected.
- **Ticket text that asks for a version bump (GH-85).** The spec and `CLAUDE.md` overruled it without cost, as in the previous window.
- **Rules that reach the base branch late.** Three days between retrospective 2 and the merge of its PR meant that seven tickets ran without it. Merging the retrospective PR before the next tickets start is up to the developer; no stage agent can change it.
- **Gaps in the run records.** No token counts, two idle gaps of about two hours, and the fix rounds of GH-74 recorded as `dev`. Nine of ten records name plugin 1.9.0 while the base released up to 1.20.0, so the sessions ran an older plugin than the one they changed.
- `design.md` holds no rule; no ticket ran a design stage. Aborted runs: none were passed to this retrospective.
