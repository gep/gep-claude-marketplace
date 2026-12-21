"""The guidance rules a stage file says it applied."""

import re

from gated_dev.ticket_key import TicketKey


class AppliedGuidance:
    """The ids of the rules of one role listed under `## Guidance applied` in the text of a stage file."""

    HEADING = "## Guidance applied"

    def __init__(self, text: str, role: str) -> None:
        self.text = text
        self.role = role

    def ids(self) -> list[str]:
        """Every `G-<role>-<n>` in the lines from each `## Guidance applied` heading to the next `## ` heading.

        Unique and in natural order (`G-dev-2` before `G-dev-10`); ids of other roles and ids under other headings are
        not collected; a file that has no such section gives `[]`.
        """
        pattern = re.compile(rf"\bG-{re.escape(self.role)}-\d+\b")
        found: set[str] = set()
        inside = False
        for line in self.text.splitlines():
            if line.startswith("## "):
                inside = line.strip() == self.HEADING
            elif inside:
                found.update(pattern.findall(line))
        return sorted(found, key=lambda rule: TicketKey(rule).sort_key())
