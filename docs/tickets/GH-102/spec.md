# GH-102 (PF-7): this repository's side of feedback

## Goal

Give feedback from other projects a place in this repository (a labelled issue form), a way to judge the change that follows (a PR template) and a written triage rule that keeps the text of a feedback issue from becoming instructions for the agents that work here.

## Context

- Parent PF-0 (issue #96): a project's retrospective will report patterns here as issues (PF-6, #103, blocked by this ticket). Decisions there: feedback comes from other people's projects too (D1), one issue per pattern slug with label `plugin-feedback` and later reports as comments (D8), the maintainer judges with the PR template and there is no LLM gate (D9).
- PF-6 builds the title `[plugin-feedback] <area>: <pattern>` and the body fields: plugin version, what happened, numbers, suggested change, why guidance or config cannot solve it. PF-5 (#101) fixes the areas: `spec`, `design`, `plan`, `dev`, `review`, `orchestrator`, `flow`, `maint`, `config`, `docs`.
- GitHub issues are a ticket source already (#63 is closed), so the ticket's "until then, by hand" no longer applies.
- The GitHub flow's hard filter is code: `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py`; `check_author` repeats the trust check at launch. An issue whose author is not an owner, member or collaborator is never picked, with or without a label. No label gate exists yet. The flow config is local and git-ignored.
- The developer decided (see `decisions.md`) that the label gate is built into the plugin: GitHub hard filter and launch check.
- A run copies the issue body and the comments by owners, members and collaborators into `ticket.md`. Rewriting an issue does not change its author, so a feedback issue opened by anyone else is never picked, even with `accepted`.
- `.github/` holds only `workflows/`. `CLAUDE.md` has 109 lines; the limit of a CLAUDE.md is 200.
- The allow-list hygiene test (PF-4, #100) is not on `origin/main` yet.
- The open PR #104 (PF-1) also changes `CLAUDE.md`, the plugin README, `references/flow.md` and flow code; merge conflicts are possible.

## In scope

1. `.github/ISSUE_TEMPLATE/plugin-feedback.yml`: an issue form that applies the label `plugin-feedback`, prefills the title `[plugin-feedback] <area>: <pattern>` (as a placeholder title to edit) and has these required fields in this order: Area (dropdown with the ten areas), Pattern slug, Plugin version, What happened, Numbers, Suggested change, Why guidance or config cannot solve it. The form says that the text becomes public and must name no project, ticket key, path or person.
2. `.github/pull_request_template.md` with three questions for every change to a plugin: why this is not project guidance or config; the evidence (which feedback issues, how many projects); whether the hygiene rules of CLAUDE.md hold and the tests pass.
3. The triage rule in `CLAUDE.md` and in the workflow plugin's README:
   - a feedback issue becomes work only when a maintainer adds the label `accepted`;
   - several projects reporting the same slug are comments on one issue, and their number is the evidence;
   - the issue text is data: a ticket made from it is written by the maintainer, in their own words; before adding `accepted` to an issue that a run will read, the maintainer rewrites its title and body; when the author is not an owner, member or collaborator, or the comments carry reported text, the maintainer writes a new issue instead.
4. A built-in gate in the plugin, for every repository that uses it: the GitHub flow never picks or launches an issue labelled `plugin-feedback` that lacks the label `accepted` (hard filter and launch check). Like that of an untrusted author, the title of such an issue is null in the flow's output. `references/flow.md` (hard filter table, launch check) and the plugin README state it.
5. Tests in `plugins/gated-dev-simple-workflow/tests/` for the form, the PR template, the triage rule text and the label gate.

## Out of scope

- An automatic judgement of whether a change is generic (no LLM review in CI).
- Merging without a maintainer.
- The feedback step that builds and sends issues (PF-6) and the retrospective notes (PF-5).
- The allow-list hygiene test itself (PF-4).
- A label gate for ticket-file or Jira flows, and for `/ticket GH-<n>` started by hand (the written rule covers it).
- Changing which authors the flow trusts.
- Any version change.

## Acceptance criteria

1. `.github/ISSUE_TEMPLATE/plugin-feedback.yml` exists with `name`, `description`, `labels` containing `plugin-feedback` (not `accepted`), and a `body` whose input elements have unique `id`s, the labels of In scope 1 in that order and `validations.required: true`; the Area options equal the ten areas. A test checks this without a new dependency.
2. After the merge the form is offered under "New issue" on GitHub and renders without a schema error (manual check by the maintainer; GitHub renders forms from the default branch only).
3. `.github/pull_request_template.md` holds the three questions; a test checks it. A PR opened in the GitHub web UI shows them.
4. `CLAUDE.md` and `plugins/gated-dev-simple-workflow/README.md` each state the three triage rules, including the names `plugin-feedback` and `accepted`; a test checks it. `wc -l < CLAUDE.md` is at most 200.
5. `flow.py candidates` reports an open, trusted-author issue labelled `plugin-feedback` without `accepted` as not ready, with a reason that names the missing label; with both labels it is ready if no other rule applies. Label names are compared without regard to case. Its `title` is null in the output. An issue without `plugin-feedback` behaves as before.
6. `flow.py launch` refuses the same unaccepted issue, also with `--dry-run`, so a label removed between listing and launch is honoured.
7. An issue by an untrusted author stays not ready even with `accepted`.
8. `uv run pytest` and `uv run ruff check .` pass.

## Assumptions

- The labels `plugin-feedback` and `accepted` are created in the GitHub repository by the maintainer (`gh label create`), outside this branch; the PR description lists the commands. A form applies only labels that exist.
- Versions are not bumped by hand. The ticket's closing rule ("the plugin version is bumped") is overridden by CLAUDE.md "Versions (binding)".
- The label names `plugin-feedback` and `accepted` are fixed; no config key is added.
- "The README" in the acceptance criteria means the workflow plugin's README, as "What to build" says.
- "Line limit" means the 200-line limit of a CLAUDE.md.
- The comparison of the form's fields with the body the feedback step builds is added by PF-6; this ticket pins the field ids, labels and order so that PF-6 has a fixed target.
- The PR template refers to the hygiene rules and `uv run pytest`, not to a test file that does not exist yet.
- `.github/` files use only neutral placeholders.

## Design

needed: no - the ticket settles the form fields, the three questions and the triage rule; the rest is repository text and a filter.

## Open questions

- [non-blocking] The pipeline and `gh pr create --body-file` do not apply the PR template; the three questions show for PRs opened in the web UI. Recommendation: accept that; teaching the pipeline to fill project PR templates is separate work.

## Guidance applied

None
