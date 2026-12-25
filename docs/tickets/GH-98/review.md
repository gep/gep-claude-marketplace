## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/requirements/requirements_pass.py:213 — after a scope failure only changed files directly in `preflight/` are deleted, so a changed `input/<KEY>.json` of a later batch (or a changed `answers/<KEY>.json`) stays and becomes the baseline of the new fingerprint; reproduced with `parallel: 1`: K-1's batch rewrites `input/K-2.json` and is refused, then K-2's agent reads the rewritten text and its result is accepted with an empty `scope` and cached under the real hash, so one injected ticket can steer the reading of another — also delete changed files under `input/` and `answers/` and do not accept a ticket whose input was deleted (or end the pass when `scope` is not empty, in code and in section 8 of the skill), and add a two-batch test to `test_flow_requirements.py`.
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:69 — for a settled ticket the judgement step no longer drops it for any unfinished dependency, but the pass can only record dependencies on tickets of the flow (the agent is told to use `others`, and `trimmed` drops every other key), so a ticket whose text names an unfinished dependency outside the flow (another epic, milestone or team) is now launched without any question, where `checks` mode drops it — limit the exemption to human work and to dependencies on tickets of the flow, judge a dependency outside the flow as before, say the same in `references/flow.md:18`, and pin it in `test_requirements_skill.py`.
- plugins/gated-dev-simple-workflow/tests/test_requirements_store.py:272 — `origin/main` has moved and now holds a hygiene check that fails on the ticket keys `OTHER-5`, `OTHER-1` (lines 272, 276, 288) and `OTHER-9` (`test_requirements_units.py:231` and `:239`); on the merged tree `test_hygiene.py::test_the_plugin_holds_nothing_the_list_does_not_allow` fails, so CI would fail although the merge reports no conflict in these files — use a prefix of the allow-list, for example `XPROJ-5`, `XPROJ-1`, `XPROJ-9`.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:65 — section 2 step 1 runs the smaller stop before every pick but the first one after the start pass, while section 8 (line 180) runs it only before a pick that follows a wake-up; with `max` above 1 the two disagree for the second slot of the initial fill, where a batch would also run beside the session just launched — use the section 8 wording in step 1.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/file_candidates.py:129 — `done` calls `_blocker_done` for every ticket (and blockers are now checked for tickets that are not ready for another reason), which runs a `git log --grep` over the remote history per ticket on every `candidates` call and every `wait` poll — compute `done` cheaply for the listing, or cache `auto_merged` per key within one pass.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py:52 — after the merge with `origin/main` a `plugin-feedback` issue that awaits acceptance stays in `sources` with an empty title (also in `others`), against the docstring "whose title may be shown"; it is not eligible, so its text reaches no agent (noted in the dev report) — add `and not self.issues.awaits_acceptance(issue)` to the filter when merging.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
