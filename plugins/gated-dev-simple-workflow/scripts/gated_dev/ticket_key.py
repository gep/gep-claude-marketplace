"""Natural order of ticket keys; shared by the launcher and the flow."""

import re


class TicketKey:
    """A ticket key with its natural sort order (`T-2` before `T-10`)."""

    def __init__(self, key: str) -> None:
        self.key = key

    def sort_key(self) -> list[tuple[int, int, str]]:
        return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", self.key) if part]
