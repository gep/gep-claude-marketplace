"""All hygiene rules over one text."""

from gated_dev.hygiene.allow_list import AllowList
from gated_dev.hygiene.email_rule import EmailRule
from gated_dev.hygiene.finding import Finding
from gated_dev.hygiene.local_path_rule import LocalPathRule
from gated_dev.hygiene.mcp_server_rule import McpServerRule
from gated_dev.hygiene.provider_rule import ProviderRule
from gated_dev.hygiene.scanned_text import ScannedText
from gated_dev.hygiene.ticket_key_rule import TicketKeyRule
from gated_dev.hygiene.url_rule import UrlRule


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
