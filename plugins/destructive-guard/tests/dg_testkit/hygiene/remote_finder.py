"""Finds the URLs and SSH remotes of a line."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.remote_reference import RemoteReference


class RemoteFinder:
    """The remote references of one line: with a scheme, as an SSH remote, or a GitHub address without a scheme."""

    MARKERS = ("://", "@", "github")
    SCHEME = r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://"
    # A reference runs on up to a Markdown link target or a further URL joined to it.
    REST = rf"(?:(?!\]\(|{SCHEME})[^\s\"'`<>|\\])+"
    PATTERN = re.compile(
        rf"{SCHEME}{REST}"
        rf"|(?<![\w.@/-])[\w.-]+@[\w.-]+:(?!//){REST}"
        rf"|(?<![\w./@-])(?:[a-z-]+\.)?github(?:usercontent)?\.com/{REST}",
        re.IGNORECASE,
    )

    def __init__(self, line: str) -> None:
        self.line = line

    def __iter__(self) -> Iterator[tuple[int, int, RemoteReference]]:
        """Each reference with the positions in the line where it starts and where its authority ends."""
        lowered = self.line.lower()
        # A line without a marker holds no reference, and the pattern is slow on long lines.
        if not any(marker in lowered for marker in self.MARKERS):
            return
        position = 0
        while match := self.PATTERN.search(self.line, position):
            reference = RemoteReference(match.group(0))
            # The next search starts here, not at the end of the match: a path or query can hold a further one.
            position = match.start() + reference.authority_end
            yield match.start(), position, reference
