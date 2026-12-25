"""Whether a note holds anything that must not leave the project."""

import re
import unicodedata

from gated_dev.feedback.project_keys import ProjectKeys
from gated_dev.feedback.scrub_entry import ScrubEntry
from gated_dev.feedback.scrub_hit import ScrubHit
from gated_dev.hygiene.text_check import TextCheck


class TextScrub:
    """Looks for the names `entries`, the ticket keys `keys` and the findings of the hygiene rules `check`.

    Not read, and so passed without a hit: a name joined to other letters (`billingService`), a one-word name written as
    several words, a name with another character between its words (`acme.shop` for `acme-shop`) or without the `-` or `_`
    at its edge, split by markup inside the word, or spelled in look-alike letters or character escapes; a first name
    alone; a relative path without a top-level directory name; an `@mention`. The person who reads the text before it is
    sent is the last check.
    """

    USER_INFORMATION = re.compile(r"(?<=://)[^/\s]*@")

    def __init__(self, entries: list[ScrubEntry], keys: ProjectKeys, check: TextCheck) -> None:
        self.entries = entries
        self.keys = keys
        self.check = check

    def hits(self, parts: list[tuple[str, str]]) -> list[ScrubHit]:
        """The hits in the `(field, text)` parts of a note, in their order; one per category, text and field."""
        return list(dict.fromkeys(ScrubHit(category, name, field) for field, text in parts for category, name in self._found(text)))

    def _found(self, text: str) -> list[tuple[str, str]]:
        """`(category, text)` of everything in one part; a hygiene finding has the name of its rule as the category.

        The rules also read the text with compatibility characters, such as full-width letters, replaced.
        """
        spellings = dict.fromkeys((text, unicodedata.normalize("NFKC", text)))
        return [
            *((entry.category, entry.text) for entry in self.entries if entry.matches(text)),
            *((self.keys.CATEGORY, key) for key in self.keys.matches(text)),
            *(
                (finding.rule, self.USER_INFORMATION.sub("", finding.text))
                for spelling in spellings
                for finding in self.check.findings(spelling)
            ),
        ]
