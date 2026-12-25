## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/feedback/scrub_entry.py:28 — only white space inside a name is flexible, so a multi-word project, repository, owner or author name written with another separator passes the scrub and is offered for a public issue: an entry `acme-shop` does not hit "Acme Shop", `acme_shop` does not hit "acme-shop", and `Jane Doe` does not hit "jane-doe" (also in the pattern half of the slug); checked by running `ScrubEntry.matches`, and the README's list of what is not read does not name this case — split the name on runs of white space, `-` and `_` and join the pieces with `[\s_-]+` (or `*`, as `ProviderRule.BETWEEN_WORDS` does), keep the whole-word boundaries and `path_only`, and add these cases to `tests/test_feedback_scrub.py`

## Minor

- plugins/gated-dev-simple-workflow/README.md:1241 — "a local absolute path" promises more than `LocalPathRule` reads: only drive letters and the listed roots are matched, so a path under `~/` or `/srv/` passes when it holds no top-level directory name, and "What the check does not read" (line 1248) does not say so — name it there and in the `TextScrub` docstring
- plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md:8 — "the session never changes the config" is no longer true after **Turn feedback off**, which runs `feedback.py off` — limit the sentence to config proposals
- plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md:186 — a `--feedback` session interrupted during the merge of section 8a leaves its worktree on a detached HEAD, which this branch-based lookup misses, so its records count as sent in this clone but never reach the base branch (noted in the dev report) — also find the worktree by its `maint-feedback-*` directory and switch it back to its branch

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
