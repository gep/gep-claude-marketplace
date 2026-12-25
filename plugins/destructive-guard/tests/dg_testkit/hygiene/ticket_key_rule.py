"""The rule for ticket keys."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.hygiene_rule import HygieneRule


class TicketKeyRule(HygieneRule):
    """Capital letters, a hyphen and a number, whose prefix is not listed."""

    NAME = "ticket-key"
    PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Z][0-9A-Z]*)-[0-9]+(?![0-9])")

    def matches(self, line: str) -> Iterator[str]:
        for match in self.PATTERN.finditer(line):
            if not self.allow.allows_key(match.group(1), match.group(0)):
                yield match.group(0)
