# Dev report: GH-103

## Task T1

### Steps

- Step 1, the config key `pluginFeedback`: `b05fbf3`
- Step 2, from a note to the issue text: `29b8ce4`

### Checks

- Step 1 check (`test_plugin_feedback_config.py`, `test_launch_units.py`,
  `test_telemetry_config.py`, `test_config_proposal.py`): 614 passed.
- Step 2 check (`test_feedback_issue.py`, `test_plugin_feedback.py`,
  `test_plugin_notes.py`, `test_retro_check.py`, `test_one_class_per_file.py`):
  202 passed.
- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`
  (with the content of both steps): 4418 passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

None. One choice the plan leaves open: when an item of a note starts on the line
after its label, `PluginNote.values()` drops the empty first line, so the field
of the issue does not start with a blank line.

## Guidance applied

- G-dev-1

## Task T2

### Steps

- Step 3, the local scrub: `cd29bf1`

### Checks

- Step 3 check (`test_feedback_scrub.py`, `test_hygiene.py`,
  `test_hygiene_copies.py`, `test_one_class_per_file.py`): 130 passed.
- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`:
  4524 passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

No other approach and no other files. Choices within step 3, each of which finds
more than the plan's text asks for or settles a case it leaves open:

- The push addresses of a remote (`git remote get-url --push --all`) are read as
  well as the fetch addresses.
- The hygiene rules read each part twice, as written and NFKC-normalised, so a
  finding in full-width letters counts.
- A vocabulary name is compared without case: a directory `Docs` is matched as a
  path only, like `docs`.
- `keyPattern` is tried on every piece of a run of words, so `fix-PROJ-1` is found
  with a pattern that is anchored at both ends. The shortest piece is reported.
- A name without a letter or a digit is left out of the list.
- The user information of a URL is also cut from the text of a hygiene finding.

For task T4: `TextScrub` gets a ready `TextCheck`, so an `AllowListError` of
`AllowListFile().read()` is raised where the caller builds it and is not a
`FeedbackError`. The caller has to treat it like one.

## Guidance applied

None

## Task T3

### Steps

- Step 4, the log of sent notes and the notes to offer: `699a7bf`
- Step 5, the target repository, the `gh` client and the draft: `c33c0fe`

### Checks

- Step 4 check (`test_feedback_notes.py`, `test_maint_units.py`,
  `test_maint_cli.py`): 213 passed.
- Step 5 check (`test_feedback_repo.py`, `test_marketplace_source.py`,
  `test_hygiene.py`, run with `test_one_class_per_file.py`): 144 passed.
- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`
  (with the content of both steps): 4693 passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

No other approach and no other files. Choices within the two steps:

- `FeedbackNotes` raises `FeedbackError` for every log or report it cannot read,
  an invalid log included (the `MaintError` is wrapped).
- `installed_plugins.json` is read as `{"plugins": {"<name>@<marketplace>":
  [{"installPath": ...}]}}`; a single object instead of the list counts too. The
  files of a real Claude Code installation are outside the worktree and were not
  read, so this shape rests on the plan and on the test fixtures.
- A git address is read with `.git` appended, so `RemoteReference` does not cut a
  `_` or `.` at the end of a repository name.
- A message of the runner that does not start with the command line is not
  repeated; the error line then names only the class of the error.

For task T4: `FeedbackDraft.NEW` and `.COMMENT` are the two values of `action`;
the dict `find` returns (with `state`) can be passed as `issue` as it is.
`MarketplaceSource` takes the directory that holds `.claude-plugin/plugin.json`
as `plugin_root`, and `FeedbackRepo` lists the issues once per object.

## Guidance applied

- G-dev-1

## Task T4

### Steps

- Step 6, `scripts/feedback.py` with `offer`, `send` and `off`: `ddd2d33`

### Checks

- Step 6 check (`test_feedback_cli.py`, `test_entry_stubs.py`, `test_run_sh.py`,
  `test_one_class_per_file.py`), run with `test_hygiene.py`: 136 passed.
- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`:
  4768 passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

No other approach and no other files. Choices within the step:

- The stub `scripts/feedback.py` has two `noqa` comments (UP036, UP031), the one
  difference from `scripts/maint.py` besides the import. The other stubs are
  exempted by name in `pyproject.toml`, which the plan does not list, so that file
  was left alone. Adding `scripts/feedback` there would replace the comments.
- `off` prints the outcome `ok`; the plan names none.
- `send` for a note that is missing from the report or incomplete is an error (exit
  1). Of several notes with one slug it takes the first complete one, which is the
  one `offer` offers.
- A note that was sent but could not be written to the log is an error (exit 1)
  whose message holds the issue URL and says not to send the note again.
- A target repository that cannot be told gives `send` the outcome `failed`, like a
  failing `gh`.
- An option given twice is a usage error.

For task T5: exit 1 of `send` is not proof that nothing was sent (see the log
failure above), so the skill should print the message of the error.

## Guidance applied

None

## Task T5

### Steps

- Step 7, the feedback step (6b) and `--feedback` (section 11) in the
  `ticket-retro` skill: `e6d31c2`

### Checks

- Step 7 check (`test_feedback_skill.py`, `test_retro_skill.py`,
  `test_retro_triggers.py`, `test_run_sh.py`, `test_no_named_mcp.py`): 141 passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`:
  4796 passed.
- After that run two sentences of the skill and the line of the test that reads
  one of them changed. Run again with the tests that read the skill, the hygiene
  and the link tests: 250 passed.
- `uv run ruff check .`: passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

No other approach and no other files. Choices within the step:

- Section 0 names both calls that reach GitHub, the read of `offer` and the post
  of `send`; the plan names `send` only.
- 6b step 3 says `--feedback` offers the notes again once the report is on the
  base branch, because `offer --pending` reads the reports there.
- 6b step 5 also handles the outcome `disabled`, and on exit 1 prints the
  `message` of the error, which says when a note was sent but not recorded.
- In section 11, **Abort** during delivery keeps the worktree and does not run
  section 10, which would record a failed retrospective. No notification is sent.
- Section 11 step 1 says that no `feedback.py` command runs, not "no command":
  finding `<root>` runs `git`.

One limit of section 11 step 2: it finds an interrupted session by the branch of
its worktree. A session interrupted during the merge of section 8a, on a detached
`HEAD`, is not found; its records stay on the `maint/feedback-*` branch, which
`offer` and `send` read, but they are not delivered to the base branch.

## Guidance applied

- G-dev-1

## Steps done

- Step 1, the config key `pluginFeedback`: `b05fbf3`
- Step 2, from a note to the issue text: `29b8ce4`
- Step 3, the local scrub: `cd29bf1`
- Step 4, the log of sent notes and the notes to offer: `699a7bf`
- Step 5, the target repository, the `gh` client and the draft: `c33c0fe`
- Step 6, `scripts/feedback.py`: `ddd2d33`
- Step 7, the feedback step and `--feedback` in the `ticket-retro` skill: `e6d31c2`
- Step 8, documentation and descriptions (task T6): `77cf351`, followed by
  `a257e6b` (rewrap of two README lines) and `c5f0cfc` (see below)
- A fix found by the verification: `feb81b8`

## Verification

On `c5f0cfc`:

- `env -u TYPESAFE_API_KEY uv run pytest`: 5698 passed, 1 skipped, 64
  deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main...HEAD | grep -E '^[+-].*"version": "[0-9]+\.[0-9]+\.[0-9]+"'`:
  prints nothing.
- `git diff --name-only origin/main...HEAD -- .github plugins/destructive-guard release`:
  prints nothing.

Two things failed first and were fixed:

- The `version` grep printed one line, a fixture of
  `tests/test_marketplace_source.py`. The entry now holds `scope` instead of a
  version number; what the test case checks is the same (`feb81b8`).
- One test of the full run failed: `test_ticket_init_docs.py` pins a sentence of
  `references/config.md` that step 8 had reworded. The sentence is back and
  `pluginFeedback` is named after it; the test is unchanged (`c5f0cfc`).

## Deviations from the plan

No other approach. Task T6:

- `tests/test_marketplace_source.py`, a file of step 5, changed for the
  verification (above).
- Besides what step 8 lists, sentences of the planned files that the feature
  made untrue were corrected: `references/maintenance.md` said that only
  `maint.py record` writes the log, that every log entry has a `baseCommit` and
  that a question nobody can answer ends as its Abort option;
  `references/guidance.md` said that no check enforces the neutral wording of a
  note.

Not changed, for the review:

- `skills/ticket-retro/SKILL.md`, introduction: "the session never changes the
  config" is written about config proposals. Read on its own it is not true
  after **Turn feedback off**, which runs `feedback.py off`. The file is not one
  of step 8.

## Guidance applied

- G-dev-1

## Review fixes round 1

### Findings fixed

- `review.md` line 7 (Important), `feedback/scrub_entry.py`: a name of several
  words passed the scrub when it was written with another separator. Fixed in
  `93fca12`: the words of a name may be joined or separated by white space, `-`
  and `_`, so `acme-shop` is found in `Acme Shop`, `acme_shop` and `AcmeShop`,
  and `Jane Doe` in `jane-doe`, the pattern half of the slug included. The
  whole-word boundaries and `path_only` are unchanged. The new cases are in
  `tests/test_feedback_scrub.py`.

Choices within the fix:

- Of the two forms the finding allows, words with nothing between them are found
  too (`*`, not `+`). A directory `web-hooks` therefore also blocks `webhooks`:
  a false block is preferred over a miss.
- A `-` or `_` at the edge of a name stays part of it. Otherwise a directory
  `__tests__` would block the bare word `tests`.
- Known ticket keys use the same class, so `PROJ 1` and `PROJ1` are now found for
  a ticket directory `PROJ-1`.
- Still not found, and now named in the README and in the docstring of
  `TextScrub`: a one-word name written as several words, another character
  between the words (`acme.shop`), and a name without the `-` or `_` at its edge.

The minor findings are not fixed.

### Verification

On `93fca12`:

- `env -u TYPESAFE_API_KEY uv run pytest`: 5742 passed, 1 skipped, 64
  deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main...HEAD | grep -E '^[+-].*"version": "[0-9]+\.[0-9]+\.[0-9]+"'`:
  prints nothing.
- `git diff --name-only origin/main...HEAD -- .github plugins/destructive-guard release`:
  prints nothing.

## Guidance applied

- G-dev-1
