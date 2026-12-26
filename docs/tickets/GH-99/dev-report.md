# Dev report: GH-99

## Task T1

Shared ticket text and the provisional flag.

- Step 1 (one place for the source text and its hash): `f2ac6dd`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "requirements or github or one_class"`: 756 passed, no existing test changed.
- Step 2 (store `provisional` with an answer): `ef15e38`. Check `uv run pytest` on `test_requirements_store.py` and `test_flow_requirements.py`: 188 passed. `-k "requirements or github or one_class or hygiene"`: 943 passed.
- `uv run ruff check .`: passed. The test runs used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan: None.

For the review: a GitHub issue that is not eligible has an empty `blockedBy` in the listing (`GithubCandidates._entry`), so `_is_waiting` does not see its blocker. A listing opens questions for eligible tickets only; this matters for a `flow.py answer` given for a ticket that a later listing made ineligible. The code follows the plan's rule.

## Guidance applied

None

## Task T2

The seeding command.

- Step 3 (read a stored result for a run that starts): `90e2fae`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "preflight_seed or requirements or one_class"`: 437 passed.
- Step 4 (the command `preflight_seed.py`): `0ba3b75`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "preflight_seed or entry_stubs or one_class or hygiene"`: 266 passed; `run.sh preflight_seed.py --help` prints the usage.
- `uv run ruff check .`: passed. The test runs used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan:

- `pyproject.toml` is not in the file list of step 4: the new entry stub is added to the ruff `per-file-ignores` of the other stubs (`UP031`, `UP036`), without which `uv run ruff check .` of the plan's verification fails.

For the later tasks and the review:

- `--source` with a GitHub tracker is a usage error only when there is a collected result: without one the command prints `none` first, as the order of work of step 4 says.
- `RequirementsStore.current` now returns None for a key that is no file name, where it raised `FlowError` before.

## Guidance applied

None

## Task T3

The counts in the run record.

- Step 5 (the `preflight` counts in `run.json`): `a802caf`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "run_record or audit or telemetry or corpus"`: 857 passed.
- `uv run ruff check .`: passed. The test run used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan: None. The existing test of the optional keys is renamed and expects `design` and `preflight`, as step 5 says.

For the later tasks: `reopened` counts a `reopens` value only when it equals the question of a seeded entry character for character, so the orchestrator has to copy it unchanged.

## Guidance applied

None

## Task T4

The orchestrator skill and the stage agents.

- Step 6 (the orchestrator skill, new section 3c): `6ea37d5`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "skill or triggers or launch_units or wait or github or guidance or doc_links"`: 1813 passed. One sentence of section 3c was tightened while that run was going; `test_preflight_answers_skill.py`, `test_ticket_init_triggers.py` and `test_run_record_skill.py` were run again after it: 49 passed.
- Step 7 (the stage agents): `b704a00`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "agent or no_named_mcp or hygiene or doc_links"`: 524 passed.
- `uv run ruff check .`: passed. The test runs used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan: None.

For the review: the bullet of the seven agents, taken word for word from the plan, says a `provisional: true` answer "was given while a ticket that this one depends on was not done". That is one of its two causes: the flag is also `true` when the result the answer belongs to was marked `provisional` (spec, "Provisional answers"). The rule the agent follows is the same for both.

For task T5: `preflight_seed.py` is run by section 3c of `SKILL.md`, at the **Preflight answers** paragraph of kickoff step 6. A preflight warning is in `state.warnings`, so the PR body lists it under "Skipped checks" like the `guidance` and `maint` ones; the plan does not exclude it.

## Guidance applied

None

## Task T5

Retrospective, references and documentation.

- Step 8 (retrospective, references, README, history and CLAUDE.md): `371a6a0`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "docs or doc_links or retro or hygiene or flow_skill or plugin_feedback"`: 959 passed. Two sentences of `flow.md` were tightened while that run was going; `test_requirements_docs.py`, `test_retro_agent.py` and `test_doc_links.py` ran again with them (149 passed), and the full suite below ran on the commit.
- `git grep -nE "answers are not passed" -- plugins CLAUDE.md ':(exclude)plugins/*/tests'`: prints nothing. Its exclude pattern does not leave out the files inside `tests/`, so the new test writes its needle as a regular expression (`answers\s+are\s+not\s+passed`), which also finds a wrapped line.

Deviations from the plan: None.

For the review: the `answers/<KEY>.json` row of `flow.md` words the second cause of `provisional` as "the listing held an unfinished blocker of the ticket", because the listing has no blockers for a ticket that is not eligible (see the note of task T1).

## Guidance applied

- G-dev-1

## Steps done

- Step 1, one place for the ticket source text and its hash: `f2ac6dd`
- Step 2, `provisional` stored with a preflight answer: `ef15e38`
- Step 3, a collected result read for a run that starts: `90e2fae`
- Step 4, the command `preflight_seed.py`: `0ba3b75`
- Step 5, the `preflight` counts in `run.json`: `a802caf`
- Step 6, the orchestrator skill: `6ea37d5`
- Step 7, the stage agents: `b704a00`
- Step 8, retrospective, references and documentation: `371a6a0`

## Verification

Run after step 8, at `371a6a0`.

- `env -u TYPESAFE_API_KEY uv run pytest`: 5807 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- The `git diff origin/main` check for changed `"version"` lines in the plugin and catalog manifests: prints nothing.

## Deviations from the plan

- Step 4 also changed `pyproject.toml`: the new entry stub is in the ruff `per-file-ignores` of the other stubs (task T2).

## Guidance applied

- G-dev-1
