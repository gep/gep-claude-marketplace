"""The `telemetry` key of the project config."""

from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch_error import LaunchError


class TelemetryConfig:
    """The `telemetry` object of the config file at `file`, checked and filled with the defaults."""

    DEFAULTS: ClassVar[dict[str, Any]] = {"enabled": False, "endpoint": None, "key": None}
    TEXT_KEYS = ("endpoint", "key")

    def __init__(self, raw: Any, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any]:
        """A fresh dict of the settings with the defaults filled in; raises `LaunchError` on invalid content. `None` means not set.

        No message holds a value: an endpoint or a key must not end up in an error text.
        """
        if self.raw is None:
            return dict(self.DEFAULTS)
        if not isinstance(self.raw, dict):
            raise LaunchError(f"{self.file}: telemetry must be an object")
        for key in self.raw:
            if key not in self.DEFAULTS:
                raise LaunchError(f'{self.file}: telemetry has unknown key "{key}"')
        telemetry = dict(self.DEFAULTS)
        for key, value in self.raw.items():
            if key == "enabled" and not isinstance(value, bool):
                raise LaunchError(f"{self.file}: telemetry.enabled must be true or false")
            if key in self.TEXT_KEYS and not (value is None or isinstance(value, str)):
                raise LaunchError(f"{self.file}: telemetry.{key} must be a string or null")
            telemetry[key] = value
        return telemetry
