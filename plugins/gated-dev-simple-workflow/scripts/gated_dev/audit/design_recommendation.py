"""The concept the designer recommended, read from design.md."""

import re


class DesignRecommendation:
    """The text of one design.md."""

    HEADING = "## Recommendation"
    CONCEPT = re.compile(r"Concept\s+([A-Za-z])\b")

    def __init__(self, text: str) -> None:
        self.text = text

    @property
    def concept(self) -> str | None:
        """The letter of `Concept <letter>` in the first non-empty line under `## Recommendation`, upper case, else None."""
        lines = iter(self.text.splitlines())
        for line in lines:
            if line.strip() == self.HEADING:
                break
        first = next((line for line in lines if line.strip()), "")
        match = self.CONCEPT.match(first.replace("*", "").replace("`", "").strip())
        return match.group(1).upper() if match else None
