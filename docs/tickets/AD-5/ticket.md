---
parent: AD-0
rank: 6
blockedBy: [AD-3]
status: todo
---

# Opt-in anonymous telemetry across installs

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/58 (overview: issue #52)

## Why

One project gives about ten tickets per window: too few to tell whether a stage, a tier or a default earns its cost. The shipped agent files and defaults are the same for every project and no per-project retrospective can change them. Anonymous numbers from many installs can show the plugin author what to change.

## What to build

1. **Off by default.** Config key `telemetry: { "enabled": false, "endpoint": null, "key": null }`. Nothing is sent until `enabled` is `true` and an endpoint is set. `/ticket` section 0 mentions the option once; it never asks again.
2. **What is sent**, one event per finished run and one per maintenance session, built from `run.json` (version 2, see the run-record ticket): plugin version, mode and raises, tiers and promotions, stage durations, tokens when known, review rounds, finding counts, stop counts by stage, PR feedback rounds, delivery, number of guidance rules per role, rules applied (counts only), an install id (random, stored locally, not derived from anything).
3. **What is never sent:** repository name or URL, paths, ticket keys, titles, any text of a ticket, rule, finding or commit, user or host names. A test builds an event from a fixture full of such text and asserts none of it is in the payload; the event schema is an allow-list class.
4. **Transport.** One class `TelemetrySink` posting JSON over HTTPS with the standard library, 2 s timeout, never retried, never a stop: a failure is one warning in the run state. First backend: a PostHog-compatible capture endpoint; the endpoint and key are config, so any collector that accepts the JSON works.
5. **Inspectable.** `run_record.py telemetry --key KEY --dry-run` prints the exact payload. The README has a section listing every field.

## Out of scope

Dashboards and the analysis itself. Any use of telemetry inside a project's own retrospective.

## Acceptance criteria

- With the default config no network call is made (test with a sink that fails when called).
- The payload contains only allow-listed fields; the leak test passes.
- An unreachable endpoint adds one warning and does not slow the run by more than the timeout.
- The README section and the allow-list are kept in sync by a test.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
