"""The names that identify a project, its people and its machine."""

import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.scrub_entry import ScrubEntry
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.hygiene.remote_reference import RemoteReference
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class ProjectNames:
    """The scrub list of the repository with the main checkout `root` and the session's checkout `top`.

    `config` is the result of `TicketProject.read_config`; `user` and `host` are the names of the account and the machine.
    """

    # The plugin's own words. A top-level directory of such a name is matched only as a path; no setting changes the list.
    VOCABULARY = frozenset((*PluginNote.AREAS, "agents", "hooks", "references", "scripts", "skills", "templates", "tests"))

    # `<helper>::<address>`, `<scheme>://<address>` and `[<user>@]<host>:<path>`; `C:\` and `C:/` start a local path.
    HELPER = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*::")
    SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*)://")
    SCP = re.compile(r"(?![A-Za-z]:[\\/])(?:[^/]*@)?(\[[^\]]*\]|[^/:]+):(.*)")
    AFTER_PATH = re.compile(r"[?#]")
    SEPARATORS = re.compile(r"[\\/]")

    def __init__(self, root: str | Path, top: str | Path, config: dict[str, Any], run: ProcessRunner.Run, user: str, host: str) -> None:
        self.root = root
        self.top = top
        self.config = config
        self.run = run
        self.user = user
        self.host = host

    def entries(self) -> list[ScrubEntry]:
        """Every name once; one without a letter or a digit is left out. Raises `FeedbackError` when git fails."""
        found = [
            *self._remotes(),
            ScrubEntry("repository", Path(self.root).name),
            *self._directories(),
            *self._persons(),
            *(ScrubEntry("machine", name) for name in (self.user, self.host, self.host.split(".")[0])),
            ScrubEntry("tracker", (self.config["tracker"] or {}).get("site") or ""),
        ]
        return [entry for entry in dict.fromkeys(found) if any(char.isalnum() for char in entry.text)]

    def _remotes(self) -> list[ScrubEntry]:
        """The names in the fetch and push addresses of every remote."""
        urls = [
            url
            for name in self._lines("remote")
            for direction in ((), ("--push",))
            for url in self._lines("remote", "get-url", "--all", *direction, name)
        ]
        return [entry for url in dict.fromkeys(urls) for entry in self._address(url)]

    def _address(self, url: str) -> list[ScrubEntry]:
        """The names in one address; its user information is dropped before anything else is read."""
        helper = self.HELPER.match(url)
        url = url[helper.end() :] if helper else url
        scheme = self.SCHEME.match(url)
        if scheme:
            authority, slash, path = url[scheme.end() :].partition("/")
            host = authority.rpartition("@")[2]
            path = self._trimmed(self.AFTER_PATH.split(path, maxsplit=1)[0])
            if scheme[1].lower() == "file":
                return self._local(slash + path)
            return self._remote(host, slash, path)
        remote = self.SCP.fullmatch(url)
        return self._remote(remote[1], ":", self._trimmed(remote[2])) if remote else self._local(self._trimmed(url))

    def _remote(self, authority: str, separator: str, path: str) -> list[ScrubEntry]:
        host = authority[1:].split("]")[0] if authority.startswith("[") else authority.split(":")[0]
        github = host.lower().rstrip(".") in RemoteReference.GITHUB_HOSTS
        segments = [unquote(segment).lstrip("~") for segment in self.SEPARATORS.split(path)]
        return [
            *(ScrubEntry("repository", segment) for segment in reversed(segments)),
            ScrubEntry("remote", f"{authority}{separator}{path}" if path else authority),
            *(() if github else (ScrubEntry("remote", host),)),
        ]

    def _local(self, path: str) -> list[ScrubEntry]:
        return [ScrubEntry("repository", self.SEPARATORS.split(path)[-1]), ScrubEntry("remote", path)]

    def _trimmed(self, path: str) -> str:
        return path.rstrip("/").removesuffix(".git").rstrip("/")

    def _directories(self) -> list[ScrubEntry]:
        names = self._git("ls-tree", "-d", "-z", "--full-tree", "--name-only", "HEAD").split("\0")
        return [ScrubEntry("directory", name, path_only=name.casefold() in self.VOCABULARY) for name in names]

    def _persons(self) -> list[ScrubEntry]:
        """The authors of all commits and the configured user; an unset value is empty, not a failure of git."""
        authors = self._lines("log", "--all", "--no-show-signature", "--encoding=UTF-8", "--format=%an%n%ae")
        settings = [self._git("config", "--default", "", "--get", key).strip() for key in ("user.name", "user.email")]
        return [ScrubEntry("person", name) for name in dict.fromkeys((*authors, *settings))]

    def _lines(self, *argv: str) -> list[str]:
        return [line for line in self._git(*argv).split("\n") if line]

    def _git(self, *argv: str) -> str:
        try:
            return str(self.run("git", ["-C", str(self.top), *argv]).stdout)
        except (LaunchError, UnicodeError) as error:
            raise FeedbackError(f"cannot list the names of the project: {error}") from error
