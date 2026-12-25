"""The source text of a ticket, as the requirements pass reads it."""

import hashlib


class TicketText:
    """`text`, the one thing a stored result and its answers are matched by."""

    def __init__(self, text: str) -> None:
        self.text = text

    @property
    def hash(self) -> str:
        """SHA-256 of `text`, without regard to line ends, trailing spaces and tabs, and blank lines at the ends."""
        lines = [line.rstrip(" \t") for line in self.text.replace("\r\n", "\n").split("\n")]
        return hashlib.sha256("\n".join(lines).strip("\n").encode("utf-8", "surrogatepass")).hexdigest()
