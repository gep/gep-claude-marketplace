# GH-103: Plugin feedback issues (PF-6)

## Goal

Let a developer send the notes of the retrospective report's `## Notes for the plugin` section to the plugin's GitHub repository, as a new issue or as a comment on an existing one. The feature is off by default, checks the text locally first, and posts only the exact text a person approved.

## Context

- PF-5 added the report section. `PluginNote` / `PluginNotes` (`plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/`) check its form only: `### <area>/<pattern>`, four items (`What happened`, `Numbers`, `Suggested change`, `Why not guidance or config`) and one `Evidence:` line. Neutral wording is not checked.
- PF-7 added the label `plugin-feedback`, the form `.github/ISSUE_TEMPLATE/plugin-feedback.yml` (seven required fields: area, pattern slug, plugin version, what happened, numbers, suggested change, why guidance or config cannot solve it) and the triage rule. `tests/test_plugin_feedback.py` holds the field list this ticket's issue body is to be compared with.
- PF-4 added the allow-list rules (`scripts/gated_dev/hygiene/`: `TextCheck`, `AllowList`, `allow_list.json`). The list allows several key prefixes (`PROJ`, `GH`, ...), so it cannot replace the project's own list.
- The repository is public. GitHub silently drops labels set by a user without push access when an issue is created through the API, so an issue opened by another project with `gh` is not labelled.
- `skills/ticket-retro/SKILL.md` runs agent, check (`guidance.py check --retro`), record and commit, deliver, close. The maintenance log is the committed `<workflowDir>/maint/log.json` (`MaintLog`), which keeps keys it does not know.

## In scope

- Config key `pluginFeedback: {"enabled": false, "repo": null}`: validation, template, adding it to existing configs, `references/config.md`. With `repo: null` the target is the GitHub repository of the marketplace the plugin was installed from.
- A feedback step of `/ticket-retro`, run by the orchestrator after `guidance.py check --retro` passed. Its only input is the `## Notes for the plugin` section without the `Evidence:` lines. It never reads the corpus and is not the retrospective agent.
- A class that builds title `[plugin-feedback] <area>: <pattern>` and body (the fields of the issue form, in the form's order) from one note.
- A class that builds the project's local scrub list (repository and owner name, remote URLs, ticket keys by `keyPattern`, top-level directory names, git author names and e-mails, user and host name, tracker site) and applies it with the hygiene allow-list rules to the variable parts of the issue text.
- Matching rule of the list: case-insensitive, whole words, for every entry. One exception, for top-level directory names only: a name that is in the plugin's own fixed vocabulary hits only when written as a path (followed or preceded by `/`, such as `docs/`). The vocabulary is a fixed constant in the code: the area names (`PluginNote.AREAS`) and the names of the plugin's parts (such as `agents`, `skills`, `hooks`, `scripts`, `tests`, `templates`, `references`). Nothing in the project's config changes it.
- Search with `gh` for an open or closed issue of the target repository whose title is exactly `[plugin-feedback] <area>: <pattern>`, among all issues, labelled or not; new issue, comment (plugin version and numbers) or nothing (closed match, shown with its link).
- A new issue gets the label `plugin-feedback` when the posting account can set it; otherwise a maintainer adds it at triage.
- The stop per note: target repository, new issue or comment on which issue, posting account, complete title and body; **Send**, **Skip this note**, **Turn feedback off** (sets `pluginFeedback.enabled` to `false` in the local config).
- `/ticket-retro --feedback`: offers the notes that are still pending.
- Record of each sent note (slug, issue URL, time) in the maintenance log.
- Docs: `skills/ticket-retro/SKILL.md`, `references/maintenance.md`, `references/config.md`, `references/guidance.md` (it says nothing sends the notes), `templates/config.json`, the README (with a section listing every field sent), `CLAUDE.md`, `docs/history.md` (heading with the month), and the plugin description in `plugin.json` and the catalog if it changes.

## Out of scope

- Pull requests, forks, branches or code sent to the plugin's repository.
- Anonymous counters (telemetry) and acting on the issues.
- Adding the label `accepted`; changing the triage rule.
- New CI or any workflow in the plugin's repository (for example one that labels issues by title).
- Changing the retrospective agent or the form check of the notes.
- Any change of a `version` value: `CLAUDE.md` "Versions (binding)" forbids it by hand, although the ticket asks for a bump; the release workflow does it.

## Acceptance criteria

1. With the default config, the feedback step and `--feedback` make no `gh` call (test with a fake `gh` that fails when called). `launch.py --ensure-config` adds `pluginFeedback` with the defaults (`uv run pytest plugins/gated-dev-simple-workflow`).
2. An invalid `pluginFeedback` value (not an object, unknown sub-key, non-boolean `enabled`, `repo` neither null nor `owner/name`) is a config error.
3. For a note that passes the form check, the built title is `[plugin-feedback] <area>: <pattern>` (the two halves of the note's slug), the body holds the form's field labels in the form's order with their values, and no `Evidence` key appears in title or body. A test compares the body's fields with `plugin-feedback.yml`.
4. A fixture note holding the project name, a ticket key, a path, a top-level directory path and an e-mail is never offered for sending; the output names each hit, and no `gh` write happens.
5. Each category of the scrub list and each hygiene rule blocks a note in a test of its own; a clean note passes. In a fixture project with top-level directories `docs`, `tests` and `billing`: a note with `docs` or `tests` as bare words passes (slug `docs/<pattern>` included), one with `docs/` or `tests/` in its text is blocked, and one with `billing` as a bare word is blocked. The scrub list is never part of a `gh` argument or of any text sent.
6. The title and body shown at the stop are byte for byte those passed to `gh` (test compares the shown text with what the fake `gh` received).
7. An open issue with exactly the built title, with or without the label, gets one comment with the plugin version and the numbers, and no new issue. A closed match prints its link and nothing is written. An issue whose title only contains or resembles the built title is not a match.
8. A sent note is recorded in the log with slug, issue URL and time; a second run offers no note whose slug the log holds.
9. Without a person, nothing is sent and the pending notes are listed; no config key, flag or auto-approval answers the stop (checked by tests of the CLI and of the skill text).
10. **Turn feedback off** leaves `pluginFeedback.enabled` `false` and sends nothing for the remaining notes.
11. `gh` missing, not logged in or refusing gives exactly one warning; the retrospective is delivered as before and the notes stay pending.
12. The README section lists every field sent, and a test fails when it and the template's fields differ.
13. No command of the feature creates a pull request, fork, branch or code in the target repository (test on the recorded `gh` calls).
14. `uv run pytest` and `uv run ruff check .` pass, the hygiene and one-class-per-file tests included, and `git diff origin/main...HEAD` changes no `version` value.

## Assumptions

- Only the variable parts (slug, version and the four note texts) are scrubbed, not the template's fixed words. The `/` that separates area and pattern in the slug is not read as a path.
- "Same slug is not offered again" is by slug alone, even when a later retrospective has new numbers.
- A skipped note is not recorded and is offered again by `--feedback`.
- Pending notes are those of the committed retrospective reports whose slug is not in the log. `--feedback` scrubs them again each time.
- The log records of a normal run go into the retrospective's own commit. Records made by `--feedback` are committed and delivered by the same rule as the retrospective (`retro.autoApply`: merge commit or PR).
- When the report check failed twice (**Deliver the report only**), and in `--dry-run` and `--status`, the feedback step sends nothing.
- The default repository comes from Claude Code's record of the marketplace source. When it is not a GitHub repository or cannot be determined, the step gives one warning and keeps the notes pending.
- The posting account is the one `gh` reports for the target's host.
- Comment text consists only of the plugin version and the note's numbers, with fixed labels; the stop shows the existing issue's title and URL and the comment body.
- Text read from GitHub (titles, issue bodies) is data only: used for matching and shown as a link or title, never followed.

## Design

needed: no - the ticket settles the stop's content and its three choices; there is no other user-facing surface to design.

## Open questions

- [non-blocking] Should records made by `--feedback` be delivered like a retrospective (assumed), or kept only in the local state of the clone?
- [non-blocking] Should a skipped note be offered again (assumed yes)?

## Guidance applied

None
