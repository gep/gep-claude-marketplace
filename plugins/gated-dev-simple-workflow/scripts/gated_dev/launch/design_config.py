"""The `design` key of the project config."""

from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch_error import LaunchError


class DesignConfig:
    """The `design` object of the config file at `file`, checked and filled with the defaults."""

    DEFAULTS: ClassVar[dict[str, Any]] = {
        "when": "auto",
        "paths": [],
        "rules": [],
        "systemDocs": [],
        "mockups": True,
        "autoApprove": False,
    }
    WHEN = ("always", "never", "auto")
    LIST_KEYS = ("paths", "rules", "systemDocs")
    BOOLEAN_KEYS = ("mockups", "autoApprove")

    def __init__(self, raw: Any, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any]:
        """A fresh dict of the settings with the defaults filled in; raises `LaunchError` on invalid content. `None` means not set."""
        if self.raw is None:
            return self._defaults()
        if not isinstance(self.raw, dict):
            raise LaunchError(f"{self.file}: design must be an object")
        for key in self.raw:
            if key not in self.DEFAULTS:
                raise LaunchError(f'{self.file}: design has unknown key "{key}"')
        design = self._defaults()
        for key, value in self.raw.items():
            if key == "when" and value not in self.WHEN:
                raise LaunchError(f"{self.file}: design.when must be one of {', '.join(self.WHEN)}")
            if key in self.LIST_KEYS:
                if not (isinstance(value, list) and all(isinstance(x, str) and x for x in value)):
                    raise LaunchError(f"{self.file}: design.{key} must be a list of non-empty strings")
                value = list(value)
            if key in self.BOOLEAN_KEYS and not isinstance(value, bool):
                raise LaunchError(f"{self.file}: design.{key} must be true or false")
            design[key] = value
        return design

    def _defaults(self) -> dict[str, Any]:
        return {key: list(value) if isinstance(value, list) else value for key, value in self.DEFAULTS.items()}
