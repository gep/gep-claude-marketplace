"""Reads the issues of a GitHub flow through `gh api`."""

import json
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import quote

from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.flow_error import FlowError
from gated_dev.requirements.issue_text import IssueText


class GithubIssues:
    """The issues of `repo` (`owner/repo`) on `host`. GET requests only; every failure is a `FlowError`.

    `run` is the CLI's `gh` runner (`run(cmd, args, cwd=...)`, `RuntimeError` on failure). Issues are the objects of the REST API.
    """

    TRUSTED = frozenset(("OWNER", "MEMBER", "COLLABORATOR"))
    """Author associations whose issues the flow may pick. On a public repository anyone can open an issue."""
    FEEDBACK_LABEL = "plugin-feedback"
    """Label of an issue that holds feedback about a plugin, written by an agent in another project."""
    ACCEPTED_LABEL = "accepted"
    """Label a maintainer adds after triage; without it the flow never picks a `FEEDBACK_LABEL` issue."""

    def __init__(self, repo: str, *, host: str, run: Callable[..., str], cwd: str) -> None:
        self.repo = repo
        self.host = host
        self.run = run
        self.cwd = cwd
        self._login: str | None = None
        self._sources: dict[str, dict] = {}

    # --- requests -------------------------------------------------------------

    def _documents(self, endpoint: str, *options: str) -> list[Any]:
        """The JSON documents `gh` prints: one per page with `--paginate`, or a single merged one."""
        try:
            text = str(self.run("gh", ["api", "--hostname", self.host, endpoint, *options], cwd=self.cwd)).strip()
        except RuntimeError as error:
            raise FlowError(str(error)) from error
        decoder, documents, rest = json.JSONDecoder(), [], text
        try:
            while rest or not documents:
                document, end = decoder.raw_decode(rest)
                documents.append(document)
                rest = rest[end:].lstrip()
        except ValueError as error:
            raise FlowError(f"gh api {endpoint}: unreadable answer ({error})") from error
        return documents

    def _object(self, endpoint: str) -> dict:
        documents = self._documents(endpoint)
        if len(documents) != 1 or not isinstance(documents[0], dict):
            raise FlowError(f"gh api {endpoint}: expected one JSON object")
        return documents[0]

    def _list(self, path: str) -> list[dict]:
        """Every item of all pages of `repos/<repo>/<path>`."""
        endpoint = f"repos/{self.repo}/{path}{'&' if '?' in path else '?'}per_page=100"
        pages = self._documents(endpoint, "--paginate")
        if not all(isinstance(page, list) and all(isinstance(item, dict) for item in page) for page in pages):
            raise FlowError(f"gh api {endpoint}: expected a list of JSON objects")
        return [item for page in pages for item in page]

    def _issues(self, path: str) -> list[dict]:
        """The issues of a list, in its order, without the pull requests GitHub mixes in."""
        issues = [item for item in self._list(path) if not item.get("pull_request")]
        if not all(isinstance(issue.get("number"), int) for issue in issues):
            raise FlowError(f"gh api repos/{self.repo}/{path}: an issue has no number")
        return issues

    # --- one issue ------------------------------------------------------------

    def issue(self, number: int) -> dict:
        """The issue `number`; a pull request and an issue transferred to another repository raise."""
        issue = self._object(f"repos/{self.repo}/issues/{number}")
        if issue.get("pull_request"):
            raise FlowError(f"GH-{number} is a pull request, not an issue")
        if not self.is_own(issue):
            raise FlowError(f"GH-{number} is in another repository ({self.repository(issue)})")
        if issue.get("number") != number:
            raise FlowError(f"gh api repos/{self.repo}/issues/{number}: the answer is not issue {number}")
        return issue

    def repository(self, issue: Mapping) -> str:
        """`owner/repo` of the issue: a sub-issue or a blocker can live in another repository."""
        url = issue.get("repository_url")
        parts = url.rstrip("/").split("/") if isinstance(url, str) else []
        return "/".join(parts[-2:]) if len(parts) >= 2 else "unknown"

    def is_own(self, issue: Mapping) -> bool:
        return self.repository(issue).lower() == self.repo.lower()

    def key(self, issue: Mapping) -> str:
        """`GH-<n>`, or `<owner>/<repo>#<n>` for an issue of another repository."""
        return f"GH-{issue['number']}" if self.is_own(issue) else f"{self.repository(issue)}#{issue['number']}"

    def trusted(self, issue: Mapping) -> bool:
        """The author is an owner, member or collaborator of the repository; a missing association is not trusted."""
        association = issue.get("author_association")
        return isinstance(association, str) and association in self.TRUSTED

    def label_names(self, issue: Mapping) -> list[str]:
        """The label names in GitHub's order: an entry is an object with `name` or a plain string, anything else is left out."""
        entries = issue.get("labels") or []
        names = [entry.get("name") if isinstance(entry, Mapping) else entry for entry in entries]
        return [name for name in names if isinstance(name, str)]

    def awaits_acceptance(self, issue: Mapping) -> bool:
        """The issue has `FEEDBACK_LABEL` and not `ACCEPTED_LABEL`; whole names, without regard to case."""
        names = {name.strip().lower() for name in self.label_names(issue)}
        return self.FEEDBACK_LABEL in names and self.ACCEPTED_LABEL not in names

    def title(self, issue: Mapping) -> str | None:
        """The title, or None when the driver session must not read it.

        That is the case for an untrusted author, another repository and feedback that awaits acceptance.
        """
        readable = self.is_own(issue) and self.trusted(issue) and not self.awaits_acceptance(issue)
        return issue.get("title") if readable else None

    def text(self, issue: Mapping) -> str:
        """The source text of the issue, as the requirements pass reads it: its title, where it may be read, and its body."""
        return IssueText(self.title(issue) or "", issue.get("body")).text

    def blockers(self, number: int) -> list[dict]:
        """The native "blocked by" relations of the issue, open and closed."""
        return self._issues(f"issues/{number}/dependencies/blocked_by")

    def login(self) -> str:
        """The login of the `gh` user, asked at most once."""
        if self._login is None:
            login = self._object("user").get("login")
            if not isinstance(login, str) or not login:
                raise FlowError("gh api user: the answer has no login")
            self._login = login
        return self._login

    # --- the set of a flow ----------------------------------------------------

    def source(self, flow_set: GithubFlowSet) -> dict:
        """`{kind, name, url}` of the set as GitHub names it (`title` for a parent issue); raises when it does not exist."""
        found = self._source(flow_set)
        return {"kind": flow_set.kind, "name": found["name"], "url": found["url"]}

    def _source(self, flow_set: GithubFlowSet) -> dict:
        """The source with the `query` that lists its issues; looked up once per set."""
        if flow_set.name not in self._sources:
            self._sources[flow_set.name] = {"parent": self._parent, "milestone": self._milestone, "label": self._label}[flow_set.kind](flow_set.value)
        return self._sources[flow_set.name]

    def _parent(self, number: int) -> dict:
        issue = self.issue(number)
        return {"name": self.title(issue), "url": issue.get("html_url"), "query": f"issues/{number}/sub_issues"}

    def _milestone(self, title: str) -> dict:
        found = self._named("milestones?state=all", "title", title)
        if len(found) > 1:
            raise FlowError(f"several milestones {title!r} in {self.repo}; rename one or use a label")
        if not found:
            raise FlowError(f"no milestone {title!r} in {self.repo}")
        return {"name": found[0]["title"], "url": found[0].get("html_url"), "query": f"issues?milestone={found[0].get('number')}&state=all"}

    def _label(self, name: str) -> dict:
        found = self._named("labels", "name", name)
        if not found:
            raise FlowError(f"no label {name!r} in {self.repo}")
        return {"name": found[0]["name"], "url": None, "query": f"issues?labels={quote(found[0]['name'], safe='')}&state=all"}

    def _named(self, path: str, field: str, wanted: str) -> list[dict]:
        """The items whose `field` is `wanted`, without regard to case (as GitHub compares them)."""
        return [item for item in self._list(path) if isinstance(item.get(field), str) and item[field].strip().lower() == wanted.lower()]

    def members(self, flow_set: GithubFlowSet) -> list[dict]:
        """The issues of the set, open and closed: sub-issues in the order of their parent, otherwise by number."""
        issues = self._issues(self._source(flow_set)["query"])
        return issues if flow_set.kind == "parent" else sorted(issues, key=lambda issue: issue["number"])
