# GH-102 dev report

## Task T1

Steps done:

- Step 1, the label gate in the GitHub flow: `08d837e`
- Step 2, the gate in the flow's documentation: `73917ab`

Checks:

- Step 1: `env -u TYPESAFE_API_KEY uv run pytest -q .../test_github_flow.py .../test_flow_source.py`: 157 passed; `git grep -n check_author -- plugins`: nothing.
- Step 2: `env -u TYPESAFE_API_KEY uv run pytest -q .../test_github_skill.py .../test_github_docs.py .../test_doc_links.py .../test_no_named_mcp.py`: 80 passed.
- After both: `env -u TYPESAFE_API_KEY uv run pytest -q plugins/gated-dev-simple-workflow`: 3868 passed; `uv run ruff check .`: passed.

Deviations from the plan: None.

## Guidance applied

- G-dev-1

## Task T2

Steps done:

- Step 3, the issue form: `48ea893`
- Step 4, the pull request template: `5b54c26`
- Step 5, the triage rule: `d7d541c`

Checks:

- Step 3: `tests/test_plugin_feedback.py`: 7 passed; the one-time `ruby -ryaml` check parsed the form and printed the markdown element and the seven fields, each required.
- Step 4: `tests/test_plugin_feedback.py`: 8 passed.
- Step 5: `tests/test_plugin_feedback.py` and `tests/test_doc_links.py`: 53 passed; `wc -l < CLAUDE.md`: 117.

Deviations from the plan: None.

## Steps done

- Step 1, the label gate in the GitHub flow: `08d837e`
- Step 2, the gate in the flow's documentation: `73917ab`
- Step 3, the issue form: `48ea893`
- Step 4, the pull request template: `5b54c26`
- Step 5, the triage rule: `d7d541c`

## Verification

Run at `d7d541c`:

- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest`: 4737 passed, 1 skipped, 64 deselected.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: valid.
- `wc -l < CLAUDE.md`: 117 (limit 200).
- Version lines in the diff of the catalog and the `plugin.json` files against `origin/main`: none.

## Deviations from the plan

None

## For the PR description: what the maintainer does by hand

No pipeline step runs these.

- Before the merge, create the labels:
  - `gh label create plugin-feedback --description "Feedback from a project that uses a plugin"`
  - `gh label create accepted --description "Feedback a maintainer has triaged and rewritten"`
- After the merge, open "New issue" and check that the form renders and applies the label (AC2), and that a PR opened in the web UI shows the three questions (AC3).

## Guidance applied

- G-dev-1
