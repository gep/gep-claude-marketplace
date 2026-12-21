# Decisions

## 2026-12-21T15:29:49Z (spec)

Question: How may the release workflow push the release commit and tags to main?

Answer: GITHUB_TOKEN with permissions contents: write (main has no branch protection or rulesets as of now; README documents swapping in an app token if protection is added later).

## 2026-12-21T15:37:40Z (plan)

Question: plan approval

Answer: auto-approved (config)
