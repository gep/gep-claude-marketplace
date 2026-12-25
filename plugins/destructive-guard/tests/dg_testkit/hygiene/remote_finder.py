"""Finds the URLs and SSH remotes of a line."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.remote_reference import RemoteReference


class RemoteFinder:
    """The remote references of one line: with a scheme, as an SSH remote, or a GitHub address without a scheme."""

    MARKERS = ("://", "@", "github")
    PATTERN = re.compile(
        r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'`<>|\\]+"
        r"|(?<![\w.@/-])[\w.-]+@[\w.-]+:(?!//)[^\s\"'`<>|\\]+"
        r"|(?<![\w./@-])(?:[a-z-]+\.)?github(?:usercontent)?\.com/[^\s\"'`<>|\\]+",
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
        for match in self.PATTERN.finditer(self.line):
            reference = RemoteReference(match.group(0))
            yield match.start(), match.start() + reference.authority_end, reference
