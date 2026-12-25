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
