---
tracker: github
url: https://github.com/gep/gep-claude-marketplace/issues/103
labels: [enhancement]
status: Backlog
fetchedAt: 2026-12-25T20:01:11Z
---

# [PF-6] Plugin feedback issues: local scrub, approval of the exact text, open or add to an issue

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 7 · blocked by: [PF-4](https://github.com/gep/gep-claude-marketplace/issues/100), [PF-5](https://github.com/gep/gep-claude-marketplace/issues/101), [PF-7](https://github.com/gep/gep-claude-marketplace/issues/102)

## Why

The shipped agent files and defaults are the same for every project, and one project cannot tell whether a problem is its own or the plugin's. When several projects report the same pattern, the maintainer can act on it. The retrospective already writes such observations down (`## Notes for the plugin`); this ticket brings them to the plugin's repository, as issues, with the developer's approval each time.

The session that writes the note has read a project's tickets, which may be private, and the target is a public repository. Anything posted there cannot be fully taken back. So the text is checked locally, a person approves the exact text, and nothing is ever sent automatically.

## What to build

1. **Off by default.** Config key `pluginFeedback: { "enabled": false, "repo": null }`; `repo` defaults to the repository of the marketplace the plugin was installed from.
2. **A step of `/ticket-retro`**, after the report passed `guidance.py check --retro`. It is not the retrospective agent and never reads the corpus: its only input is the `## Notes for the plugin` section, without the `Evidence` lines.
3. **Issue text.** A class builds title and body from one note with a fixed template: `[plugin-feedback] <area>: <pattern>`, plugin version, what happened, numbers, suggested change, why guidance or config cannot solve it. No field of the template can hold a ticket key, a path or the project's name.
4. **Local scrub.** A class builds the project's own list on the developer's machine (repository and owner name, remote URLs, ticket keys by `keyPattern`, names of top-level directories, git author names and e-mails, user and host name, the tracker site) and applies it together with the allow-list rules of the hygiene test. A hit means the note is not offered for sending; it is shown with the hit. The list never leaves the machine.
5. **Search first.** With `gh`, look for an open issue with the label `plugin-feedback` and the same slug. A match means a comment (plugin version and numbers) instead of a new issue. A closed match is shown with its link, and nothing is sent for that note.
6. **The stop.** For each note: the target repository, whether it is a new issue or a comment on which issue, the account it will be posted from, and the complete title and body. **Send** · **Skip this note** · **Turn feedback off**. No config key, flag or auto-approval answers this stop. A session without a person (headless maintenance) sends nothing and keeps the notes as pending; `/ticket-retro --feedback` offers them later.
7. **Record.** A sent note is recorded in the maintenance log (slug, issue URL, time) and is not offered again.
8. **Failures.** `gh` missing, not logged in, or refused: one warning; the retrospective itself is delivered as before.
9. **Never** a pull request, a fork, a branch or code.
10. SKILL.md of `ticket-retro`, `references/maintenance.md`, `references/config.md`, the config template and the README (a section listing every field that is sent) are updated.

## Out of scope

Pull requests from a project to the plugin's repository. Anonymous counters (the telemetry ticket of the AD set, #58; both share the allow-list idea). Acting on the issues (the plugin repository's own tickets).

## Acceptance criteria

- With the default config no `gh` call is made (test with a fake `gh` that fails when called).
- A fixture note full of project text (name, keys, paths, an e-mail) is never offered for sending, and the hit is named.
- The text shown at the stop is byte for byte the text sent.
- A matching open issue gets a comment and no new issue; a second run offers no note that the log already holds.
- A session without a person sends nothing and lists the pending notes.
- The README section and the template fields are kept in sync by a test.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
