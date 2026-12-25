---
parent: PF-0
rank: 2
blockedBy: []
status: todo
---

# Allow-list hygiene test: CI fails on anything outside the placeholder vocabulary

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/100 (overview: issue #96)

Note: the version rule in the last section is superseded by "Versions (binding)" in CLAUDE.md (issue #65): never change a version by hand.

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 2 · blocked by: none

## Why

This repository is public, and CLAUDE.md forbids the names of any source project here. Today only a few tests enforce that (`test_no_named_mcp.py`, the generic MCP names in `prompts/*.json`); the rest is a rule people and agents have to remember (see also #71). Once other projects send feedback here, the risk grows.

CI cannot know which project a change came from, and a list of forbidden project names in a public repo would itself leak them. So the check is an allow-list: it knows the placeholder vocabulary and fails on anything outside it.

## What to build

1. **One test per plugin** (and one place, decided in the spec, that covers the repo-level files: CLAUDE.md, the README, `docs/`, `.github/`), over every tracked text file. It fails on:
   - a ticket key (`LETTERS-number`) whose prefix is not in the allowed list (the placeholders and this repo's own sets), with a second list for look-alikes such as `UTF-8`, `ISO-8601`, `SHA-256`;
   - a URL whose host, or for GitHub whose owner and repository, is not in the allowed list;
   - an e-mail address other than the allowed placeholders;
   - an absolute path under a home directory, or any other machine-local absolute path;
   - a tool name `mcp__<server>__...` whose server is not one of the made-up names;
   - a provider CLAUDE.md already excludes by name.
2. **The lists** live in one reviewed file per plugin; a new entry is a visible change in a PR. There is no per-line escape marker.
3. **Failure output**: file, line, the matched text and the rule, one line each.
4. The check runs in the existing `python` job of `.github/workflows/test.yml` as part of `uv run pytest`. It needs no secret, so it runs for PRs from forks too.
5. `test_no_named_mcp.py` becomes part of it or keeps running next to it; the spec decides. CLAUDE.md's "Public repo hygiene" section names the test.
6. The rule classes are written so the feedback step of this set can use the same rules on its outgoing text.

## Out of scope

Judging whether a change is generic in substance; a rule can name nothing and still fit one project only. Stripping or rewriting anything: CI fails, it never edits. An LLM review in CI.

## Acceptance criteria

- The current tree passes, after the offenders the first run finds are fixed or the lists are extended on purpose.
- A fixture with one offender of each kind fails with one line per offender.
- Adding an unknown key prefix, host or MCP server name to a shipped file fails the `python` job.
- Each plugin's test runs on its own (`uv run pytest plugins/<name>`).

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.

