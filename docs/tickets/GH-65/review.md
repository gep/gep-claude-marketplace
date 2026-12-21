# Review GH-65: bump versions in CI after merge, never in PRs

Scope reviewed: `git diff origin/main...HEAD` (release tooling under `release/`, `.github/workflows/release.yml`, the `version-guard` job in `test.yml`, CLAUDE.md, README.md, `pyproject.toml`, five de-pinned gated-dev tests plus `gd_testkit/release_notes.py`). Checked against spec.md (AC 1-9), plan.md (steps 1-16) and dev-report.md. Recorded deviations (module `git_hub_pulls.py`, tag cleanup before fetch, restore on failed check, CLI root detection) stay inside the planned files and are acceptable.

Verified by the reviewer:
- `uv run pytest release` plus the five rewritten gated-dev test files and `test_one_class_per_file.py`: 309 passed; `uv run ruff check .`: clean.
- No `version` value changed in `.claude-plugin/` or `plugins/*/.claude-plugin/` (AC 9). `run.json` was not touched. No path under a workflow dir changed.
- On the real history, `git rev-list --first-parent origin/main -- plugins/<p>/.claude-plugin/plugin.json` returns the `--no-ff` merge commits that changed the version (`822024d` for gated-dev, `79dbbca` for destructive-guard), so the fallback base for the first release is correct.
- Workflow: push to `main` plus `workflow_dispatch`, `contents: write`, non-cancelling `concurrency`, `chore(release):` skip, `GITHUB_TOKEN` as `GH_TOKEN` (matches DECISIONS), atomic push with three attempts, no `${{ }}` inside `run:` blocks. The guard compares parsed JSON at the merge-base with head, so a release landing on `main` or a PR merging `main` in does not fail it.
- CLAUDE.md has `## Versions (binding)`; no tracked file outside `docs/tickets/` (historical stage files) and the release docs mentions bumping a version.

## Critical

None

## Important

None

## Minor

- README.md:113 — "one run at a time (a later push waits, nothing is cancelled)" is not quite what GitHub does: a concurrency group keeps at most one pending run, and a newer push cancels an older run that is still waiting (only the running one is never cancelled). This does no harm, because the newest run releases everything since the last tag, but the text is misleading — reword to "a newer push replaces a run that is still waiting; a running release is never cancelled".
- README.md:129 — the Releases section does not say that a commit pushed straight to `main` without a pull request takes its level from the commit subject. This covers `/ticket` auto-merge (`Ticket-Merge`) and retro merges (`Maint-Merge`): a `Merge ...` subject gives patch, and no `release:*` label can be set. Add one sentence saying so.
- release/tests/test_history.py:49 — the fallback tests change the version only in direct commits, but real `main` records version changes in `--no-ff` merge commits. The reviewer checked by hand that the real history works, but no test covers it — add a case where `set_version` runs on a branch merged with `merge_branch`, and assert that `LastRelease.commit()` returns the merge commit.
- release/marketplace_release/release_run.py:960 — `_plan()` and `_commit_and_tag(plan)` have no type hints, unlike the rest of the package — annotate them with `ReleasePlan | None` and `ReleasePlan`.

VERDICT: PASS
