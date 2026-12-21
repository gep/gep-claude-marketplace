"""A plain X.Y.Z version."""

import re
from functools import total_ordering

from marketplace_release.bump_level import BumpLevel
from marketplace_release.release_error import ReleaseError


@total_ordering
class ReleaseVersion:
    """Immutable X.Y.Z; no pre-release suffix, no leading v."""

    PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")

    def __init__(self, text: str):
        match = self.PATTERN.fullmatch(text) if isinstance(text, str) else None
        if match is None:
            raise ReleaseError(f"not a version X.Y.Z: {text!r}")
        self._parts = (int(match[1]), int(match[2]), int(match[3]))

    def parts(self) -> tuple[int, int, int]:
        return self._parts

    def bumped(self, level: BumpLevel) -> ReleaseVersion:
        major, minor, patch = self._parts
        if level == BumpLevel.MAJOR:
            return ReleaseVersion(f"{major + 1}.0.0")
        if level == BumpLevel.MINOR:
            return ReleaseVersion(f"{major}.{minor + 1}.0")
        if level == BumpLevel.PATCH:
            return ReleaseVersion(f"{major}.{minor}.{patch + 1}")
        return ReleaseVersion(str(self))

    def __str__(self) -> str:
        return ".".join(str(part) for part in self._parts)

    def __repr__(self) -> str:
        return f"ReleaseVersion({str(self)!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ReleaseVersion):
            return NotImplemented
        return self._parts == other._parts

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, ReleaseVersion):
            return NotImplemented
        return self._parts < other._parts

    def __hash__(self) -> int:
        return hash(self._parts)
