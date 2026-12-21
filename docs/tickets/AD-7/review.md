## Critical

None

## Important

- plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md (the `## Scheduling` yaml example, workflow-level `env:` block, `PLUGIN: ${{ runner.temp }}/gep-claude-marketplace/...`) — the `runner` context is not available in a workflow-level `env:` (only `github`, `secrets`, `inputs` and `vars` are), so GitHub Actions rejects the workflow with "Unrecognized named-value: 'runner'" and the example does not run as written; the test only compares strings, so it cannot catch this (the stated purpose of AC 11 is a working example) — build the path from `github.workspace`/a fixed relative path, or set it in a step (`echo "PLUGIN=$RUNNER_TEMP/gep-claude-marketplace/plugins/gated-dev-simple-workflow" >> "$GITHUB_ENV"` before the first use), and update the matching assertion in `tests/test_scheduling_example.py::test_the_example_grants_what_the_sessions_need`.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md (same example, `git clone --depth 1 https://github.com/gep/gep-claude-marketplace`) — the plugin is cloned unpinned, so a scheduled job runs whatever is on the default branch; say in the text that a project should pin a tag or commit (`--branch <tag>`).
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md (section 9d step 4, host `plain`) — a developer who merely works in a plain terminal (no Orca or iTerm2) now gets a full retrospective inline in the ticket session after a merge, before the worktree cleanup of step 5; this follows AC 10 and the open-question assumption, but README or `maintenance.md` could say that the trigger is blocking on a plain host and that `retro.enabled: false` turns it off.
- plugins/gated-dev-simple-workflow/scripts/run.sh — a repository whose git common dir is not `<checkout>/.git` (submodule, `GIT_DIR` set elsewhere) skips the `.gep-sw-venv` step silently and falls back to `python3.14`/`python3`; this is the documented assumption, so no change is needed, but a line in the README would save a support question.

Verification run by the reviewer: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` 1764 passed; `uv run ruff check .` passed; `claude plugin validate .` passed. No change to `run.json` or to files under the workflow directory; versions are consistent (plugin 1.8.0, catalog entry 1.8.0, `metadata.version` 1.9.0). All 13 acceptance criteria have code and tests; the single finding is in the documented CI example.

VERDICT: CHANGES_REQUIRED
