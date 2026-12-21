# Guidance: plan

<!-- One rule per list item: "- **G-plan-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->

- **G-plan-1** Write every pytest command that runs a whole plugin or the whole repo (in
  `## Verification` and in each step's or task's check) as
  `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest ...`. Ticket sessions started by
  the launcher set `TICKET_FLOW_KEY`, and `tests/test_notify.py::test_silent_without_ticket_flow_key`
  then fails for a reason unrelated to the change. (retro-1: AD-7, AD-3)
