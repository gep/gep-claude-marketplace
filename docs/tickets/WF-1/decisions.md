# Decisions

## 2026-12-19T14:30:35Z (plan)

- Question: plan approval
- Answer: auto-approved (--auto-approve)

## 2026-12-19T14:43:20Z (dev)

- Question: verification failed (expected): 16 failures in tests/test_flow_wait.py in the ticket worktree, pre-existing; FlowWaitRepo fake git returns a relative .git, which breaks in a linked worktree
- Answer: Skip in the worktree: run the full suite with test_flow_wait.py deselected, run test_flow_wait.py on its own in a fresh clone of the ticket branch in the scratchpad; if it passes there, record a warning and list it under Skipped checks; do not fix the helper in this PR (coordinator)
