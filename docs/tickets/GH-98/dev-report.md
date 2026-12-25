# GH-98 (PF-2): dev report

## Task T1

Steps:

- Step 1 (config `models.preflight`, `flow.preflight.parallel`, `CheckName`): `31cc74a`
- Step 2 (flow state `runLast`, `dependencies`, `requirements`; `DependencyGraph`): `35d5c38`
- Step 3 (candidates: `blocked`, `done`, `runLast`, `acceptedBlockers`; `RequirementsTicket`; `sources`): `655ec33`

Each step's `Check:` passed, and `uv run ruff check .` passed. The plan's `## Verification` runs after the last task.

Deviations from the plan:

- Step 3 also changes `tests/gd_testkit/github_flow_repo.py` (a `sources` helper) and `tests/test_requirements_units.py` (tests of the hash), which the step does not list.

Choices the plan left open, for the later tasks:

- `RequirementsTicket.blocked_by` holds the unfinished declared blockers only, not the accepted dependencies (those are in `FlowState.dependencies`).
- In a GitHub flow blockers are read only for an issue that passes every other check (as before). Any other issue has `blocked_by == []`, so a cycle check built from the listing does not see its native "blocked by" relations.
- A GitHub entry that does not pass every other check has `acceptedBlockers: null`, like its `blockedBy`.
- A file flow ticket that cannot be read is a `RequirementsTicket` with empty `title` and `text`, not eligible.
- The hash also ignores trailing tabs.
- `FlowState.load` also checks the entries of `requirements.tickets` and `requirements.failed` (objects; `blockedBy` a list of strings).
- The Jira text of step 4 has the same form as the GitHub one in `GithubCandidates.sources`: `# <title>\n\n<body>`.

## Guidance applied

None

## Task T2

Steps:

- Step 4 (result, answers, store, items, Jira ticket file): `8adb3cb`
- Step 5 (scope check): `acf5352`

Each step's `Check:` passed, and `uv run ruff check .` passed. The plan's `## Verification` runs after the last task.

Signatures (package `gated_dev.requirements`; every failure is a `FlowError`):

- `RequirementsText(raw).clean`, `.line`: the cleaning shared by results and free text.
- `RequirementsResult(data)`: `checked() -> dict` (shape only); `trimmed(source, tickets) -> tuple[dict, list[str]]`, with `source` the content of the input file and `tickets` the value of `FlowState.requirements["tickets"]`. `trimmed` is the one that refuses a foreign `ticketHash` or `baseCommit` and that returns the messages, those about unknown fields included.
- `RequirementsStore(flow_dir)`, `flow_dir` as from `FlowState.flow_dir`: `result_path(key)`, `input_path(key)`, `answers_path(key)`, `scope_path(stem)`; `read(path)` (None: no file; raises when unreadable), `read_or_none(path)`, `write(path, data)`, `remove(path)`; `accept(key, result, *, at, checks)` (stamps the result, then removes the input file); `current(key, ticket_hash) -> dict | None`, the result with `acceptedAt` and `checks`.
- `RequirementsItem(text)`: `group`, `key`, `id`, `option`; `answer(result, accepted=()) -> str` (the word, the option's label or the free text; raises when the result has nothing it answers); `question(result) -> dict`.
- `RequirementsAnswers(store, key, ticket_hash)`: `question_answer(question)`, `human_work_answer(flow, items)`, `dependency_answer(flow, other)` (each the answer or None), `has_seen(need)`; `answer_question(question_id, question, answer, *, at)`, `answer_human_work(flow, answer, items, *, at)`, `answer_dependency(flow, other, answer, *, at)`, `see_needs(needs, *, at)`; `save()`.
- `JiraTicketsFile(path, config).tickets() -> list[RequirementsTicket]`.
- `RequirementsScope(root, common_dir, run, state_path)`: `snapshot() -> dict[str, str]`, `changed(before, allowed=()) -> list[str]`; `allowed` takes the paths of `result_path`. A `before` that is no snapshot (None for a missing file) raises.

For the later tasks:

- `current` is None while the input file of the ticket exists: such a result was never collected, so its stamps may be the agent's own. `collect` has to remove the input file (`accept` does) before it asks for the open items.
- `trimmed` trusts the input file, so the scope check of `collect` comes first.
- `see_needs` gets the uncovered needs only; the answers do not know the declared checks.
- After `flow.py retry` the stored `skip` of `human_work_answer` is still there. `open` has to treat it as unanswered when the state no longer has the ticket as skipped.
- Pass the accepted edges of the ticket as `accepted`, so that `ignore` can undo one that a new result no longer names.
- The agent file (step 7) should say that no option may be labelled "Decide later" and that `context` and `reason` cannot be blank: both refuse the result.

Deviations from the plan:

- New files that step 4 does not list: `requirements_text.py` (one class per file; two classes use it) and `tests/test_requirements_store.py` (the split the plan allows, made earlier than 400 lines).
- An option labelled "Decide later" is refused, which the plan does not list: the question gets that place from the driver, and two equal labels could not be told apart.
- `RequirementsStore.current` also needs the input file to be gone (see above), and `ignore` also takes an edge accepted earlier.
- The scope check also covers `config.worktree` of the git dir, which can set the hooks path like `config`.

Choices the plan left open:

- A needed check name that the config accepts passes through the cleaning unchanged, so `CheckName` still matches it; the invisible characters that are not format characters (variation selectors, fillers) therefore stay, but a text of nothing else counts as blank.
- A second `dependsOn` entry for the same key is dropped with a message.
- Refusals name the field and quote nothing the agent wrote; messages show a name escaped and cut to 40 characters.
- In the Jira file a blocker may have a key outside `keyPattern` (another project); a ticket that is both `eligible` and `done` is refused; unknown fields are ignored.
- The scope check does not see `.claude/settings.local.json` when it is git-ignored. It is left out on purpose: Claude Code writes it when the developer allows a permission for good, which is likely during a batch. It also does not see the rest of the git dir (`HEAD`, refs) or the inside of a submodule; step 9 should name these limits.

## Guidance applied

None

## Task T3

Steps:

- Step 6 (the commands `requirements`, `collect`, `answer`, `preflight --for`, additions to `status`): `1f2e3c7`

The step's `Check:` passed, and `uv run ruff check .` passed. `test_flow_skill.py::test_the_docs_name_flow_commands` and `::test_the_skill_documents_every_command` fail until step 8, as the plan says. The plan's `## Verification` runs after the last task.

Output that the plan left open:

- `answer` prints `{"command", "parent", "key", "recorded": [{"item", "answer"}], "open": [...]}`; `open` is what is still open for that ticket, in the form of the other two commands.
- The reasons of `--failed` in `refused`: `the agent stopped with NEEDS_DECISION`, `the agent ended without a result line`, `the agent was denied`.
- `stops` is in every output of `preflight` with `--result`, also without `--for`; the listing without `--result` is unchanged.

For the later tasks:

- One `collect` call per batch, with all its keys: a call for a part of a batch reports the results of the others as `scope` paths and refuses the part.
- While the agents of a batch run, the driver may run no command that saves the flow state (`status` and `preflight --result` included): the scope check would report the state file.
- `collect` takes only `--failed` values when every agent of the batch failed. An error (no fingerprint, a key that is not waiting) changes nothing.
- `settled` is part of `requirements` only. A ticket that `collect` accepted and that has no `humanWork` or `dependsOn` in the `open` list of that call is settled too.
- `answer` refuses a whole call when one item is invalid or closes a cycle, so an edge is best sent in a call of its own.
- `--tickets` is an error in a file or GitHub flow with `mode: "full"`, and required in a Jira flow with it. A Jira ticket that is in the flow state is not read, whatever its `eligible` says.
- `--dry-run` does not fetch: it uses `origin/<base>` as last fetched.
- The input file is JSON with non-ASCII characters escaped (`\uXXXX`), and the ticket text is one string in one line. The agent file (step 7) should say that `text` is a JSON string to be decoded.
- The input's `others` has every other ticket of the flow that is not done, declared blockers included. `checks` has the declared check names, not the built-in ones.

Deviations from the plan:

- "Nothing is reverted" has one exception: a result file of a ticket outside the call that the scope check reports is deleted, and that ticket is read again. Its content was never checked, and it could otherwise count as a current result.
- When an accepted result has no `humanWork`, the ticket's `runLast` is removed: `humanWork run`, the only way to take it back, is refused for such a result.
- An answer with an effect (`skip`, `last`, `accept`) counts as answered only while its effect is in the flow state. This gives "a retried ticket shows its open items again" and also covers a deleted state file.
- `provisional` also becomes true for an accepted dependency that is not done.
- Two items of one `answer` call that answer the same thing are refused.

## Guidance applied

None

## Task T4

Steps:

- Step 7 (agent `ticket-preflight`): `08ba6b7`, one sentence of the agent corrected in `4addb02`
- Step 8 (driver skill: section 8 "Requirements pass", `--preflight`, `--refresh-preflight`, pointers in sections 1 to 7): `3dba4a5`

Each step's `Check:` passed, `uv run ruff check .` passed and `claude plugin validate .` passed. `test_flow_skill.py::test_the_docs_name_flow_commands` and `::test_the_skill_documents_every_command` pass again. The plan's `## Verification` runs after the last task.

Choices the plan left open:

- The agent reads nothing under `.git` but its input file, and is told not to list what the three built-in checks cover.
- Its `NEEDS_DECISION` is only for "cannot do the work": the driver warns and does not ask the question.
- The skill has two items in section 8 that the plan does not name: "Quiet until the last collect" (from the notes of T2 and T3: no other `flow.py` command, no session, no changed file) and "Settled" (the definition section 2 step 2 points to).
- The `idle-check` bullet of section 3 also points to the smaller stop, because a Jira flow picks there.

For task T5:

- Section 7 of the skill has a new bullet "With `mode: \"full\"`": before a launch only `stops` leads to the question, and at the start the failed checks are asked in the sitting of section 8. The sentence in `flow.md`, "Preflight checks", that a failed check is one question with every failed check now holds for `checks` mode and the start pass only; step 9 has to reword it.
- `test_flow_skill.py` parses every `flow.py` span of the skill and `flow.md`: a span with `answer` needs `--item`, one with `--for` needs `--result`.
- The scope check's limits (T2 notes) are still to be documented.

Deviations from the plan: None.

## Guidance applied

- G-dev-1

## Steps done

- Step 1 (config keys): `31cc74a`
- Step 2 (flow state, dependency graph): `35d5c38`
- Step 3 (candidates): `655ec33`
- Step 4 (result, answers, store): `8adb3cb`
- Step 5 (scope check): `acf5352`
- Step 6 (flow commands): `1f2e3c7`
- Step 7 (agent `ticket-preflight`): `08ba6b7`, `4addb02`
- Step 8 (driver skill): `3dba4a5`
- Step 9 (`config.md`, `flow.md`): `946d5c2`
- Step 10 (README, history, `CLAUDE.md`): `17bc85a`, `18008d3`

## Verification

Run after step 10.

| Command | Result |
| --- | --- |
| `env -u TYPESAFE_API_KEY uv run pytest` | 5210 passed, 1 skipped, 64 deselected, exit 0 (18.5 minutes). `18008d3` (one README sentence) was committed while it ran; the requirements, preflight and doc link tests were run again on it: 61 passed |
| `uv run ruff check .` | All checks passed |
| `claude plugin validate .` | Validation passed |
| `jq . .claude-plugin/marketplace.json` | exit 0 |
| `git diff origin/main -- plugins/*/.claude-plugin/plugin.json .claude-plugin/marketplace.json \| grep -E '^[+-].*"version"'` | **Prints six lines, the plan expects none.** `origin/main` moved after the branch was created (PR #105, then the release commit `2fce5ea`), so the two-dot diff shows the newer versions of the base. The same command with `origin/main...HEAD` prints nothing: this branch changes no version |

## Deviations from the plan

Deviations of the earlier tasks are in their sections above. Task T5:

- The README says in the "Preflight checks" paragraph that not every failed check asks with the pass on, and in the diagram text that writes to the tracker (not all writes) stay in `/ticket`: both kept sentences would no longer be true.
- `flow.md` also changes its first lines (`--preflight` prints no guidance hint), the judgement step of "Pick" (a settled ticket) and lists one limit the plan does not name (the cycle check of a GitHub flow).

For the orchestrator and the reviewer:

- **The base branch moved and the merge conflicts.** `git merge-tree` of `HEAD` and `origin/main` reports one conflict, in `skills/ticket-flow/SKILL.md`; the other shared files merge by themselves. Nothing was merged, and no test has run on the merged result.
- **GH-102 meets this ticket in `GithubCandidates.sources`.** The base now holds back `plugin-feedback` issues without the label `accepted`. By reading the code, such an issue is not ready, so not eligible: no input file and no agent for it, and its title is empty. `sources` still keeps it in the listing (key with an empty title, also in `others`), while its docstring says it lists issues whose title may be shown. The merge may want `not self.issues.awaits_acceptance(issue)` in that filter.
- `maintenance.md` (not a planned file) says that the CLAUDE.md review and the retrospective are triggered at the start of `/ticket-flow`; it does not name `--preflight`, which triggers neither.

## Guidance applied

- G-dev-1

## Review fixes round 1

| Finding (`review.md`) | Fix | Commit |
| --- | --- | --- |
| `requirements_pass.py:213`: a rewritten `input/` or `answers/` file became the baseline of the new fingerprint | After a scope failure `collect` deletes every changed file of the pass. A ticket of a later batch whose input file changed is refused in the same call, and the skill starts no agent for it. Tests with batches of one ticket, a deleted input file and changed answers | `0ddefe6` |
| `skills/ticket-flow/SKILL.md:69`: a settled ticket was launched despite an unfinished dependency outside the flow | The exemption covers human work and dependencies on tickets of the flow; any other unfinished dependency drops the ticket as without the pass. Same in `references/flow.md`, pinned in `test_requirements_skill.py` | `a70739c` |
| `test_requirements_store.py:272`: ticket keys that the hygiene check of the base refuses | `XPROJ-5`, `XPROJ-1`, `XPROJ-9` | `d49230f` |

The minor findings are not changed.

Choice for the first finding: the review also offered to end the pass when `scope` is not empty. The plan says that a scope failure hits its own batch only, and an existing test pins that, so the pass goes on.

Kept sentences that the first fix made untrue were corrected in `references/flow.md`: how long an answer stays, what a failed scope check deletes, and which tickets run as without the pass.

Verification, on `a70739c`:

| Command | Result |
| --- | --- |
| `env -u TYPESAFE_API_KEY uv run pytest` | 5216 passed, 1 skipped, 64 deselected, exit 0 (16.5 minutes) |
| `uv run ruff check .` | All checks passed |
| `claude plugin validate .` | Validation passed |
| `jq . .claude-plugin/marketplace.json` | exit 0 |
| `git diff origin/main -- ... \| grep -E '^[+-].*"version"'` | Prints ten lines, the plan expects none: the base has newer releases. With `origin/main...HEAD` it prints nothing, so this branch changes no version |
| `test_hygiene.py` and three requirements test files on the merged tree (a scratch copy of `git merge-tree`, conflict markers left in) | 270 passed |

For the orchestrator and the reviewer:

- **Not fixed, not in the review: a broken fingerprint skips the clean-up.** An agent that writes junk into `scope/<flow file stem>.json` and forges the stored result of another ticket makes `collect` stop with "no usable fingerprint". That error changes nothing, so the next listing takes the forged result as cached. Reproduced with a throwaway test. Before this round it was the same.
- A changed file outside the pass (the checkout, the config, the flow state) is still only reported, and agents of later batches read the checkout with it. `flow.md`, "Known limits", says so.
- The merge with `origin/main` now conflicts in `docs/history.md` as well as in `skills/ticket-flow/SKILL.md`. The conflict in `docs/history.md` was there before the commits of this round. The full suite has not run on a merged tree.

## Guidance applied

- G-dev-1

## Review fixes round 2

| Finding (`review.md`) | Fix | Commit |
| --- | --- | --- |
| `requirements_pass.py:159`: the clean-up after a scope check failed open when `collect` itself errors | (a) When the scope check cannot run (missing or unusable fingerprint, `git status` fails), `collect` deletes every file of the pass and ends with an error that asks for a check of the checkout and the git config and hooks. (b) The changed files are deleted first, before the listing is used, then the refused results, then their input files; a directory in the place of a file is deleted too, and one failed removal stops none of the others. Both cases are in `test_flow_requirements.py` | `64907e2` |

The minor findings are not changed.

Choices for this finding:

- The same agent can also rewrite the flow state, which made `collect` stop in the same way. A state that cannot be read is now handled like an unusable fingerprint. When the state changed and a ticket of the call is no longer in its listing, the changed files of the pass are deleted before the error, which names the changed paths. `FlowState.load` now checks the fields of each listed ticket, so a damaged listing is an error line and not a traceback.
- "Every file of the pass" includes the results and answers of the other flows of the clone: they are read, or asked, again.
- A wrong call (a key that is not waiting, given twice, a wrong `--failed`) still changes nothing.
- An input file is deleted only after its refused result: while it is there, a result that could not be deleted does not count.

**Not closed: a `collect` that never reaches the scope check.** When the session ends during a batch, or an agent breaks the plugin's `config.json`, `.git/config` or the lock file of the flow, nothing is compared or deleted, and the next listing takes the stored results as they are. By reading the code, not reproduced. `flow.md`, "Known limits", says it and what to do. Closing it needs a check at the start of `requirements` too, which is a new behaviour that the plan does not have.

Kept sentences that were not true on every path, corrected: how long a result stays (`README.md`, `flow.md` "Hash") and how long an answer stays (`flow.md`, "The sitting").

Verification, on `64907e2`:

| Command | Result |
| --- | --- |
| `env -u TYPESAFE_API_KEY uv run pytest` | 5236 passed, 1 skipped, 64 deselected, exit 0 (17.5 minutes) |
| `uv run ruff check .` | All checks passed |
| `claude plugin validate .` | Validation passed |
| `jq . .claude-plugin/marketplace.json` | exit 0 |
| `git diff origin/main -- ... \| grep -E '^[+-].*"version"'` | Prints ten lines, the plan expects none: the base has newer releases. With `origin/main...HEAD` it prints nothing, so this branch changes no version |

For the orchestrator: the merge with `origin/main` (`e6953a4`) conflicts in `CLAUDE.md`, `docs/history.md` and `skills/ticket-flow/SKILL.md`. The suite has not run on a merged tree.

## Guidance applied

- G-dev-1
