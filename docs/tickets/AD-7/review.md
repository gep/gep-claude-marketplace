## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md (`## Scheduling` example, `git clone --depth 1 https://github.com/gep/gep-claude-marketplace`) — the plugin is cloned unpinned, so a scheduled job runs whatever is on the default branch — say in the text that a project should pin a tag or commit (`--branch <tag>`).
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md (section 9d step 4, host `plain`) — on a plain host the retrospective now runs inline and blocks the ticket session before the worktree cleanup — README or `maintenance.md` could say that the trigger is blocking on a plain host and that `retro.enabled: false` turns it off.
- plugins/gated-dev-simple-workflow/scripts/run.sh — a repository whose git common dir is not `<checkout>/.git` (submodule, `GIT_DIR` set elsewhere) skips the `.gep-sw-venv` step silently and falls back to `python3.14`/`python3`; documented assumption, a README line would save a support question.

Review round 2 (subject: the fix `de1c109` for the round 1 finding, with the full `origin/main...HEAD` diff re-read as context). The round 1 `## Important` finding is fixed: the `runner` context is gone from the workflow-level `env:` of the CI example, `PLUGIN` is written to `$GITHUB_ENV` in the install step right after the clone and before its first use, a sentence under the example says why, and the new test `test_plugin_is_set_in_a_step_before_its_first_use` checks the three points (no `${{ runner.`, no `PLUGIN:` env key, setter after the clone and before the first use). No other file changed in the fix; the dev report records it.

Verification run by the reviewer: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` in `plugins/gated-dev-simple-workflow`: 1765 passed; `uv run ruff check .` passed; `claude plugin validate .` passed. No change to `run.json`, to files under the workflow directory or outside the plugin, CLAUDE.md, marketplace and `TICKET_DIR`; versions consistent (plugin 1.8.0, catalog entry 1.8.0, `metadata.version` 1.9.0). All 13 acceptance criteria have code and tests; no schema, dependency or security change.

VERDICT: PASS
