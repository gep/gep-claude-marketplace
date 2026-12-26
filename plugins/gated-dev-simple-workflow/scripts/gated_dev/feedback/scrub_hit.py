"""One reason not to send a note."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ScrubHit:
    """The name or finding `text` of `category`, seen in the part `field` of a note."""

    category: str
    text: str
    field: str
