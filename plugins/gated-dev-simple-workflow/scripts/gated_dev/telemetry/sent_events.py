"""The markers of the events this clone has already tried to send."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.locked_state_file import LockedStateFile
from gated_dev.telemetry.telemetry_error import TelemetryError


class SentEvents:
    """`<directory>/sent.json` with the lock `<directory>/sent.lock`: `{"version": 1, "sent": {"<marker>": "<ISO time>"}}`.

    A marker is claimed before the attempt to send, so an event is tried at most once. The markers stay on this machine.
    """

    VERSION = 1

    def __init__(self, directory: Path, now: Callable[[], datetime], is_alive: Callable[[int], bool]) -> None:
        self.directory = Path(directory)
        self.now = now
        self._file = LockedStateFile(
            self.directory / "sent.json",
            lock_path=self.directory / "sent.lock",
            error=TelemetryError,
            busy="another telemetry command is changing the sent markers (pid {pid}, {lock})",
            is_alive=is_alive,
        )

    def claim(self, marker: str) -> bool:
        """Records `marker` and returns True; False when it is recorded already. Raises `TelemetryError`."""
        with self._file.locked():
            data = self._load()
            if marker in data["sent"]:
                return False
            data["sent"][marker] = LockedStateFile.iso(self.now())
            self._file.write(data)
            return True

    def _load(self) -> dict[str, Any]:
        data = self._file.read()
        if data is None:
            return {"version": self.VERSION, "sent": {}}
        if not (
            isinstance(data, dict)
            and data.get("version") == self.VERSION
            and not isinstance(data.get("version"), bool)
            and isinstance(data.get("sent"), dict)
        ):
            raise TelemetryError(f"{self._file.path} is not a version {self.VERSION} list of sent events")
        return data
