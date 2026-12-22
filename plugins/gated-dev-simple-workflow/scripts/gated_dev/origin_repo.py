"""The GitHub repository behind the remote `origin`."""

import re
from pathlib import Path

from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class OriginRepo:
    """`owner/repo` of `origin` in the repository at `root`.

    Not the `{owner}/{repo}` placeholders of `gh`: in a fork those can resolve to an `upstream` remote.
    """

    _URL = re.compile(
        r"(?:(?:https?|ssh|git)://[^/]+/|(?:[^/@:\s]+@)?[^/@:\s]+:(?!//))"  # scheme and host, or the scp form (also a host alias)
        r"(?:[^\s?#]*/)?([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?"
    )

    def __init__(self, root: str | Path, run: ProcessRunner.Run = ProcessRunner.default_run) -> None:
        self.root = root
        self.run = run

    def slug(self) -> str:
        """`owner/repo`; raises `LaunchError` when there is no `origin` or its URL names no repository."""
        url = str(self.run("git", ["-C", str(self.root), "remote", "get-url", "origin"]).stdout).strip()
        match = self._URL.fullmatch(url)
        if not match or {match[1], match[2]} & {".", ".."}:
            # The URL is not printed: it can carry credentials.
            raise LaunchError(f"{self.root}: the URL of the remote origin does not name a GitHub repository (<owner>/<repo>)")
        return f"{match[1]}/{match[2]}"
