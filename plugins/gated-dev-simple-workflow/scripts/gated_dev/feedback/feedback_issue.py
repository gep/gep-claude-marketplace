"""The title, body and comment of the feedback issue for one note."""

from gated_dev.guidance.plugin_note import PluginNote


class FeedbackIssue:
    """The issue for the note `slug` with `values` (`PluginNote.values()`), seen with plugin `version`.

    Title and fields follow `.github/ISSUE_TEMPLATE/plugin-feedback.yml`; a text is written as GitHub renders that form.
    """

    LABEL = "plugin-feedback"
    TITLE = "[plugin-feedback] {area}: {pattern}"
    # The labels of the form in its order; the last four hold the texts of `PluginNote.ITEMS`.
    FIELDS = (
        "Area",
        "Pattern slug",
        "Plugin version",
        "What happened",
        "Numbers",
        "Suggested change",
        "Why guidance or config cannot solve it",
    )
    COMMENT_FIELDS = ("Plugin version", "Numbers")

    def __init__(self, slug: str, values: dict[str, str], version: str) -> None:
        self.slug = slug
        self.values = values
        self.version = version
        self.area, _, self.pattern = slug.partition("/")

    def title(self) -> str:
        return self.TITLE.format(area=self.area, pattern=self.pattern)

    def body(self) -> str:
        """The body of a new issue: every field of `FIELDS`."""
        return self._rendered(self.FIELDS)

    def comment(self) -> str:
        """The comment on an issue of the same title: the fields of `COMMENT_FIELDS`."""
        return self._rendered(self.COMMENT_FIELDS)

    def parts(self) -> list[tuple[str, str]]:
        """`(field, text)` of what differs from note to note, for the scrub.

        Area and pattern are two entries, so no entry holds the `/` between them, which a scrub could read as a path.
        """
        texts = {**self._texts(), "Pattern slug": self.pattern}
        return [(label, texts[label]) for label in self.FIELDS]

    def _texts(self) -> dict[str, str]:
        items = (self.values[item] for item in PluginNote.ITEMS)
        return dict(zip(self.FIELDS, (self.area, self.slug, self.version, *items), strict=True))

    def _rendered(self, labels: tuple[str, ...]) -> str:
        texts = self._texts()
        return "\n\n".join(f"### {label}\n\n{texts[label]}" for label in labels)
