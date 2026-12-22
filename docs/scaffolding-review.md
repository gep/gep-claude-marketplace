# Scaffolding review: which stages, tiers and stop points still earn their cost

For the author of `gated-dev-simple-workflow`. Steps added for a weaker model
turn into cost without benefit as models improve. This page holds the questions
to ask about that, and the rule for acting on the answers.

## When

At each release that has new cross-install numbers since the last review.
Without numbers the answer to every question is "not yet".

## Where the numbers come from

- **The opt-in telemetry events** of finished runs and maintenance sessions. The
  [Telemetry section of the plugin README](../plugins/gated-dev-simple-workflow/README.md#telemetry)
  names every field. Telemetry is off by default and sends to the collector the
  user configures, so the numbers come only from installs that turned it on and
  report to a collector you can read.
- **`maint.py audit`** in your own repositories
  ([The audit](../plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md#the-audit)).
  It reads the committed run records and marks a step that ran often enough and
  changed nothing as `no-effect`.

## Questions

A name ending in `.*` stands for every field that starts that way.

| Question | Numbers | Points to removal when |
| --- | --- | --- |
| Is the spec stage worth it in medium mode? Medium runs without one, so compare heavy and medium runs (heavy tickets are the harder ones, so read the difference with that in mind). | `mode`, `findings.critical`, `findings.important`, `reviewRounds`, `prFeedbackRounds`, `stops.spec` | Heavy runs get no fewer critical or important findings, review rounds or PR feedback rounds than medium runs, and the spec stage rarely stops for a decision. |
| Are three tiers better than two? | `devTier`, `taskTiers.*`, `promotions.from`, `promotions.to`, `stages.tier`, `stages.seconds` | One tier is rarely chosen, or its runs take about as long as those of the next tier up and are promoted out of it as often as they stay. |
| Does the review find anything, per mode? | `mode`, `findings.*`, `reviewRounds`, `prFeedbackRounds` | In one mode the review finds no critical or important issue over many runs, and PR feedback in that mode does not show it missed any. |
| Is light ever raised? | `mode`, `raises.from`, `raises.by` | Light runs are never raised: the check that raises them earns nothing. If they are raised often, ask whether light is chosen too readily. |
| Which stop points are always answered the same way? | `stops.*` | The telemetry gives counts only, because the answers never leave a machine. Read `decisions.md` in your own repositories: a stop point always answered with the recommended option is a candidate. |

## Rule

A stage, tier, mode or stop point is removed only with numbers. The pull request
that removes it names the runs, the installs, the period and what the step
changed in them. Few runs or one install are not enough: keep the step and ask
again next time.
