# PR feedback round 2

- PR: https://github.com/gep/gep-claude-marketplace/pull/78
- Collected: 2026-12-22T12:45:14Z
- Base commit: 1b7d1b9304d817bb19bd63bed8cb6dd0eab5b2cc

The developer chose the scope of this round (`decisions.md`, 2026-12-22T12:53:46Z): only the line in `ticket-retrospective.md` stays. This replaces every acceptance criterion of `spec.md`, step of `plan.md` and part of `pr-feedback-1.md` that asks for something removed here. `<P>` is `plugins/gated-dev-simple-workflow`; `<main>` is `e82723454b0cacd6786208f48f44bcd049ad24e2`, which is already merged into this branch.

## Item 5017266483

- Source: inline
- Author: gep
- Created: 2026-12-22T12:42:12Z
- Location: <P>/agents/ticket-dev-godzilla.md:138
- Thread: none
- Body: "I am not sure why did you add those changes here. this agent will hardly ever modify CLAUDE file. What is the purpose of this?"
- Class: change
- Plan: `git restore --source=<main> -- <P>/agents/ticket-dev-godzilla.md`.

## Item 5017267606

- Source: inline
- Author: gep
- Created: 2026-12-22T12:42:17Z
- Location: <P>/agents/ticket-dev-pawn.md:138
- Thread: none
- Body: the same text as item 5017266483
- Class: change
- Plan: `git restore --source=<main> -- <P>/agents/ticket-dev-pawn.md`.

## Item 5017269182

- Source: inline
- Author: gep
- Created: 2026-12-22T12:42:26Z
- Location: <P>/agents/ticket-dev-workhorse.md:138
- Thread: none
- Body: the same text as item 5017266483
- Class: change
- Plan: `git restore --source=<main> -- <P>/agents/ticket-dev-workhorse.md`.

## Item 5017282231

- Source: inline
- Author: gep
- Created: 2026-12-22T12:43:27Z
- Location: <P>/skills/ticket/SKILL.md:303
- Thread: none
- Body: "I think this is unnessessary here. CLAUDE file is not changed via this, and the check should go elsewhere"
- Class: change
- Plan: remove the check and all that describes it.
  - `git restore --source=<main> --` these files: `<P>/skills/ticket/SKILL.md`, `<P>/skills/ticket/references/pipeline-spec.md`, `<P>/README.md`, `<P>/agents/ticket-planner.md`, `<P>/agents/ticket-reviewer.md`, `<P>/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`.
  - `<P>/tests/test_claude_md_limit_text.py`: reduce it to one test, that the `## Notes for the CLAUDE.md review` bullet of `ticket-retrospective.md` names the 200-line limit; drop everything else from the file.
  - Leave `<P>/agents/ticket-retrospective.md` exactly as it is.

## Result to check

All four items may go in one commit with one `PR-Fix: <id>` trailer line per item, in the last paragraph together with the attribution line. Afterwards `git diff --stat <main> HEAD -- . ':(exclude)docs/tickets'` lists exactly two files: `<P>/agents/ticket-retrospective.md` and `<P>/tests/test_claude_md_limit_text.py`. For verification run the tests of `<P>` that cover the restored files and the reduced one, `uv run ruff check .`, `claude plugin validate .` and `jq . .claude-plugin/marketplace.json`; the orchestrator runs the whole suite before the push.
