# Guidance: review

<!-- One rule per list item: "- **G-review-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->

- **G-review-1** In the first review round, run every command block that the diff adds or changes in
  a README, reference or skill for a developer to paste: the whole block with plain `bash` in a
  scratch repository, without `CLAUDE_PLUGIN_ROOT` and with `gh` stubbed, and once more with its
  first command failing. Where an exit code decides something, try a failing case with the Bash tool.
  A block that fails as written for its reader, or goes on after a failure, is at least an
  `## Important` finding, also when a test of the branch passes. (retro-3: GH-74, PF-1)
