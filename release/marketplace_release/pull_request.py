"""A pull request and the version bump it asks for."""

import re
from dataclasses import dataclass
from typing import ClassVar

from marketplace_release.bump_level import BumpLevel


@dataclass(frozen=True)
class PullRequest:
    """A merged pull request, or a commit subject standing in for one (number None)."""

    LABELS: ClassVar[dict[str, BumpLevel]] = {
        "release:major": BumpLevel.MAJOR,
        "release:minor": BumpLevel.MINOR,
        "release:patch": BumpLevel.PATCH,
        "release:none": BumpLevel.NONE,
    }
    TITLE = re.compile(r"^(?P<type>[A-Za-z]+)(\([^)]*\))?(?P<bang>!)?:")

    number: int | None
    title: str
    labels: tuple[str, ...]

    def level(self) -> BumpLevel:
        from_labels = [self.LABELS[label] for label in self.labels if label in self.LABELS]
        if from_labels:
            return max(from_labels)
        return self._level_from_title()

    def _level_from_title(self) -> BumpLevel:
        match = self.TITLE.match(self.title)
        if match is None:
            return BumpLevel.PATCH
        if match["bang"]:
            return BumpLevel.MAJOR
        if match["type"] == "feat":
            return BumpLevel.MINOR
        return BumpLevel.PATCH
