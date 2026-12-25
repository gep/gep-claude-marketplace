# Guidance: plan

<!-- One rule per list item: "- **G-plan-<n>** <rule>. (manual)"; format: references/guidance.md of the gated-dev-simple-workflow plugin. -->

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
- **G-plan-6** Run every check whose expected output is "nothing" or "only these lines" on the
  unchanged branch before you write it down, and fit the command to what it prints. Compare with the
  base by three dots, because a release changes `origin/main` while the ticket runs; for version
  fields: `git diff origin/main...HEAD -- <manifests> | grep -E '^[+-].*"version"'`, run after the
  commit, because it reads commits only. In a pattern search, exclude the files that hold the pattern
  on purpose: the ticket's own stage files (`':(exclude)docs/tickets/<KEY>'`) and test fixtures.
  (retro-3: GH-63, AD-6)
- **G-plan-7** When a step changes the plugin description in `plugin.json` and `marketplace.json`, or
  adds a section at the end of `plugins/gated-dev-simple-workflow/docs/history.md`, name the likely
  merge conflict and its resolution under `## Risks`, which whoever resolves it reads. Manifests: the
  base's `version` values with the additions of both sides to the description, line by line, never
  one side of a whole file. `history.md`: both sections, the base's first. When the entry belongs to
  a section that exists, plan it as a bullet there instead of a new section at the end.
  (retro-3: GH-63, GH-67, GH-75, GH-85, PF-4)
- **G-plan-8** When a step brings text that outsiders can write (issue titles, bodies, labels,
  comments) into the pipeline, search `skills/`, `agents/` and `scripts/` for every place that reads,
  prints, stores or passes on the same field (`gh api`, `gh issue`, `<title>`, `ticket.md`), and list
  them in the step. For each place name the filter by author and repository, or the single-quoted
  argument or file through which the text reaches a shell command. A field withheld in one place is
  withheld in all of them, parent and blocker issues included. (retro-3: GH-63, GH-102)
- **G-plan-9** When a step adds a test that reads a section, paragraph or code block of a Markdown
  file, plan the reader as a class in `plugins/gated-dev-simple-workflow/tests/gd_testkit/` (reuse
  the one that is there, else add it) and list it in `Files:`. The "plain functions" and the local
  `_section` functions of the older tests are not the pattern to copy. (retro-3: GH-74, GH-75, GH-102)
