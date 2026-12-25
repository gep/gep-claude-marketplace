"""The GitHub tracker in the skills (`/ticket`, `/ticket-flow`, `/launch`), `flow.md` and the tracker-free stage agents."""

import re

import pytest

from gated_dev.flow.github_candidates import GithubCandidates
from gated_dev.flow.github_issues import GithubIssues
from gated_dev.flow_error import FlowError
from gd_testkit import GD
from gd_testkit.github_flow_repo import GithubFlowRepo

SKILL = GD / "skills" / "ticket" / "SKILL.md"
FLOW_SKILL = GD / "skills" / "ticket-flow" / "SKILL.md"
FLOW_REFERENCE = GD / "skills" / "ticket" / "references" / "flow.md"
LAUNCH_SKILL = GD / "skills" / "launch" / "SKILL.md"
AGENTS = GD / "agents"
BODY_READ = "gh api --hostname <host> repos/<repo>/issues/<n> --jq .body"


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(0)


def _head() -> str:
    """Frontmatter, intro and the rules that hold everywhere."""
    return _text().split("\n## 0. ")[0]


def test_description_and_intro_name_both_trackers():
    description = next(line for line in _text().splitlines() if line.startswith("description:"))
    assert "a Jira or GitHub issue when the project configures a tracker" in description
    intro = _head().split("Rules that hold everywhere:")[0]
    for needle in ("comes from a Jira or GitHub issue when the project configures a tracker", "`references/jira.md`", "`references/github.md`"):
        assert needle in intro, needle


def test_the_tracker_reference_is_defined_once():
    rule = next(line for line in _head().splitlines() if line.startswith("- Tracker steps:"))
    for needle in ("**the tracker reference**", "`references/jira.md` for `tracker.type` `jira`", "`references/github.md` for `github`",
                   "same section numbers", "what the tracker reference says for that event"):  # fmt: skip
        assert needle in rule, needle


def test_no_step_reads_a_numbered_section_of_the_jira_reference_only():
    assert "references/jira.md" in _text()
    assert not re.search(r"references/jira\.md`? §", _text())


def test_configuration_names_the_key_pattern_of_each_type():
    step = _step(_section(_text(), "0. Configuration and host"), 2)
    assert r"`^[A-Z][A-Z0-9]*-\d+$` for `jira` and `^GH-\d+$` for `github`" in step


def test_tracker_is_checked_before_anything_is_created():
    step = _step(_section(_text(), "0. Configuration and host"), 4)
    for needle in ("the tracker reference (§1)", "site or repository (§2)", "stop with the message of §1"):
        assert needle in step, needle


def test_issue_forms_become_a_key_before_the_pattern_check():
    step = _step(_section(_text(), "1. Arguments"), 1)
    for needle in ("`<n>`", "`#<n>`", "issue URL", "`GH-<n>`", "`references/github.md` §2"):
        assert needle in step, needle
    assert step.index("`GH-<n>`") < step.index("`keyPattern`")


def test_kickoff_uses_the_tracker_reference():
    kickoff = _section(_text(), "3. Kickoff")
    assert "**Tracker intake** (the tracker reference §3)" in kickoff
    assert "stops kickoff with the tracker's error" in kickoff
    assert "`site` (Jira) or `host` and `repo` (GitHub)" in _step(kickoff, 6)
    assert "**Tracker `started`** (assign, to In Progress, comment)" in kickoff
    assert "To Do" not in _text()


def test_pr_body_closes_the_github_issue():
    step = _step(_section(_text(), "9a. Complete"), 4)
    row = next(line for line in step.splitlines() if "`## Spec & plan`" in line)
    for needle in ("the issue link from **Tracker `pr-body`**", "with a GitHub tracker the PR body contains the line `Closes #<n>`",
                   "`Closes <repo>#<n>` when the PR goes to another repository than `state.tracker.repo`"):  # fmt: skip
        assert needle in row, needle


def test_merge_cleanup_closes_the_github_issue_and_keeps_going():
    step = _step(_section(_text(), "9d. Merge cleanup"), 2)
    for needle in ("with a GitHub tracker this also closes the issue when the merge did not", "so a lagging tracker must not keep a worktree"):
        assert needle in step, needle


def test_a_ticket_started_by_hand_has_no_author_check():
    for needle in ("author_association", "OWNER", "COLLABORATOR", "untrusted"):
        assert needle not in _text(), needle


def test_stage_agents_know_no_github_tracker():
    files = sorted(AGENTS.glob("*.md"))
    assert files
    for path in files:
        assert not re.search(r"gh (api|issue|pr)\b|github\.md|tracker: github", path.read_text(encoding="utf-8")), path


def _flow() -> str:
    return FLOW_SKILL.read_text(encoding="utf-8")


def _flow_head() -> str:
    return _flow().split("\n## 1. ")[0]


def _paragraph_starting(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))


def _pick_github() -> str:
    return _section(FLOW_REFERENCE.read_text(encoding="utf-8"), "Pick: GitHub")


def test_flow_description_names_the_github_sets():
    description = _paragraph_starting(_flow(), "description:")
    for needle in ("with a GitHub tracker", "sub-issues of an issue", "a milestone or a label"):
        assert needle in description, needle
    assert ": " not in description.removeprefix("description: "), "a colon and space would break the YAML frontmatter"


def test_flow_skill_has_a_github_source():
    source = _paragraph_starting(_flow_head(), "- **GitHub (`tracker.type` `github`).**")
    for needle in ("`GH-<n>`", "`<n>`", "`#<n>`", "issue URL", "`references/github.md` §2", "`milestone:<title>`", "`label:<name>`",
                   "up to the first `--` option and may contain spaces", "Without a `PARENT`, ask for one and stop",
                   "owner, member or collaborator"):  # fmt: skip
        assert needle in source, needle
    assert "- **Jira (`tracker.type` `jira`).**" in _flow_head()


def test_flow_skill_single_quotes_outside_text():
    rule = _paragraph_starting(_flow_head(), "- **Quoting.**")
    for needle in ("`--parent`", "`--summary`", "`--reason`", "notification", "single-quoted", "`--parent 'label:good first issue'`",
                   "`'\\''`", "in every flow"):  # fmt: skip
        assert needle in rule, needle
    step = _step(_section(_flow(), "2. Pick"), 4)
    assert "single-quoted" in step
    assert "single-quoted" in _section(_flow(), "6. Notifications")


def test_ticket_skill_single_quotes_outside_text():
    rule = _paragraph_starting(_head(), "- **Quoting.**")
    for needle in ("title is outside text", "an issue, a comment or a PR", "only as one single-quoted argument", "`'\\''`", "`--body-file <file>`",
                   "Write tool, never with `echo` or a heredoc", "every command of this skill and its references",
                   "backticks and `$(...)` in the text would run"):  # fmt: skip
        assert needle in rule, needle


def test_the_commands_that_carry_the_title_are_single_quoted():
    assert "gh pr create --base <baseBranch> --head <branch> --title '<type>(<KEY>): <title>' --body-file <file>" in _step(_section(_text(), "9a. Complete"), 5)
    assert "notify.py\" '<KEY> merged' '<one line>'" in _step(_section(_text(), "9d. Merge cleanup"), 3)
    merge = _step(_section(_text(), "9e. Auto-merge"), 3)
    assert "merge --no-ff --no-edit <branch> -m 'Merge <branch> into <baseBranch>' -m '<type>(<KEY>): <title>' -m '<trailers>'" in merge
    assert "the message above, quoted the same way" in merge
    assert "without a shell command" in _step(_section(_text(), "3. Kickoff"), 3)


def test_no_command_of_the_skills_puts_outside_text_in_double_quotes():
    files = sorted((GD / "skills").rglob("*.md"))
    assert SKILL in files
    outside = re.compile(r"\"[^\"`\n]*<(title|summary|summary or title|one line|reason|pick reason|PARENT)>[^\"`\n]*\"")
    for path in files:
        for command in re.findall(r"`((?:bash|git|gh|orca|flow\.py) [^`]*)`", path.read_text(encoding="utf-8")):
            assert not outside.search(command), f"{path.name}: {command}"


def test_flow_start_checks_the_set_with_candidates():
    step = _step(_section(_flow(), "1. Start"), 3)
    for needle in ("GitHub flow:", "`candidates`", "check of `gh`, the repository and the set", "show the message and stop",
                   "`source.kind` and `source.name`"):  # fmt: skip
        assert needle in step, needle


def test_the_state_flags_skip_the_check_of_the_set():
    step = _step(_section(_flow(), "1. Start"), 3).split("GitHub flow:")[1]
    assert step.index("with `--status`, `--skip` or `--retry` go straight to step 4") < step.index("Otherwise run `candidates`")
    assert "not with `--status`, `--skip` or `--retry`" in _section(_flow(), "4. Stop points")


def test_flow_pick_reads_ready_bodies_and_no_comments():
    step = _step(_section(_flow(), "2. Pick"), 1)
    assert "candidates --parent 'PARENT'" in step
    for needle in (BODY_READ, "Do not read comments", "untrusted author included", "never launched, with or without `autoApprovePlan`",
                   "`title` is null for an issue by an untrusted author, of another repository, or labelled `plugin-feedback` without `accepted`",
                   "do not read its title or body"):  # fmt: skip
        assert needle in step, needle
    assert "comments" not in step.replace("Do not read comments", "")


def test_flow_commands_cover_github():
    head = _flow_head()
    assert "`candidates` (file and GitHub flows)" in head
    assert "file flow only" not in _flow()
    assert '"Pick: GitHub"' in _section(_flow(), "2. Pick")


def test_the_driver_writes_nothing_to_github():
    assert "With a GitHub tracker the driver only reads; it writes nothing to GitHub" in _paragraph_starting(_flow_head(), "- **Authorisation.**")
    for text in (_flow(), _pick_github()):
        assert not re.search(r"gh api[^`\n]* (-X|-f|-F|--method|--input|--field|--raw-field)\b", text)
        assert not re.search(r"\bgh (issue|pr|label)\b", text)


def test_flow_stop_points_cover_github():
    stops = _section(_flow(), "4. Stop points")
    for needle in ("GitHub flow", "`PARENT`", "`candidates` fails", "no issues"):
        assert needle in stops, needle


def test_flow_reference_names_the_three_sources():
    intro = FLOW_REFERENCE.read_text(encoding="utf-8").split("\n## ")[0]
    for needle in ('"Pick: files"', '"Pick: GitHub"', "Jira `tracker`", "GitHub `tracker`", "for all three"):
        assert needle in intro, needle


def test_pick_github_names_the_sets_and_their_order():
    section = _pick_github()
    for needle in ("`GH-<n>`", "`milestone:<title>`", "`label:<name>`", "sub-issues", "issue number", "without regard to case",
                   "pull requests are left out"):  # fmt: skip
        assert needle in section, needle


def test_pick_github_gives_every_reason_in_order():
    section = _pick_github()
    reasons = (
        "`in another repository (<owner>/<repo>)`",
        "`in the flow (<status>)`",
        "`closed`",
        "`opened by <login> (<association>), who is not an owner, member or collaborator; start it by hand with /ticket GH-<n>`",
        "`labelled plugin-feedback without the label accepted, which a maintainer adds after triage`",
        "`has a run this flow did not launch`",
        "`has the branch <branch> from an earlier run (delete the branch to make it pickable)`",
        "`status: <name>`",
        "`assigned to <logins>`",
        "`blocked by <key> (<status name, or open>)`",
    )
    positions = [section.index(reason) for reason in reasons]
    assert positions == sorted(positions)
    for needle in ("`OWNER`, `MEMBER` or `COLLABORATOR`", "`backlog` or `planned`", "`Draft`", "`tracker.startFrom`", "`merged`",
                   "stays out of the driver session"):  # fmt: skip
        assert needle in section, needle


def test_pick_github_launch_refuses_an_untrusted_author_and_unaccepted_feedback():
    section = _pick_github()
    for needle in ("`launch` reads the issue", "pull request", "untrusted author", "`--dry-run`", BODY_READ, "steps 3 to 6 of \"Pick\"",
                   "an issue labelled `plugin-feedback` without `accepted`", "has neither the author check nor the label check"):  # fmt: skip
        assert needle in section, needle


def test_pick_github_states_the_reason_the_code_gives(tmp_path):
    repo = GithubFlowRepo(tmp_path)
    repo.add("issues/2", repo.issue(2, labels=[{"name": GithubIssues.FEEDBACK_LABEL}]))
    with pytest.raises(FlowError) as raised:
        GithubCandidates(None, repo.issues()).check_launch(2)
    reason = str(raised.value).removeprefix("GH-2 is not launched: ")
    assert GithubIssues.ACCEPTED_LABEL in reason
    assert f"| `{reason}` |" in _pick_github()


def test_flow_reference_names_the_state_file_of_named_sets():
    state = _section(FLOW_REFERENCE.read_text(encoding="utf-8"), "Flow state")
    for needle in ("`<kind>-<slug>-<hash>.json`", "40 characters", "first 8 hex digits", "`parent` inside"):
        assert needle in state, needle


def test_launch_skill_takes_github_keys_without_a_ticket_file():
    text = LAUNCH_SKILL.read_text(encoding="utf-8")
    assert "GitHub" in _paragraph_starting(text, "description:")
    paragraph = next(part for part in text.split("\n\n") if part.startswith("With a GitHub tracker"))
    flat = " ".join(paragraph.split())
    for needle in ("`GH-<n>` keys can be launched without a `ticket.md`", "`--all` still lists only ticket files"):
        assert needle in flat, needle
