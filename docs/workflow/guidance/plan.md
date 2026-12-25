# Guidance: plan

<!-- One rule per list item: "- **G-plan-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->

- **G-plan-2** Run every check whose expected output is "nothing" or "only these lines" on the
  unchanged branch before you write it down, and fit the command to what it prints. For version
  fields write `git diff origin/main -- <manifests> | grep -E '^[+-].*"version"'`: a plain
  `grep '"version"'` also prints unchanged context lines. In a pattern search, exclude the files
  that hold the pattern on purpose: the ticket's own stage files
  (`':(exclude)docs/tickets/<KEY>'`) and test fixtures. (retro-2: AD-4, GH-65, AD-2)
- **G-plan-3** When a step adds a `maint.py` or `launch.py` command, an agent, a maintenance kind, a
  config key or a `launch.py` line in a README code block, search `plugins/*/tests` for an existing
  sibling of it (for example `merged-prs`, `ticket-retrospective`, `firstAfter`) and list each
  test that enumerates the whole set in the step's `Files:` and `Check:`. Known ones:
  `test_retro_skill.py` (all `maint.py` commands), `test_agent_guidance.py` (all `ticket-*` agents),
  `test_maint_config.py` and `test_maint_cli.py` (kinds, keys, `status` lines), `test_launch_cli.py`
  (runs each README `launch.py` line with `--dry-run`). (retro-2: AD-1, GH-66, AD-4)
- **G-plan-4** When a step adds a check that rejects text or values (guidance rules, config
  proposals, `modeRules` sentences, commands), write in the step which parts of the input the check
  does not read and what happens to them, and list at least five inputs it must reject as test
  cases: everyday paraphrases without the obvious keyword ("docs changes can be light"), text placed
  where only another part is parsed, and invisible characters. (retro-2: AD-1, AD-4)
- **G-plan-5** When a step changes the plugin description in `plugin.json` and the catalog entry in
  `marketplace.json`, add this to `## Risks`: the release workflow changes the neighbouring `version`
  line after merges to `main`, so merging the base conflicts in both files; the resolution is the
  base's `version` values with this branch's `description`, line by line, never one side of a whole
  file. (retro-2: AD-1, AD-4, AD-5, GH-66)
