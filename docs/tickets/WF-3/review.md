## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_launcher.py:100 — `--dry-run` also refuses while a launch is running or a PR is open (plan I7), although acceptance criterion 7 says a dry run only prints the plan; the refusal is documented in maintenance.md, but a dry run could instead print the plan and put the block in `note` — decide in WF-5/WF-6 whether a dry run should refuse.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_kinds.py:25 — the kind table names `/ticket-retro` and `/claude-md-review`, which do not exist in this release, so a real `launch.py --maint retro` opens a session on an unknown command and records a running launch for up to 48 hours — expected for this ticket (the commands belong to WF-5/WF-6); `maint.py finish --kind K --outcome failed` clears it, and the docs already say the commands arrive later.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_cli.py:293 — `record` builds a `LockedStateFile` for the working-tree log with a `log.lock` path and an empty `busy` text that are never used (`write` takes no lock) — build it with no lock path, or take the lock; only the atomic write is needed.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_cli.py:140 — `--changed` entries are stored without the relative-path check that `--report` gets (`..` or absolute paths pass), and `MaintLog` checks them only as strings — apply the same relative-path check to `changed` entries in `MaintLog._check_entry`.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_state.py:19 — a `failed` run does not move the due window (plan I2), so a kind whose session keeps failing is due again at once; spec rule 5 says "the state's last `finishedAt`" — documented in maintenance.md and the README design entry, but WF-5/WF-6 should know the caller must not relaunch in a loop (the 48-hour stale limit and `finish --outcome failed` do not stop it).
- plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_launcher.py:154 and plugins/gated-dev-simple-workflow/scripts/gated_dev/maint/maint_cli.py:204 — `_pr_state` (the `gh pr view <url> --json state` rule) exists twice, and `MaintLauncher` calls the private `TicketProject._exclude` and `LaunchNaming._PLAIN_ARG` — move the PR state read into one shared class (for example `PrClient`) and expose a public method for the exclude entry.

VERDICT: PASS
