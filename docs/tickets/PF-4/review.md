# PF-4 review

Subject: the diff of `origin/main...HEAD`, after review fixes round 1. The base branch has no commits that the ticket branch lacks. The hygiene, one-class-per-file and `test_no_named_mcp.py` tests of both plugins pass (216 passed) and `ruff check` is clean. The full suite was not run again; the dev report records it as passing.

The Critical finding of round 1 (only the first URL of a run of characters was checked) is fixed in both copies: the Markdown link, badge link, comma-joined and nested-query forms are reported, and label and target that are both allowed give no finding.

## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/remote_finder.py:36 — two rare GitHub forms are still not read: an address without a scheme joined by a comma to a URL that has a port and no path (`http://localhost:8080,github.com/<owner>/<repo>`, because the search resumes after the whole authority), and an SSH remote without a user (`github.com:<owner>/<repo>`). — Resume the search at a `,` or `;` inside an authority and read the user-less form, or name both in the `TextCheck` docstring (and copy to the other plugin).
- plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/local_path_rule.py:15 — the lookbehind also hides a path in Markdown bold or italics (`**` or `_` directly before the root), one directly after `)`, and one glued to a flag such as `-I`; the `TextCheck` docstring lists none of these. — Read a path after Markdown emphasis or name these forms in the docstring (and copy to the other plugin).
- plugins/gated-dev-simple-workflow/tests/test_hygiene.py:86 — the `GIT_CEILING_DIRECTORIES` patch has no effect, because `TrackedFiles.all` removes every `GIT_*` variable; the test passes only because `tmp_path` is outside a repository. — Drop the patch and run `TrackedFiles` on a directory that does not exist (`tmp_path / "missing"`), which makes git fail wherever the temporary directory is.
- plugins/gated-dev-simple-workflow/tests/test_hygiene_rules.py:185 — the accepted case `<WORKTREE>/tmp/x` passes only because `/tmp/x` is in the test's list; any other path written that way is reported, although the plan lists the form as accepted (the dev report records this). — Drop the case or add a comment that says why it passes.

## Guidance applied

None

VERDICT: PASS
