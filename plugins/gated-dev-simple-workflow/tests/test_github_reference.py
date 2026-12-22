"""The GitHub tracker reference (`references/github.md`): its sections, commands and rules."""

import re

from gd_testkit import GD

REFERENCES = GD / "skills" / "ticket" / "references"
GITHUB = REFERENCES / "github.md"
JIRA = REFERENCES / "jira.md"


def _text() -> str:
    return GITHUB.read_text(encoding="utf-8")


def _section(number: int) -> str:
    match = re.search(rf"^## {number}\. [^\n]*\n(.*?)(?=^## \d\. |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(1)


def _flat(number: int) -> str:
    """A section on one line, so a sentence may wrap anywhere."""
    return " ".join(_section(number).split())


def _numbers(text: str) -> list[str]:
    return re.findall(r"^## (\d)\. ", text, re.MULTILINE)


def _row(number: int, start: str) -> str:
    row = next((line for line in _section(number).splitlines() if line.startswith(start)), None)
    assert row, start
    return row


def test_section_numbers_match_the_jira_reference():
    jira = _numbers(JIRA.read_text(encoding="utf-8"))
    assert jira == [str(n) for n in range(1, 9)]
    # The generated ticket.md of section 3 has headings of its own, none numbered.
    assert _numbers(_text()) == jira


def test_it_applies_only_to_a_github_tracker_and_never_to_stage_agents():
    head = " ".join(_text().split("## 1. ")[0].split())
    for needle in ('"tracker": {"type": "github"', "Stage agents never read this file and never call GitHub"):
        assert needle in head, needle


def test_tools_are_gh_only_and_checked_before_anything_is_created():
    text = _flat(1)
    for needle in ("only `gh`", "no GitHub MCP server", "`gh auth status --hostname <host>`", "`gh api --hostname <host> repos/<repo> --jq .full_name`",
                   "before creating anything", "public preview"):  # fmt: skip
        assert needle in text, needle
    message = next(line for line in _section(1).splitlines() if line.startswith('tracker "github"'))
    for needle in ("gh", "gh auth login --hostname <host>", '"tracker"', ".claude/gated-dev-simple-workflow/config.json"):
        assert needle in message, needle


def test_repository_is_the_one_of_origin():
    text = _flat(2)
    for needle in ("git remote get-url origin", "`owner/repo`", "`{owner}/{repo}`", "upstream", "state.tracker.repo"):
        assert needle in text, needle


def test_the_host_is_the_one_of_origin():
    text = _flat(2)
    for needle in ("without user and port", "`ssh -G <name>`", "`ssh.github.com`", "Never replace another host by `github.com`",
                   "`state.tracker.host`", "The host in a URL must be `<host>`"):  # fmt: skip
        assert needle in text, needle


def test_every_ticket_form_resolves_to_the_same_key():
    text = _flat(2)
    for form in ("`12`", "`#12`", "`GH-12`", "`https://<host>/<owner>/<repo>/issues/12`"):
        assert form in text, form
    assert "all become the key `GH-12`" in text
    assert "leading zeros" in text
    assert "another host or another repository stops the run" in text


def test_intake_stops_on_an_issue_it_cannot_use():
    text = _flat(3)
    assert "`gh api --hostname <host> repos/<repo>/issues/<n>`" in text
    assert "non-null `pull_request`" in text
    assert "kickoff stops and nothing is created" in text


def test_intake_reads_only_native_relations():
    text = _flat(3)
    for needle in ("repos/<repo>/issues/<n>/parent", "HTTP 404 means none", "repos/<repo>/issues/<n>/dependencies/blocked_by",
                   "task lists and body text are not parsed"):  # fmt: skip
        assert needle in text, needle


def test_intake_filters_comments_inside_the_command():
    command = next(line.strip() for line in _section(3).splitlines() if "issues/<n>/comments" in line and "--paginate" in line)
    assert command.startswith('gh api --hostname <host> "repos/<repo>/issues/<n>/comments?per_page=100" --paginate --jq ')
    assert '["OWNER","MEMBER","COLLABORATOR"] | index($a)' in command
    assert 'select(.user.type != "Bot")' in command
    assert 'select(.body | startswith("Pipeline:") | not)' in command
    text = _flat(3)
    assert "last 5" in text
    assert "Never read the comments without this filter" in text


def test_generated_ticket_file():
    section = _section(3)
    block = re.search(r"```markdown\n(.*?)```", section, re.DOTALL)
    assert block
    ticket = block.group(1)
    for key in ("tracker: github", "url:", "type:", "labels:", "status:", "parent: GH-", "base:", "fetchedAt:"):
        assert re.search(rf"^{re.escape(key)}", ticket, re.MULTILINE), key
    for heading in ("# <title>", "## Parent", "## Linked issues", "## Recent comments"):
        assert heading in ticket.splitlines(), heading
    assert "- is blocked by GH-2: <title> (Done)" in ticket
    assert "`open` or `closed`" in section
    assert "Leave out" in section


def test_rewrite_resume_and_base_rules():
    text = _flat(3)
    for needle in ("`tracker: github` in its front matter", "**Use GitHub (recommended)** · **Keep the file**",
                   "## Notes from the developer", "On `--resume`", "**Re-run from spec**",
                   '`git ls-remote --heads origin "<glob>"`', "`{parent}`"):  # fmt: skip
        assert needle in text, needle


def test_a_ticket_started_by_hand_has_no_author_check():
    text = _flat(3)
    assert "No author check here" in text
    assert "`/ticket GH-<n>` started by hand runs an issue by any author" in text
    assert "only `/ticket-flow` checks the author" in text


def test_status_table_is_forward_only():
    assert "Forward only" in _section(4)
    assert "`inProgress`" in _row(4, "| Kickoff (`started`)")
    assert "`startFrom`" in _row(4, "| Kickoff (`started`)")
    opened = _row(4, "| PR opened or reused (`pr-opened`)")
    for needle in ("`inReview`", "`inProgress` or a `startFrom` status"):
        assert needle in opened, needle
    merged = _row(4, "| PR merged, or auto-merged into the base (`merged`)")
    for needle in ("`done`", "not already", "close"):
        assert needle in merged, needle
    assert "none" in _row(4, "| Abort, restart, PR feedback rounds, resume")


def test_default_start_statuses():
    text = _flat(4)
    for needle in ("category `backlog` or `planned` except the status `Draft`, or no status", "without regard to case",
                   "`inReview: null`"):  # fmt: skip
        assert needle in text, needle


def test_assignment_goes_through_a_json_file():
    text = _flat(4)
    for needle in ("`gh api --hostname <host> user --jq .login`", "gh api --hostname <host> -X POST repos/<repo>/issues/<n>/assignees --input <file>",
                   '{"assignees": ["<login>"]}', "`assignees[]=`"):  # fmt: skip
        assert needle in text, needle


def test_every_status_write_is_read_back_and_no_label_is_added():
    text = _flat(4)
    for needle in ('gh api --hostname <host> -X PATCH repos/<repo>/issues/<n> -f status="<name>"', "read the issue again", "`status.name`",
                   "status <X> did not stick (now <Y>)", "`tracker` warning", "Never add a status label",
                   "never use GitHub Projects"):  # fmt: skip
        assert needle in text, needle


def test_merge_closes_the_issue_when_the_merge_did_not():
    text = _flat(4)
    for needle in ("gh api --hostname <host> -X PATCH repos/<repo>/issues/<n> -f state=closed -f state_reason=completed",
                   "`Closes #<n>`", "default branch", "auto-merge has no PR"):  # fmt: skip
        assert needle in text, needle


def test_comments_are_pipeline_comments_posted_from_a_file():
    text = _flat(5)
    for needle in ("Pipeline: <event> finished", "`started`", "`design-done`", "`pr-opened`", "`merged`", "`aborted`",
                   "`tracker.comments` is `false`", "gh api --hostname <host> -X POST repos/<repo>/issues/<n>/comments -F body=@<file>",
                   "scratchpad", "No remote link"):  # fmt: skip
        assert needle in text, needle


def test_comments_carry_only_repo_relative_paths():
    text = _flat(5)
    assert "only repo-relative paths" in text
    assert "never an absolute path, host name or worktree path" in text


def test_a_second_merge_step_posts_no_second_comment():
    text = _flat(5)
    assert "`merged` is skipped when" in text
    for needle in ("`Pipeline: PR merged`", "`Pipeline: merged into <baseBranch>`", "trusted author"):
        assert needle in text, needle
    check = next(line for line in _section(5).splitlines() if 'startswith("Pipeline: PR merged")' in line)
    assert '["OWNER","MEMBER","COLLABORATOR"] | index($a)' in check
    assert 'startswith("Pipeline: merged into")' in check
    assert check.rstrip().endswith(".html_url'")


def test_pr_body_closes_the_issue():
    text = _flat(5)
    assert "**PR body** (`pr-body`)" in text
    assert "`Closes #<n>`" in text


def test_failures_are_warnings_and_comments_queue():
    text = _flat(6)
    for needle in ('{stage: "tracker", command: "<operation>", reason, at}', "`state.warnings`", "`state.tracker.pending`",
                   "next event that sets a status", "Skipped checks"):  # fmt: skip
        assert needle in text, needle


def test_state_has_the_repository_and_no_site():
    fields = [row.split("|")[1].strip(" `") for row in _section(7).splitlines() if row.startswith("| `")]
    assert fields == ["type", "host", "repo", "url", "status", "statusAt", "pending"]
    assert "`github`" in _row(7, "| `type`")


def test_authorisation_lists_what_is_done_and_what_never():
    text = _flat(8)
    for needle in ("the assignment", "three status changes", "`Pipeline:` comments", "closing the issue after the merge",
                   "creating issues", "editing the title, body, labels or milestone", "other statuses", "reopening", "deleting"):  # fmt: skip
        assert needle in text, needle
    assert "`/ticket-flow` authorises only reading and launching `/ticket` sessions. It writes nothing to GitHub" in text


def test_every_call_uses_the_host_and_repository_of_origin():
    calls = [" ".join(call.split()) for call in re.findall(r"gh\s+api\s+[^`]+", _text())]
    assert len(calls) >= 11
    for call in calls:
        assert re.match(r'gh api --hostname <host> (-X [A-Z]+ )?"?(repos/<repo>[/ ]|user )', call), call
