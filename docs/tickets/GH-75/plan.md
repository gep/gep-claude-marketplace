# Plan GH-75: say what a session does when Claude Code runs its agent in the background

All plugin paths below are relative to the repository root; `<gd>` is `plugins/gated-dev-simple-workflow`.

**Finding.**

The ticket's first alternative ("the agents run in the foreground, as the skills say") is not something a skill can guarantee. The Claude Code docs (`https://code.claude.com/docs/en/sub-agents.md`, section "Run subagents in foreground or background", read 2026-12-22; Claude Code 2.1.356 here) say:

- A subagent spawned from the main conversation starts in the background by default.
- In an interactive session (terminal, VS Code, desktop) Claude cannot wait for a subagent while fork mode is on, and it is on by default (`CLAUDE_CODE_FORK_SUBAGENT`). The Agent tool then has no `run_in_background` parameter, as the orchestrating session observed.
- In `claude -p` and the Agent SDK, Claude can wait. When it does not, `claude -p` stops background agents after 10 minutes of idle waiting (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`) and drops their result.
- The result of a background agent arrives as a completion notification in a later turn.

So the plan takes the ticket's second alternative (the skills say what the session does then) and pins the wording with a test (the third).

The same wrong assumption stands in `/ticket` and `/ticket-init`, which the ticket does not list under "Where" (it does say that the AD-2 planner, a `/ticket` stage, ran in the background too). In `/ticket` it has one more effect: `finishedAt` of a stage run is taken "right after the Agent call returns", which for a background agent is the moment it started. The developer decided (`decisions.md`, 2026-12-23) that the fix covers all four skills: step 1 changes the two the ticket names, step 2 `/ticket` and `/ticket-init`.

## Acceptance criteria

1. `skills/ticket-retro/SKILL.md` (section 6) and `skills/claude-md-review/SKILL.md` (section 7 step 2) no longer rely on the foreground: they ask for it where the Agent tool offers it, and say what the session does when the agent runs in the background: wait for the completion notification, do nothing that depends on the result before it, and read the message in it like a foreground result, a `NEEDS_DECISION` block included.
2. The dry runs of both skills (section 4 step 7; section 6 step 4) follow the same rule, and nothing after the spawn runs before the result is there.
3. A test pins the rule in each of the four skills that spawn an agent, and fails when the wording is removed or differs between the skills.
4. `/ticket` and `/ticket-init` hold the same rule, and `/ticket` takes `finishedAt` when the result is there, not when the call returns.
5. The full test suite, `ruff` and `claude plugin validate .` pass.

## Mode

keep

## Steps

### Step 1: The rule in `/ticket-retro` and `/claude-md-review`, pinned by a test

Test first. New file `<gd>/tests/test_agent_wait.py` (plain test functions, no helper class; `GD` from `gd_testkit`):

- `SKILLS = ("ticket-retro", "claude-md-review")` (step 2 adds two names) and the constant `RULE` with the paragraph below, one line.
- Parametrized over `SKILLS`: `RULE` occurs exactly once in `skills/<name>/SKILL.md`; the file does not contain `in the foreground`, `**foreground**` or `Foreground only` (the old claims).
- `RULE` stands in the right place: in `ticket-retro` between the headings `## 6. Agent and check` and `## 7. Record and commit`, in `claude-md-review` between `## 7. Review` and `## 8. Delivery`; in both after the prompt block of the agent and before the text that reads its result (`Read its final message:`; `3. **Result.**`).
- The dry runs name the rule: the section `## 4. Dry run` of `ticket-retro` and `## 6. Dry run` of `claude-md-review` contain `**Wait for the agent**`.

The rule, the same text in every skill (in `claude-md-review` indented by three spaces, as part of list item 2):

```
**Wait for the agent.** When the Agent tool offers `run_in_background`, pass `false`. Claude Code can start the agent in the background all the same (in an interactive session it does so by default): the call then returns at once, without the agent's final message. In that case print one line that names the running agent, start no further step, do not spawn the agent again, do not touch its files, never guess its result, and end the turn. The completion notification starts the next turn and brings the agent's final message: read it exactly like the result of a foreground call, a `NEEDS_DECISION` block included, and go on from there. A notification that the agent failed or was stopped is a run without a result line, whatever text it holds. When the developer writes in the meantime, answer and keep waiting.
```

"A run without a result line" is on purpose: it falls under the existing "Anything else" branch of each skill, so no new failure path is needed.

Edits in `<gd>/skills/ticket-retro/SKILL.md`:

- Section 6, first sentence: `Spawn the agent with the Agent tool, in the foreground: ...` becomes `Spawn the agent with the Agent tool and wait for its result (**Wait for the agent** below): ...`; the rest of the sentence stays.
- Section 6: insert the rule as its own paragraph between the prompt block and `Read its final message:`.
- Section 4 step 7: append `Wait for its result (**Wait for the agent**, section 6) before step 8.`

Edits in `<gd>/skills/claude-md-review/SKILL.md`:

- Section 7 step 2: `Spawn ... in the **foreground** (never `run_in_background`) with `model` ...` becomes `Spawn ... with `model` set to `models.claudeMd` (default `sonnet`) and this prompt, and wait for its result (**Wait for the agent** below):`.
- After the prompt block of step 2: insert the rule, indented.
- Section 6 step 4: append `Wait for its result (**Wait for the agent**, section 7 step 2) before step 5: the comparison of step 6 means nothing while the agent still runs.`

Update `<gd>/tests/test_claude_md_review_skill.py`: rename `test_review_spawns_the_agent_in_the_foreground_with_its_model` to `test_review_spawns_the_agent_and_waits_with_its_model` and replace the `"**foreground**"` assertion with one for `**Wait for the agent.**`. Its other assertions stay.

Files: `plugins/gated-dev-simple-workflow/tests/test_agent_wait.py` (new), `plugins/gated-dev-simple-workflow/skills/ticket-retro/SKILL.md`, `plugins/gated-dev-simple-workflow/skills/claude-md-review/SKILL.md`, `plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py`

Check: before the skill edits the new test fails, after them it passes: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_agent_wait.py plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_skill.py`

### Step 2: The same rule in `/ticket` and `/ticket-init`

Test first: add `ticket` and `ticket-init` to `SKILLS` in `test_agent_wait.py`, with their places: in `ticket` inside section `## 4. Stage prompt and result handling`, before `**Stage runs.**`; in `ticket-init` inside `## 5. Agent and check`, before `Read its final message:`. Add `## 3. Dry run` of `ticket-init` to the dry-run test. Add a test that the **Stage runs** paragraph of `ticket` contains `not when the call returns`.

Edits in `<gd>/skills/ticket/SKILL.md`:

- "Rules that hold everywhere", the spawn rule becomes: `Pass `model` explicitly to every stage subagent (section 4), run one at a time and wait for its result before the next step (section 4, **Wait for the agent**). The only background work you start on purpose is the PR watcher of section 9c: a Bash command with `run_in_background: true`, not a subagent.`
- Section 4, Prompt: replace `Foreground only.` with `Then wait for its result (**Wait for the agent** below).` and insert the rule as its own paragraph directly before `**Stage runs.**`.
- Section 4, **Stage runs**: `` `finishedAt` right after it returns, whatever it returned `` becomes `` `finishedAt` when its result is there, whatever it is: for a background agent that is when the completion notification arrives, not when the call returns ``. In the `tokens` sentence, `the Agent tool result` becomes `the Agent tool result or the completion notification`. Nothing else in the paragraph changes.

Edits in `<gd>/skills/ticket-init/SKILL.md`: section 5 as in `ticket-retro` section 6 (first sentence, and the rule between the prompt block and `Read its final message:`); section 3 step 6: append `Wait for its result (**Wait for the agent**, section 5) before the next step.`

Edit in `<gd>/skills/ticket/references/pipeline-spec.md`, the `stageRuns` paragraph: say that `finishedAt` is the time the agent's result arrived (for a background agent the completion notification), and that `tokens` may come from either. The shape of `state.json` and `run.json` does not change.

Update `<gd>/tests/test_run_record_skill.py`, `test_prompt_has_a_stage_runs_paragraph_after_the_spawn_sentence`: use `Spawn with the Agent tool` instead of `Foreground only.` as the first marker, and add `**Wait for the agent.**` between it and `**Stage runs.**`.

Files: `plugins/gated-dev-simple-workflow/tests/test_agent_wait.py`, `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`, `plugins/gated-dev-simple-workflow/skills/ticket-init/SKILL.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md`, `plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_agent_wait.py plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py plugins/gated-dev-simple-workflow/tests/test_ticket_init_skill.py`; `grep -rniE 'foreground only|in the foreground|\*\*foreground\*\*' plugins/gated-dev-simple-workflow/skills` prints nothing.

### Step 3: Reference note and history

- `<gd>/skills/ticket/references/maintenance.md`, section `## Scheduling`, in the text after the yaml example (inside option 3, same indentation; the yaml block stays as it is): the skill asks for a foreground agent, which `claude -p` allows. If the agent runs in the background all the same, `claude -p` stops it after 10 minutes of idle waiting and the run ends without its result; `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` raises that limit (`0`: no limit).
- `<gd>/docs/history.md`, new last section `### Waiting for a background agent (December 2026)`, in the style of its neighbours (short paragraph, then bullets), with these decisions:
  - The skills asked for the foreground, but Claude Code starts subagents in the background by default and in an interactive session offers no way to wait. So the skills say how to wait instead of forbidding the background.
  - One paragraph, word for word the same in every skill that spawns an agent, pinned by `tests/test_agent_wait.py`; a shared reference would be one more file to read at the moment of the spawn.
  - No environment variable is set for the user: `CLAUDE_CODE_FORK_SUBAGENT=0` turns forks off for the whole session and still leaves the waiting to the model, and `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` would also stop the PR watcher and the flow wait.
  - `finishedAt` of a stage run is the time of the result, not of the call's return.

No version number, no ticket key of another project, no change to `CLAUDE.md` or a plugin description.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md`, `plugins/gated-dev-simple-workflow/docs/history.md`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_scheduling_example.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py`

## Tasks

### Task T1: Wait rule in the skills, its test and the docs

Steps: 1, 2, 3

Read first: `plugins/gated-dev-simple-workflow/tests/gd_testkit/__init__.py`

Provides: None

Tier: workhorse - three small steps with the wording given, but they edit the orchestrator text of `/ticket`, where a wrong word changes every run

## Gated operations

None

## Verification

```bash
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
claude plugin validate .
git diff origin/main -- '*.json'    # no plugin manifest or version changed (docs/tickets files aside)
```

By hand, optional and not part of the dev stage (it spawns a real agent): `/ticket-retro --dry-run` in an interactive session with this version of the plugin prints one line that the agent runs, ends the turn, and prints the report path only after the completion notification.

## Risks

- **Wording is not enforcement.** The model could still go on early. Limit: the rule names what not to do (no further step, no second spawn, no guess), stands between the prompt and the reading of the result, and existing checks catch a missing result (`RESULT: OK` and the file must exist).
- **A second agent on the same worktree.** Reading the early return as "no marker" would trigger the automatic retry while the first agent still runs. Limit: the rule forbids a second spawn while the agent runs, and defines the only failed cases by the notification.
- **Claude Code may change its default again.** Limit: the rule works in both cases, because it asks for the foreground where the tool offers it.
- **Text pinned by other tests.** `test_run_record_skill.py` and `test_claude_md_review_skill.py` pin the old words; both are updated in the step that changes the text. The full suite covers the rest.
- **Desktop notifications.** Ending the turn while an agent runs may let Claude Code raise its idle notification in launcher-started sessions, as it can today while the PR watcher waits. Not changed here.

## Dev tier

workhorse - three steps in one task, wording spelled out, no gated operation; touches the text of four skills, two references, the history and three test files

## Guidance applied

- G-plan-1
