"""A committed review.md: finding counts per section and the verdict."""

import re


class ReviewFile:
    """The text of one review.md round, as the reviewer agent writes it (sections Critical, Important, Minor, last line VERDICT)."""

    SECTIONS = (("## Critical", "critical"), ("## Important", "important"), ("## Minor", "minor"))
    VERDICT = re.compile(r"VERDICT:\s*(PASS|CHANGES_REQUIRED)\s*")

    def __init__(self, text: str) -> None:
        self.text = text

    def counts(self) -> dict[str, int]:
        """The `- ` lines under each section up to the next `## ` heading; "None" and a missing section count 0."""
        sections = dict(self.SECTIONS)
        counts = dict.fromkeys(sections.values(), 0)
        current = None
        for line in self.text.splitlines():
            if line.startswith("## "):
                current = sections.get(line.strip())
            elif current is not None and line.startswith("- ") and not self._is_none(line[2:]):
                counts[current] += 1
        return counts

    @property
    def verdict(self) -> str | None:
        """`PASS` or `CHANGES_REQUIRED` from the last non-empty line, otherwise None."""
        lines = [line for line in self.text.splitlines() if line.strip()]
        match = self.VERDICT.fullmatch(lines[-1].strip()) if lines else None
        return match.group(1) if match else None

    def _is_none(self, item: str) -> bool:
        return item.strip().rstrip(".").lower() == "none"
