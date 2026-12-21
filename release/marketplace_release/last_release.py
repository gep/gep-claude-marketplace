"""The last release of a plugin: its newest tag, or the commit that last changed its version."""

import json

from marketplace_release.git_runner import GitRunner
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_version import ReleaseVersion


class LastRelease:
    """Finds where the previous release of `plugin` is in the history of `head`."""

    def __init__(self, git: GitRunner, plugin: str, head: str = "HEAD"):
        self._git = git
        self._plugin = plugin
        self._head = head

    def tag(self) -> str | None:
        """The highest tag `<plugin>/vX.Y.Z` merged into head; tags that are not versions are ignored."""
        prefix = f"{self._plugin}/v"
        listing = self._git.run("tag", "--list", f"{prefix}*", "--merged", self._head).split()
        found = []
        for name in listing:
            try:
                found.append((ReleaseVersion(name.removeprefix(prefix)), name))
            except ReleaseError:
                continue
        return max(found)[1] if found else None

    def commit(self) -> str | None:
        tag = self.tag()
        if tag is not None:
            return self._git.run("rev-parse", f"{tag}^{{commit}}").strip()
        return self._last_version_change()

    def _last_version_change(self) -> str | None:
        """The newest first-parent commit whose plugin.json version differs from its first parent's."""
        path = f"plugins/{self._plugin}/.claude-plugin/plugin.json"
        shas = self._git.run("rev-list", "--first-parent", self._head, "--", path).split()
        for sha in shas:
            parent = self._git.show(f"{sha}^1", path)
            if parent is None or self._version(self._git.show(sha, path)) != self._version(parent):
                return sha
        return None

    def _version(self, text: str | None) -> object:
        try:
            return json.loads(text or "").get("version")
        except (ValueError, AttributeError):
            return None
