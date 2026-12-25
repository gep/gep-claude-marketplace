## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/requirements/requirements_pass.py:159 — the clean-up after a scope check fails open when `collect` itself errors, and the agent being checked can cause that with its Write tool; reproduced twice: (a) junk in `scope/<flow>.json` makes `collect` stop with "no usable fingerprint", so a planted `.git/hooks/post-checkout` is not reported and a rewritten stored result of another ticket is listed as `cached` at the next start; (b) a file written below the agent's own result path (which makes it a directory) makes `_store` (line 214) raise on the removal before the changed files are deleted, so the rewritten result stays — treat a missing or unusable fingerprint as a scope failure (delete the pass files `<KEY>.json`, `input/` and `answers/` before raising, and say in the message that the checkout and the git hooks have to be checked), delete the changed files before the refused results and do not let one failed removal stop the others, and add both cases to `test_flow_requirements.py`.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:65 — section 2 step 1 runs the smaller stop before every pick but the first one after the start pass, while section 8 (line 180) runs it only before a pick that follows a wake-up; read literally, step 1 also asks for `requirements --before-launch` (which writes) in the second slot of the initial fill and in the pick of `--dry-run` — use the section 8 wording in step 1.
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:24 — the authorisation sentence lost its separator: "(section 1 step 6) running the preflight checks" joins two permissions into one — put a comma before "running".
- plugins/gated-dev-simple-workflow/skills/ticket/references/flow.md:252 — the known limits do not say that the result files of all tickets of one batch are exempt from the scope check, so an agent can overwrite the result of a ticket read beside it and that is accepted — add this limit.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/file_candidates.py:129 — `done` calls `_blocker_done` for every ticket, which runs a `git log --grep` over the remote history per ticket on every `candidates` call and every `wait` poll — compute `done` cheaply for the listing, or cache `auto_merged` per key within one pass.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py:52 — after the merge with `origin/main` a `plugin-feedback` issue that awaits acceptance stays in `sources` with an empty title (also in `others`), against the docstring "whose title may be shown"; it is not eligible, so its text reaches no agent — add `and not self.issues.awaits_acceptance(issue)` to the filter when merging.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
