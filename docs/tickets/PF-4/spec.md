# PF-4 spec: allow-list hygiene test

## Goal

CI fails when a tracked text file of this public repository holds a ticket key, URL, e-mail address, machine-local path, MCP server name or provider name that is not covered by a reviewed allow-list. The check only reports; it never edits.

## Context

- CLAUDE.md, "Public repo hygiene (binding)", is today enforced only in part: `plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py` (Markdown of one plugin) and the MCP and provider checks in `plugins/destructive-guard/tests/test_jev_prompt.py` (prompts).
- The `python` job of `.github/workflows/test.yml` already runs `uv run pytest` on every pull request, forks included, without a secret.
- The two plugins are independent: each test suite runs on its own, with its own helper package. CLAUDE.md says the repo root has no tests of its own.
- A later ticket of this set (the feedback step) applies the same rules to outgoing text, so they must be usable on a plain string and from shipped plugin code.
- A first scan of the tree shows what the lists must cover on purpose:
  - test keys with short or odd prefixes (`A-1`, `K-1`, `XPROJ-1`, `OLD-1`);
  - real third-party hosts (documentation sites, package indexes, the classifier service);
  - templated and invented hosts in tests (`{port}`, `.test`, `.invalid`, loopback, userinfo forms);
  - placeholder home directories and `/tmp`, `/var`, `/opt` paths in test data;
  - made-up MCP servers beyond the ones `test_no_named_mcp.py` allows;
  - the excluded provider names in CLAUDE.md itself, in a test that forbids them and in an old dev report under `docs/tickets/`.

## In scope

- Rule classes, one per rule, that take a text and the allow-list and return findings (line, matched text, rule). They read neither git nor the file system, so text that is not a file can be checked too.
- The six rules:
  - `ticket-key`: `LETTERS-number` whose prefix is neither an allowed prefix (the placeholders and this repo's own sets) nor a listed look-alike (`UTF-8`, `ISO-8601`, `SHA-256` and the like).
  - `url`: a host that is not allowed; for GitHub (web, API, raw content and SSH remote forms) also an owner and repository pair that is not allowed.
  - `email`: an address that is not an allowed placeholder. The userinfo part of a URL is not reported as an e-mail address.
  - `local-path`: an absolute path under a home directory or another machine-local root (`/Users`, `/home`, `/root`, `/private`, `/var`, `/tmp`, `/opt`, `/Volumes`, `/mnt`, a Windows drive) that is not an allowed placeholder. `~/...`, repo-relative paths and system paths such as `/dev/null` or `/usr/bin/env` are not findings.
  - `mcp-server`: a tool name `mcp__<server>__...` whose server is not a listed made-up name. Matchers and templates such as `mcp__.*` are not findings.
  - `provider`: a provider CLAUDE.md excludes by name, matched without regard to case.
- One allow-list file per plugin. The one of `gated-dev-simple-workflow` ships with the plugin, next to the rule classes, so the feedback step can use both; the one of `destructive-guard` is in its `tests/` directory.
- One tree test per plugin over every tracked text file of that plugin (`git ls-files`).
- Repo-level files (every tracked file outside `plugins/`, including CLAUDE.md, the README, `docs/`, `.github/` and `release/`): a second test in the `gated-dev-simple-workflow` suite, with that plugin's list.
- Fixing the offenders of the current tree, or adding them to a list.
- `test_no_named_mcp.py` stays and keeps running unchanged.
- CLAUDE.md "Public repo hygiene" names the new tests and the list files; a plugin README is updated only where its content would otherwise be wrong.

## Out of scope

- Judging whether a change is generic in substance.
- Rewriting or stripping anything automatically.
- An LLM review in CI.
- The feedback step itself (a later ticket of this set).
- Checking commit messages, branch names, PR texts or git history.
- Changing any version number (CLAUDE.md "Versions (binding)" supersedes the ticket's last section).

## Acceptance criteria

1. `uv run pytest` passes on the final tree, and `uv run ruff check .` is clean.
2. `uv run pytest plugins/destructive-guard` and `uv run pytest plugins/gated-dev-simple-workflow` each pass on their own, and each runs its plugin's tree test.
3. For each plugin, a test feeds a fixture with one offender of each of the six kinds to the check and gets exactly six findings, each formatted as one line holding the file, the line number, the matched text and the rule name.
4. A tree test that fails prints every finding of its files in one run, one line each, in the format of criterion 3.
5. Adding to a tracked shipped file of either plugin an unknown key prefix, an unknown host, an unknown GitHub owner or repository on the GitHub host, or an unknown MCP server name makes that plugin's tree test fail. The same holds for a repo-level file and the repo-level test.
6. Every tracked text file belongs to exactly one tree test. A test fails if a directory under `plugins/` has no hygiene test. Binary files are skipped.
7. Look-alikes listed for `ticket-key`, the URL userinfo form, `~/...` paths and `mcp__.*` produce no finding (unit tests).
8. The list files are the only place where something is allowed. There is no per-line escape marker: a comment in a checked file cannot suppress a finding.
9. An exemption, where one is needed, names the file, the rule and the matched text in the list file; the same text in another file is still a finding.
10. Each rule can be run on a plain string without a git repository (unit test).
11. The check needs no secret, no network and no environment variable, and runs as part of the existing `python` job; `.github/workflows/test.yml` needs no new step.
12. `test_no_named_mcp.py` is unchanged and passes.
13. CLAUDE.md "Public repo hygiene" names the tests and says where the lists are.
14. No version field changes.

## Assumptions

- "One place" for the repo-level files is the `gated-dev-simple-workflow` suite, because the repo root has no tests and that plugin holds the rules the feedback step will use. A run of `destructive-guard` alone does not check repo-level files.
- Plugin independence is kept the same way as for the testkits: `destructive-guard` has its own copy of the rule classes under its `tests/`, and neither plugin imports from the other. A test in one of the suites keeps the two copies of the rule logic equal, and is skipped when the other plugin is absent. The lists may differ.
- Committed stage files under `docs/tickets/` are tracked text and are checked like any other file, this spec and the later stage files included. Offenders in old ones are reworded or listed.
- A text that must name an excluded provider (CLAUDE.md, the list files, the tests that forbid it) is covered by exemptions as in criterion 9 rather than by allowing the word everywhere. A list file cannot exempt itself line by line, so its own entries are treated as allowed within that file only.
- A new key prefix, host or name becomes valid by editing a list file in the same PR; review of that diff is the control.
- Offender fixtures are assembled at run time or listed, so the test sources do not fail the tree scan.
- The rules are pattern based. A leak that matches none of the six patterns (a bare product or project name) is not caught.

## Design

needed: no - tooling and tests only; nothing a user sees or operates changes.

## Open questions

- [non-blocking] Copies of the rule classes in two places, or one repo-level module imported by both test suites? Recommended and assumed: copies with an equality test, because shipped plugin code cannot import from outside its plugin and each plugin's tests run on their own.
- [non-blocking] Are file-scoped exemptions (criterion 9) acceptable next to "no per-line escape marker"? Recommended and assumed: yes, since they are reviewed entries in the list file, and without them CLAUDE.md could not name the providers it excludes.

## Guidance applied

None
