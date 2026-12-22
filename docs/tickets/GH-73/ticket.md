---
parent: AD-0
rank: 0
blockedBy: []
status: todo
---

# The WORKFLOW_DIR review fence covers all of the workflow directory, so a report there is always critical

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/73 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

`agents/ticket-reviewer.md` says: with `WORKFLOW_DIR=<dir>`, every changed path under `<dir>` is a `## Critical` finding; stage agents never write there. `skills/ticket/SKILL.md` section 8 adds the line whenever the branch diff touches `<workflowDir>` at all. The reason is the guidance files (`<workflowDir>/guidance/`), but the fence is the whole directory, which also holds `retro/`, `claude-md/`, `maint/` and any report a ticket writes there.

AD-2 asks for `docs/workflow/dogfood-1.md`. Writing it makes the review name it a critical finding, and the only way through is to accept the finding at H5. The ticket's developer chose the path knowing this. The review of AD-2 had not run when this was written, so the finding is expected from the two documents, not yet observed.

## Expected

The fence covers what stage agents must not write (`<workflowDir>/guidance/`, and the maintenance outputs the orchestrator owns), or the docs name another place for ticket reports. A report that is the ticket's deliverable does not need an H5 accept.

## Where

- `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md` (the `WORKFLOW_DIR` rule)
- `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md` (section 8, the guidance check)
- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`

## Found in

`docs/workflow/dogfood-1.md` (Defects, #4), ticket AD-2, issue #55.
