# AD-4: dev report

## Task T1

Proposal model and retrospective check.

- Step 1 (proposal model): d0685fa. Check: `test_proposals_units.py` and `test_one_class_per_file.py`, 160 passed; `uv run ruff check .` clean.
- Step 2 (the retrospective check covers the proposals file): 57fc331. Check: `-k "proposals or retro or guidance"`, 600 passed; `test_one_class_per_file.py` and `test_no_named_mcp.py` passed; `uv run ruff check .` clean.

The plan's `## Verification` commands were not run: T1 is not the last task.

Deviations from the plan: none in behaviour that the plan sets out. Local choices:

- `counts as light` also matches `count as light`.
- `earlier proposal removed or changed: <key>` carries no `proposal <position>` label, because the entry is no longer in the file.

Open point for the review (implemented as the plan says): two list proposals that add the same entries share an id, so the earlier one is reported as `replaced by a later proposal: remove it`. When the earlier one is already on the base branch, removing it is then reported as `earlier proposal removed or changed`; only removing the newer one passes.

## Guidance applied

None

## Task T2

Apply command.

- Step 3 (local settings, answers and pending proposals): 0229527. Check: `test_proposals_apply.py`, `test_launch_units.py` and `test_one_class_per_file.py`, 454 passed; `uv run ruff check .` clean.
- Step 4 (`launch.py --apply-proposals`): 260f343. Check: `-k "proposals or launch or one_class"`, 838 passed; `uv run ruff check .` clean. The entry script was also run through `run.sh` in a scratch repository, without a terminal and with the questions on a pseudo-terminal.

The plan's `## Verification` commands were not run: T2 is not the last task.

Deviations from the plan: none in behaviour that the plan sets out. Choices where the plan leaves it open:

- Ctrl-C at a question drops the answers given before it in that run; end of input only ends the questions and keeps them.
- On a terminal each proposal is printed right before its question, not all proposals first.
- `nothing changed: no answer given` is printed only when something is pending.
- A list without entries prints `none`. A local value that is blank or holds a line break or control character is printed as JSON, so that it stays on one line; proposed values cannot hold such characters and are always raw.
- With `--accept` or `--decline` the list is printed too, before the answers are carried out.
- A proposals file that is not UTF-8 is an error (one line, exit 1), not an `ignored` line.
- `LocalSettings.missing(proposal)` is an extra method, for the `adds:` list.

For T3: exit code 1 also means that some of the given ids were not pending while the others were carried out, so the config must be read again after an accepted answer in that case too.

## Guidance applied

None

## Task T3

Skills and agent.

- Step 5 (retrospective agent and session): 1221f48. Check: `-k "retro"`, 292 passed; `uv run ruff check .` clean.
- Step 6 (the question in `/ticket` and `/ticket-flow`): cd2b468. Check: `-k "skill or triggers or first_use or no_named_mcp"`, 216 passed; `uv run ruff check .` clean. Every test file that reads a skill or the retrospective agent, plus `test_run_sh.py`: 890 passed.

The plan's `## Verification` commands were not run: T3 is not the last task.

Deviations from the plan: none. Choices where the plan leaves it open:

- The agent's report names a proposal left out because of a secret by its key only.
- A config proposal is not evidenced by `ABORTED:` directories, as for guidance rules.
- The question says that unselected proposals are declined and not asked again; with more proposals than one `AskUserQuestion` call holds, further calls are used.
- `--accept` and `--decline` are left out of the answer command when empty; without any answer no command runs.
- The `/ticket-flow` paragraph repeats the rules of `/ticket` section 2a in short (question form, auto-approval line, skip line), so the flow can follow them and the text tests can assert them.

## Guidance applied

None

## Task T4

Documentation.

- Step 7 (references): 2cc0e84. Check: `-k "docs or skill"`, 253 passed; `uv run ruff check .` clean.
- Step 8 (README, CLAUDE.md and descriptions): dfe8df9 and dc55b21. Check: `-k "docs"`, 75 passed; `claude plugin validate .` passed; no `"version"` line changed against the merge base.

Choices where the plan leaves it open:

- `CLAUDE.md` has a bullet of its own for the config proposals, next to the retrospective bullet, which now names the proposals file as a path the check allows.
- The README also names the question under "Usage" and the proposals in the agents table.

## Task T5

Merge of the moved base branch and the fence gap.

- Step 9 (merge `origin/main`): 4b7d5ee. Conflicts in `plugin.json` and `.claude-plugin/marketplace.json` only, resolved with the version of `origin/main` and the description of this branch. Check: `git diff --check` reports nothing; no added or removed `"version"` line against `origin/main`; `claude plugin validate .` passed. The files git merged on its own fit together, apart from the fence wording that step 10 changes.
- Step 10 (the proposals file behind the review fence): b94396d. Check: `-k "fence or proposals or skill or docs"`, 568 passed; `uv run ruff check .` clean.

Choices where the plan leaves it open:

- The passages call the fenced items "paths", since one of them is a file.
- The fence test takes the file name from `ProposalsFile.NAME` and each case can add files to its base branch.

The check of step 9 is worded as `grep '"version"'` printing nothing. It prints two unchanged context lines, so only added and removed lines were counted.

## Steps done

| Step | Commit |
| --- | --- |
| 1. Proposal model | d0685fa |
| 2. The retrospective check covers the proposals file | 57fc331 |
| 3. Local settings, answers and pending proposals | 0229527 |
| 4. `launch.py --apply-proposals` | 260f343 |
| 5. Retrospective agent and session | 1221f48 |
| 6. The question in `/ticket` and `/ticket-flow` | cd2b468 |
| 7. References | 2cc0e84 |
| 8. README, CLAUDE.md and descriptions | dfe8df9, dc55b21 |
| 9. Merge the moved base branch | 4b7d5ee |
| 10. Put the proposals file behind the review fence | b94396d |

## Verification

Run at b94396d, on the merged branch.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3227 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: exit 0.

No fix attempt was needed. Earlier, after T4, the first full run at dfe8df9 failed one test, `test_documented_invocations_run`: it runs every `launch.py` line of the README with `--dry-run`, and the `--accept <id>` example cannot run like that. dc55b21 moved the answer options from the code block into prose. No test was changed for it.

## Deviations from the plan

None in behaviour. The check of step 8 compared the version lines with the merge base, because `origin/main` had moved past the branch point; step 9 has since merged it. The check of step 9 is noted under Task T5.

## Guidance applied

None

## Review fixes round 1

- `proposal_key.py:29` (Important: plainly worded `modeRules` sentences that lower a mode pass the check): 2b17103. A `modeRules` sentence that names `light` is now rejected, except as `never light` or `not light`; the `at most medium` and `never|not heavy|medium` cases stay. The sentences of the finding are in `test_proposals_units.py`, and nine of the ten new rejection cases failed before the fix. `agents/ticket-retrospective.md` and `references/guidance.md` state the rule, so the agent does not write a sentence the check refuses.

One difference from the wording of the finding: `light theme` also passes, because the existing test sentence "a change to the light theme needs a design" must keep passing. A second `light` in such a sentence is still rejected.

The check stays a wording check: a sentence that lowers a mode without the word `light` or the other listed cases (for example "docs need only the lightest mode") still passes, and the developer sees it before accepting.

The minor findings were left alone.

Verification, run at 2b17103:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3238 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: exit 0.

No fix attempt was needed.

## Guidance applied

None
