# AD-5: review

## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/telemetry/maint_telemetry.py:121 — a session that fails before a usable corpus file exists (the `corpus` command fails in `/claude-md-review` section 7 step 1) claims the marker and then raises, so no `failed` event is sent (criterion 10; accepted in the plan's risks) — for outcome `failed`, send `windowTickets: null` when the corpus cannot be read.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/telemetry/install_id.py:78 — the id is published with `os.link` only, so a state directory on a filesystem without hard links fails every send with `cannot write the install id` — fall back to an exclusive `os.open(O_CREAT | O_EXCL)` when `link` is not supported.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/telemetry/sent_events.py:33 — the claim does not wait for a live lock, so two sessions closing at the same moment (parallel `/ticket-flow` merges) drop one event with a warning, and nothing reruns it after the worktree is removed — retry taking the lock for a short, bounded time (this repeats no send).

## Guidance applied

None

VERDICT: PASS
