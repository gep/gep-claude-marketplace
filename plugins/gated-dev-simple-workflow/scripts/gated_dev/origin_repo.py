"""The GitHub repository behind the remote `origin`."""

import re
from pathlib import Path

from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class OriginRepo:
    """Host and `owner/repo` of `origin` in the repository at `root`.

    Not the `{owner}/{repo}` placeholders of `gh`: in a fork those can resolve to an `upstream` remote. The host goes to
    `gh api --hostname`: without it `gh` asks its default host, where another repository can have the same name.
    """

    _HOST = r"[A-Za-z0-9][A-Za-z0-9._-]*"
    _URL = re.compile(
        rf"(?:(?:https?|(?P<ssh>ssh)|git)://(?:[^/]*@)?(?P<host>{_HOST})(?::\d+)?/|(?:[^/@:\s]+@)?(?P<scp>{_HOST}):(?!//))"  # or the scp form
        r"(?:[^\s?#]*/)?(?P<owner>[A-Za-z0-9._-]+)/(?P<name>[A-Za-z0-9._-]+?)(?:\.git)?/?"
    )
    _GITHUB = "github.com"
    _GITHUB_NAMES = frozenset((_GITHUB, "www.github.com", "ssh.github.com"))
    """Names of github.com in a remote URL; `ssh.github.com` is its SSH endpoint on port 443."""

    def __init__(self, root: str | Path, run: ProcessRunner.Run = ProcessRunner.default_run) -> None:
        self.root = root
        self.run = run
        self._parts: re.Match[str] | None = None

    def slug(self) -> str:
        """`owner/repo`; raises `LaunchError` when there is no `origin` or its URL names no repository."""
        parts = self._origin()
        return f"{parts['owner']}/{parts['name']}"

    def host(self) -> str:
        """The host in lower case, without user and port, an SSH host alias resolved; raises like `slug`."""
        parts = self._origin()
        host = (parts["host"] or parts["scp"]).lower()
        if (parts["ssh"] or parts["scp"]) and host not in self._GITHUB_NAMES:
            host = self._ssh_host(parts["host"] or parts["scp"])
        return self._GITHUB if host in self._GITHUB_NAMES else host

    def _origin(self) -> re.Match[str]:
        if self._parts is None:
            url = str(self.run("git", ["-C", str(self.root), "remote", "get-url", "origin"]).stdout).strip()
            parts = self._URL.fullmatch(url)
            if not parts or {parts["owner"], parts["name"]} & {".", ".."}:
                # The URL is not printed: it can carry credentials.
                raise LaunchError(f"{self.root}: the URL of the remote origin does not name a GitHub repository (<owner>/<repo>)")
            self._parts = parts
        return self._parts

    def _ssh_host(self, name: str) -> str:
        """The `HostName` the SSH config gives `name`. Without an answer `name` stays, and `gh` then fails on an alias."""
        try:
            answer = str(self.run("ssh", ["-G", name]).stdout)
        except LaunchError:
            return name.lower()
        found = re.search(rf"^hostname ({self._HOST})$", answer, re.MULTILINE)
        return (found[1] if found else name).lower()
