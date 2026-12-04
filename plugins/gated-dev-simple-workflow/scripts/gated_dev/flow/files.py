"""Candidates of a file-based flow (no `tracker`): the ticket files of `<ticketsDir>` in the main checkout.

A flow named `all` takes every ticket; any other flow takes the tickets whose front matter has
`parent: <PARENT>`. The order is `rank:` (lowest first; unranked last), then the key in natural
order. Front matter `status: done` drops a ticket; `blockedBy:` names tickets that must be done first.
"""

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from gated_dev.errors import LaunchError
from gated_dev.flow.state import FlowState
from gated_dev.launch.ticket_project import TicketProject


class FileCandidates:
    """Lists, orders and filters the ticket files of a file-based flow. Writes nothing."""

    ALL = "all"
    """The flow name that takes every ticket of `ticketsDir`."""
    DONE = frozenset(("done", "closed", "merged"))
    _FRONT_MATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
    _TITLE = re.compile(r"^# +(.+?)\s*$", re.MULTILINE)

    @classmethod
    def front_matter(cls, text: str) -> dict[str, Any]:
        """The simple YAML front matter of a ticket: `key: value`, `key: [a, b]` and `key:` with `- item` lines."""
        match = cls._FRONT_MATTER.match(text)
        if not match:
            return {}
        result: dict[str, Any] = {}
        current: str | None = None
        for line in match[1].splitlines():
            item = re.match(r"^\s+-\s*(.*?)\s*$", line)
            if item and current is not None:
                result.setdefault(current, [])
                if isinstance(result[current], list):
                    result[current].append(cls._unquote(item[1]))
                continue
            pair = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*?)\s*$", line)
            if not pair:
                current = None
                continue
            current, value = pair[1], pair[2]
            if value.startswith("[") and value.endswith("]"):
                result[current] = [cls._unquote(v) for v in value[1:-1].split(",") if v.strip()]
            elif value:
                result[current] = cls._unquote(value)
        return result

    @staticmethod
    def _unquote(value: str) -> str:
        value = value.strip()
        return re.sub(r"""^(["'])(.*)\1$""", r"\2", value)

    @staticmethod
    def _keys(value: Any) -> list[str]:
        """`blockedBy` as a list: a YAML list, or one string with keys separated by commas or spaces."""
        if isinstance(value, list):
            return [v for v in value if v]
        if isinstance(value, str):
            return [v for v in re.split(r"[,\s]+", value) if v]
        return []

    @staticmethod
    def _natural(key: str) -> list:
        return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", key) if part]

    def __init__(self, project: TicketProject, *, auto_merged: Callable[[str], bool]) -> None:
        self.project = project
        self.auto_merged = auto_merged

    def _read(self, key: str, config: Mapping) -> dict:
        file = Path(self.project.root) / config["ticketsDir"] / key / "ticket.md"
        text = file.read_text(encoding="utf-8")
        meta = self.front_matter(text)
        body = text[self._FRONT_MATTER.match(text).end() :] if self._FRONT_MATTER.match(text) else text
        title = self._TITLE.search(body)
        rank = meta.get("rank")
        try:
            rank = float(rank) if rank is not None else None
        except (TypeError, ValueError):
            rank = None
        status = meta.get("status")
        return {
            "key": key,
            "title": title[1] if title else None,
            "parent": meta.get("parent") if isinstance(meta.get("parent"), str) else None,
            "rank": int(rank) if rank is not None and rank == int(rank) else rank,
            "status": status.lower() if isinstance(status, str) else None,
            "blockedBy": self._keys(meta.get("blockedBy")),
            "file": str(file),
        }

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
        for key in self.project.list_ticket_keys(config=config):
            try:
                tickets[key] = self._read(key, config)
            except OSError as error:
                tickets[key] = {"key": key, "title": None, "parent": None, "rank": None, "status": None, "blockedBy": [], "file": None, "error": str(error)}
        members = [t for t in tickets.values() if t["key"] != parent and (parent == self.ALL or t["parent"] == parent)]
        members.sort(key=lambda t: (t["rank"] is None, t["rank"] if t["rank"] is not None else 0, self._natural(t["key"])))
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
