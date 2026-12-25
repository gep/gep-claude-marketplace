"""The `pluginFeedback` key of the project config."""

import re
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch_error import LaunchError


class PluginFeedbackConfig:
    """The `pluginFeedback` object of the config file at `file`, checked and filled with the defaults."""

    DEFAULTS: ClassVar[dict[str, Any]] = {"enabled": False, "repo": None}
    REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/(?P<name>[A-Za-z0-9._-]+)")
    NO_NAMES = (".", "..")

    def __init__(self, raw: Any, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any]:
        """A fresh dict of the settings with the defaults filled in; raises `LaunchError` on invalid content. `None` means not set."""
        if self.raw is None:
            return dict(self.DEFAULTS)
        if not isinstance(self.raw, dict):
            raise LaunchError(f"{self.file}: pluginFeedback must be an object")
        for key in self.raw:
            if key not in self.DEFAULTS:
                raise LaunchError(f'{self.file}: pluginFeedback has unknown key "{key}"')
        feedback = dict(self.DEFAULTS)
        for key, value in self.raw.items():
            if key == "enabled" and not isinstance(value, bool):
                raise LaunchError(f"{self.file}: pluginFeedback.enabled must be true or false")
            if key == "repo" and not (value is None or self._is_repo(value)):
                raise LaunchError(f'{self.file}: pluginFeedback.repo must be null or "<owner>/<name>"')
            feedback[key] = value
        return feedback

    def _is_repo(self, value: Any) -> bool:
        match = self.REPO.fullmatch(value) if isinstance(value, str) else None
        return match is not None and match["name"] not in self.NO_NAMES
