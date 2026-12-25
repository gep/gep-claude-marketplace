"""The rule for providers that are excluded by name."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.allow_list import AllowList
from dg_testkit.hygiene.hygiene_rule import HygieneRule


class ProviderRule(HygieneRule):
    """An excluded name anywhere in a line, whatever its case; the words of a name may be joined or separated."""

    NAME = "provider"
    BETWEEN_WORDS = r"[\s_-]*"

    def __init__(self, allow: AllowList) -> None:
        super().__init__(allow)
        self.patterns = tuple(
            re.compile(self.BETWEEN_WORDS.join(map(re.escape, name.split())), re.IGNORECASE)
            for name in allow.providers
        )

    def matches(self, line: str) -> Iterator[str]:
        for pattern in self.patterns:
            for match in pattern.finditer(line):
                yield match.group(0)
