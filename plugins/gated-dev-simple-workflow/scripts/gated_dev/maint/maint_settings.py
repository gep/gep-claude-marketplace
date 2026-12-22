"""The `retro`, `claudeMd` and `bootstrap` sections of the project config."""

import os
import re
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any

from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_kinds import MaintKinds


class MaintSettings:
    """Checks the maintenance sections of a config object and merges them over the defaults of `MaintKinds`.

    Imports no launcher module (`TicketProject` uses this class).
    """

    DELIVERIES = ("pr", "merge")
    BOOLEANS = frozenset(("enabled", "autoApply"))
    INTERVALS = frozenset(("every", "everyDays", "firstAfter", "outcomeDays", "prs"))

    def __init__(self, file: Path | str, kinds: MaintKinds | None = None) -> None:
        self.file = file
        self.kinds = kinds if kinds is not None else MaintKinds()

    def read(self, raw: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        """`{<configKey>: section}` for every kind, from the config object `raw`; a missing or null section is the defaults."""
        return {self.kinds.config_key(kind): self._section(kind, raw.get(self.kinds.config_key(kind))) for kind in self.kinds.names()}

    def _section(self, kind: str, raw: Any) -> dict[str, Any]:
        name = self.kinds.config_key(kind)
        section = deepcopy(self.kinds.spec(kind)["defaults"])
        if raw is None:
            return section
        if not isinstance(raw, dict):
            raise LaunchError(f"{self.file}: {name} must be an object")
        for key, value in raw.items():
            if key not in section:
                raise LaunchError(f'{self.file}: {name} has unknown key "{key}"')
            self._check(name, key, value)
            section[key] = value
        return section

    def _check(self, name: str, key: str, value: Any) -> None:
        where = f"{self.file}: {name}.{key}"
        if key in self.BOOLEANS:
            if not isinstance(value, bool):
                raise LaunchError(f"{where} must be true or false")
        elif key in self.INTERVALS:
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise LaunchError(f"{where} must be a positive integer")
        elif key == "delivery":
            if value not in self.DELIVERIES:
                raise LaunchError(f"{where} must be pr or merge")
        elif key == "files":
            self._check_files(where, value)

    def _check_files(self, where: str, value: Any) -> None:
        if value is None:
            return
        if not (isinstance(value, list) and all(isinstance(x, str) and x for x in value)):
            raise LaunchError(f"{where} must be null or a list of non-empty relative paths")
        for path in value:
            if os.path.isabs(path) or ".." in re.split(r"[\\/]", path):
                raise LaunchError(f"{where} must be null or a list of non-empty relative paths inside the repo ({path!r} is not)")
