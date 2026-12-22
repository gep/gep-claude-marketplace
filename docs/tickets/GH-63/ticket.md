---
parent: AD-0
rank: 8
blockedBy: []
status: todo
---

# Solid GitHub issue support as a ticket source (not only files and Jira)

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/63 (not part of the AD set; run in the AD-0 flow)

## Problem

`gated-dev-simple-workflow` takes a ticket from two sources: a ticket file (`docs/tickets/<KEY>/ticket.md`) or a Jira issue (`tracker` in the config). A project that tracks its work in GitHub issues has to copy each issue into a ticket file by hand, and nothing moves the issue as the run progresses.

## Goal

GitHub issues are a first-class ticket source, on the same level as ticket files and Jira.

## Scope (to be refined in the spec)

- `/ticket <issue>`: fetch the issue into `ticket.md` and run the normal pipeline.
- Status over the run (in progress, in review, done): reflected on the issue, for example with labels, assignee, a comment, and closing it through the PR (`Closes #n`) or after an auto-merge.
- `/ticket-flow`: pick the next ready issue from a set (sub-issues of a parent, a milestone or a label), with the same pick rules as today (`rank`, `blockedBy`, `status`).
- Config: a GitHub value for `tracker`, documented in `references/config.md`, with a reference file next to `references/jira.md`.
- The stage agents stay tracker-free; only the orchestrator talks to GitHub (`gh`).
- Tests and README updated.

## Open questions

- Ticket key format for an issue (`#12`, `GH-12`, ...) and the resulting ticket directory and branch names.
- How "blocked by" and the parent/child relation are read (sub-issues, task lists, issue dependencies).
- Which status signals to write on the issue, and which of them are configurable.
