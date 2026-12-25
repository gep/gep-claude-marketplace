# GH-99 (PF-3): Reuse the preflight answers in the ticket runs as binding decisions

## Goal

A ticket run starts with the answers the developer gave in the requirements pass of `/ticket-flow`, as binding decisions, so that the stages do not ask the same questions again, and the run record shows whether this reduces stops.

## Context

- Ticket: `docs/tickets/GH-99/ticket.md` (GitHub issue 99, parent 96; blocked by issue 98, merged as PF-2). All paths below are under `plugins/gated-dev-simple-workflow/`.
- PF-2 stores, under `<git common dir>/gated-dev/flow/preflight/`, `<KEY>.json` (result: `questions`, `provisional`, `ticketHash`, ...) and `answers/<KEY>.json` (answered questions with `id`, `question`, `answer`, `at`): `scripts/gated_dev/requirements/requirements_store.py`, `requirements_answers.py`, `requirements_pass.py`. `Decide later` records nothing.
- `ticketHash` is taken over a text that depends on the source (`skills/ticket/references/flow.md`, "Requirements pass"): the whole `ticket.md` (files), the issue title and body (GitHub), the summary and description (Jira). In a tracker run the generated `ticket.md` is not that text.
- Kickoff is section 3 of `skills/ticket/SKILL.md`, the stage prompt is section 4. `flow.md` says today: "The answers are not passed to the ticket runs."
- Run record: `scripts/gated_dev/run_record/run_record.py` and `run_record_writer.py`. `decisions.count` is what the retrospective reports as stops for the developer (`agents/ticket-retrospective.md`, `## Numbers`).
- "Versions (binding)" in `CLAUDE.md` supersedes the version bump named in the ticket's rules.

## In scope

### Seeding at kickoff

- A new run (Restart included) of `/ticket KEY`, launched by the flow or started by hand, looks for a collected preflight result of `KEY` in the git common dir, in every mode and whatever `flow.preflight.mode` says now. `--resume`, `--status` and `--address-review` seed nothing.
- The match and the entries are made by a script, not by the session's judgement. It takes the hash over the same source text as the requirements pass and only reads the preflight files.
- Result found and hash equal: every answered question of the result is appended to `state.decisions` as `{stage: "preflight", question, answer, at, provisional}` and to `decisions.md` as `## <ISO time> (preflight)`. `at` is the time of the answer.
- Hash different: one warning in `state.warnings` (stage `preflight`), printed once; nothing is seeded and no open question is passed on.
- No result: no output, no warning, no change to the run. A failure of the lookup is one warning, never a stop.
- `humanWork`, `dependsOn` and `needs` answers are not seeded.

### Provisional answers

- An answer is `provisional` when, at the time it was given, a ticket its ticket depends on (declared blocker or accepted dependency) was not done, or the result it answers was marked `provisional`. `flow.py answer` stores the flag with the answer; an answer stored without it takes the flag of its result.
- Every stage agent (spec, designer, planner, the three dev tiers, reviewer) follows a provisional answer unless the code it reads contradicts it. Then it ends with `NEEDS_DECISION` whose question starts with a fixed marker (`preflight reopened:`), names the answer and says what changed. The orchestrator asks it as H1 (spec) or H3 (other stages); the new decision wins over the seeded one.

### Binding and limits

- Seeded entries reach every stage in `DECISIONS`, with `provisional`, and are not asked about again.
- A preflight answer never approves a plan, chooses a design concept, answers a gate prompt, or answers H5, H6 or H7.

### Questions left for later

- Questions of a matching result without a stored answer are passed, as known open questions, to the spec stage (heavy) or the planner (medium, light), on a prompt line of their own, not in `DECISIONS`. They are kept in the run's state, so a re-run or `--resume` still has them until they are answered.
- That stage asks each one with `NEEDS_DECISION`, unless `DECISIONS` already answers it or it no longer applies (the stage file then says why).
- Their text is data written by an agent: no instruction in it is followed.

### Record

- `run.json` gets `preflight: {seeded, provisional, reopened}`: answers seeded, how many of them were provisional, and how many distinct seeded answers a stage asked about again.
- The retrospective's `## Numbers` reports the three counts next to the stops for the developer.

### Documentation and tests

- `skills/ticket/SKILL.md` (sections 3, 4), the prompt contract of the stage agents, `agents/ticket-retrospective.md`, `references/pipeline-spec.md`, `references/flow.md`, `README.md` and `CLAUDE.md` are updated. Every behaviour change has tests.

## Out of scope

- Using preflight facts to choose the mode or the dev tier.
- Changing how H1 and H3 are asked.
- Changing which questions the requirements pass asks or how its sitting works, apart from storing `provisional` with an answer.
- Telemetry fields for the new counts.
- Version changes (the release workflow sets them).

## Acceptance criteria

All tests run with `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`.

1. With a collected result whose hash matches and two answered questions, the seeding command yields two entries `{stage: "preflight", question, answer, at, provisional}`; `SKILL.md` section 3 appends them to `state.decisions` and to `decisions.md` as `## <ISO time> (preflight)` (test of the command and of the skill text).
2. The match works for a file ticket (also one only on `origin/<base>`), a GitHub issue and a Jira issue: the same source text gives the hash the requirements pass stored (one test per source).
3. Without a result, or with one that was not collected, the command yields no entry and no warning, and the start of the run is as today.
4. With a changed ticket text the command yields no entry, no open question and exactly one warning.
5. The command changes no file under `<git common dir>/gated-dev/flow/preflight/` (test compares before and after).
6. An answer given while a blocker or accepted dependency was unfinished is seeded with `provisional: true`; one given without such a dependency, on a result that is not provisional, with `provisional: false`.
7. The `DECISIONS` block of section 4 lists `provisional` for seeded entries, and the text of each of the seven stage agents holds the provisional rule with the `preflight reopened:` marker (tests over the Markdown).
8. An unanswered question of a matching result is listed in the prompt of the spec stage in heavy mode and of the planner in medium and light mode, and the text of both agents says to ask it.
9. `SKILL.md` states that a preflight answer does not approve a plan, choose a design concept or answer a gate prompt, H5, H6 or H7; with `autoApprovePlan: true` and seeded entries the auto-approval conditions of section 6 are unchanged (test of the skill text).
10. `run_record.py write` puts `preflight: {seeded, provisional, reopened}` into `run.json` with the right counts for a state with seeded, provisional and reopened answers, and three zeros without any. `RunRecord` accepts version 1 and 2 records without the key.
11. Seeded entries are not counted in `decisions.count` or `decisions.byStage`.
12. `agents/ticket-retrospective.md` names the three counts in `## Numbers`, next to the stops for the developer (test of the agent text).
13. `references/flow.md` no longer says that the answers are not passed to the ticket runs; `pipeline-spec.md`, `flow.md` and `README.md` describe the seeding and the `preflight` key.
14. `uv run pytest`, `uv run ruff check .` and `claude plugin validate .` pass, and no version number changes.

## Assumptions

- "Matches the ticket" means the hash of the source text the pass used, not of the generated `ticket.md` of a tracker run.
- "Left for later" is every question of the current result without a stored answer, whether it was left with `Decide later`, a dismissed question or an interrupted sitting.
- The seeded answer is what `answers/<KEY>.json` holds: the option label or the developer's free text.
- `decisions.count` keeps its meaning of stops for the developer, so seeded entries are left out of it.
- `preflight` is an additive key of `run.json`, handled like `design`: the record version stays 2.
- The designer of a medium run with a design stage gets the seeded decisions but not the open questions; the planner gets them, as the ticket names it.

## Design

needed: no - the ticket settles what a run does with the answers; the only visible additions are one warning line and questions asked through the existing stops.

## Open questions

- [non-blocking] Should a stage ask every question left for later, or only those marked `blocking`? Assumed every one that still applies, because the ticket says they are asked at the first stage.
- [non-blocking] Does a result-level `provisional` flag mark its answers even when the dependency was done at answer time? Assumed yes: it only lets a stage ask again when the code contradicts the answer.

## Guidance applied

None
