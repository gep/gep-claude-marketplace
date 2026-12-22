"""The committed file that carries the proposals."""

import json
from collections.abc import Sequence

from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.proposal_key import ProposalKey


class ProposalsFile:
    """The text of `<workflowDir>/config-proposals.json`: `{"version": 1, "proposals": [...]}`."""

    NAME = "config-proposals.json"
    VERSION = 1
    FIELDS = ("version", "proposals")

    def __init__(self, text: str) -> None:
        self.text = text

    def problem(self) -> str | None:
        """Why the file as a whole cannot be read, or None."""
        try:
            document = json.loads(self.text)
        except (ValueError, RecursionError) as error:
            return f"not valid JSON ({error})"
        if not isinstance(document, dict):
            return "not a JSON object"
        unknown = [json.dumps(name) for name in document if name not in self.FIELDS]
        if unknown:
            return f"unknown top-level key: {', '.join(unknown)}"
        version = document.get("version")
        if type(version) is not int or version != self.VERSION:
            return f"version must be {self.VERSION}"
        if not isinstance(document.get("proposals"), list):
            return "proposals must be a list"
        return None

    def entries(self) -> list[ConfigProposal]:
        """The proposals in file order; none when the file has a problem."""
        if self.problem():
            return []
        return [ConfigProposal(raw, position) for position, raw in enumerate(json.loads(self.text)["proposals"], 1)]

    def superseded(self, entries: Sequence[ConfigProposal]) -> list[ConfigProposal]:
        """The entries a later one of `entries` replaces: the same scalar key, or the same `id` of a list proposal."""
        seen: set[str] = set()
        replaced: list[ConfigProposal] = []
        for entry in reversed(entries):
            key = ProposalKey(entry.key)
            # Without an allowed key, or without anything it adds, an entry has nothing to compare.
            if key.problem() or (key.is_list and not entry.change):
                continue
            mark = entry.id if key.is_list else entry.key
            if mark in seen:
                replaced.append(entry)
            seen.add(mark)
        return replaced[::-1]
