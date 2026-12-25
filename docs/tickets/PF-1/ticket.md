---
parent: PF-0
rank: 1
blockedBy: []
status: todo
---

# Preflight checks: logins and tools checked by commands, at the start and before each launch

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/97 (overview: issue #96)

Note: the version rule in the last section is superseded by "Versions (binding)" in CLAUDE.md (issue #65): never change a version by hand.

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 1 · blocked by: none

## Why

A flow runs for hours or days. A login that has expired (the GitHub CLI, a cloud CLI, a database client) is found only when a ticket run hits it, and that run then stops and waits for the developer. Whether a login is live is a fact a command can answer; no model is needed for it.

## What to build

1. **Config.** New key `flow.preflight`:

   ```json
   {
     "mode": "checks",
     "timeoutSeconds": 30,
     "checks": [
       { "name": "cloud login", "command": "cloudctl auth status", "fix": "cloudctl auth login" }
     ]
   }
   ```

   `mode` is `off`, `checks` (default) or `full` (`full` adds the requirements pass of the next ticket of this set; until that ticket lands it behaves as `checks`). `checks` is a list the developer writes; `fix` is optional text shown to the developer and is never run.
2. **Built-in checks**, always part of the list unless `mode` is `off`: the GitHub CLI is logged in, `origin/<base>` can be fetched, the account may push to `origin`.
3. **When they run.** At the start of `/ticket-flow` (section 1, after the status call) and again before every launch (section 2, step 4), so a login that expired during the wait is found before the next ticket starts.
4. **Where they run.** Each command runs where the approval gate and the permission rules see the exact command, as `setupCommand` does today, never hidden inside a script. The spec decides the exact shape; the results (`name`, `ok`, exit code, `at`) are stored in the flow state under `preflight.checks`.
5. **A failed check is a stop**, asked once with every failed check listed (name, command, the last lines of its output, `fix`): **Check again (recommended)** · **Launch anyway** · **Stop the flow**. While the flow waits unattended, a failed check before a launch also sends the notification of section 6. `Launch anyway` is recorded in the flow state with the reason of the pick.
6. **The plugin never logs in.** It never runs `fix`, never asks for a credential and never stores one.
7. `--status` shows the last result of every check. `--dry-run` runs the checks and reports them without stopping.
8. SKILL.md (sections 1, 2, 4, 5, 6), `references/flow.md`, `references/config.md`, the config template and the README are updated.

## Out of scope

A login that expires inside a running ticket session. Checks chosen per ticket (the requirements pass adds the mapping). Any login, token refresh or credential storage.

## Acceptance criteria

- With the default config the three built-in checks run at the start and before each launch; `mode: "off"` runs none.
- A failing declared check stops before the launch with its name, command and `fix`; after `Check again` with a passing check the launch goes on.
- A check that runs longer than `timeoutSeconds` counts as failed and says so.
- No `fix` text is ever executed (test with a `fix` that would leave a marker file).
- The template lists `flow.preflight` with its defaults (`test_config_template_lists_every_key_with_the_defaults`).

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.

