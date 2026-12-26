"""One ticket of a flow, as the requirements pass sees it."""

import hashlib
from typing import NamedTuple


class RequirementsTicket(NamedTuple):
    """`text` is what an agent may read of the ticket, empty when there is nothing to read.

    `blocked_by` holds the unfinished blockers the ticket itself declares (front matter, native relation, link), not the
    accepted dependencies. `eligible`: ready, or not ready only because of an unfinished blocker.
    """

    key: str
    title: str
    text: str
    blocked_by: list[str]
    eligible: bool
    done: bool

    @property
    def hash(self) -> str:
        """SHA-256 of `text`, without regard to line ends, trailing spaces and tabs, and blank lines at the ends."""
        lines = [line.rstrip(" \t") for line in self.text.replace("\r\n", "\n").split("\n")]
        return hashlib.sha256("\n".join(lines).strip("\n").encode("utf-8", "surrogatepass")).hexdigest()
