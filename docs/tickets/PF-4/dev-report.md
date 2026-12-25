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
