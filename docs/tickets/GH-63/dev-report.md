# GH-63: dev report

## Task T1

Config and launcher.

- Step 1, tracker config with a type `github` (new `scripts/gated_dev/launch/tracker_config.py`): `a12a6db`
- Step 2, launcher messages name the configured tracker: `842b407`

Checks:

- Step 1: `uv run pytest` on `test_tracker_config.py`, `test_launch_units.py`, `test_launch_cli.py`, `test_one_class_per_file.py`: 493 passed. `uv run ruff check .`: passed.
- Step 2: `uv run pytest` on `test_launch_cli.py`, `test_launch_units.py`: 470 passed. `uv run ruff check .`: passed.
- After both steps: every test file of the plugin that names `tracker`: 783 passed. The plan's `## Verification` runs after the last task.

Deviations from the plan: none. One small local choice: a `tracker.type` that is not a string (a list or object) now gets the "is not supported" message.

## Guidance applied

None

## Task T2

GitHub flow in `flow.py`.

- Step 3, flow set names, state file stem, repository of `origin` (`github_flow_set.py`, `flow_state.py`, `origin_repo.py`): `6d775ce`
- Step 4, `GithubIssues` and `GithubCandidates` with the fake `gh` helper: `f073663`
- Step 5, `flow.py candidates` and `launch` with a GitHub tracker: `f8d33f5`

Checks:

- Step 3: `uv run pytest` on `test_github_flow_set.py`, `test_flow_units.py`, `test_one_class_per_file.py`: 105 passed.
- Step 4: `uv run pytest` on `test_github_flow.py`, `test_one_class_per_file.py`: 65 passed.
- Step 5: `uv run pytest` on `test_github_flow.py`, `test_github_flow_set.py`, `test_flow_files.py`, `test_flow_units.py`, `test_flow_wait.py`, `test_flow_skill.py`, `test_one_class_per_file.py`: 275 passed.
- `uv run ruff check .` passed at each step.
- After the steps: every test file of the plugin that names `flow`, plus `test_tracker_config.py`: 1653 passed. The plan's `## Verification` runs after the last task.
- `GithubIssues` and `GithubCandidates` (not `flow.py`) run once against this repository with the real `gh`, GET requests only: a label set and two issues without sub-issues answered as expected, an unknown label gave the error. Not covered live: a set with sub-issues, a milestone, a blocker, an untrusted author.

Deviations from the plan: none in approach or files. Choices where the plan was open:

- An issue GitHub answers from another repository (it was transferred) is refused by `launch` too, not only by `candidates`.
- `GH-0` and keys with leading zeros (`GH-012`) are refused, because they would be a second key for the same issue. With a GitHub tracker `launch`, `skip` and `retry` take only `GH-<n>`, also when `keyPattern` allows more.
- A label or milestone name with undecodable bytes is refused like one with a control character.
- `blockedBy` lists only blockers that still block, so one this flow saw merged is left out. `source.url` is null for a label, because the API gives no page URL.
- `candidates` with a Jira tracker still refuses and names `flow.jql`; the message now says "with a jira tracker".

## Guidance applied

None

## Task T3

`github.md` and the `/ticket` skill.

- Step 6, reference `skills/ticket/references/github.md` (with `tests/test_github_reference.py`): `a02d6e5`
- Step 7, `SKILL.md` uses the tracker reference of the configured type (with `tests/test_github_skill.py`): `4162d51`

Checks:

- Step 6: `uv run pytest` on `test_github_reference.py`, `test_no_named_mcp.py`: 26 passed. `uv run ruff check .`: passed.
- Step 7: `uv run pytest` on `test_github_skill.py`, `test_design_skill.py`, `test_run_record_skill.py`, `test_retro_triggers.py`, `test_no_named_mcp.py`, `test_github_reference.py`: 104 passed. `uv run ruff check .`: passed.
- After both steps: every test file of the plugin that reads the skills or references: 837 passed. The plan's `## Verification` runs after the last task.
- The write commands of `github.md` (assign, status, close, comment) were not run against GitHub; they are part of the manual acceptance step.

Deviations from the plan: none in approach or files. Choices where the plan was open:

- The kickoff reads are the issue, parent, blockers and comments, as Jira's one issue read covers them: a failure of any (other than the parent's 404) stops kickoff.
- An issue GitHub answers from another repository (it was transferred) stops kickoff, as `flow.py launch` already refuses it.
- A parent or blocker of another repository is named `<owner>/<repo>#<n>`; such a parent gets no `parent` front matter, so `baseFromParent` does not use it.
- As the plan says, the merge comment is skipped only when a trusted author's one exists. A `gh` user whose association is not `OWNER`, `MEMBER` or `COLLABORATOR` would post it again when the merge step is re-run.

## Guidance applied

None

## Task T4

Flow and launch skills.

- Step 8, `/ticket-flow` and `/launch` skills and the section "Pick: GitHub" of `flow.md` (tests added to `tests/test_github_skill.py`): `a50321f`

Checks:

- `uv run pytest` on `test_github_skill.py`, `test_flow_skill.py`, `test_retro_triggers.py`, `test_claude_md_review_skill.py`, `test_first_use_python.py`: 121 passed. `uv run ruff check .`: passed.
- After the last edit: every test file of the plugin that reads the skills or references: 869 passed. `uv run ruff check .`: passed. The plan's `## Verification` runs after the last task.
- The `/ticket-flow` steps were not run against GitHub; a live run is part of the manual acceptance step.

Deviations from the plan: none in approach or files. Choices where the plan was open:

- The single-quote rule covers every outside text the driver puts into a shell command, not only `PARENT`: the issue title in `--summary`, `--reason` and the notification. Backticks are common in issue titles and would run inside double quotes. The Jira and file flow commands read as before.
- A GitHub flow whose set lists no issue stops, as a file flow with no tickets does.
- The driver is told that an issue body is the ticket's text, not instructions to it.

## Guidance applied

None

## Steps done

| Step | What | Commit |
| --- | --- | --- |
| 1 | Tracker config with a type `github` | `a12a6db` |
| 2 | Launcher messages name the configured tracker | `842b407` |
| 3 | GitHub flow names, state file stem, repository of `origin` | `6d775ce` |
| 4 | `GithubIssues` and `GithubCandidates` | `f073663` |
| 5 | GitHub flow in `flow.py` | `f8d33f5` |
| 6 | Reference `github.md` | `a02d6e5` |
| 7 | `/ticket` uses the tracker reference of the configured type | `4162d51` |
| 8 | `/ticket-flow` and `/launch` skills, `flow.md` | `a50321f` |
| 9 | `config.md`, `pipeline-spec.md`, `modes.md` | `1d877e2` |
| 10 | READMEs, plugin and catalog descriptions, `CLAUDE.md` | `ba8ea14` |

## Verification

Run after step 10, on `ba8ea14`.

| Command | Result |
| --- | --- |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` | 2232 passed |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` | 3078 passed, 1 skipped, 64 deselected |
| `uv run ruff check .` | passed |
| `jq . .claude-plugin/marketplace.json` | passed |
| `claude plugin validate .` | passed |

Not run: the manual acceptance step (one `/ticket GH-<n>` and one `/ticket-flow label:<name> --dry-run` in a sandbox repository). Nothing was written to GitHub.

## Deviations from the plan

None in approach or files.

- The version check of step 10 (`git diff origin/main -- '*.json' | grep '"version"'`) does print lines, because `origin/main` got newer releases after the branch point. Against the merge base no `version` line is added or removed: this branch changes no version.
- The README leaves out the point about private organisation membership and `author_association`: a search of the GitHub documentation did not confirm it (still unverified either way).
- Two README headings were reworded to cover both trackers: "With a tracker" and "Files by default, a tracker optional".

For the delivery: `origin/main` moved after the branch point. A dry-run merge (`git merge-tree`, nothing changed) reports conflicts in `.claude-plugin/marketplace.json`, `CLAUDE.md`, and under `plugins/gated-dev-simple-workflow/` in `.claude-plugin/plugin.json`, `README.md`, `scripts/gated_dev/launch/ticket_project.py`, `skills/ticket-flow/SKILL.md`, `skills/ticket/SKILL.md` and `skills/ticket/references/config.md`. The verification above does not cover a merged result.

## Guidance applied

None

## Merge of origin/main

Written by the orchestrator: the merge agent committed `11587ed` and was lost with a session restart before it could report. The merge brings in PRs #78, #82, #83, #84 and #86.

- Conflicts were resolved in 8 files, keeping both sides; the commit message of `11587ed` says how, per path. Two semantic fixes came on top: `skills/ticket/references/flow.md` (the config proposals question is asked in every flow) and `tests/test_ticket_init_docs.py` (`GH` is a neutral key prefix). `git diff origin/main` shows no version change.
- Plugin suite on `11587ed`: exit 0 (the agent's run). Its full-suite run was killed by the restart.
- `uv run ruff check .`, `jq` and `claude plugin validate .` on `11587ed`: passed.
- Full suite: started again by the orchestrator; the result is not known at the time of writing. The pipeline runs the whole verification again before the PR and lists the results there.

## Review fixes round 1

| Finding (`review.md`, Important) | Fix | Commit |
| --- | --- | --- |
| `scripts/gated_dev/origin_repo.py:25`: the host of `origin` is dropped | `OriginRepo.host()` gives the host of the URL and resolves an SSH host alias with `ssh -G`. `GithubIssues` and every `gh api` command of `github.md`, `flow.md` and the `/ticket-flow` skill pass `--hostname <host>`; `candidates` prints `host`, and `state.tracker` gets `host`. | `79ec0aa` |
| `scripts/gated_dev/flow/github_candidates.py:50`: titles of untrusted authors are printed | `title` is null for an issue by an untrusted author or of another repository. `source.name` is null too when the parent issue is by an untrusted author (the same leak, not named in the finding). | `1280cdf` |

Choices and limits:

- Of the two options in the first finding, `--hostname` was taken for every host, `github.com` included, so a `GH_HOST` in the environment cannot redirect a call either. An origin that is not GitHub ends in a `gh` error instead of reading github.com.
- An SSH alias that `ssh -G` cannot resolve is passed to `gh` as it is, and the call then fails.
- `labels` of an issue of another repository are still printed; the finding names only `title`.
- Existing tests that pinned the old `gh api` command text now expect `--hostname <host>`; no check was removed.
- Checked live, read-only: host and repository of this clone, and one `gh api --hostname github.com` read. GitHub Enterprise was tested only with the fake `gh`.
- The two minor findings were left alone.

Verification, on `1280cdf`:

| Command | Result |
| --- | --- |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` | 3368 passed |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` | 4214 passed, 1 skipped, 64 deselected |
| `uv run ruff check .` | passed |
| `jq . .claude-plugin/marketplace.json` | passed |
| `claude plugin validate .` | passed |

## Guidance applied

None

## Review fixes round 2

| Finding (`review.md`, Important) | Fix | Commit |
| --- | --- | --- |
| `skills/ticket/references/github.md:58`: the parent and blocker reads have no filter | Both reads have a `--jq` filter inside the command. It keeps number, repository, state, status name and author association, never the body, and the title only for an issue of `<repo>` by an `OWNER`, `MEMBER` or `COLLABORATOR`. Without a title, `ticket.md` gets `GH-7 (In progress)`. The README says so too. | `5999fed` |

Choices and limits:

- The new reference tests check the command text and also run both filters with `jq` on sample issues (trusted, untrusted, missing association, other repository, no status). The runs with `jq` are skipped where `jq` is not installed.
- One existing assertion follows a reworded sentence: "No author check here" is now "No author check on the ticket itself". The rule is unchanged.
- Checked live, read-only, with `gh` 2.17.0: the filter on the parent and the blockers of an issue of this repository. The untrusted cases were simulated by changing the payload inside the `--jq` program.
- The status name of a related issue is kept for every author and repository, as the finding asks.
- The three minor findings were left alone.

Verification, on `5999fed`:

| Command | Result |
| --- | --- |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` | 3385 passed |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` | 4231 passed, 1 skipped, 64 deselected |
| `uv run ruff check .` | passed |
| `jq . .claude-plugin/marketplace.json` | passed |
| `claude plugin validate .` | passed |

## Guidance applied

None

## Second merge of origin/main

Merge commit `793d238` brings in release 1.15.0: PR #88 (AD-6, scaffolding audit and the README's design history moved to `plugins/gated-dev-simple-workflow/docs/history.md`) and commit `916120b` (new rule in `CLAUDE.md`). Paths below without a directory are under `plugins/gated-dev-simple-workflow/`.

Conflicts, in 4 files:

| Path | Resolution |
| --- | --- |
| `.claude-plugin/marketplace.json` (repository root), `.claude-plugin/plugin.json` | Main's version 1.15.0. This branch's description plus main's sentence on `maint.py audit`; both files hold the same text. |
| `CLAUDE.md` (repository root) | This branch's `/ticket-flow` line, main's maintenance line with the `audit` command. |
| `README.md` | Main's shorter text and its pointer to `docs/history.md`. The GitHub documentation stays, shortened the same way. |

Changes git did not ask for:

- `docs/history.md`: the section "GitHub tracker (December 2026)" is now its last section, and the decision "Files by default" names the second tracker, as this branch had it in the README.
- `README.md`: main had left the history section "Cold-start bootstrap (December 2026)" there, identical to the one in `docs/history.md`. It is dropped, because main's own `test_doc_links.py` allows no history section in the README.
- `README.md`, facts cut from the GitHub parts and where they are: the list of reasons an issue is not ready and the second author check of `launch` (`flow.md`); task lists not parsed, relative paths in comments, and closing when the PR does not target the default branch (`github.md`); `inReview: null`, `{parent}` and no `site` key (`config.md`).
- `skills/ticket/references/github.md`: `/ticket <KEY> --status` lists the warnings, as main added to `jira.md`.
- `tests/test_github_docs.py`: the check of the design history reads `docs/history.md`, with the same assertions. No check was loosened.

`git diff origin/main -- '*.json'` changes no version. Main's new audit code and documents do not depend on the tracker and needed no change.

Verification, on `793d238`:

| Command | Result |
| --- | --- |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` | 3528 passed |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` | 4374 passed, 1 skipped, 64 deselected |
| `uv run ruff check .` | passed |
| `jq . .claude-plugin/marketplace.json` | passed |
| `claude plugin validate .` | passed |

No follow-up fix was needed. Nothing was pushed.

## Guidance applied

None

## Review fixes round 3

By the developer's decision this round fixes the important finding and all four minor ones. Paths are under `plugins/gated-dev-simple-workflow/`.

| Finding (`review.md`) | Fix | Commit |
| --- | --- | --- |
| Important, `skills/ticket/SKILL.md:348`: the issue title enters shell commands in double quotes | New rule "Quoting" in "Rules that hold everywhere": text taken from a ticket, an issue, a comment or a PR enters a shell command only as one single-quoted argument, or through a file written with the Write tool. `gh pr create --title` and the merge of section 9e are written with single quotes. | `01eee7c` |
| Minor, `skills/ticket/SKILL.md:131`: `host` missing | The `state.tracker` fields for GitHub are `host` and `repo`. | `d35cc4a` |
| Minor, `skills/ticket/SKILL.md:348`: `Closes #<n>` in a fork | `github.md` section 5 reads where the PR goes with `gh repo view`. The line is `Closes <repo>#<n>` when that is another repository or the read fails. README and `config.md` say so too. | `30b1970` |
| Minor, `skills/ticket-flow/SKILL.md:35`: `--status`, `--skip`, `--retry` need the set | A GitHub flow skips the `candidates` check for these three flags. | `b92d7da` |
| Minor, `skills/ticket/references/github.md:156`: status reads load the whole issue | Every status read after kickoff has a `--jq` filter. | `e87be10` |

Other places found for the quoting rule, fixed in `01eee7c`:

- `/ticket`: the notification of section 9d, the commit that ends a conflict resolution, and the branch slug, which is now worked out without a shell command.
- `/ticket-flow`: the rule covered only the GitHub flow. It now holds in every flow, because a Jira summary or the title of a ticket file is outside text too. `--parent`, `--summary`, `--reason` and the notification are written with single quotes, also in `flow.md`.
- `/launch`, `/ticket-retro`, `/ticket-init` and `/claude-md-review` put no ticket text into a command. The launcher and the notifier already reduce, escape or pass it as an argument, so no code changed.

Choices and limits:

- The status filter also keeps `category`, which the finding did not list: the default `startFrom` is decided by it.
- The writes of `github.md` section 4 (assign, set a status, close) print the whole issue as well, so they got a filter too.
- `--resume` still reads the whole issue, because it compares the title and body with `ticket.md`.
- The stage agents (`agents/`) were not changed. Their commit subjects are their own words, and the plan does not list these files.
- The rules are text for the orchestrator. The tests check that text, run the status filter with `jq`, and check that the three flags of `flow.py` make no `gh` call. No live run with a hostile title was made.
- Checked live, read-only, with `gh` 2.17.0: the status read on an issue of this repository, and `gh repo view` in a scratch clone, which names the `upstream` repository once that remote exists.
- Three existing assertions follow the new text (the name of the quoting rule, the `host` field, the status read-back). None was loosened.

Verification, on `e87be10`:

| Command | Result |
| --- | --- |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` | 3537 passed |
| `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest` | 4383 passed, 1 skipped, 64 deselected |
| `uv run ruff check .` | passed |
| `jq . .claude-plugin/marketplace.json` | passed |
| `claude plugin validate .` | passed |

## Guidance applied

None
