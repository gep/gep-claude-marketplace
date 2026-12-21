"""The release headings of the README, compared with the plugin version instead of pinned to a number."""

import re


class ReleaseNotes:
    """Finds `### <title> (X.Y.Z, <month year>)` headings in README text and compares them with the plugin version."""

    VERSION = r"(\d+)\.(\d+)\.(\d+)"

    def __init__(self, readme_text: str, plugin_version: str):
        self.text = readme_text
        self.current = self._parts(plugin_version)

    def heading(self, title: str) -> str:
        """The full heading line of the section `title`; fails the assertion when there is none."""
        found = self._find(title)
        assert found, f"no release heading for {title!r}"
        return found.group(0)

    def version(self, title: str) -> tuple[int, int, int]:
        found = self._find(title)
        assert found, f"no release heading for {title!r}"
        return int(found.group(1)), int(found.group(2)), int(found.group(3))

    def reached(self, title: str) -> bool:
        """True when the version in the heading is not newer than the plugin version."""
        return self.version(title) <= self.current

    def names_an_earlier_release(self, prefix: str) -> bool:
        """True when the version that follows `prefix` in the text (for example `(until `) is not newer than the plugin."""
        found = re.search(re.escape(prefix) + self.VERSION, self.text)
        assert found, f"no version after {prefix!r}"
        return tuple(int(part) for part in found.groups()) <= self.current

    def _find(self, title: str) -> re.Match | None:
        return re.search(rf"^### {re.escape(title)} \({self.VERSION}, [^)\n]*\)$", self.text, re.MULTILINE)

    def _parts(self, text: str) -> tuple[int, int, int]:
        found = re.fullmatch(self.VERSION, text)
        assert found, f"not a version: {text!r}"
        return int(found.group(1)), int(found.group(2)), int(found.group(3))
