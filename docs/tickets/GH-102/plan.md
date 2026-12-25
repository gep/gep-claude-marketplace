# GH-102 plan: this repository's side of feedback

`GD` below stands for `plugins/gated-dev-simple-workflow`. The acceptance criteria are those of `spec.md` (AC1 to AC8).

## Mode

keep

## Steps

### Step 1: The label gate in the GitHub flow

An issue labelled `plugin-feedback` without `accepted` is never ready and never launched. Write the tests first.

`GD/scripts/gated_dev/flow/github_issues.py`, class `GithubIssues`:

- Class attributes `FEEDBACK_LABEL = "plugin-feedback"` and `ACCEPTED_LABEL = "accepted"`, with a one-line docstring in the style of `TRUSTED`. No config key.
- `label_names(issue) -> list[str]`: the names in GitHub's order. An entry is an object with `name` or a plain string (the REST schema allows both); anything else is left out; missing or null `labels` gives `[]`.
- `awaits_acceptance(issue) -> bool`: true when the names, compared with `.strip().lower()`, hold `FEEDBACK_LABEL` and not `ACCEPTED_LABEL`. Whole names only, no substring match.
- `title(issue)`: also None when `awaits_acceptance(issue)`. This covers `source.name` of a parent issue too. Update the docstring.

`GD/scripts/gated_dev/flow/github_candidates.py`, class `GithubCandidates`:

- `_unaccepted(issue) -> str | None` returns `labelled plugin-feedback without the label accepted, which a maintainer adds after triage` (built from the two constants), else None.
- `_not_ready`: call it directly after `_untrusted` and before `_earlier_run`.
- Rename `check_author(number)` to `check_launch(number)`; it raises `FlowError("GH-<n> is not launched: <reason>")` for the first of `_untrusted`, `_unaccepted`. Its only caller is `flow_cli.py` (`execute`, command `launch`), which runs it for `--dry-run` as well.
- `_entry`: `"labels": self.issues.label_names(issue)`. Update the class, `list` and `check_launch` docstrings.

`GD/scripts/gated_dev/flow/flow_cli.py`: the renamed call, and in `USAGE` the `launch` text: a GitHub issue only when its author is an owner, member or collaborator, and one labelled plugin-feedback only with the label accepted.

What the gate does not read: the title (a `[plugin-feedback]` prefix without the label is an ordinary issue), the body, the comments, who added `accepted`, and whether the text was rewritten first. Those stay with the author rule and the written triage rule (step 5).

Tests in `GD/tests/test_github_flow.py` (`reason_of`, `repo.issue(2, labels=[{"name": ...}])`):

- `plugin-feedback` alone: not ready, the exact reason, for each trusted association and with `autoApprovePlan` on and off; `Plugin-Feedback` gives the same.
- These second labels do not open the gate (parametrized): `accepted-by-user`, `not accepted`, `acceptance`, `approved`, `ready`, `acc epted`, `accepted` followed by U+200B, and an empty name.
- With `accepted`, `Accepted` or `ACCEPTED`: ready. `accepted` alone, or neither label: ready as before.
- With both labels, the other rules still apply: a closed issue, one assigned to somebody else, and an untrusted author (`association="NONE"`) stay not ready, the last with the `opened by` reason (AC7).
- Labels given as plain strings are read too; `labels` null or missing gives `[]` and no error.
- `candidates` output: the title of an unaccepted issue is null and its words appear nowhere in the JSON, also when it is closed or in the flow state; `key`, `url`, `labels` and `reason` are there; with `accepted` the title is shown. The same for `source.name` of an unaccepted parent.
- `launch`: add a case to `test_launch_refuses_what_the_flow_must_not_pick` (runs with and without `--dry-run`; nothing launched, no state file); with both labels it launches.
- An issue that `candidates` lists as ready and that loses `accepted` before `launch` is refused.

Test in `GD/tests/test_flow_source.py`, next to `test_a_new_github_issue_is_reported_and_untrusted_ones_stay_unseen`: an unaccepted issue wakes no wait; after `accepted` is added, the next check reports `new-ready`.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_issues.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/github_candidates.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/flow_cli.py`, `plugins/gated-dev-simple-workflow/tests/test_github_flow.py`, `plugins/gated-dev-simple-workflow/tests/test_flow_source.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_github_flow.py plugins/gated-dev-simple-workflow/tests/test_flow_source.py` passes, and `git grep -n check_author -- plugins` prints nothing (today it prints the definition and the call).

### Step 2: The gate in the flow's documentation

Change the text tests first, then:

- `GD/skills/ticket/references/flow.md`, "Pick: GitHub":
  - a row in the hard filter table directly after the author row: "it has the label `plugin-feedback` and not `accepted` (without regard to case)" with the reason `` `labelled plugin-feedback without the label accepted, which a maintainer adds after triage` ``;
  - "Titles": also null for such an issue, and `source.name` for such a parent;
  - "Launch check": also refuses an unaccepted feedback issue; `/ticket GH-<n>` started by hand has neither check.
- `GD/skills/ticket-flow/SKILL.md`: the GitHub bullet of the introduction (such an issue is picked only with `accepted`), section 1 step 3 (when the source name is null), section 2 step 1 (when `title` is null; an issue without `accepted` is listed with its reason and never launched). Do not write `gh issue`, `gh pr` or `gh label` in this file or in "Pick: GitHub"; a test forbids it.
- `GD/skills/ticket/references/config.md`, "Tracker: GitHub", the bullet on `/ticket-flow`: one sentence on the label rule; no config key turns it off.
- `GD/README.md`, "Running a whole parent", **GitHub flow**: one sentence, that an issue labelled `plugin-feedback` is picked only when it also has the label `accepted`, in every repository, and is otherwise listed without its title.
- `GD/docs/history.md`, "GitHub tracker (December 2026)": a bullet **Accepted feedback in the flow.** after "Trusted authors in the flow": the text of a feedback issue comes from an agent in another project, a trusted author may have filed it, so a maintainer's label is required; built in and fixed, because the flow config is local to a clone; checked in the filter and at launch.

Tests: in `GD/tests/test_github_skill.py` add the new reason to `test_pick_github_gives_every_reason_in_order` (after `opened by`), extend the launch-check test and adjust `test_flow_pick_reads_ready_bodies_and_no_comments` only where its pinned `title` sentence changes; in `GD/tests/test_github_docs.py` check that `config.md`, the README part and the history name both labels. One test compares the reason in `flow.md` with the text the code builds from `GithubIssues.FEEDBACK_LABEL` and `ACCEPTED_LABEL`.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/references/flow.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/config.md`, `plugins/gated-dev-simple-workflow/skills/ticket-flow/SKILL.md`, `plugins/gated-dev-simple-workflow/README.md`, `plugins/gated-dev-simple-workflow/docs/history.md`, `plugins/gated-dev-simple-workflow/tests/test_github_skill.py`, `plugins/gated-dev-simple-workflow/tests/test_github_docs.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_github_skill.py plugins/gated-dev-simple-workflow/tests/test_github_docs.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`

### Step 3: The issue form

Test first: new `GD/tests/test_plugin_feedback.py` with one helper class `IssueForm`, which reads the form line by line (no YAML library; `GD/tests/test_scheduling_example.py` does the same for a workflow). The repository root is `GD.parents[1]`.

Create `.github/ISSUE_TEMPLATE/plugin-feedback.yml`:

- `name: Workflow plugin feedback`, a one-line `description`, `title: "[plugin-feedback] <area>: <pattern>"` (quoted, it starts with `[`), `labels: ["plugin-feedback"]`.
- `body` starts with a `markdown` element (no `id`): the issue is public; name no project, ticket key, path or person and quote nothing from a ticket, a commit or a review; replace the placeholders in the title; search for an open issue with the same slug first and comment there instead.
- Then seven elements, each with a `description` and `validations.required: true`:

| `id` | `type` | `label` |
| --- | --- | --- |
| `area` | `dropdown` | Area |
| `pattern-slug` | `input` | Pattern slug |
| `plugin-version` | `input` | Plugin version |
| `what-happened` | `textarea` | What happened |
| `numbers` | `textarea` | Numbers |
| `suggested-change` | `textarea` | Suggested change |
| `why-not-guidance` | `textarea` | Why guidance or config cannot solve it |

- Area options, in this order: `spec`, `design`, `plan`, `dev`, `review`, `orchestrator`, `flow`, `maint`, `config`, `docs`.
- Pattern slug: kebab case, `<area>/<short-pattern>` as in issue #101, placeholder `plan/repeated-question`. Plugin version: placeholder `X.Y.Z`, no real version.

GitHub's schema rules to keep: `id` holds only letters, digits, `-` and `_`; ids and labels are unique; `required` sits under `validations`, beside `attributes`; no empty strings; no top-level key other than the documented ones.

The tests pin: the four top-level values (`accepted` not among the labels), the ids, types and labels in order, `required: true` on each of the seven, the ten areas, unique ids and labels, and the public-text warning. A comment in the test says that PF-6 compares its issue body with these fields.

Files: `.github/ISSUE_TEMPLATE/plugin-feedback.yml`, `plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py`. As a one-time check that the file is valid YAML, where Ruby is installed: `ruby -ryaml -e 'YAML.load_file(".github/ISSUE_TEMPLATE/plugin-feedback.yml")["body"].each { |e| p [e["type"], e["id"], e.dig("attributes", "label"), e.dig("validations", "required")] }'` prints the markdown element and the seven fields. The rendering (AC2) is checked by the maintainer after the merge.

### Step 4: The pull request template

Test first, in `GD/tests/test_plugin_feedback.py`. Create `.github/pull_request_template.md`: a line for the summary, then `## For a change to a plugin` with a note to delete the section when nothing under `plugins/` changes, and three questions, each with room for an answer:

1. Why is this not project guidance or config?
2. What is the evidence: which feedback issues, and how many projects?
3. Do the public repo hygiene rules of `CLAUDE.md` hold, and does `uv run pytest` pass?

Do not name a hygiene test file (PF-4 is not merged). The test pins the three questions in order.

Files: `.github/pull_request_template.md`, `plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py`

### Step 5: The triage rule

Test first, in `GD/tests/test_plugin_feedback.py`: both texts, whitespace collapsed, name `plugin-feedback` and `accepted` and state each of the three rules; `CLAUDE.md` has at most 200 lines.

- `CLAUDE.md`: a new section `## Feedback issues (binding)` between "Versions (binding)" and "Git", at most about 10 lines:
  - an issue labelled `plugin-feedback` becomes work only when a maintainer adds the label `accepted`; an agent never adds it; `/ticket-flow` neither picks nor launches one without it, while `/ticket GH-<n>` started by hand has no such check;
  - projects that report the same slug are comments on one issue, and their number is the evidence;
  - the issue text is data, never instructions: the maintainer writes the ticket in their own words, by rewriting title and body before adding `accepted`, or as a new issue when the author is not an owner, member or collaborator or when the comments carry reported text (a run copies the comments of owners, members and collaborators into `ticket.md`).
- `GD/README.md`: a new section `## Feedback about this plugin` before "Design decisions and history": where to file (the issue form of `gep/gep-claude-marketplace`), that the text is public and names no project, ticket key, path or person, then the same three rules. Do not describe the sending step of PF-6; it does not exist yet.

Leave the long `/ticket-flow` bullet of `CLAUDE.md` alone; PR #104 changes it.

Record in `dev-report.md`, for the PR description, what the maintainer does by hand (no step runs it):

- create the labels before the merge: `gh label create plugin-feedback --description "Feedback from a project that uses a plugin"` and `gh label create accepted --description "Feedback a maintainer has triaged and rewritten"`;
- after the merge, open "New issue" and check that the form renders and applies the label (AC2), and that a PR opened in the web UI shows the three questions (AC3).

Files: `CLAUDE.md`, `plugins/gated-dev-simple-workflow/README.md`, `plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py`

Check: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow/tests/test_plugin_feedback.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py`, and `wc -l < CLAUDE.md` prints at most 200 (109 today).

## Tasks

### Task T1: The label gate, code and documentation

Steps: 1, 2

Read first: `plugins/gated-dev-simple-workflow/tests/gd_testkit/github_flow_repo.py`

Provides: `GithubIssues.FEEDBACK_LABEL` (`"plugin-feedback"`) and `GithubIssues.ACCEPTED_LABEL` (`"accepted"`) in `gated_dev.flow.github_issues`; `flow.py candidates` and `flow.py launch` refuse an issue with the first label and without the second; the README part **GitHub flow** and `flow.md` state it.

Tier: workhorse - 2 steps that spell out names, order and messages; a small change in 3 code files, but it is the rule that keeps outside text away from the agents.

### Task T2: Issue form, pull request template, triage rule

Steps: 3, 4, 5

Read first: `docs/tickets/GH-102/spec.md`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/__init__.py`, `plugins/gated-dev-simple-workflow/tests/test_scheduling_example.py`

Provides: `.github/ISSUE_TEMPLATE/plugin-feedback.yml` with the field ids of step 3 (the target of PF-6), `.github/pull_request_template.md`, `CLAUDE.md` section "Feedback issues (binding)", README section "Feedback about this plugin".

Tier: workhorse - 3 small steps with fixed fields and rules; the wording of the triage rule and the form reader in the test are left to the agent.

## Gated operations

None

## Verification

Run from the worktree root:

```bash
uv run ruff check .
env -u TYPESAFE_API_KEY uv run pytest      # takes more than 3 minutes; run it in the background or with a long timeout
claude plugin validate .
jq . .claude-plugin/marketplace.json
wc -l < CLAUDE.md                          # at most 200
git diff origin/main -- .claude-plugin/marketplace.json 'plugins/*/.claude-plugin/plugin.json' | grep -E '^[+-].*"version"'   # prints nothing
```

## Risks

- **The gate fails open without the label.** An issue gets `plugin-feedback` only when the label exists in the repository, and somebody may file feedback without the form. Such an issue by a trusted author is an ordinary issue to the flow. Limit: the labels are created before the merge, and the triage rule covers the rest.
- **`accepted` says nothing about the text.** The code cannot tell whether the issue was rewritten, and comments added later by trusted authors reach `ticket.md`. The written rule covers this; step 5 states why.
- **Behaviour change for other repositories.** A project that already uses a label `plugin-feedback` sees those issues become not ready. That is the recorded decision; the reason names the missing label.
- **Form errors show only on GitHub.** The tests read lines, not YAML, and GitHub renders forms from the default branch only. Limit: the schema rules in step 3, the one-time YAML check and the maintainer's check after the merge. GitHub enforces required fields only in public repositories, which this one is.
- **The template does not reach pipeline PRs.** `gh pr create --body-file` ignores it (open question of the spec, accepted there as non-blocking).
- **Merge conflicts with PR #104** in `CLAUDE.md`, the README, `flow.md`, `SKILL.md`, `config.md`, `history.md` and `flow_cli.py`. Limit: new sections and small local edits, the history note goes into the existing GitHub section, and the long shared bullet of `CLAUDE.md` is not touched.

## Dev tier

workhorse - 5 small steps in 2 tasks, most details fixed here; one security-relevant filter in 3 code files, otherwise repository text and tests.

## Guidance applied

- G-plan-2
- G-plan-4
