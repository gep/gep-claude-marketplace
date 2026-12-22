# CLAUDE.md review 2026-12-21

## Window

`origin/main` from 2026-12-14T15:55:03Z to 8c64402: 2 tickets (AD-7, AD-3), 176 commits. Targets: `CLAUDE.md`. Retrospective notes: none.

Dry run: no file was changed. The checkout under review is at `b29f0d8`, 46 commits behind `origin/main`, so its `CLAUDE.md` is older than the one on the base branch. The base branch already holds the previous review (`1fea184`) and the documentation updates of AD-7 and AD-3.

No retrospective notes were passed to this run. `docs/workflow/retro/retro-1.md` on `origin/main` has a section for this review; it was read as part of the window, and the finding it names rests here on the ticket files and the test code.

## Findings

Line numbers are those of the checkout (`b29f0d8`) unless marked "base" (`8c64402`).

- **Missing** `CLAUDE.md:78` (base: line 79): the test commands do not say that in a launcher-started session (`TICKET_FLOW_KEY` set) `tests/test_notify.py::test_silent_without_ticket_flow_key` fails unless the variable is unset. `IsolatedEnv.clean` of `gated-dev-simple-workflow` does not drop it, at `8c64402` too. Evidence: AD-7 (`dev-report.md`), AD-3 (`dev-report.md`), `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py`, `plugins/gated-dev-simple-workflow/tests/test_notify.py`, `d7727e4`. Action: proposed, see below.
- **Stale** `CLAUDE.md:44`: the lookup order of `run.sh` and its error line lack `.gep-sw-venv` and `bootstrap.sh`. Evidence: AD-7, `00cd84a`, `622159b`. Action: none, because already fixed on `origin/main` (`712bbb8`).
- **Missing** `CLAUDE.md:39`, `CLAUDE.md:40`: headless retrospective, run record version 2, `run_record.py outcome` and `## Guidance applied` are not described. Evidence: AD-7, AD-3, `39e2669`, `d9d8e38`. Action: none, because already fixed on `origin/main` (`712bbb8`, `d9d8e38`).
- **Stale** `CLAUDE.md:78`, `CLAUDE.md:80`: the statement that the Markdown skills and agents have no tests, and three test helper names. Action: none, because already fixed on `origin/main` (`1fea184`).
- **Missing** `CLAUDE.md:38`: the run record is not mentioned. Action: none, because already fixed on `origin/main` (`1fea184`).
- **Contradiction** `CLAUDE.md:21` (base: line 21): the list of shipped skills does not name the `launch` skill. Evidence: `plugins/gated-dev-simple-workflow/skills/launch/SKILL.md`, changed in this window by AD-7 (`b198aa7`). Action: proposed, see below.
- **Missing** `CLAUDE.md` base line 40: the file names `<workflowDir>/guidance` and `## Guidance applied` but does not say that stage agents read `<workflowDir>/guidance/<role>.md` on top of their agent file. Evidence: AD-3 (`1138b36`), `2b2d353`, `docs/workflow/guidance/`. Action: proposed, see below.

## Changes

_None._

## Proposed, not applied

All entries refer to `CLAUDE.md` as it is on `origin/main`.

- `CLAUDE.md`: in "Test and validate", after the `gated-dev-simple-workflow` test command (base line 79), add: "In a session the launcher started (`TICKET_FLOW_KEY` set), run it as `env -u TICKET_FLOW_KEY uv run pytest ...`, or `tests/test_notify.py::test_silent_without_ticket_flow_key` fails." Net growth 0 lines. Not applied: dry run. This is the strongest of the proposals. Once the test helper drops the variable, the sentence is not needed.
- `CLAUDE.md`: name the `launch` skill in the "Ships" column of the plugin table (base line 21). Not applied: dry run; weak evidence, since "launcher" in that column may stand for it and the file names `/launch` elsewhere.
- `CLAUDE.md`: add a short note that stage agents read `<workflowDir>/guidance/<role>.md` (reference `skills/ticket/references/guidance.md`). Not applied: dry run; weak evidence, since the file already names the directory, the script and the reference.

## Notes for the retrospective

_None._
