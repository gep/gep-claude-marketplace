# Dev report: PF-1

## Task T1

### Steps

- Step 1 (config `flow.preflight`): `4cb3e41`. Check of the step: 926 tests passed, `uv run ruff check .` clean. After that run one docstring was reworded; `test_launch_units.py` and `test_one_class_per_file.py` passed again (509).

The plan's `## Verification` was not run: it follows the last task.

### Deviations from the plan

None.

### Notes for later tasks

- "Single line" is implemented as the plan defines it (`str.isprintable()`, a tab allowed). That rejects line separators, control characters and format characters such as U+200B, but not every invisible character (U+034F and U+3164 count as printable). Docs should not say that every zero-width character is rejected.
- Sentences that step 1 made untrue or imprecise:
  - `skills/ticket/references/config.md`, "New options": "Sub-keys of `tracker` and `flow` are not added: both are off or unset by default" (step 5 corrects it); the "Keys" table gives `none` as the default of `flow`.
  - `skills/ticket-flow/SKILL.md` section 1 step 1 ("adds keys an existing file lacks with their defaults"), `skills/ticket-init/SKILL.md` ("adds the keys it lacks with their defaults") and `CLAUDE.md` ("keys an existing file lacks are added with their defaults") do not hold for sub-keys of an existing `flow`. The same was already so for sub-keys of `tracker`. `skills/ticket-init/SKILL.md` is in no step's file list.

## Guidance applied

- G-dev-1
