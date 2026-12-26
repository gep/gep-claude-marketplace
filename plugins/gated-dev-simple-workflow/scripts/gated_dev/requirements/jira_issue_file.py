"""One Jira issue, as the session of a ticket run hands it to the preflight seeding."""

import json
from pathlib import Path

from gated_dev.flow_error import FlowError
from gated_dev.requirements.issue_text import IssueText


class JiraIssueFile:
    """`path`, a JSON object with `summary` (a string that is not blank) and `description` (a string or null); further keys are ignored.

    Only the session can query Jira, so it writes both fields as its issue read returned them.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @property
    def text(self) -> str:
        """The source text of the issue, as the requirements pass reads it; raises `FlowError` naming what is wrong."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as error:
            raise FlowError(f"cannot read {self.path}: {error}") from error
        if not isinstance(data, dict):
            raise self._error("must be a JSON object")
        summary = data.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            raise self._error("summary must be a string that is not blank")
        if "description" not in data or not isinstance(data["description"], str | None):
            raise self._error("description must be a string or null")
        return IssueText(summary, data["description"]).text

    def _error(self, problem: str) -> FlowError:
        return FlowError(f"{self.path} {problem}")
