"""The set of GitHub issues a flow works through, as named by `--parent`."""

import hashlib
import re
import unicodedata

from gated_dev.launch_error import LaunchError


class GithubFlowSet:
    """`GH-<n>` (the sub-issues of an issue), `milestone:<title>` or `label:<name>`; anything else raises `LaunchError`.

    `kind` is `parent`, `milestone` or `label`; `value` is the issue number or the title/name as given. GitHub matches titles and
    labels without regard to case, so `name` (the flow's name) and `file_stem` (its state file) do not depend on it either.
    """

    ISSUE_KEY = re.compile(r"GH-([1-9][0-9]*)")
    MAX_SLUG = 40
    _NAMED = re.compile(r"(milestone|label):(.*)", re.IGNORECASE)
    _FORBIDDEN = frozenset(("Cc", "Cs"))
    """Unicode categories a title or name must not contain: control characters and undecodable bytes."""

    def __init__(self, text: str) -> None:
        self.kind, self.value = self._parse(text)

    def _parse(self, text: str) -> tuple[str, int | str]:
        issue = self.ISSUE_KEY.fullmatch(text)
        if issue:
            return "parent", int(issue[1])
        if any(unicodedata.category(c) in self._FORBIDDEN for c in text):
            raise self._error(text, "it contains a control character")
        named = self._NAMED.fullmatch(text)
        if not named:
            raise self._error(text)
        kind, value = named[1].lower(), named[2].strip()
        if not value:
            raise self._error(text, "the name is empty")
        if kind == "label" and "," in value:
            raise self._error(text, "GitHub reads a comma in a label filter as two labels")
        return kind, value

    def _error(self, text: str, why: str | None = None) -> LaunchError:
        detail = f" ({why})" if why else ""
        return LaunchError(f"{text!a} does not name a set of GitHub issues{detail}; use GH-<n>, milestone:<title> or label:<name>")

    @property
    def name(self) -> str:
        """The flow's name, as stored in its state and printed."""
        return f"GH-{self.value}" if self.kind == "parent" else f"{self.kind}:{str(self.value).lower()}"

    @property
    def file_stem(self) -> str:
        """Safe as a file name; the hash keeps names with the same slug apart."""
        if self.kind == "parent":
            return self.name
        slug = re.sub(r"[^a-z0-9]+", "-", str(self.value).lower())[: self.MAX_SLUG].strip("-")
        digest = hashlib.sha256(self.name.encode("utf-8")).hexdigest()[:8]
        return "-".join(part for part in (self.kind, slug, digest) if part)
