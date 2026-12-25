"""One ticket of a flow, as the requirements pass sees it."""

from typing import NamedTuple

from gated_dev.requirements.ticket_text import TicketText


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
        return TicketText(self.text).hash
