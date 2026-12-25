"""The hygiene check over the files of a repository."""

from collections.abc import Iterable
from pathlib import Path

from dg_testkit.hygiene.allow_list_file import AllowListFile
from dg_testkit.hygiene.finding import Finding
from dg_testkit.hygiene.text_check import TextCheck
from dg_testkit.tracked_files import TrackedFiles


class TreeCheck:
    """Checks files of the repository at `root` with one allow-list; file names are relative to `root`."""

    def __init__(self, root: Path, allow_file: AllowListFile) -> None:
        self.root = root.resolve()
        self.files = TrackedFiles(self.root)
        self.list_path = allow_file.path.resolve()
        self.allow = allow_file.read()
        self.check = TextCheck(self.allow)

    def lines_of(self, file: str, text: str) -> list[str]:
        """The findings of one file, one line each, without those the list exempts."""
        return [finding.located(file) for finding in self.check.findings(text) if not self._accepted(file, finding)]

    def lines(self, files: Iterable[str]) -> list[str]:
        """The findings of all the files that hold text."""
        return [
            line
            for file in files
            if (text := self.files.text(file)) is not None
            for line in self.lines_of(file, text)
        ]

    def _accepted(self, file: str, finding: Finding) -> bool:
        if self.allow.exempts(file, finding):
            return True
        return self.root / file == self.list_path and self.allow.owns(finding)
