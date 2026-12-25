# PF-4 review

Subject: the diff of `origin/main...HEAD`. The hygiene, one-class-per-file and `test_no_named_mcp.py` tests of both plugins pass (204 passed) and `ruff check` is clean. The full suite was not run again; the dev report records it as passing.

## Critical

- plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/remote_finder.py:14 — the scheme alternative consumes the whole run of non-space characters and `finditer` does not look inside it, so a second URL in the same run is never checked. `[https://pypi.org/p](https://<unlisted>/x)`, a badge link `[![b](https://pypi.org/b.svg)](https://<unlisted>)` and two comma-joined URLs give no finding when the first is allowed, including when the second is an unlisted GitHub owner or repository. These are common Markdown forms, so acceptance criterion 5 is not met for them, and the `TextCheck` docstring does not list the gap. The reverse also happens: an allowed label URL without a path, directly followed by its link target, is reported because the host reads as both together. — Fix: end a URL at `](`, and after each match search again from the authority end (not from the match end) so a later `scheme://` in the same run is found. Add rejected cases for a Markdown link with a URL label, a badge link and a comma-joined pair (second URL unlisted), and accepted cases for a label and target that are both allowed. Copy the change to `plugins/destructive-guard/tests/dg_testkit/hygiene/remote_finder.py`. A scan of the current tree found no hidden offender, so the lists need no change.

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/local_path_rule.py:15 — the lookbehind also hides a path in Markdown bold or italics (`**` or `_` directly before the root) and one glued to a flag such as `-I`; none of these is in the `TextCheck` docstring's list of what is not read. — Either read a path after Markdown emphasis or name these forms in the docstring (and copy to the other plugin).
- plugins/gated-dev-simple-workflow/tests/test_hygiene_rules.py:176 — the accepted case `<WORKTREE>/tmp/x` passes only because `/tmp/x` is in the test's list; any other `<WORKTREE>/tmp/...` path is reported, although the plan lists it as accepted (the dev report records this). — Drop the case or add a comment saying why it passes, so the test does not suggest that the pattern accepts it.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
