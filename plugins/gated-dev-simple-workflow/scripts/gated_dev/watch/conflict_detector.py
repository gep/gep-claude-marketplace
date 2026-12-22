"""Whether a PR has a merge conflict the ticket session has not handled yet."""

from collections.abc import Mapping


class ConflictDetector:
    """The conflict of the normalized PR `pr` against the record in `state` (`state.json`)."""

    CONFLICTING = "CONFLICTING"

    def __init__(self, pr: Mapping, state: Mapping) -> None:
        self.pr = pr
        self.state = state

    def conflicting(self) -> bool:
        """True only when GitHub says `CONFLICTING`; `UNKNOWN` (not computed yet) or a missing value is not a conflict."""
        return self.pr.get("mergeable") == self.CONFLICTING

    def is_new(self, base_head: str) -> bool:
        """False when the session already handled a conflict at `base_head`; a missing or malformed record handled nothing."""
        record = self.state.get("prConflicts")
        return not isinstance(record, Mapping) or record.get("handledBaseHead") != base_head
