# Guidance: dev

<!-- One rule per list item: "- **G-dev-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->

- **G-dev-1** Before you commit a sentence in a README, reference, skill, agent file or plugin
  description that says never, always, every, no or only, find the code or skill section that makes
  it true on every path. When it holds for one command or stage, name that command or stage in the
  sentence; when nothing enforces it, reword it. In a fix round that removes or narrows code, search
  for the sentences that described it, the ones you were told to keep included, and report in
  `dev-report.md` each kept sentence that is no longer true. (retro-2: GH-66, AD-4)
