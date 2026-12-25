"""The source text of a ticket that is an issue of a tracker."""


class IssueText:
    """`title` and `body` of one issue (None without a body), put together as one Markdown text."""

    def __init__(self, title: str, body: str | None) -> None:
        self.title = title
        self.body = body

    @property
    def text(self) -> str:
        return f"# {self.title}\n\n{self.body or ''}"
