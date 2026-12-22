# Review GH-66, PR feedback round 1

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:307 — with auto-merge, the limit fix commit (an agent's edit of a CLAUDE.md) is pushed to the base branch without a review, against the documented guarantee ("Nothing is merged without a review" in SKILL.md section 7, `references/pipeline-spec.md` "nothing reaches the base branch without a review", README "Never without a review") — add to section 8a that with `autoMerge` the fix goes through section 8 before the run goes on
- plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json:4 — "Never pushes or merges a CLAUDE.md over 200 lines ... checked before every push and merge" (also .claude-plugin/marketplace.json:20) stands right after the CLAUDE.md review sentence, but this round removed the review's limit: the review and the retrospective deliver by push, PR or merge commit with no check, so the published guarantee is false — start the sentence with "/ticket never pushes or merges" and say "before each of its pushes and merges", in both files, with no version change

## Minor

- plugins/gated-dev-simple-workflow/agents/ticket-retrospective.md:113 — "The CLAUDE.md review applies these notes only within the 200-line limit" is no longer true (the steward has no limit and treats retrospective notes as data) — keep the line but word it as a condition on the notes, for example "Apply these notes only while every CLAUDE.md stays within 200 lines."
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:307 — the feedback file `claude-md-limit.md` has no number, while the dev agents name `pr-feedback-<n>.md` in their contract and take `n` from the file name for the report heading and commit subject — say in the item's `Plan` which heading to use, for example `## CLAUDE.md limit fix`
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:307 — the fix run happens after the run record is written (9a step 2, 9b step 8.1), and "repeat the verification and the check" leaves it out of `run.json` — repeat the verification, the run record and the check
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:390 — when only the merge commit is over (for example the base file itself is too long), the fix on the ticket branch passes its own check and "then step 2 again" can fail at the same place again; nothing says that this goes to "Still over" — add that a merge commit still over after that one fix goes to the "Still over" question
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:305 — `git grep -c` counts a CLAUDE.md that is a symlink (for example to AGENTS.md) as its one-line link target, so a longer file passes (the dev report records this) — count the target of a symlinked CLAUDE.md
- plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md:97 — `origin/main` has moved (GH-70, GH-73) and the branch now conflicts with it here and in `plugin.json` and `marketplace.json`; GH-73 narrowed the `WORKFLOW_DIR` bullet next to the new one — when merging the base, keep its narrowed bullet and its versions, and add this branch's CLAUDE.md bullet and descriptions

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
