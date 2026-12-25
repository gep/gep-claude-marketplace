"""The rule for names of MCP servers."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.hygiene_rule import HygieneRule


class McpServerRule(HygieneRule):
    """A tool or permission name of an MCP server that is not listed."""

    NAME = "mcp-server"
    PATTERN = re.compile(r"mcp__([A-Za-z0-9-](?:_?[A-Za-z0-9-])*)", re.IGNORECASE)

    def matches(self, line: str) -> Iterator[str]:
        for match in self.PATTERN.finditer(line):
            if not self.allow.allows_server(match.group(1)):
                yield match.group(0)
