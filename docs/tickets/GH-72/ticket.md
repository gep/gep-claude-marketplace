---
parent: AD-0
rank: 10
blockedBy: []
status: todo
---

# Docs and docstring say "the four guidance files" but there are five roles

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/72 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

The error table of the `--retro` check says a path "other than the four guidance files" is rejected, and the `RetroCheck` docstring says "Allowed are the four guidance role files". `GuidanceRoles.ROLES` is `("spec", "design", "plan", "dev", "review")`, five roles, and `guidance.py init` creates five files (PR #64 added all five).

- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`, the `changed outside the allowed paths` row of the `--retro` error table.
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`, docstring of `RetroCheck`.

## Expected

Both say "the five guidance role files" (or name the roles), matching `GuidanceRoles.ROLES`. A test could pin the count to `len(GuidanceRoles.ROLES)`.

## Where

- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_roles.py`

## Found in

`docs/workflow/dogfood-1.md` (Defects, #3), ticket AD-2, issue #55.
