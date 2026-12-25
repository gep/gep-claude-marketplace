"""A reference to something on another machine: a URL or an SSH remote."""

import re

from dg_testkit.hygiene.template_text import TemplateText


class RemoteReference:
    """One match of RemoteFinder, split into what the URL rule asks about.

    `host`, `owner` and `repository` are None when absent or a template; `authority_end` is where the authority
    ends in `text`.
    """

    GITHUB_HOSTS = (
        "github.com",
        "www.github.com",
        "ssh.github.com",
        "api.github.com",
        "raw.githubusercontent.com",
        "codeload.github.com",
        "gist.github.com",
    )
    PUNCTUATION = ".,;:!?)*_"
    BRACKETS = "]}"
    SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
    SSH = re.compile(r"[\w.-]+@[\w.-]+:")
    AUTHORITY = re.compile(r"[^/?#]*")
    AFTER_PATH = re.compile(r"[?#]")

    def __init__(self, text: str) -> None:
        self.text = text.rstrip(self.PUNCTUATION if "{" in text else self.PUNCTUATION + self.BRACKETS)
        scheme = self.SCHEME.match(self.text)
        start = scheme.end() if scheme else 0
        remote = None if scheme else self.SSH.match(self.text)
        if remote:
            self.authority_end = remote.end() - 1
            path = self.text[remote.end() :]
        else:
            self.authority_end = self.AUTHORITY.match(self.text, start).end()
            path = self.text[self.authority_end :]
        self.host = self._literal(self._host(self.text[start : self.authority_end]))
        self.owner, self.repository = (self._literal(name.removesuffix(".git")) for name in self._names(path))

    @property
    def github(self) -> bool:
        """Whether the host is one of GitHub's, where the owner and repository are what counts."""
        return self._host_name() in self.GITHUB_HOSTS

    def _host(self, authority: str) -> str:
        host = authority.rsplit("@", 1)[-1]
        if host.startswith("["):
            return host[1:].split("]", 1)[0]
        return host.split(":", 1)[0]

    def _host_name(self) -> str:
        return (self.host or "").lower().rstrip(".")

    def _names(self, path: str) -> tuple[str, str]:
        """The owner and the repository a GitHub path names, empty when it names none."""
        segments = [segment for segment in self.AFTER_PATH.split(path, maxsplit=1)[0].split("/") if segment]
        host = self._host_name()
        if host == "ssh.github.com" and segments and segments[0].isdigit():
            segments = segments[1:]
        first, second, third = [*segments, "", "", ""][:3]
        if host == "api.github.com":
            if first == "repos":
                return second, third
            return (second, "") if first in ("orgs", "users") else ("", "")
        return (second, "") if first in ("orgs", "users") else (first, second)

    def _literal(self, value: str) -> str | None:
        """The value, None when it is empty or a template."""
        return value if value and not TemplateText(value).matches() else None
