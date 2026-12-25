"""What the six hygiene rules share."""

from collections.abc import Iterator

from gated_dev.hygiene.allow_list import AllowList
from gated_dev.hygiene.finding import Finding
from gated_dev.hygiene.scanned_text import ScannedText


class HygieneRule:
    """One kind of thing a text may hold only as far as the allow-list says; subclasses set `NAME` and `matches`."""

    NAME: str

    def __init__(self, allow: AllowList) -> None:
        self.allow = allow

    def matches(self, line: str) -> Iterator[str]:
        """The texts of one normalised line that are not allowed."""
        raise NotImplementedError

    def findings(self, text: str) -> list[Finding]:
        """What this rule finds in a text."""
        return [
            Finding(number, match, self.NAME)
            for number, line in ScannedText(text).lines()
            for match in self.matches(line)
        ]
