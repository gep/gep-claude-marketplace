# Review: PF-1 Preflight checks for /ticket-flow

## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:37 — in a GitHub flow `candidates` runs `gh` before both preflight passes (section 1 step 3, section 2 step 1), so an expired GitHub login ends there, without the `GitHub CLI login` question, its `fix` or the notification after a wake-up; no ticket is launched and the placement follows the spec — in a follow-up, on a failed `candidates` call run a preflight pass (or show the `gh auth login` hint and notify after a wake-up).
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:124 — the `--dry-run` bullet does not say that a failed check still counts as "go on", while section 1 step 5 ends the flow on any pass that does not — add "a failed check does not stop a dry run" to the bullet.
- plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md:106 — it is not said whether a failed check covered by a **Launch anyway** from the start still notifies after a wake-up (the line is sent "before the question is asked", and there is no question) — say that a covered pass sends none, or that it does.
- plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md:35 — "adds the keys it lacks with their defaults" no longer holds for sub-keys of an existing `flow` (the same sentence is in plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:43); the dev report records the first one — add "sub-keys of an existing `flow` or `tracker` excepted" to both.

## Guidance applied

None

VERDICT: PASS
