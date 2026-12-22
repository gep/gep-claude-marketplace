"""`MergedPrs`: the merged pull requests of the base branch, read through an injected `gh` runner."""

import json

import pytest

from gated_dev.maint.merged_prs import MergedPrs
from gated_dev.watch.pr_watcher import PrWatcher

ROOT = "/repo"
CUT = " [cut at 2000 characters]"


class FakeGh:
    """Answers `gh pr list` with `prs` and `gh api .../pulls/<n>/comments` with the lines of `inline[n]`.

    `list_output` replaces the answer of the list; `list_error` and `inline_errors[n]` raise like `PrClient.default_run`.
    """

    def __init__(self, *prs, inline=None, list_output=None, list_error=None, inline_errors=None):
        self.prs = list(prs)
        self.inline = inline or {}
        self.list_output = list_output
        self.list_error = list_error
        self.inline_errors = inline_errors or {}
        self.calls: list[tuple[list[str], str | None]] = []
        self.warnings: list[str] = []

    def __call__(self, cmd, args, *, cwd=None):
        self.calls.append(([cmd, *args], cwd))
        if args[:2] == ["pr", "list"]:
            if self.list_error:
                raise RuntimeError(self.list_error)
            return json.dumps(self.prs) if self.list_output is None else self.list_output
        number = int(args[1].split("/")[-2])
        if number in self.inline_errors:
            error = self.inline_errors[number]
            if error.startswith("!"):
                return error[1:]
            raise RuntimeError(error)
        return "".join(json.dumps(item) + "\n" for item in self.inline.get(number, []))

    def read(self, base="main", limit=30):
        return MergedPrs(ROOT, self, self.warnings.append).read(base, limit)

    @staticmethod
    def pr(number, *, merged="2026-11-01T10:00:00Z", title=None, body="", reviews=(), comments=(), url=None):
        return {
            "number": number,
            "title": f"PR {number}" if title is None else title,
            "url": url or f"https://github.com/acme/my-app/pull/{number}",
            "mergedAt": merged,
            "body": body,
            "reviews": list(reviews),
            "comments": list(comments),
        }


def test_the_document_has_the_prs_newest_merge_first_with_every_kind_of_comment():
    review = {"author": {"login": "octo-reviewer"}, "authorAssociation": "MEMBER", "state": "CHANGES_REQUESTED", "body": "Name the helper."}
    comment = {"author": {"login": "octo-visitor"}, "authorAssociation": "NONE", "body": "Does this work on Linux?"}
    gh = FakeGh(
        FakeGh.pr(4, merged="2026-11-01T10:00:00Z", body="Older."),
        FakeGh.pr(3, merged="2026-11-03T10:00:00Z", body="Newer.", reviews=[review], comments=[comment]),
        inline={3: [{"association": "OWNER", "path": "src/app.py", "body": "Use the shared class."}]},
    )
    found = gh.read()
    assert found["available"] is True
    assert [pr["number"] for pr in found["prs"]] == [3, 4]
    assert found["prs"][0] == {
        "number": 3,
        "title": "PR 3",
        "url": "https://github.com/acme/my-app/pull/3",
        "mergedAt": "2026-11-03T10:00:00Z",
        "body": "Newer.",
        "comments": [
            {"kind": "review", "state": "CHANGES_REQUESTED", "association": "MEMBER", "path": "", "body": "Name the helper."},
            {"kind": "comment", "state": "", "association": "NONE", "path": "", "body": "Does this work on Linux?"},
            {"kind": "inline", "state": "", "association": "OWNER", "path": "src/app.py", "body": "Use the shared class."},
        ],
    }
    assert found["prs"][1]["comments"] == []
    assert "octo-" not in json.dumps(found)
    assert gh.warnings == []


def test_it_lists_the_base_branch_with_the_limit_and_asks_for_the_inline_comments_in_the_main_checkout():
    gh = FakeGh(FakeGh.pr(7))
    gh.read(base="develop", limit=12)
    (listing, inline) = gh.calls
    assert listing == (
        ["gh", "pr", "list", "--state", "merged", "--base", "develop", "--limit", "12", "--json", "number,title,url,mergedAt,body,reviews,comments"],
        ROOT,
    )
    assert inline[0][:5] == ["gh", "api", "repos/acme/my-app/pulls/7/comments", "--paginate", "--jq"]
    assert ".user" not in inline[0][5]
    assert inline[1] == ROOT


def test_empty_bodies_and_the_pipelines_own_replies_are_dropped():
    own = f"{PrWatcher.MARKER}\nFixed in abc1234."
    gh = FakeGh(
        FakeGh.pr(
            1,
            reviews=[{"state": "APPROVED", "body": ""}, {"state": "COMMENTED", "body": "  \n"}, {"state": "COMMENTED", "body": None}],
            comments=[{"body": own}, {"body": "Keep me."}],
        ),
        inline={1: [{"path": "a.py", "body": own}, {"path": "a.py", "body": ""}]},
    )
    assert [c["body"] for c in gh.read()["prs"][0]["comments"]] == ["Keep me."]


def test_every_text_is_cut_at_2000_characters_with_a_marker():
    long = "x" * 2001
    exact = "y" * 2000
    gh = FakeGh(
        FakeGh.pr(1, title=long, body=long, comments=[{"body": long}, {"body": exact}]),
        inline={1: [{"path": "a.py", "body": long}]},
    )
    pr = gh.read()["prs"][0]
    cut = "x" * 2000 + CUT
    assert (pr["title"], pr["body"]) == (cut, cut)
    assert [c["body"] for c in pr["comments"]] == [cut, exact, cut]


def test_no_merged_pr_is_an_answer_without_a_warning():
    gh = FakeGh()
    assert gh.read() == {"available": True, "prs": []}
    assert (len(gh.calls), gh.warnings) == (1, [])


@pytest.mark.parametrize(
    "gh",
    [
        FakeGh(list_error="gh pr list failed: [Errno 2] No such file or directory: 'gh'"),
        FakeGh(list_error="gh pr list failed: To get started with GitHub CLI, please run:\n  gh auth login"),
        FakeGh(list_error="gh pr list failed: none of the git remotes point to a known GitHub host"),
        FakeGh(list_output="<html>rate limited</html>"),
        FakeGh(list_output=""),
        FakeGh(list_output='{"message": "Bad credentials"}'),
        FakeGh(list_output="[1, 2]"),
        FakeGh(list_output='[{"title": "no number"}]'),
        FakeGh(list_output='[{"number": 1, "comments": ["text"]}]'),
    ],
    ids=["no gh", "not signed in", "no github remote", "not json", "empty", "an object", "numbers", "no number", "comments are no objects"],
)
def test_a_gh_that_cannot_answer_gives_an_unavailable_document_and_one_warning_line(gh):
    assert gh.read() == {"available": False, "prs": []}
    assert len(gh.warnings) == 1
    assert gh.warnings[0].startswith("warning: ")
    assert "\n" not in gh.warnings[0]
    assert len(gh.calls) == 1


@pytest.mark.parametrize(
    "failure",
    ["gh api failed: HTTP 403\nrate limit", "!not json\n", "!5\n"],
    ids=["gh fails", "not json", "not an object"],
)
def test_the_first_failing_inline_call_stops_the_asking_and_keeps_the_prs(failure):
    gh = FakeGh(
        FakeGh.pr(3, merged="2026-11-03T10:00:00Z"),
        FakeGh.pr(2, merged="2026-11-02T10:00:00Z", comments=[{"body": "Still here."}]),
        FakeGh.pr(1, merged="2026-11-01T10:00:00Z"),
        inline={3: [{"path": "a.py", "body": "Read before the failure."}]},
        inline_errors={2: failure},
    )
    found = gh.read()
    assert found["available"] is True
    assert [pr["number"] for pr in found["prs"]] == [3, 2, 1]
    assert [[c["body"] for c in pr["comments"]] for pr in found["prs"]] == [["Read before the failure."], ["Still here."], []]
    assert len(gh.calls) == 3
    assert len(gh.warnings) == 1
    assert "\n" not in gh.warnings[0]


def test_a_pr_url_that_cannot_be_parsed_counts_as_a_failing_inline_call():
    gh = FakeGh(FakeGh.pr(1, url="not-a-url"))
    found = gh.read()
    assert (found["available"], [pr["number"] for pr in found["prs"]], len(gh.calls), len(gh.warnings)) == (True, [1], 1, 1)
