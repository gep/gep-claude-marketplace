"""A text of the requirements pass, written by an agent or typed by the developer."""

import unicodedata


class RequirementsText:
    """`raw`, any string, made safe to store and to show.

    Space characters other than a newline and a tab become a space; control characters, format characters (zero-width ones
    included) and lone surrogates are removed. A name that `flow.preflight.checks` accepts stays as it is, apart from spaces
    at its ends.
    """

    REMOVED = frozenset(("Cc", "Cf", "Cs"))
    """Unicode categories: control, format, surrogate."""
    UNSEEN = frozenset("\u034f\u115f\u1160\u2800\u3164\uffa0")
    """Characters of other categories that show nothing; the variation selectors are in `_is_unseen`."""

    def __init__(self, raw: str) -> None:
        self.raw = raw

    @property
    def clean(self) -> str:
        """The text with its line breaks and tabs, without spaces at the ends; empty when nothing in it can be seen."""
        chars = [self._char(char) for char in self.raw.replace("\r\n", "\n")]
        text = "".join(chars).strip()
        return "" if all(self._is_unseen(char) for char in text) else text

    @property
    def line(self) -> str:
        """`clean` as a single line: a line break becomes a space."""
        return self.clean.replace("\n", " ")

    def _char(self, char: str) -> str:
        if char in "\n\t":
            return char
        if char.isspace():
            return " "
        return "" if unicodedata.category(char) in self.REMOVED else char

    def _is_unseen(self, char: str) -> bool:
        return char.isspace() or char in self.UNSEEN or "\ufe00" <= char <= "\ufe0f" or "\U000e0100" <= char <= "\U000e01ef"
