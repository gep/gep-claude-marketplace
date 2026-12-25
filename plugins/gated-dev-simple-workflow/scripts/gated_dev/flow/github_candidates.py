"""Candidates of a GitHub flow: the issues of its set, each ready or with the reason it is not."""

from collections.abc import Mapping

from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.flow.github_issues import GithubIssues
from gated_dev.flow_error import FlowError
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError


class GithubCandidates:
    """The hard filter of a GitHub flow. Writes nothing, here or on GitHub.

    An issue by an author who is not an owner, member or collaborator is never ready: its title and body would become the
    ticket the agents follow, and with `autoApprovePlan` nobody would read it first. The same holds for an issue labelled
    `plugin-feedback` until a maintainer adds the label `accepted`.
    """

    START_CATEGORIES = frozenset(("backlog", "planned"))
    """Status categories an issue starts from when `tracker.startFrom` is not set."""
    NOT_STARTABLE = frozenset(("draft",))
    """Status names (lower case) that do not start although their category does."""

    def __init__(self, project: TicketProject, issues: GithubIssues) -> None:
        self.project = project
        self.issues = issues

    def list(self, *, flow_set: GithubFlowSet, config: Mapping, state: FlowState) -> list[dict]:
        """Every issue of the set, in pick order, each with `ready` and the `reason` it is not ready.

        The driver session reads this list, so `title` is None for an untrusted author, for another repository and for
        feedback that awaits acceptance.
        """
        return [self._entry(issue, config, state) for issue in self.issues.members(flow_set)]

    def ready_keys(self, *, flow_set: GithubFlowSet, config: Mapping, state: FlowState) -> list[str]:
        """The keys of the ready issues of `list`, in pick order."""
        return [t["key"] for t in self.list(flow_set=flow_set, config=config, state=state) if t["ready"]]

    def check_launch(self, number: int) -> None:
        """Reads the issue and raises when the flow must not launch it.

        That is a pull request, another repository, an untrusted author or feedback without the label `accepted`.
        """
        issue = self.issues.issue(number)
        reason = self._untrusted(issue) or self._unaccepted(issue)
        if reason:
            raise FlowError(f"{self.issues.key(issue)} is not launched: {reason}")

    def _entry(self, issue: Mapping, config: Mapping, state: FlowState) -> dict:
        reason, blocked_by = self._not_ready(issue, config, state), None
        if reason is None:
            blocking = self._blocking(issue, state)
            blocked_by = [self.issues.key(blocker) for blocker in blocking]
            if blocking:
                reason = f"blocked by {blocked_by[0]} ({self._status(blocking[0])[0] or 'open'})"
        return {
            "key": self.issues.key(issue),
            "number": issue["number"],
            "title": self.issues.title(issue),
            "url": issue.get("html_url"),
            "author": self._author(issue),
            "association": issue.get("author_association"),
            "state": issue.get("state"),
            "status": self._status(issue)[0],
            "labels": self.issues.label_names(issue),
            "assignees": self._assignees(issue),
            "blockedBy": blocked_by,
            "ready": reason is None,
            "reason": reason,
        }

    def _not_ready(self, issue: Mapping, config: Mapping, state: FlowState) -> str | None:
        """The first reason that applies; the blockers, which need a request each, are left to the caller."""
        key = self.issues.key(issue)
        if not self.issues.is_own(issue):
            return f"in another repository ({self.issues.repository(issue)})"
        if key in state.tickets:
            return f"in the flow ({state.tickets[key]['status']})"
        if issue.get("state") != "open":
            return "closed"
        return (
            self._untrusted(issue)
            or self._unaccepted(issue)
            or self._earlier_run(key, config)
            or self._not_startable(issue, config)
            or self._taken(issue)
        )

    def _untrusted(self, issue: Mapping) -> str | None:
        if self.issues.trusted(issue):
            return None
        association = issue.get("author_association") or "no association"
        return (
            f"opened by {self._author(issue) or 'unknown'} ({association}), who is not an owner, member or collaborator; "
            f"start it by hand with /ticket {self.issues.key(issue)}"
        )

    def _unaccepted(self, issue: Mapping) -> str | None:
        if not self.issues.awaits_acceptance(issue):
            return None
        return f"labelled {self.issues.FEEDBACK_LABEL} without the label {self.issues.ACCEPTED_LABEL}, which a maintainer adds after triage"

    def _earlier_run(self, key: str, config: Mapping) -> str | None:
        try:
            if self.project.find_run(key=key, config=config) is not None:
                return "has a run this flow did not launch"
        except LaunchError as error:
            return str(error)
        branches = self.project.ticket_branches(key=key)
        return f"has the branch {branches[0]} from an earlier run (delete the branch to make it pickable)" if branches else None

    def _not_startable(self, issue: Mapping, config: Mapping) -> str | None:
        """The status rule; an issue without a native status passes (a preview feature, not available everywhere)."""
        name, category = self._status(issue)
        if name is None:
            return None
        start_from = config["tracker"]["startFrom"]
        if start_from is None:
            startable = category in self.START_CATEGORIES and name.lower() not in self.NOT_STARTABLE
        else:
            startable = name.lower() in {status.lower() for status in start_from}
        return None if startable else f"status: {name}"

    def _taken(self, issue: Mapping) -> str | None:
        assignees = self._assignees(issue)
        if not assignees or self.issues.login().lower() in {login.lower() for login in assignees}:
            return None
        return f"assigned to {', '.join(assignees)}"

    def _blocking(self, issue: Mapping, state: FlowState) -> list[dict]:
        """The open blockers, without those this flow saw merged (GitHub may close them later)."""
        summary = issue.get("issue_dependencies_summary")
        if isinstance(summary, Mapping) and summary.get("total_blocked_by") == 0:
            return []
        return [
            blocker
            for blocker in self.issues.blockers(issue["number"])
            if blocker.get("state") != "closed" and state.tickets.get(self.issues.key(blocker), {}).get("status") != "merged"
        ]

    def _author(self, issue: Mapping) -> str | None:
        return (issue.get("user") or {}).get("login")

    def _assignees(self, issue: Mapping) -> list[str]:
        return [assignee.get("login") or "unknown" for assignee in issue.get("assignees") or []]

    def _status(self, issue: Mapping) -> tuple[str | None, str | None]:
        """Name and category of the native status; both None where GitHub has none."""
        status = issue.get("status") or {}
        return status.get("name"), status.get("category")
