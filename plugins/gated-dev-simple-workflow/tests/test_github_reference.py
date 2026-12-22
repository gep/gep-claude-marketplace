"""The GitHub tracker reference (`references/github.md`): its sections, commands and rules."""

import json
import re
import shutil
import subprocess

import pytest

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


def _relation_filter(endpoint: str) -> str:
    """The `--jq` program of the intake read of `endpoint`, for the repository `acme/web`."""
    commands = [line.strip() for line in _section(3).splitlines() if f"issues/<n>/{endpoint}" in line]
    assert len(commands) == 1, commands
    match = re.fullmatch(rf"gh api --hostname <host> repos/<repo>/issues/<n>/{endpoint} --jq '([^']+)'", commands[0])
    assert match, commands[0]
    return match.group(1).replace("<repo>", "acme/web")


def _related(**changes) -> dict:
    return {
        "number": 7, "title": "Reports", "body": "SECRET", "state": "open", "author_association": "MEMBER",
        "repository_url": "https://api.github.com/repos/Acme/web", "status": {"id": 1, "name": "In progress"},
    } | changes  # fmt: skip


@pytest.mark.parametrize("endpoint", ["parent", "dependencies/blocked_by"])
def test_intake_filters_related_issues_inside_the_command(endpoint):
    program = _relation_filter(endpoint)
    assert '["OWNER","MEMBER","COLLABORATOR"] | index($a)' in program
    assert "else .title = null end" in program
    assert "body" not in program


@pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
@pytest.mark.parametrize("endpoint", ["parent", "dependencies/blocked_by"])
@pytest.mark.parametrize(
    ("changes", "title"),
    [
        ({}, "Reports"),
        ({"author_association": "OWNER", "status": None}, "Reports"),
        ({"author_association": "COLLABORATOR"}, "Reports"),
        ({"author_association": "CONTRIBUTOR"}, None),
        ({"author_association": "NONE"}, None),
        ({"author_association": None}, None),
        ({"repository_url": "https://api.github.com/repos/other/web"}, None),
    ],
)
def test_the_filter_keeps_only_trusted_titles_and_never_a_body(endpoint, changes, title):
    issue = _related(**changes)
    payload = issue if endpoint == "parent" else [issue]
    done = subprocess.run(["jq", "-c", _relation_filter(endpoint)], input=json.dumps(payload), capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == {
        "number": 7,
        "repo": "/".join(issue["repository_url"].split("/")[-2:]),
        "state": "open",
        "status": issue["status"] and "In progress",
        "association": issue["author_association"],
        "title": title,
    }


def test_a_related_issue_without_a_trusted_title_is_written_without_one():
    text = _flat(3)
    for needle in ("Never read the parent or a blocker without this filter", "never look up a title that is null",
                   "`GH-7 (In progress)`", "`- is blocked by GH-2 (Done)`"):  # fmt: skip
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
    assert "No author check on the ticket itself" in text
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
    for needle in ("`gh api --hostname <host> user --jq .login`", "gh api --hostname <host> -X POST repos/<repo>/issues/<n>/assignees --input <file> --jq '[.assignees[].login]'`",
                   '{"assignees": ["<login>"]}', "`assignees[]=`"):  # fmt: skip
        assert needle in text, needle


def test_every_status_write_is_read_back_and_no_label_is_added():
    text = _flat(4)
    for needle in ('gh api --hostname <host> -X PATCH repos/<repo>/issues/<n> -f status="<name>"', "read the status again with the command above", "compare `status`",
                   "status <X> did not stick (now <Y>)", "`tracker` warning", "Never add a status label",
                   "never use GitHub Projects"):  # fmt: skip
        assert needle in text, needle


def test_status_reads_and_writes_keep_the_title_and_body_out():
    status = "--jq '{state, status: .status.name, category: .status.category}'"
    text = _flat(4)
    assert f"every status read is this command: ```bash gh api --hostname <host> repos/<repo>/issues/<n> {status} ```" in text
    calls = [" ".join(call.split()) for call in re.findall(r"gh api [^`]+", _section(4))]
    on_the_issue = [call for call in calls if re.search(r"/issues/<n>(\s|$)", call)]
    assert len(on_the_issue) == 3
    assert all(call.endswith(status) for call in on_the_issue), on_the_issue
    assert all("--jq" in call for call in calls), calls
    assert "the status read of section 4" in _flat(7)


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq is not installed")
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ({"id": 1, "name": "Todo", "category": "planned"}, {"state": "open", "status": "Todo", "category": "planned"}),
        (None, {"state": "open", "status": None, "category": None}),
    ],
)
def test_the_status_filter_gives_what_the_start_check_needs(status, expected):
    program = re.search(r"^gh api .*/issues/<n> --jq '([^']+)'$", _section(4), re.MULTILINE)
    assert program
    issue = {"state": "open", "status": status, "title": "outside", "body": "outside"}
    done = subprocess.run(["jq", "-c", program.group(1)], input=json.dumps(issue), capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == expected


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


def test_pr_body_names_the_repository_when_the_pr_goes_elsewhere():
    text = _flat(5)
    for needle in ("`upstream` remote", "`gh repo view --json nameWithOwner --jq .nameWithOwner` in the worktree", "without regard to case",
                   "or the read fails, the line is `Closes <repo>#<n>`"):  # fmt: skip
        assert needle in text, needle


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
