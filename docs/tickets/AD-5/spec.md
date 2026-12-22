# AD-5: Opt-in anonymous telemetry across installs

## Goal

A developer who opts in sends anonymous numbers about finished runs and maintenance sessions of `gated-dev-simple-workflow` to a collector they configure, so the plugin author can see across many installs whether stages, tiers and defaults earn their cost. Nothing is sent by default.

## Context

- Ticket: `ticket.md` (GitHub issue #58, parent #52).
- The run record `<ticketsDir>/<KEY>/run.json` (version 2) is written by `scripts/run_record.py write` (package `scripts/gated_dev/run_record/`), read only through `RunRecord`; shape in `skills/ticket/references/pipeline-spec.md` section 7. It is written in stage `complete` and again after each PR feedback round.
- Its strings include free text and identifiers (`ticket`, `title`, `baseBranch`, `modeHistory[].reason`, `devTierHistory[].reason`, `warnings[]`, `tasks[]`, `guidance.files`, `stages[].model`), so the event cannot be a filtered copy of it.
- It has the rule ids applied per role (`guidance.applied`) but not the number of rules in the guidance files.
- Maintenance sessions (`/ticket-retro`, `/claude-md-review`) have no `run.json`; their data is in `scripts/gated_dev/maint/` (log, local state) and the skills' closing sections.
- Config: `templates/config.json`, `TicketProject` (`scripts/gated_dev/launch/ticket_project.py`, unknown keys are errors, `--ensure-config` adds missing keys), `references/config.md`.
- PostHog capture API (checked in its docs): `POST <host>/i/v0/e/` with JSON `api_key`, `event`, `distinct_id` (top level) and optional `properties`; `properties.$process_person_profile: false` makes the event anonymous.

## In scope

- Config key `telemetry: {"enabled": false, "endpoint": null, "key": null}`: template, validation (object with only these keys; `enabled` boolean; `endpoint` and `key` string or null), added to existing configs by `--ensure-config`, documented in `references/config.md`.
- One mention of the option in `/ticket` section 0.
- An allow-list event class for the finished-run event and the maintenance-session event.
- `TelemetrySink`: JSON over HTTPS, standard library, 2 s limit, no retry, failure is one warning.
- A locally stored random install id.
- `run_record.py telemetry --key KEY --dry-run` and the sending commands the skills call.
- Sending from `/ticket` (and so `/ticket-flow` runs) and from both maintenance skills.
- README section listing every field; `references/*.md` and `CLAUDE.md` updated; tests.

## Out of scope

- Dashboards and analysis of the collected data; running or choosing a collector; a default endpoint or key.
- Using telemetry in a project's own retrospective.
- Telemetry from `destructive-guard`.
- Retrying, queueing or back-filling events; events for aborted runs or closed, unmerged PRs.
- Changing the `run.json` schema.
- Changing any version number by hand.

## Acceptance criteria

1. With the default config (also with no `telemetry` key, with `enabled: false` and an endpoint set, and with `enabled: true` and no endpoint) the send commands open no connection and create no install-id file: tests use a sink that fails when called.
2. `launch.py --ensure-config` creates the key with its default and adds it to an existing config without changing set values; an unknown sub-key or a wrong type is a config error. `uv run pytest plugins/gated-dev-simple-workflow` passes, including the template-and-defaults test.
3. The run event is built from a `RunRecord` (version 2) plus guidance rule counts per role, and has only allow-listed fields: plugin version; install id; mode; raises (`from`, `to`, `by`, `stage`, no reason); dev tier, task tiers as counts per tier, promotions (`from`, `to`, `stage`, no task or reason); stage runs (stage, round, duration in seconds, model, tier, tokens or null); review rounds; finding counts per round with verdict; stop counts by stage; PR feedback rounds; delivery; number of guidance rules per role; number of applied rules per role.
4. Values are restricted, not only field names: enumerations (mode, stage, tier, delivery, role, verdict, raise source) accept only their known values, counts are non-negative integers, and a model name other than `opus`, `sonnet`, `haiku` or a match of `^claude-(opus|sonnet|haiku|fable)(-[0-9]+)+$` is sent as `other`. A stop stage outside the known stages is counted as `other`.
5. A leak test builds both events from fixtures full of repository names and URLs, paths, ticket keys, titles, ticket, rule, finding and commit texts, rule ids, user and host names (also placed in enum, model and stage fields) and finds none of them anywhere in the serialized payload.
6. The body is PostHog-compatible: `api_key` (the configured key, may be null), `event`, `distinct_id` (the install id) and `properties` with `$process_person_profile: false`, posted to the configured endpoint as given, with `Content-Type: application/json`.
7. An endpoint that is not `https://` gets no connection and one warning. An HTTP error, a redirect (not followed), a network error or a timeout gives one warning, no retry, exit 0; a test with a server that never answers shows the send returns within the 2 s limit (plus test tolerance).
8. A failed send of a run event adds exactly one entry with stage `telemetry` to `state.warnings`; the warning holds no key and no payload; it changes no stage and is left out of the PR body's `## Skipped checks`. A failed send of a maintenance event prints one warning line and does not change the session's outcome.
9. A finished run sends one event when it reaches `merged` (PR merge or auto-merge, section 9d of `/ticket`), so it carries the final PR feedback rounds. Running section 9d again (`--resume`) does not send a second one.
10. Each maintenance session (`retro`, `claude-md`) that reaches its close (delivered, no change, empty window, failed or aborted) sends one event, with an event name distinct from the run event; closing it again does not send a second one, and a dry run and `--status` send none. Its properties are only: plugin version; install id; kind (`retro`, `claude-md`); outcome (`delivered`, `no-change`, `failed`); delivery (`pr`, `merge` or null); number of tickets in the window; duration in seconds or null; number of guidance rules per role; number of changed files; number of guidance rules added, changed and removed; and the model (restricted as in criterion 4). A test builds it for each kind and outcome and fails on any other property.
11. The install id is random (not derived from user, host, path or repository), created on the first real send, kept in a user-level file outside any repository and reused by every project of that user.
12. `run_record.py telemetry --key KEY --dry-run` prints the exact JSON body a send would post (with `distinct_id` null while no id exists), sends nothing and writes nothing, whether or not telemetry is enabled.
13. `/ticket` section 0 mentions the option in one line once: when `--ensure-config` first adds the `telemetry` key (new or existing config). Later runs say nothing and no question is ever asked.
14. The README has a section listing every field of both events, saying that telemetry is off by default and that the collector sees the sender's IP address; a test fails when the README list and the allow-list differ.
15. New Python follows CLAUDE.md (classes, one class per file, standard library only, no named MCP server); `uv run ruff check .`, `uv run pytest` and `claude plugin validate .` pass; no version is changed.

## Assumptions

- "Finished run" means merged. A merge nobody's session sees (no watch running and no resume) is never sent.
- "Stop counts by stage" is `run.json`'s `decisions.byStage`.
- Guidance rule counts are read from `<workflowDir>/guidance/<role>.md` when the event is built; `run.json` does not change.
- The install id is per user account, not per clone or repository.
- No timestamps or ticket identifiers are in the payload; only durations. The collector's receive time is enough.
- The ticket's line "the plugin version is bumped in `plugin.json` and the catalog" is overridden by the binding rule of `CLAUDE.md`: the release workflow sets versions after the merge (a `feat` title gives a minor release). Descriptions change in both places only if needed.
- Maintenance event: "changed files" are the files the session delivers (for `claude-md` the check's `changedTargets`; for `retro` the files of its commit), 0 when nothing is delivered. Guidance rules added, changed and removed are counted by rule id between the session's base commit and its delivered guidance files, so they are 0 for `claude-md` and when no guidance change is delivered. The model is the configured `models.retro` or `models.claudeMd`. Duration runs from the recorded launch to the close, null when no launch is recorded (headless runs).
- `endpoint` and `key` live in the local, git-ignored config; a dry run prints the key as part of the exact payload.

## Design

needed: no - a config key, a CLI command and one informational line, all settled by the ticket.

## Open questions

None

## Guidance applied

None
