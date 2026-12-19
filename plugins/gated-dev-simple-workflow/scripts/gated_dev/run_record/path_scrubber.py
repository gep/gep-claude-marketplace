"""Removes absolute paths from the strings of a run record."""

import re


class PathScrubber:
    """Makes the worktree path repo-relative, the home directory `~` and any other absolute path `<path>`."""

    POSIX = re.compile(r"(?<![\w.~:/-])/[^\s/'\"`]+/[^\s'\"`]*")
    WINDOWS = re.compile(r"(?<![\w])[A-Za-z]:[\\/][^\s'\"`]*")
    PLACEHOLDER = "<path>"

    def __init__(self, worktree: str | None, home: str | None) -> None:
        self.worktree = self._normal(worktree)
        self.home = self._normal(home)

    def text(self, value: str) -> str:
        if self.worktree:
            value = value.replace(self.worktree + "/", "")
            value = re.sub(re.escape(self.worktree) + r"(?![\w.\-/])", ".", value)
        if self.home:
            value = re.sub(re.escape(self.home) + r"(?![\w.\-])", "~", value)
        value = self.POSIX.sub(self.PLACEHOLDER, value)
        return self.WINDOWS.sub(self.PLACEHOLDER, value)

    def value(self, obj):
        """A copy of `obj` with every string in nested dicts and lists scrubbed; keys stay."""
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, dict):
            return {key: self.value(item) for key, item in obj.items()}
        if isinstance(obj, list):
            return [self.value(item) for item in obj]
        return obj

    def _normal(self, path: str | None) -> str | None:
        path = (path or "").rstrip("/")
        return path or None
