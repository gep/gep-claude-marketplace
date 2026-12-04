"""Candidates of a file-based flow (no `tracker`): the ticket files of `<ticketsDir>` in the main checkout.

A flow named `all` takes every ticket; any other flow takes the tickets whose front matter has
`parent: <PARENT>`. The order is `rank:` (lowest first; unranked last), then the key in natural
order. Front matter `status: done` drops a ticket; `blockedBy:` names tickets that must be done first.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from gated_dev import ticket_file
from gated_dev.errors import LaunchError
from gated_dev.flow.state import FlowState
from gated_dev.launch.ticket_project import TicketProject

ALL = "all"
"""The flow name that takes every ticket of `ticketsDir`."""
DONE = frozenset(("done", "closed", "merged"))


def _rank(value: object) -> int | float | None:
    try:
        rank = float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
    return int(rank) if rank is not None and rank == int(rank) else rank


class FileCandidates:
    """Lists, orders and filters the ticket files of a file-based flow. Writes nothing."""

    def __init__(self, project: TicketProject, *, auto_merged: Callable[[str], bool]) -> None:
        self.project = project
        self.auto_merged = auto_merged

    def _read(self, key: str, config: Mapping) -> dict:
        file = Path(self.project.root) / config["ticketsDir"] / key / "ticket.md"
        meta, body = ticket_file.split(file.read_text(encoding="utf-8"))
        status, parent = meta.get("status"), meta.get("parent")
        return {
            "key": key,
            "title": ticket_file.title(body),
            "parent": parent if isinstance(parent, str) else None,
            "rank": _rank(meta.get("rank")),
            "status": status.lower() if isinstance(status, str) else None,
            "blockedBy": ticket_file.key_list(meta.get("blockedBy")),
            "file": str(file),
        }

    def _blocker_done(self, key: str, tickets: Mapping[str, dict], state: FlowState) -> tuple[bool, str]:
        """Done: merged in this flow, `status: done` in its ticket file, or auto-merged to `origin`."""
        if state.tickets.get(key, {}).get("status") == "merged":
            return True, "merged"
        ticket = tickets.get(key)
        if ticket and ticket["status"] in DONE:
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
        for key in self.project.list_ticket_keys(config=config):
            try:
                tickets[key] = self._read(key, config)
            except OSError as error:
                tickets[key] = {"key": key, "title": None, "parent": None, "rank": None, "status": None, "blockedBy": [], "file": None, "error": str(error)}
        members = [t for t in tickets.values() if t["key"] != parent and (parent == ALL or t["parent"] == parent)]
        members.sort(key=lambda t: (t["rank"] is None, t["rank"] or 0, ticket_file.natural_order(t["key"])))
        result = []
        for ticket in members:
            reason = self._not_ready(ticket, tickets, state, config)
            entry = {k: v for k, v in ticket.items() if k != "error"}
            result.append({**entry, "ready": reason is None, "reason": reason})
        return result

    def _not_ready(self, ticket: Mapping, tickets: Mapping[str, dict], state: FlowState, config: Mapping) -> str | None:
        key = ticket["key"]
        if ticket.get("error"):
            return f"unreadable: {ticket['error']}"
        if not ticket["title"]:
            return 'ticket.md has no "# " title'
        if ticket["status"] in DONE:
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
