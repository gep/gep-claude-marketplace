# Dev report: GH-70

## Steps done

- Step 1: drop `TICKET_FLOW_KEY` in `IsolatedEnv.clean` (test first). Commit `a129610` (`test(GH-70): drop TICKET_FLOW_KEY from isolated test env`, trailer `Plan-Step: 1`).
  - `test_silent_without_ticket_flow_key` now sets `TICKET_FLOW_KEY` with `monkeypatch`; it failed on `assert call is None` before the helper change.
  - `IsolatedEnv.clean` drops `TICKET_FLOW_KEY` by exact name next to `CLAUDE_PROJECT_DIR`; `_DROP` unchanged; docstrings of the module and of `clean` name the launcher's variable.
  - The helper file was formatted with `ruff format`. `test_notify.py` was not reformatted: its existing layout already differed from `ruff format` before this change.

## Verification

- `env -u TYPESAFE_API_KEY TICKET_FLOW_KEY=PROJ-1 uv run pytest`: 2813 passed, 1 skipped, 64 deselected, exit 0.
- `uv run ruff check .`: All checks passed.

## Deviations from the plan

None

## Guidance applied

None
