"""One `## <name>` section of a Markdown report."""

from gated_dev.maint.protected_text import ProtectedText


class ReportSection:
    """The section `## <name>` of `text`; line numbers are 1-based and count the lines of the whole report.

    The heading is a line outside fenced code blocks that is exactly `## <name>` but for trailing white space. The section
    ends before the next heading of level 1 or 2 outside a fence, or at the end of the text. Only the first such heading
    starts the section.
    """

    def __init__(self, text: str, name: str) -> None:
        self.text = text
        self.name = name

    def heading(self) -> int | None:
        """The line number of the heading, None without it."""
        headings = self._headings()
        return headings[0] if headings else None

    def lines(self) -> list[tuple[int, str, bool]] | None:
        """`(number, line without its line break, fenced)` of each line after the heading; None without the heading."""
        first = self.heading()
        if first is None:
            return None
        body: list[tuple[int, str, bool]] = []
        for number, line, fenced in self._all()[first:]:
            if not fenced and self._ends(line):
                break
            body.append((number, line, fenced))
        return body

    def repeated(self) -> list[int]:
        """The line numbers of the headings of this name after the first."""
        return self._headings()[1:]

    def _headings(self) -> list[int]:
        heading = f"## {self.name}"
        return [number for number, line, fenced in self._all() if not fenced and line.rstrip() == heading]

    def _all(self) -> list[tuple[int, str, bool]]:
        protected = ProtectedText(self.text)
        pairs = zip(protected.LINES.findall(self.text), protected.fenced(), strict=True)
        return [(number, line.rstrip("\r\n"), fenced) for number, (line, fenced) in enumerate(pairs, 1)]

    def _ends(self, line: str) -> bool:
        match = ProtectedText.HEADING.match(line)
        return match is not None and len(match[1]) <= 2
