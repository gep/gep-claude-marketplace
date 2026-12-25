"""One thing the hygiene check found."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    """A text on a line that a rule does not allow."""

    line: int
    text: str
    rule: str

    def located(self, file: str) -> str:
        """The finding in `file`, on one line."""
        return f"{file}:{self.line}: {self.text} [{self.rule}]"
