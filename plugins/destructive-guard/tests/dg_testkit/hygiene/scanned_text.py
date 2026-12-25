"""A text as the hygiene rules read it."""

import re
from collections.abc import Iterator


class ScannedText:
    """The numbered lines of a text, normalised so that what is not seen cannot hide a match."""

    INVISIBLE = re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
    HYPHENS = str.maketrans("\u2010\u2011", "--")
    ESCAPED_SLASH = "\\/"

    def __init__(self, text: str) -> None:
        self.text = text

    def lines(self) -> Iterator[tuple[int, str]]:
        """Each line with its number from 1, split on newlines only, so numbers agree with editors."""
        for number, line in enumerate(self.text.split("\n"), start=1):
            visible = self.INVISIBLE.sub("", line).translate(self.HYPHENS)
            yield number, visible.replace(self.ESCAPED_SLASH, "/")
