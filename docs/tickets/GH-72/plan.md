# Plan: GH-72

## Acceptance criteria

- The `changed outside the allowed paths` row of the `--retro` error table in `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md` says "the five guidance role files".
- The docstring of `RetroCheck` in `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py` says "the five guidance role files".
- A test derives the number from `len(GuidanceRoles.ROLES)` and fails when either text states another number.
- No behaviour changes: `GuidanceRoles.ROLES` and the logic of `RetroCheck` stay as they are.

## Mode

keep

## Steps

### Step 1: Correct the number of guidance role files and pin it with a test

Write the test first, see it fail, then correct the two texts. A search of the repo outside `docs/` found no other wrong count (`guidance.md` already says "the five roles" for `init`). `docs/workflow/dogfood-1.md` quotes the old wording as the record of the defect; leave it alone.

1. In `plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`, add these imports above `from gd_testkit import GD`, in the same import block:

   ```python
   from gated_dev.guidance.guidance_roles import GuidanceRoles
   from gated_dev.guidance.retro_check import RetroCheck
   ```

   and add this test after `test_guidance_reference_describes_how_the_retrospective_writes_guidance`:

   ```python
   def test_the_retro_check_texts_state_the_number_of_guidance_roles():
       count = {4: "four", 5: "five", 6: "six", 7: "seven"}[len(GuidanceRoles.ROLES)]
       phrase = f"the {count} guidance role files"
       row = next(line for line in GUIDANCE.splitlines() if line.startswith("| `changed outside the allowed paths`"))
       assert phrase in row
       assert phrase in " ".join(RetroCheck.__doc__.split())
   ```

2. Run the check below; the new test must fail.
3. In `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`, in the `changed outside the allowed paths` row, replace "the four guidance files" with "the five guidance role files". Keep the rest of the row.
4. In `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`, in the `RetroCheck` docstring, replace "the four guidance role files" with "the five guidance role files".
5. Run the check again; it must pass. Commit all three files as `fix(gated-dev-simple-workflow): say five guidance role files in the retro check texts`.

Files: `plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`, `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/retro_check.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests/test_retro_docs.py plugins/gated-dev-simple-workflow/tests/test_retro_check.py` passes, and `git grep -niE "four guidance" -- plugins` prints nothing.

## Tasks

### Task T1: Correct and pin the number of guidance role files

- Steps: 1
- Read first: `plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_roles.py`
- Provides: None
- Tier: pawn - one mechanical step with the exact texts and test given; no gated operation, no risk path

## Gated operations

None

## Verification

```bash
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow
uv run ruff check .
claude plugin validate .
```

## Risks

- A later role changes the count: the new test then fails and points at both texts. This is intended.
- The docstring is wrapped over several lines, so the test collapses whitespace before it searches for the phrase.
- Version fields must not be touched; the release workflow sets them after the merge.

## Dev tier

pawn - 1 step, nothing left open, wording only plus one small test, 3 files in one plugin, no gated operations

## Guidance applied

- G-plan-1
