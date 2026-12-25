"""The rule for paths of one machine."""

import re
from collections.abc import Iterator

from dg_testkit.hygiene.hygiene_rule import HygieneRule
from dg_testkit.hygiene.template_text import TemplateText


class LocalPathRule(HygieneRule):
    """An absolute path under a home directory or another machine-local root that is not listed."""

    NAME = "local-path"
    PATTERN = re.compile(
        r"(?:(?<=file://)|(?<=\\[nrt])|(?<![\w.~/$})\]*-]))"
        r"(?P<root>/(?:Users|home|root|private|var|tmp|opt|Volumes|mnt)/)"
        rf"(?:{TemplateText.PATTERN}|[^\s\"'`()<>{{}}\[\],;:|\\])+"
        r"|(?P<drive>(?<![A-Za-z0-9])[A-Za-z]:(?:\\{1,2}|/(?!/)))[^\s\"'`()<>|,;:]+"
    )
    SEPARATORS = re.compile(r"[\\/]+")

    def matches(self, line: str) -> Iterator[str]:
        for match in self.PATTERN.finditer(line):
            path = match.group(0).rstrip(".")
            root = match.group("root") or match.group("drive")
            if not self._names_nothing(path[len(root) :]) and not self.allow.allows_path(path):
                yield path

    def _names_nothing(self, below_root: str) -> bool:
        """Whether nothing follows the root but templates."""
        return all(TemplateText(part).matches() for part in self.SEPARATORS.split(below_root) if part)
