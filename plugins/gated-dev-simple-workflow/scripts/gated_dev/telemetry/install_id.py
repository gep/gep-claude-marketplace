"""The random id of this install, kept in a user-level state file."""

import os
import tempfile
import uuid
from collections.abc import Mapping
from pathlib import Path

from gated_dev.telemetry.telemetry_error import TelemetryError


class InstallId:
    """`<state directory>/gated-dev-simple-workflow/install-id`, one per user account, shared by every project.

    The state directory is `XDG_STATE_HOME` when it is absolute, else `HOME/.local/state` (both from `env`). The id is a
    version 4 UUID: random, derived from nothing. Error texts name the exception class, never the path.
    """

    FOLDER = "gated-dev-simple-workflow"
    FILE = "install-id"
    MODE = 0o600

    def __init__(self, env: Mapping[str, str]) -> None:
        self.env = env

    @property
    def path(self) -> Path:
        state = Path(self.env.get("XDG_STATE_HOME") or "")
        if state.is_absolute():
            return state / self.FOLDER / self.FILE
        home = Path(self.env.get("HOME") or "")
        if not home.is_absolute():
            raise TelemetryError("no home directory for the install id")
        return home / ".local" / "state" / self.FOLDER / self.FILE

    def read(self) -> str | None:
        """The stored id, or None when there is no state directory, no file or no version 4 UUID in it. Writes nothing."""
        try:
            path = self.path
        except TelemetryError:
            return None
        try:
            text = path.read_text(encoding="utf-8").strip()
            parsed = uuid.UUID(text)
        except (FileNotFoundError, ValueError):
            return None
        except OSError as error:
            raise TelemetryError(f"cannot read the install id ({type(error).__name__})") from error
        return text if parsed.version == 4 and str(parsed) == text else None

    def create(self) -> str:
        """The stored id, created first when there is none.

        The new file is written aside and linked into place, which fails when a file is there: an id another process wrote
        meanwhile is kept. A file that holds no id is replaced.
        """
        existing = self.read()
        if existing is not None:
            return existing
        path = self.path
        try:
            self._publish(path)
        except OSError as error:
            raise TelemetryError(f"cannot write the install id ({type(error).__name__})") from error
        created = self.read()
        if created is None:
            raise TelemetryError("cannot write the install id")
        return created

    def _publish(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                os.fchmod(handle.fileno(), self.MODE)
                handle.write(f"{uuid.uuid4()}\n")
            try:
                os.link(temporary, path)
            except FileExistsError:
                if self.read() is None:
                    os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
