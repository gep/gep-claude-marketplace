# PF-4 dev report

## Task T1

Rule classes, in `plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/`.

### Steps

- Step 1, allow-list and text helpers: `1cc8a27`
- Step 2, the six rules and `TextCheck`: `2b0717b`

### Checks

- `uv run pytest` on `test_hygiene_allow_list.py`, `test_hygiene_rules.py` and `test_one_class_per_file.py`: 156 passed
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 3975 passed
- `uv run ruff check .`: clean

### Deviations from the plan

- The character class of the ticket key prefix is written `[0-9A-Z]`, not `[A-Z0-9]`. It matches the same texts. In the plan's order the source itself holds the look-alike `Z0-9`, which the `destructive-guard` list of Step 5 does not have, so the copy of that module would fail its tree test.
- `<WORKTREE>/tmp/x` is accepted because `/tmp/x` is a listed path, not by the pattern. The plan's pattern reads a path that follows `>`, which the rejected case "after `>`" needs. Another path written after a `<...>` placeholder is reported.

### For Task T2

A temporary scan of the tree with the lists of Steps 3 and 5 (with no `destructive-guard` paths and no exemptions) reported the places those exemptions and the four path entries are for, and nothing else.

## Guidance applied

None

## Task T2

The list, the tree test of `gated-dev-simple-workflow` and the repo-level test.

### Steps

- Step 3, allow-list, test helpers and `test_hygiene.py`: `6cfca2f`
- Step 4, `test_hygiene_repo.py`: `1f72139`

### Checks

- `uv run pytest` on `test_hygiene.py`, `test_no_named_mcp.py` and `test_one_class_per_file.py`: 24 passed
- `uv run pytest` on `test_hygiene_repo.py`: 7 passed
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 4000 passed
- `uv run ruff check .`: clean

### Deviations from the plan

- `Offenders` has a second method, `unlisted()`: the five new names of criterion 5 (prefix, host, GitHub owner, GitHub repository, MCP server). Both tree tests use it, and the copy of Step 5 can too.

The tree needed no rewording: before the exemptions were added, the scan reported only the places Step 3 lists.

### For Task T3

In the copy of `test_hygiene.py`, the last three tests (and the `GitRepo`, `TrackedFiles` and `os` imports) are the `TrackedFiles` cases to leave out; the file count becomes 50.

## Guidance applied

None

## Task T3

The copy for `destructive-guard` and the documentation.

### Steps

- Step 5, copy, its allow-list and tree test, and the equality test: `0d09e9f`
- Step 6, `CLAUDE.md` and `docs/history.md` of the workflow plugin: `65d7115`

### Checks

- `uv run pytest` on `destructive-guard`'s `test_hygiene.py` and `test_one_class_per_file.py` and on `test_hygiene_copies.py`: 21 passed
- `git grep -nE 'gated_dev|gd_testkit' -- plugins/destructive-guard/tests`: no output
- `uv run pytest` on `test_hygiene.py` and `test_hygiene_repo.py` of the workflow plugin: 25 passed
- `wc -l CLAUDE.md`: 110

### Deviations from the plan

- `CLAUDE.md` says that an exemption names a file, a kind and a text, because the rule is part of the match, and that a bare app or product name is not caught with the excluded providers aside, because those are.

## Guidance applied

- G-dev-1

## Steps done

- Step 1: `1cc8a27`
- Step 2: `2b0717b`
- Step 3: `6cfca2f`
- Step 4: `1f72139`
- Step 5: `0d09e9f`
- Step 6: `65d7115`

## Verification

All run after Step 6.

- `uv sync`: ok
- `uv run ruff check .`: clean
- `env -u TYPESAFE_API_KEY uv run pytest`: 4863 passed, 1 skipped, 64 deselected
- `env -u TYPESAFE_API_KEY uv run pytest plugins/destructive-guard`: 682 passed, 1 skipped, 64 deselected
- `uv run pytest plugins/gated-dev-simple-workflow`: 4002 passed
- `claude plugin validate .`: passed
- `git diff origin/main...HEAD` over the manifests, filtered for version lines (criterion 14): no output
- `git diff --name-only origin/main...HEAD` over `test_no_named_mcp.py` and `test.yml` (criteria 11 and 12): no output

## Deviations from the plan

The points under the three task sections above. None changes the approach, and no file outside the plan was changed.

## Guidance applied

- G-dev-1

## Review fixes round 1

### Findings fixed

- Critical, `review.md:7` (`remote_finder.py:14`, only the first URL of a run of characters was checked): `43e4d6b`. A URL ends at a Markdown link target, and the next search starts where the authority of the last match ends. The copy in `destructive-guard` has the same change. New cases in `test_hygiene_rules.py`: 8 rejected and 3 accepted, all 11 failing before the fix.

One addition to the suggested fix: a URL also ends where a further scheme starts. Without it, two comma-joined URLs whose first one has a port and no path still hid the second, because it starts before the first authority ends and the first host reads as allowed. So a URL inside the query or path of another is now checked on its own.

No sentence that describes the check in `CLAUDE.md`, `docs/history.md` or the docstrings became untrue, and the lists did not change. The minor findings are left as they are.

### Verification

- `uv sync`: ok
- `uv run ruff check .`: clean
- `env -u TYPESAFE_API_KEY uv run pytest`: 4875 passed, 1 skipped, 64 deselected
- `env -u TYPESAFE_API_KEY uv run pytest plugins/destructive-guard`: 682 passed, 1 skipped, 64 deselected
- `uv run pytest plugins/gated-dev-simple-workflow`: 4014 passed
- `claude plugin validate .`: passed
- Version lines in the manifest diff (criterion 14): none
- Changes to `test_no_named_mcp.py` and `test.yml` (criteria 11 and 12): none

## Guidance applied

- G-dev-1
