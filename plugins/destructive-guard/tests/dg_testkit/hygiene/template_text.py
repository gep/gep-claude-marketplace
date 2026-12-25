"""A placeholder that stands for a value."""

import re


class TemplateText:
    """A text that is a template, such as `{host}`, `<name>`, `$USER` or `...`, and so names nothing."""

    PATTERN = r"(?:\{[^{}]*\}|\$\{?\w+\}?|<[^<>]*>|\.\.\.|…|\*+)"

    def __init__(self, text: str) -> None:
        self.text = text

    def matches(self) -> bool:
        """Whether the whole text is one template."""
        return re.fullmatch(self.PATTERN, self.text) is not None
