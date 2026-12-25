"""The rule for URLs and SSH remotes."""

from collections.abc import Iterator

from dg_testkit.hygiene.hygiene_rule import HygieneRule
from dg_testkit.hygiene.remote_finder import RemoteFinder
from dg_testkit.hygiene.remote_reference import RemoteReference


class UrlRule(HygieneRule):
    """A host that is not listed; on GitHub, an owner and repository that are not listed."""

    NAME = "url"

    def matches(self, line: str) -> Iterator[str]:
        for _, _, reference in RemoteFinder(line):
            if reference.host is not None and not self._allows(reference):
                yield reference.text

    def _allows(self, reference: RemoteReference) -> bool:
        if not reference.github:
            return self.allow.allows_host(reference.host)
        return reference.owner is None or self.allow.allows_repository(reference.owner, reference.repository)
