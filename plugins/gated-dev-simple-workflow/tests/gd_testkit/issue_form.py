"""A GitHub issue form, read line by line (no YAML library)."""

import re


class IssueForm:
    """A GitHub issue form as text: its top-level keys and the elements of `body`."""

    def __init__(self, text: str):
        self.text = text

    def top(self) -> dict[str, str]:
        return dict(re.findall(r"^(\w+):[ \t]*(.*)$", self.text, re.MULTILINE))

    def elements(self) -> list[str]:
        """The text of each `body` element; each starts with `type:`."""
        body = self.text.partition("\nbody:\n")[2]
        return [part for part in re.split(r"^  - ", body, flags=re.MULTILINE) if part.strip()]

    def fields(self) -> list[str]:
        """The elements the reporter fills in."""
        return [element for element in self.elements() if not element.startswith("type: markdown")]

    def value(self, element: str, key: str) -> str | None:
        match = re.search(rf"^ *{key}: (.+)$", element, re.MULTILINE)
        return match.group(1) if match else None

    def required(self, element: str) -> bool:
        return re.search(r"^    validations:\n      required: true$", element, re.MULTILINE) is not None

    def options(self, element: str) -> list[str]:
        block = re.search(r"^      options:\n((?:        - .+\n)+)", element, re.MULTILINE)
        return [line.strip().removeprefix("- ") for line in block.group(1).splitlines()] if block else []
