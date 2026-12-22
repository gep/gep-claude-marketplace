# Plan: GH-70

`GD` = `plugins/gated-dev-simple-workflow`.

## Acceptance criteria

- `IsolatedEnv.clean()` in `GD/tests/gd_testkit/isolated_env.py` leaves out an inherited `TICKET_FLOW_KEY`; an overlay that sets it still wins.
- `test_silent_without_ticket_flow_key` passes with `TICKET_FLOW_KEY` set in the session, and fails without the fix in any session, CI included.
- The whole test suite passes with `TICKET_FLOW_KEY` set.

Outside this branch: removing G-plan-1 from `docs/workflow/guidance/plan.md`. The ticket lists it as "to remove afterwards", and a ticket run may not change guidance (`GD/skills/ticket/references/guidance.md`, "Stage agents never write guidance"). A person removes the rule on the base branch after the merge. The note for `CLAUDE.md` was only proposed in `docs/workflow/retro/retro-1.md`; `CLAUDE.md` does not contain it, so nothing is to be removed there.

## Mode

keep

## Steps

### Step 1: Drop `TICKET_FLOW_KEY` in `IsolatedEnv.clean`

Test first. In `GD/tests/test_notify.py`, make the existing test independent of the session it runs in:

```python
def test_silent_without_ticket_flow_key(tmp_path, monkeypatch):
    monkeypatch.setenv("TICKET_FLOW_KEY", "PROJ-1")  # as in a launcher-started session: IsolatedEnv.clean drops it
    status, _, call = run_notify(tmp_path, stdin=EVENT)
    assert status == 0
    assert call is None
```

Run it and see it fail on `assert call is None`. Then in `GD/tests/gd_testkit/isolated_env.py`:

- drop `TICKET_FLOW_KEY` by exact name, next to `CLAUDE_PROJECT_DIR` (for example `k not in ("CLAUDE_PROJECT_DIR", "TICKET_FLOW_KEY")`); keep `_DROP` as it is;
- name `TICKET_FLOW_KEY` in the docstring of `clean`, and make the module docstring cover the launcher's variable as well as the gate settings.

Leave the other tests in `test_notify.py` alone: they already pass the variable as an overlay. Leave `plugins/destructive-guard/tests/dg_testkit/isolated_env.py` alone: that plugin does not read the variable.

Files: `plugins/gated-dev-simple-workflow/tests/test_notify.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_notify.py` fails in `test_silent_without_ticket_flow_key` before the helper change and passes completely after it.

## Tasks

### Task T1: Isolate the tests from the launcher's ticket key

Steps: 1
Read first: None
Provides: None
Tier: pawn - one mechanical step, spelled out in full, in two test files.

## Gated operations

None

## Verification

```bash
env -u TYPESAFE_API_KEY TICKET_FLOW_KEY=PROJ-1 uv run pytest
uv run ruff check .
```

The first command sets `TICKET_FLOW_KEY` on purpose, so the run proves the fix whatever session it starts in. Baseline before the fix, for the plugin alone with the variable set: 1 failed (`test_silent_without_ticket_flow_key`), 1966 passed in 6:20. The whole repo takes longer, so run it in the background.

## Risks

- A test could rely on inheriting `TICKET_FLOW_KEY`. None was found: every test that needs it passes it as an overlay, and overlays are applied after the drop.
- Until G-plan-1 is removed on the base branch, later plans keep the extra `env -u TICKET_FLOW_KEY`. That is harmless. The PR description should name the removal as a follow-up.
- The change touches only tests, but it lies under `plugins/gated-dev-simple-workflow/`, so the merge releases a new patch version unless the PR gets the label `release:none`.

## Dev tier

pawn - one step, nothing left open, low risk, two test files.

## Guidance not applied

- G-plan-1: its command unsets `TICKET_FLOW_KEY`, which would hide the defect this ticket fixes. The verification command sets the variable instead; the `-u TYPESAFE_API_KEY` part is kept.

## Guidance applied

None
