"""Candidates of a file-based flow (no `tracker`): the ticket files of `<ticketsDir>` in the main checkout, and those
that are only on `origin/<base>` as last fetched. The copy of the main checkout wins.

A flow named `all` takes every ticket; any other flow takes the tickets whose front matter has
`parent: <PARENT>`. The order is `rank:` (lowest first; unranked last), then the key in natural
order. Front matter `status: done` drops a ticket; `blockedBy:` names tickets that must be done first.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from gated_dev.flow.flow_state import FlowState
from gated_dev.launch.origin_tickets import OriginTickets
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.ticket_file import TicketFile
from gated_dev.ticket_key import TicketKey


class FileCandidates:
    """Lists, orders and filters the ticket files of a file-based flow. Writes nothing."""

    ALL = "all"
    """The flow name that takes every ticket of `ticketsDir`."""
    DONE = frozenset(("done", "closed", "merged"))

    def __init__(self, project: TicketProject, *, auto_merged: Callable[[str], bool], origin: OriginTickets | None = None) -> None:
        self.project = project
        self.auto_merged = auto_merged
        self.origin = origin

    def _read(self, key: str, file: Path | None) -> dict:
        """The ticket of `key`, from `file` of the main checkout or, without one, from `origin/<base>`."""
        if file is not None:
            text = file.read_text(encoding="utf-8")
        else:
            text = self.origin.read(key)
            if text is None:
                raise OSError(f"cannot read {self.origin.location(key)}")
        ticket = TicketFile(text)
        status = ticket.text_value("status")
        return {
            "key": key,
            "title": ticket.title,
            "parent": ticket.text_value("parent"),
            "rank": ticket.number("rank"),
            "status": status.lower() if status else None,
            "blockedBy": ticket.keys("blockedBy"),
            **self._places(key, file),
        }

    def _places(self, key: str, file: Path | None) -> dict:
        """`file` in the main checkout; `originFile` only for a ticket that is not there."""
        if file is not None:
            return {"file": str(file), "originFile": None}
        return {"file": None, "originFile": self.origin.location(key)}

    def _blocker_done(self, key: str, tickets: Mapping[str, dict], state: FlowState) -> tuple[bool, str]:
        """Done: merged in this flow, `status: done` in its ticket file, or auto-merged to `origin`."""
        if state.tickets.get(key, {}).get("status") == "merged":
            return True, "merged"
        ticket = tickets.get(key)
        if ticket and ticket["status"] in self.DONE:
            return True, "done"
        try:
            if self.auto_merged(key):
                return True, "merged"
        except RuntimeError:
            pass
        if ticket is None:
            return False, "no ticket file"
        if key in state.tickets:
            return False, state.tickets[key]["status"]
        return False, "not done"

    def list(self, *, parent: str, config: Mapping, state: FlowState) -> list[dict]:
        """Every ticket of the flow, in pick order, each with `ready` and the `reason` it is not ready."""
        tickets: dict[str, dict] = {}
        local = set(self.project.list_ticket_keys(config=config))
        remote = set(self.origin.keys()) if self.origin else set()
        for key in sorted(local | remote):
            file = Path(self.project.root) / config["ticketsDir"] / key / "ticket.md" if key in local else None
            try:
                tickets[key] = self._read(key, file)
            except (OSError, ValueError) as error:
                places = {**self._places(key, file), "file": None}
                tickets[key] = {"key": key, "title": None, "parent": None, "rank": None, "status": None, "blockedBy": [], **places, "error": str(error)}
        members = [t for t in tickets.values() if t["key"] != parent and (parent == self.ALL or t["parent"] == parent)]
        members.sort(key=lambda t: (t["rank"] is None, t["rank"] or 0, TicketKey(t["key"]).sort_key()))
        result = []
        for ticket in members:
            reason = self._not_ready(ticket, tickets, state, config)
            entry = {k: v for k, v in ticket.items() if k != "error"}
            result.append({**entry, "ready": reason is None, "reason": reason})
        return result

    def ready_keys(self, *, parent: str, config: Mapping, state: FlowState) -> list[str]:
        """The keys of the ready tickets of `list`, in pick order."""
        return [t["key"] for t in self.list(parent=parent, config=config, state=state) if t["ready"]]

    def _not_ready(self, ticket: Mapping, tickets: Mapping[str, dict], state: FlowState, config: Mapping) -> str | None:
        key = ticket["key"]
        if ticket.get("error"):
            return f"unreadable: {ticket['error']}"
        if not ticket["title"]:
            return 'ticket.md has no "# " title'
        if ticket["status"] in self.DONE:
            return f"status: {ticket['status']}"
        if key in state.tickets:
            return f"in the flow ({state.tickets[key]['status']})"
        try:
            if self.project.find_run(key=key, config=config) is not None:
                return "has a run this flow did not launch"
        except LaunchError as error:
            return str(error)
        branches = self.project.ticket_branches(key=key)
        if branches:
            return f"has the branch {branches[0]} from an earlier run (set status: done, or delete the branch)"
        for blocker in ticket["blockedBy"]:
            done, why = self._blocker_done(blocker, tickets, state)
            if not done:
                return f"blocked by {blocker} ({why})"
        return None
