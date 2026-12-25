"""The repository the feedback goes to, through `gh`."""

import json
from collections.abc import Callable
from typing import Any

from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.feedback.feedback_unavailable import FeedbackUnavailable


class FeedbackRepo:
    """The issues of `repo` (`owner/name`) on `HOST`, reached with `gh api` run in `cwd`.

    `run` is a runner of the shape of `PrClient.default_run`. There are four calls: the account, the list of issues, a new
    issue and a comment. Text goes with `-f`, which sends the string as it is. A failure raises `FeedbackUnavailable`.
    """

    HOST = "github.com"
    LINE_LIMIT = 300
    ITEM_JQ = ".[] | {number, title, state, url: .html_url, pr: (.pull_request != null)}"
    FAILURES = (RuntimeError, OSError, ValueError)

    def __init__(self, repo: str, run: Callable[..., str], cwd: str | None) -> None:
        self.repo = repo
        self.run = run
        self.cwd = cwd
        self._listed: list[dict[str, Any]] | None = None

    def account(self) -> str:
        """The login `gh` posts as."""
        login = self._api("user", "--jq", ".login").strip()
        if login.split() != [login]:
            raise FeedbackUnavailable("gh printed no account name")
        return login

    def find(self, title: str) -> dict[str, Any] | None:
        """`{number, title, state, url}` of the issue with exactly this title, labelled or not; None without one.

        An open issue wins over closed ones, then the lowest number. Pull requests are left out. The issues are listed once
        per object and not searched: the search of GitHub is fuzzy and lags.
        """
        matches = [item for item in self._issues() if not item["pr"] and item["title"] == title]
        if not matches:
            return None
        best = min(matches, key=lambda item: (item["state"] != "open", item["number"]))
        return {name: best[name] for name in ("number", "title", "state", "url")}

    def create(self, title: str, body: str) -> str:
        """Opens an issue with the feedback label and returns its URL.

        GitHub drops the label when the account may not set it. When the answer of a successful call has no number, the URL
        is that of the list of issues, so the caller still has one to record.
        """
        path = f"repos/{self.repo}/issues"
        out = self._api("--method", "POST", path, "-f", f"title={title}", "-f", f"body={body}", "-f", f"labels[]={FeedbackIssue.LABEL}")
        try:
            number = json.loads(out)["number"]
        except (ValueError, KeyError, TypeError):
            number = None
        issues = f"https://{self.HOST}/{self.repo}/issues"
        return f"{issues}/{number}" if self._is_number(number) else issues

    def comment(self, number: int, body: str) -> None:
        self._api("--method", "POST", f"repos/{self.repo}/issues/{number}/comments", "-f", f"body={body}")

    def _issues(self) -> list[dict[str, Any]]:
        if self._listed is None:
            out = self._api(f"repos/{self.repo}/issues?state=all&per_page=100", "--paginate", "--jq", self.ITEM_JQ)
            try:
                items = [json.loads(line) for line in out.split("\n") if line.strip()]
            except ValueError:
                items = [None]
            if not all(self._is_issue(item) for item in items):
                raise FeedbackUnavailable("gh printed no list of issues")
            self._listed = items
        return self._listed

    def _is_issue(self, item: Any) -> bool:
        if not isinstance(item, dict) or not self._is_number(item.get("number")) or not isinstance(item.get("pr"), bool):
            return False
        return all(isinstance(item.get(name), str) for name in ("title", "state", "url"))

    def _is_number(self, value: Any) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    def _api(self, *args: str) -> str:
        argv = ["api", "--hostname", self.HOST, *args]
        try:
            return self.run("gh", argv, cwd=self.cwd)
        except self.FAILURES as error:
            # No chaining: the runner's message holds the command line, and that holds the text to post.
            raise FeedbackUnavailable(self._line(argv, error)) from None

    def _line(self, argv: list[str], error: Exception) -> str:
        """What the runner says after its command line, on one line; only the class of a message of another shape."""
        command = f"gh {' '.join(argv)} failed: "
        message = str(error)
        detail = " ".join(message.removeprefix(command).split()) if message.startswith(command) else ""
        return f"gh api failed: {detail}"[: self.LINE_LIMIT] if detail else f"gh api failed ({type(error).__name__})"
