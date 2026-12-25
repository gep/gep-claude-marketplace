"""What the hygiene check accepts, and the names it excludes."""

import json
import re
from collections.abc import Mapping

from dg_testkit.hygiene.allow_list_error import AllowListError
from dg_testkit.hygiene.finding import Finding


class AllowList:
    """The validated content of an allow-list file.

    Every entry allows something, except `providers`: those are the excluded names.
    """

    LISTS = ("ticketPrefixes", "lookAlikes", "hosts", "githubRepositories", "emails", "paths", "mcpServers", "providers")
    EXEMPTIONS = "exemptions"
    EXEMPTION_KEYS = ("file", "rule", "text", "reason")
    ANY_BELOW = ("/*", "\\*")

    def __init__(self, data: Mapping) -> None:
        keys = (*self.LISTS, self.EXEMPTIONS)
        if not isinstance(data, Mapping) or set(data) != set(keys):
            raise AllowListError(f"an allow-list has exactly the keys {', '.join(keys)}")
        lists = {key: self._strings(key, data[key]) for key in self.LISTS}
        self.ticket_prefixes = lists["ticketPrefixes"]
        self.look_alikes = lists["lookAlikes"]
        self.hosts = tuple(self._host(entry) for entry in lists["hosts"])
        self.repositories = tuple(entry.lower() for entry in lists["githubRepositories"])
        self.emails = tuple(entry.lower() for entry in lists["emails"])
        self.paths = lists["paths"]
        self.servers = tuple(entry.lower() for entry in lists["mcpServers"])
        self.providers = lists["providers"]
        self.exemptions = self._exemptions(data[self.EXEMPTIONS])

    def allows_key(self, prefix: str, key: str) -> bool:
        """Whether the prefix of a ticket key is listed, or the whole key is a listed look-alike."""
        return prefix in self.ticket_prefixes or key in self.look_alikes

    def allows_host(self, host: str) -> bool:
        """Whether a host is listed; an entry with a leading dot covers the domain and its subdomains."""
        name = self._host(host)
        return any(
            name == entry or (entry.startswith(".") and (name == entry[1:] or name.endswith(entry)))
            for entry in self.hosts
        )

    def allows_repository(self, owner: str, repository: str | None) -> bool:
        """Whether a repository is listed; without a repository, whether the owner is in an entry."""
        owner = owner.lower()
        if repository is None:
            return any(entry.split("/")[0] == owner for entry in self.repositories)
        return f"{owner}/{repository.lower()}" in self.repositories or f"{owner}/*" in self.repositories

    def allows_email(self, address: str) -> bool:
        """Whether an address is listed."""
        return address.lower() in self.emails

    def allows_path(self, path: str) -> bool:
        """Whether a path is listed; a path with a `..` segment needs an entry of its own."""
        path = path.replace("\\\\", "\\")
        if path in self.paths:
            return True
        if ".." in re.split(r"[\\/]", path):
            return False
        return any(self._is_below(path, entry) for entry in self.paths if entry.endswith(self.ANY_BELOW))

    def allows_server(self, server: str) -> bool:
        """Whether the name of an MCP server is listed."""
        return server.lower() in self.servers

    def exempts(self, file: str, finding: Finding) -> bool:
        """Whether an exemption names this file, rule and text."""
        return any(
            (entry["file"], entry["rule"], entry["text"]) == (file, finding.rule, finding.text)
            for entry in self.exemptions
        )

    def owns(self, finding: Finding) -> bool:
        """For the list file only: whether the text is one of its own provider names or exemption texts."""
        if finding.text.lower() in (name.lower() for name in self.providers):
            return True
        return any(finding.text in (entry["text"], json.dumps(entry["text"])[1:-1]) for entry in self.exemptions)

    def _is_below(self, path: str, entry: str) -> bool:
        directory, separator = entry[:-2], entry[-2]
        return path == directory or path.startswith(directory + separator)

    def _host(self, host: str) -> str:
        return host.lower().rstrip(".")

    def _strings(self, key: str, value: object) -> tuple[str, ...]:
        if not isinstance(value, list) or not all(isinstance(entry, str) and entry for entry in value):
            raise AllowListError(f"{key} is a list of non-empty strings")
        return tuple(value)

    def _exemptions(self, value: object) -> tuple[dict[str, str], ...]:
        if not isinstance(value, list) or not all(self._is_exemption(entry) for entry in value):
            keys = ", ".join(self.EXEMPTION_KEYS)
            raise AllowListError(f"{self.EXEMPTIONS} is a list of objects with exactly the non-empty strings {keys}")
        return tuple(dict(entry) for entry in value)

    def _is_exemption(self, entry: object) -> bool:
        return (
            isinstance(entry, Mapping)
            and set(entry) == set(self.EXEMPTION_KEYS)
            and all(isinstance(value, str) and value for value in entry.values())
        )
