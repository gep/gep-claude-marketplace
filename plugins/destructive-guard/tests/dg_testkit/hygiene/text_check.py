"""All hygiene rules over one text."""

from dg_testkit.hygiene.allow_list import AllowList
from dg_testkit.hygiene.email_rule import EmailRule
from dg_testkit.hygiene.finding import Finding
from dg_testkit.hygiene.local_path_rule import LocalPathRule
from dg_testkit.hygiene.mcp_server_rule import McpServerRule
from dg_testkit.hygiene.provider_rule import ProviderRule
from dg_testkit.hygiene.scanned_text import ScannedText
from dg_testkit.hygiene.ticket_key_rule import TicketKeyRule
from dg_testkit.hygiene.url_rule import UrlRule


class TextCheck:
    """Runs the six rules on a text.

    Not read, and so passed without a finding: file names; binary files; lower-case ticket keys (branch names);
    hosts without a scheme other than GitHub's; `//host` references; addresses without a top-level domain; paths
    under roots that are not listed; Windows network shares; bare product names; text that another encoding hides
    (percent or character escapes).
    """

    RULES = (TicketKeyRule, UrlRule, EmailRule, LocalPathRule, McpServerRule, ProviderRule)

    def __init__(self, allow: AllowList) -> None:
        self.rules = tuple(rule(allow) for rule in self.RULES)

    def findings(self, text: str) -> list[Finding]:
        """What the rules find, ordered by line and then by the order of the rules."""
        return [
            Finding(number, match, rule.NAME)
            for number, line in ScannedText(text).lines()
            for rule in self.rules
            for match in rule.matches(line)
        ]
