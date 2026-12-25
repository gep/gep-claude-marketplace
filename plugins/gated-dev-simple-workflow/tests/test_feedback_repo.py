"""The `gh` calls on the target repository, and the draft that is shown at the stop."""

import json
import re
from dataclasses import replace

import pytest

from gated_dev.feedback.feedback_draft import FeedbackDraft
from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.feedback_repo import FeedbackRepo
from gated_dev.feedback.feedback_unavailable import FeedbackUnavailable
from gated_dev.watch.pr_client import PrClient
from gd_testkit.fake_bin import FakeBin

TITLE = "[plugin-feedback] plan: known-flag"
ISSUES = "https://github.com/acme/web/issues"
API = ["api", "--hostname", "github.com"]
LIST = [
    *API,
    "repos/acme/web/issues?state=all&per_page=100",
    "--paginate",
    "--jq",
    ".[] | {number, title, state, url: .html_url, pr: (.pull_request != null)}",
]
# Values `gh -F` would convert or read from a file, and text a shell or a fence could trip over.
BODIES = ["@file", "true", "null", "5", "say \"no\" and 'yes'", "a\n\nb\n", "~~~\ncode\n~~~~\n~~~~~~ more", "`x` $(y) \\n {owner}"]


class GhRunner:
    """A runner of `PrClient.default_run`'s shape: records `(argv, cwd)` and returns `answer`, or raises `failure`."""

    def __init__(self, answer: str = "", failure: Exception | None = None) -> None:
        self.answer = answer
        self.failure = failure
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(self, cmd: str, args: list[str], *, cwd: str | None = None) -> str:
        assert cmd == "gh"
        self.calls.append((list(args), cwd))
        if self.failure is not None:
            raise self.failure
        return self.answer


def item(number: int, title: str = TITLE, state: str = "open", pr: bool = False) -> dict:
    return {"number": number, "title": title, "state": state, "url": f"{ISSUES}/{number}", "pr": pr}


def lines(*items: dict) -> str:
    return "".join(f"{json.dumps(entry)}\n" for entry in items)


def repo(run: GhRunner) -> FeedbackRepo:
    return FeedbackRepo("acme/web", run, "the-checkout")


def draft(**change) -> FeedbackDraft:
    values = {"repo": "acme/web", "action": "new", "issue": None, "account": "jdoe", "title": TITLE, "body": "### Area\n\nplan"}
    return FeedbackDraft(**{**values, **change})


def read_back(shown: str) -> tuple[str, str]:
    """The title and the body a reader takes from the shown text."""
    text = shown.split("\n")
    [title] = [line.removeprefix("Title: ") for line in text[:6] if line.startswith("Title: ")]
    start = next(index for index, line in enumerate(text) if re.fullmatch("~{3,}", line))
    end = text.index(text[start], start + 1)
    assert end == len(text) - 1
    return title, "\n".join(text[start + 1 : end])


# --- the account --------------------------------------------------------------


def test_account_is_the_login_gh_reports():
    run = GhRunner("jdoe\n")
    assert repo(run).account() == "jdoe"
    assert run.calls == [([*API, "user", "--jq", ".login"], "the-checkout")]


@pytest.mark.parametrize("answer", ["", "\n", "two words\n", "a\nb\n"])
def test_an_answer_that_is_no_login_is_unavailable(answer):
    with pytest.raises(FeedbackUnavailable, match="no account name"):
        repo(GhRunner(answer)).account()


# --- finding an issue ---------------------------------------------------------


def test_find_lists_all_issues_once_without_a_label_or_a_search():
    run = GhRunner(lines(item(7)))
    client = repo(run)
    assert client.find(TITLE) == {"number": 7, "title": TITLE, "state": "open", "url": f"{ISSUES}/7"}
    assert client.find("another title") is None
    assert run.calls == [(LIST, "the-checkout")]


@pytest.mark.parametrize(
    "other",
    [
        item(1, title=f"{TITLE} again"),
        item(1, title=TITLE[:-1]),
        item(1, title=TITLE.upper()),
        item(1, title=f" {TITLE}"),
        item(1, title="plan: known-flag"),
        item(1, pr=True),
    ],
)
def test_only_an_issue_with_exactly_the_title_matches(other):
    assert repo(GhRunner(lines(other))).find(TITLE) is None


def test_an_open_match_wins_over_closed_ones():
    listed = lines(item(3, state="closed"), item(9), item(5, state="closed"), item(12))
    assert repo(GhRunner(listed)).find(TITLE)["number"] == 9


def test_of_closed_matches_the_lowest_number_wins():
    assert repo(GhRunner(lines(item(9, state="closed"), item(3, state="closed")))).find(TITLE)["number"] == 3


def test_find_without_issues():
    assert repo(GhRunner("")).find(TITLE) is None


@pytest.mark.parametrize(
    "answer",
    [
        "not json\n",
        "[]\n",
        "5\n",
        '{"message": "Not Found"}\n',
        lines({**item(1), "number": "1"}),
        lines({**item(1), "title": None}),
        lines({**item(1), "pr": "no"}),
    ],
)
def test_an_answer_that_is_no_list_of_issues_is_unavailable(answer):
    with pytest.raises(FeedbackUnavailable, match="no list of issues"):
        repo(GhRunner(answer)).find(TITLE)


# --- writing ------------------------------------------------------------------


@pytest.mark.parametrize("body", BODIES)
def test_create_sends_title_body_and_label_as_raw_strings(body):
    run = GhRunner(json.dumps({"number": 7, "html_url": "ignored"}))
    assert repo(run).create(TITLE, body) == f"{ISSUES}/7"
    expected = [*API, "--method", "POST", "repos/acme/web/issues", "-f", f"title={TITLE}", "-f", f"body={body}", "-f", "labels[]=plugin-feedback"]
    assert run.calls == [(expected, "the-checkout")]


@pytest.mark.parametrize("answer", ["", "{}", "[]", "not json", '{"number": "7"}', '{"number": true}'])
def test_a_created_issue_without_a_number_gives_the_issue_list(answer):
    assert repo(GhRunner(answer)).create(TITLE, "body") == ISSUES


@pytest.mark.parametrize("body", BODIES)
def test_comment_sends_the_body_as_a_raw_string(body):
    run = GhRunner("{}")
    assert repo(run).comment(7, body) is None
    assert run.calls == [([*API, "--method", "POST", "repos/acme/web/issues/7/comments", "-f", f"body={body}"], "the-checkout")]


# --- failures -----------------------------------------------------------------

SECRET = "the body text failed: with these words"


def failure_of(argv_to_message) -> str:
    """The message of the error a failing `create` gives when the runner raises `argv_to_message(command line)`."""

    def run(cmd: str, args: list[str], *, cwd: str | None = None) -> str:
        raise argv_to_message(f"{cmd} {' '.join(args)}")

    with pytest.raises(FeedbackUnavailable) as raised:
        FeedbackRepo("acme/web", run, None).create(TITLE, SECRET)
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
    return str(raised.value)


def test_a_failure_gives_one_line_without_the_command_line():
    message = failure_of(lambda command: RuntimeError(f"{command} failed: gh: Not Found (HTTP 404)\nsee the   docs"))
    assert message == "gh api failed: gh: Not Found (HTTP 404) see the docs"
    assert issubclass(FeedbackUnavailable, FeedbackError)


def test_the_line_is_cut_at_300_characters():
    message = failure_of(lambda command: RuntimeError(f"{command} failed: {'x' * 1000}"))
    assert len(message) == 300


@pytest.mark.parametrize(
    "error",
    [
        lambda command: RuntimeError(f"something else: {command}"),
        lambda command: OSError(command),
        lambda command: ValueError(command),
    ],
)
def test_a_message_of_another_shape_is_not_repeated(error):
    message = failure_of(error)
    assert message.startswith("gh api failed (")
    assert "body text" not in message
    assert "known-flag" not in message


@pytest.mark.parametrize(
    ("status", "stderr", "expected"),
    [(1, "gh: Validation Failed (HTTP 422)\n", "gh: Validation Failed (HTTP 422)"), (4, "", "exit status 4")],
)
def test_a_failing_gh_through_the_default_runner(tmp_path, monkeypatch, status, stderr, expected):
    fake = FakeBin(tmp_path)
    fake.add("gh", status=status, stderr=stderr)
    monkeypatch.setenv("PATH", str(fake.path))
    with pytest.raises(FeedbackUnavailable) as raised:
        FeedbackRepo("acme/web", PrClient.default_run, str(tmp_path)).create(TITLE, SECRET)
    assert str(raised.value) == f"gh api failed: {expected}"
    assert fake.calls("gh")[0]["argv"][-3:] == [f"body={SECRET}", "-f", "labels[]=plugin-feedback"]


def test_a_missing_gh_through_the_default_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FeedbackUnavailable) as raised:
        FeedbackRepo("acme/web", PrClient.default_run, str(tmp_path)).create(TITLE, SECRET)
    assert str(raised.value).startswith("gh api failed: ")
    assert "body text" not in str(raised.value)


# --- the draft ----------------------------------------------------------------


@pytest.mark.parametrize("body", [*BODIES, "### Area\n\nplan"])
def test_title_and_body_read_back_from_the_shown_text_are_those_of_the_draft(body):
    assert read_back(draft(body=body).shown()) == (TITLE, body)


def test_the_shown_text_of_a_new_issue():
    assert draft().shown() == "\n".join(
        ["Repository: acme/web", "Action: new issue", "Account: jdoe", f"Title: {TITLE}", "", "~~~", "### Area", "", "plan", "~~~"]
    )


def test_the_shown_text_of_a_comment_names_the_issue():
    issue = {"number": 7, "title": TITLE, "url": f"{ISSUES}/7", "state": "open"}
    shown = draft(action="comment", issue=issue, body="### Numbers\n\n3").shown()
    assert f'Action: comment on issue #7 "{TITLE}" ({ISSUES}/7)' in shown.split("\n")
    assert read_back(shown) == (TITLE, "### Numbers\n\n3")


def test_the_fence_is_longer_than_any_tildes_in_the_body():
    assert "~~~~~~~\n~~~~~~ x\n~~~~~~~" in draft(body="~~~~~~ x").shown()


ISSUE = {"number": 7, "title": TITLE, "url": f"{ISSUES}/7"}


@pytest.mark.parametrize(
    "change",
    [
        {"repo": "acme/other"},
        {"action": "new"},
        {"issue": {**ISSUE, "number": 8}},
        {"issue": {**ISSUE, "title": "x"}},
        {"issue": {**ISSUE, "url": "x"}},
        {"issue": None},
        {"account": "other"},
        {"title": f"{TITLE}x"},
        {"body": "### Area\n\nplan "},
    ],
)
def test_the_digest_changes_with_each_field(change):
    base = draft(action="comment", issue=ISSUE)
    assert replace(base, **change).digest() != base.digest()


def test_the_digest_is_a_sha_256_of_the_content():
    first = draft(action="comment", issue=ISSUE)
    again = draft(action="comment", issue={"state": "open", "url": ISSUE["url"], "title": TITLE, "number": 7})
    assert re.fullmatch("[0-9a-f]{64}", first.digest())
    assert first.digest() == again.digest()
