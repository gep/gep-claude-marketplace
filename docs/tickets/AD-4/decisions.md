# Decisions

## 2026-12-22T10:24:21Z (spec)

- Question: Which config keys may the retrospective propose changes to?
- Answer: Seven named keys: only modeRules, riskPaths, devTier, design.rules, design.paths, setupCommand, formatCommand; commands are shown verbatim before acceptance.

## 2026-12-22T10:36:43Z (plan)

- Question: plan approval
- Answer: auto-approved (config)

## 2026-12-22T12:44:55Z (dev)

- Question: origin/main moved: it conflicts with this branch in plugin.json and marketplace.json, and its narrowed review fence (GH-73) does not cover config-proposals.json. Handle this in AD-4?
- Answer: Fix both in AD-4: merge main into this branch (main's versions, AD-4's descriptions) and add config-proposals.json to the review fence with a test, then rerun the tests and review the result.
