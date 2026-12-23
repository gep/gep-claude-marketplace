# Decisions

## 2026-12-22T16:15:16Z (spec)

**Question:** What limits apply before the session pushes a conflict resolution without asking (a cap on rounds per PR, and whether light runs ask first)?

**Answer:** Cap 5, light resolves: after 5 resolved rounds on one PR the session asks; light runs resolve without asking, like the other modes.

## 2026-12-22T16:15:32Z (spec)

**Question:** Should the cap on conflict resolution rounds per PR be fixed? (change requested by the developer)

**Answer:** No: 5 is the default, and the cap is configurable in the project config.

## 2026-12-22T16:20:58Z (plan)

**Question:** plan approval

**Answer:** auto-approved (config)
