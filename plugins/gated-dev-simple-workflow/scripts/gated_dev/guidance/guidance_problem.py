"""One problem found in a guidance file."""

import json


class GuidanceProblem:
    """A format problem: the repo-relative file, the reason and, where it applies, the line."""

    def __init__(self, file: str, reason: str, line: int | None = None) -> None:
        self.file = file
        self.reason = reason
        self.line = line

    def json(self) -> str:
        """One line of JSON, as `guidance.py check` prints it."""
        return json.dumps({"file": self.file, "line": self.line, "reason": self.reason}, ensure_ascii=False)
