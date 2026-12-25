"""The rule for e-mail addresses."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.hygiene_rule import HygieneRule
from dg_testkit.hygiene.remote_finder import RemoteFinder


class EmailRule(HygieneRule):
    """An address that is not listed; the userinfo of a remote reference is not one."""

    NAME = "email"
    PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

    def matches(self, line: str) -> Iterator[str]:
        if "@" not in line:
            return
        authorities = [(start, end) for start, end, _ in RemoteFinder(line)]
        for match in self.PATTERN.finditer(line):
            if any(start <= match.start() < end for start, end in authorities):
                continue
            if not self.allow.allows_email(match.group(0)):
                yield match.group(0)
