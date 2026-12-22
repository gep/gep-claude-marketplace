"""The `tracker` key of the project config."""

import re
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch_error import LaunchError


class TrackerConfig:
    """The `tracker` object of the config file at `file`, checked and filled with the defaults of its type."""

    # What differs per tracker type. A GitHub tracker has no `site`: the repository is the one of `origin`.
    KEYS: ClassVar[dict[str, tuple[str, ...]]] = {
        "jira": ("type", "site", "statuses", "startFrom", "assign", "comments", "baseFromParent"),
        "github": ("type", "statuses", "startFrom", "assign", "comments", "baseFromParent"),
    }
    STATUSES: ClassVar[dict[str, dict[str, str]]] = {
        "jira": {"inProgress": "In Progress", "inReview": "In Review", "done": "Done"},
        "github": {"inProgress": "In progress", "inReview": "In review", "done": "Done"},
    }
    KEY_PATTERNS: ClassVar[dict[str, str]] = {"jira": r"^[A-Z][A-Z0-9]*-\d+$", "github": r"^GH-\d+$"}
    LABELS: ClassVar[dict[str, str]] = {"jira": "Jira", "github": "GitHub"}
    _SITE = re.compile(r"[A-Za-z0-9.-]+")

    def __init__(self, raw: Any, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any] | None:
        """The checked, normalised settings, or None when the key is not set; raises `LaunchError` on invalid content."""
        raw = self.raw
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise LaunchError(f"{self.file}: tracker must be an object")
        # The type comes first: the allowed keys depend on it.
        kind = self._kind()
        for key in raw:
            if key not in self.KEYS[kind]:
                raise LaunchError(f'{self.file}: tracker has unknown key "{key}"')
        site = self._site()
        statuses = self._statuses(kind)
        start_from = raw.get("startFrom")
        if start_from is not None and not (isinstance(start_from, list) and all(isinstance(x, str) and x for x in start_from)):
            raise LaunchError(f"{self.file}: tracker.startFrom must be a list of non-empty strings")
        for flag in ("assign", "comments"):
            if not isinstance(raw.get(flag, True), bool):
                raise LaunchError(f"{self.file}: tracker.{flag} must be true or false")
        return {
            "type": kind,
            **({"site": site} if "site" in self.KEYS[kind] else {}),
            "statuses": statuses,
            "startFrom": start_from,
            "assign": raw.get("assign", True),
            "comments": raw.get("comments", True),
            "baseFromParent": self._base_from_parent(),
        }

    def _kind(self) -> str:
        if "type" not in self.raw:
            raise LaunchError(f"{self.file}: tracker.type is required")
        kind = self.raw["type"]
        if not isinstance(kind, str) or kind not in self.KEYS:
            raise LaunchError(f"{self.file}: tracker.type {LaunchNaming._json(kind)} is not supported (use {' or '.join(self.KEYS)})")
        return kind

    def _site(self) -> str | None:
        site = self.raw.get("site")
        if site is not None and not (isinstance(site, str) and self._SITE.fullmatch(site)):
            raise LaunchError(f"{self.file}: tracker.site must be a host name without scheme or path")
        return site

    def _statuses(self, kind: str) -> dict[str, str | None]:
        """The status names of `kind` with the given ones over the defaults; only `inReview` may be null."""
        defaults = self.STATUSES[kind]
        given = self.raw.get("statuses", {})
        if not isinstance(given, dict):
            raise LaunchError(f"{self.file}: tracker.statuses must be an object")
        for key in given:
            if key not in defaults:
                raise LaunchError(f'{self.file}: tracker.statuses has unknown key "{key}"')
        statuses = {**defaults, **given}
        for key, value in statuses.items():
            if not (value is None and key == "inReview") and not (isinstance(value, str) and value):
                raise LaunchError(f"{self.file}: tracker.statuses.{key} must be a non-empty string")
        return statuses

    def _base_from_parent(self) -> str | None:
        base = self.raw.get("baseFromParent")
        if base is not None and not (
            isinstance(base, str) and "{parent}" in base and LaunchNaming._SAFE_REF.fullmatch(base.replace("{parent}", "PROJ-1").replace("*", "x"))
        ):
            raise LaunchError(f"{self.file}: tracker.baseFromParent must contain {{parent}} and only safe branch characters and *")
        return base
