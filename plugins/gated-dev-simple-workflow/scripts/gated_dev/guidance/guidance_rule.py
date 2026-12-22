"""One rule of a guidance file."""

import re


class GuidanceRule:
    """A rule list item of `<workflowDir>/guidance/<role>.md`: its id, line, tier section and text.

    `text` is the rule's lines joined with single spaces, without the leading `- `.
    """

    ORIGIN = re.compile(r"\(([^()]*)\)$")
    RETRO = re.compile(r"^retro-([1-9]\d*): (.+)$")
    EVIDENCE = r"(?:#[1-9]\d*|[^\s(),#][^\s(),]*)"
    BOOTSTRAP = re.compile(rf"^bootstrap: ({EVIDENCE}(?:, {EVIDENCE})*)$")
    ID_PREFIX = re.compile(r"^\*\*G-[a-z]+-\d+\*\*\s*")

    def __init__(self, id: str, line: int, section: str | None, text: str) -> None:
        self.id = id
        self.line = line
        self.section = section
        self.text = text

    @property
    def origin(self) -> str | None:
        """The text inside the final parentheses, or None."""
        match = self.ORIGIN.search(self.text)
        return match[1] if match else None

    @property
    def manual(self) -> bool:
        return self.origin == "manual"

    @property
    def retro(self) -> int | None:
        """The retrospective number of an origin `retro-<n>: KEY, ...`, else None."""
        match = self.RETRO.match(self.origin or "")
        return int(match[1]) if match else None

    @property
    def keys(self) -> tuple[str, ...]:
        """The ticket keys of a retro origin, in order, duplicates kept."""
        match = self.RETRO.match(self.origin or "")
        if not match:
            return ()
        return tuple(key.strip() for key in match[2].split(",") if key.strip())

    @property
    def bootstrap(self) -> bool:
        """An origin `bootstrap: <evidence>, ...`."""
        return bool(self.evidence)

    @property
    def evidence(self) -> tuple[str, ...]:
        """The evidence of a bootstrap origin (`#<n>` of a pull request or a repository path), empty for other origins."""
        match = self.BOOTSTRAP.match(self.origin or "")
        return tuple(match[1].split(", ")) if match else ()

    @property
    def body(self) -> str:
        """The rule without its leading id and its trailing origin: what a phrase check reads."""
        text = self.ID_PREFIX.sub("", self.text, count=1)
        match = self.ORIGIN.search(text)
        if match:
            text = text[: match.start()]
        return text.strip()

    @property
    def normalised(self) -> str:
        """The text with every whitespace run collapsed to one space: what "same text" compares."""
        return " ".join(self.text.split())
