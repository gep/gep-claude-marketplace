# Decisions

## 2026-12-25T18:48:48Z (plan)

- Question: plan approval
- Answer: auto-approved (config)

## 2026-12-25T19:00:26Z (dev)

- Question: origin/main moved during the run (GH-102 merged and released), so the version check of the plan (git diff origin/main -- <manifests>) reports the version change of main itself; which form applies?
- Answer: orchestrator, not a developer decision: use the form of spec criterion 13, git diff origin/main...HEAD -- <manifests>; do not merge or rebase the base branch
