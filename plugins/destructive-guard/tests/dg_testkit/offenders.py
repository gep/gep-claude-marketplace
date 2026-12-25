"""Texts the hygiene check must report.

The check scans this file too, so each one is assembled at run time.
"""

from dg_testkit.hygiene.allow_list import AllowList


class Offenders:
    """Invented names that no list holds; each is exactly the text a finding names."""

    def __init__(self, allow: AllowList) -> None:
        self.allow = allow

    def by_rule(self) -> dict[str, str]:
        """One offender for each rule, in the order of the rules."""
        return {
            "ticket-key": "ZETA" + "-12",
            "url": "https://" + "zeta.dev/x",
            "email": "bob" + "@" + "zeta.dev",
            "local-path": "/Users/" + "zeta/notes",
            "mcp-server": "mcp__" + "zeta",
            "provider": self.allow.providers[0],
        }

    def unlisted(self) -> dict[str, str]:
        """A new name of each kind a reviewed change would have to add to a list."""
        by_rule = self.by_rule()
        github = "https://github.com/"
        return {
            "prefix": by_rule["ticket-key"],
            "host": by_rule["url"],
            "owner": github + "zeta/web",
            "repository": github + "gep/zeta",
            "server": by_rule["mcp-server"],
        }
