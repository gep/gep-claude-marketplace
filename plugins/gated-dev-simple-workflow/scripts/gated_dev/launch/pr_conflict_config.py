"""The `resolvePrConflicts` and `maxConflictRounds` keys of the project config."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch_error import LaunchError


class PrConflictConfig:
    """The PR conflict keys of the config object `raw` of the file at `file`, checked and filled with the defaults."""

    DEFAULTS: ClassVar[dict[str, Any]] = {"resolvePrConflicts": True, "maxConflictRounds": 5}

    def __init__(self, raw: Mapping, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any]:
        """Exactly the two keys; raises `LaunchError` on invalid content. A missing key or `None` means the default."""
        settings = {key: default if self.raw.get(key) is None else self.raw[key] for key, default in self.DEFAULTS.items()}
        if not isinstance(settings["resolvePrConflicts"], bool):
            raise LaunchError(f"{self.file}: resolvePrConflicts must be true or false")
        rounds = settings["maxConflictRounds"]
        if not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 1:
            raise LaunchError(f"{self.file}: maxConflictRounds must be a positive integer")
        return settings
