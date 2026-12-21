"""What one release run changes: plugin versions, the marketplace version, the commit and the tags."""

from marketplace_release.bump_level import BumpLevel
from marketplace_release.release_version import ReleaseVersion


class ReleasePlan:
    """The result of planning: current versions and the bump level of each plugin."""

    def __init__(
        self,
        current: dict[str, ReleaseVersion],
        levels: dict[str, BumpLevel],
        metadata: ReleaseVersion,
    ):
        self._current = dict(current)
        self._levels = dict(levels)
        self._metadata = metadata

    def _released(self) -> list[str]:
        return sorted(
            name
            for name, level in self._levels.items()
            if level > BumpLevel.NONE and name in self._current
        )

    def versions(self) -> dict[str, ReleaseVersion]:
        return {name: self._current[name].bumped(self._levels[name]) for name in self._released()}

    def metadata_version(self) -> ReleaseVersion | None:
        released = self._released()
        if not released:
            return None
        return self._metadata.bumped(max(self._levels[name] for name in released))

    def is_empty(self) -> bool:
        return not self._released()

    def commit_message(self) -> str:
        versions = self.versions()
        subject = ", ".join(f"{name} v{version}" for name, version in versions.items())
        return f"chore(release): {subject}\n\nmarketplace {self.metadata_version()}\n"

    def tags(self) -> list[str]:
        return [f"{name}/v{version}" for name, version in self.versions().items()]

    def as_json(self) -> dict:
        metadata = self.metadata_version()
        return {
            "plugins": {
                name: {
                    "from": str(self._current[name]),
                    "to": str(version),
                    "level": self._levels[name].name.lower(),
                }
                for name, version in self.versions().items()
            },
            "metadata": None if metadata is None else {"from": str(self._metadata), "to": str(metadata)},
            "tags": self.tags(),
            "commit_message": None if self.is_empty() else self.commit_message(),
        }
