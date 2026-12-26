"""The tickets of a Jira flow, as the driver session hands them to the flow CLI."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.flow_error import FlowError
from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.requirements.issue_text import IssueText
from gated_dev.requirements.requirements_ticket import RequirementsTicket


class JiraTicketsFile:
    """`path`, a JSON list with one `{key, summary, description (string or null), eligible, done, blockedBy}` per ticket.

    `eligible`, `done` and `blockedBy` (the unfinished blockers) are the driver's own finding: only its session can query Jira.
    """

    FIELDS: ClassVar[dict[str, tuple[type, ...]]] = {
        "summary": (str,),
        "description": (str, type(None)),
        "eligible": (bool,),
        "done": (bool,),
        "blockedBy": (list,),
    }

    def __init__(self, path: str | Path, config: Mapping[str, Any]) -> None:
        self.path = Path(path)
        self.config = config

    def tickets(self) -> list[RequirementsTicket]:
        """The tickets in the order of the file; raises `FlowError` on a file that cannot be read or has another shape."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as error:
            raise FlowError(f"cannot read {self.path}: {error}") from error
        if not isinstance(data, list):
            raise self._error("must be a JSON list")
        tickets = [self._ticket(entry, f"entry {number}") for number, entry in enumerate(data, 1)]
        keys = [ticket.key for ticket in tickets]
        for key in keys:
            if keys.count(key) > 1:
                raise self._error(f"has {key} twice")
        return tickets

    def _ticket(self, entry: Any, where: str) -> RequirementsTicket:
        if not isinstance(entry, dict):
            raise self._error(f"{where} must be an object")
        try:
            TicketProject.check_key(entry.get("key"), self.config)
        except LaunchError as error:
            raise self._error(f"{where}: {error}") from error
        key = entry["key"]
        for field, types in self.FIELDS.items():
            if field not in entry or not isinstance(entry[field], types):
                names = " or ".join({str: "a string", bool: "true or false", list: "a list"}.get(kind, "null") for kind in types)
                raise self._error(f"{key}: {field} must be {names}")
        # A blocker may be in another project, so keyPattern does not apply to it.
        if not all(LaunchNaming.is_safe_key(blocker) for blocker in entry["blockedBy"]):
            raise self._error(f"{key}: blockedBy must hold ticket keys")
        if entry["eligible"] and entry["done"]:
            raise self._error(f"{key} cannot be both eligible and done")
        text = IssueText(entry["summary"], entry["description"]).text
        return RequirementsTicket(key=key, title=entry["summary"], text=text, blocked_by=list(entry["blockedBy"]), eligible=entry["eligible"], done=entry["done"])

    def _error(self, problem: str) -> FlowError:
        return FlowError(f"{self.path} {problem}")
