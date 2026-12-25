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
